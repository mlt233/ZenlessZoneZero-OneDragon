"""祸首歼灭战（CRUSH）扫荡模式：画面识别、进度解析与单场战斗操作。

基于 1920x1080 标准坐标系实测建档：
- 入口页（迷失之地-入口-常规）：「祸首歼灭战 / CRUSH」卡片区域
- 副本列表页：右上角双页签「战线巡查」「特遣突袭」+ 横向可滚动角色卡片（每张含 目标进度、低/高活性、未通关、角色名）
- 副本详情页：右上角「低活性 / 高活性」切换胶囊、右侧「歼灭行动·低/高活性」「未通关」、左侧「通关「歼灭行动·...」 0/1」、右下角「下一步」
- 角色试用预览页（防误入）：左上角「代理人攻略」+「试用」
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar

import cv2
from cv2.typing import MatLike

from one_dragon.base.geometry.point import Point
from one_dragon.base.geometry.rectangle import Rect
from one_dragon.base.matcher.match_result import MatchResult
from one_dragon.base.operation.operation import Operation
from one_dragon.base.operation.operation_edge import node_from
from one_dragon.base.operation.operation_node import operation_node
from one_dragon.base.operation.operation_round_result import OperationRoundResult
from one_dragon.utils.i18_utils import gt
from one_dragon.utils.log_utils import log
from zzz_od.operation.challenge_mission.exit_in_battle import ExitInBattle
from zzz_od.operation.zzz_operation import ZOperation

if TYPE_CHECKING:
    from zzz_od.context.zzz_context import ZContext


# 祸首歼灭战顶栏两个分类页签（按扫荡先后顺序）
CRUSH_TABS: tuple[str, ...] = ('战线巡查', '特遣突袭')

# 单个角色卡片内的两个活性难度（按扫荡先后顺序）
CRUSH_DIFFICULTIES: tuple[str, ...] = ('低活性', '高活性')

# 每个 (页签, 角色, 活性) 关卡最大尝试次数，避免高活性打不过时死循环
CRUSH_MAX_ATTEMPTS: int = 2

# 关键 UI 区域（1920x1080 基准）
RECT_ENTRY_CRUSH = Rect(740, 500, 1220, 740)
POS_ENTRY_CRUSH_FALLBACK = Point(975, 610)

RECT_LIST_TABS = Rect(1200, 10, 1780, 90)
RECT_LIST_CARDS_TEXT = Rect(60, 665, 1860, 880)
POS_LIST_TAB_FALLBACK: dict[str, Point] = {
    '战线巡查': Point(1350, 50),
    '特遣突袭': Point(1620, 50),
}
POS_LIST_RIGHT_ARROW = Point(1855, 540)
POS_LIST_LEFT_ARROW = Point(65, 540)
POS_TOP_LEFT_BACK = Point(116, 52)

RECT_DETAIL_DIFF_TABS = Rect(1470, 15, 1840, 85)
RECT_DETAIL_LOW_PILL = Rect(1490, 22, 1635, 78)
RECT_DETAIL_HIGH_PILL = Rect(1670, 22, 1815, 78)
POS_DETAIL_LOW_FALLBACK = Point(1562, 48)
POS_DETAIL_HIGH_FALLBACK = Point(1742, 48)

RECT_DETAIL_TITLE = Rect(1100, 160, 1620, 240)
RECT_DETAIL_STATUS = Rect(1120, 220, 1650, 275)
RECT_DETAIL_OBJECTIVES = Rect(270, 690, 1050, 910)
RECT_DETAIL_NEXT_BTN = Rect(1550, 980, 1880, 1070)
POS_DETAIL_NEXT_FALLBACK = Point(1720, 1028)

RECT_AGENT_SELECT_TOP_LEFT = Rect(200, 15, 450, 85)
RECT_AGENT_SELECT_CARD1 = Rect(1010, 0, 1280, 275)
RECT_SELECT_EDGE = Rect(1790, 400, 1915, 680)  # 选人 / 选邦布页右侧竖排银白「SELECT」栏
POS_AGENT_SELECT_CARD1 = Point(1145, 135)
POS_AGENT_SELECT_CONFIRM = Point(1855, 540)  # 右侧竖排「SELECT」确认按钮（代理人与邦布共用）
RECT_NO_AGENT_MODAL = Rect(740, 480, 1180, 565)
POS_NO_AGENT_MODAL_CONFIRM = Point(960, 626)
RECT_DEPLOY_1P_SLOT = Rect(300, 150, 700, 750)
RECT_DEPLOY_BANGBOO_SLOT = Rect(1580, 665, 1800, 885)
POS_DEPLOY_BANGBOO_SLOT = Point(1690, 775)
POS_DEPLOY_AGENT_SLOTS: tuple[Point, ...] = (
    Point(540, 380),   # 1P 左侧主槽位（实测编队卡片中心）
    Point(1000, 380),  # 2P 中间槽位
    Point(1480, 380),  # 3P 右侧槽位
)

# 卡片内文本分带 Y 坐标边界
_CARD_PROGRESS_Y = (665, 722)
_CARD_DIFF_Y = (718, 760)
_CARD_STATUS_Y = (755, 800)
_CARD_NAME_Y = (802, 875)
_CARD_X_MIN_VALID = 140
_CARD_X_MAX_VALID = 1780
_CARD_CLUSTER_DX = 185

_PROGRESS_RE = re.compile(r'(\d+)\s*/\s*(\d+)')
_TIME_RECORD_RE = re.compile(r'\d+\s*[分:]\s*\d+')
_CLEARED_KEYWORDS: tuple[str, ...] = ('最佳时间', '已通关', '已完成', '已达成')
_NON_NAME_TOKENS = (
    '目标进度',
    '低活性',
    '高活性',
    '未通关',
    '已通关',
    '已完成',
    '已达成',
    '最佳时间',
    'NEW',
    'LOCK',
)


def _has_cleared_text(text: str) -> bool:
    """判断状态文本是否体现已通关（如「最佳时间 02分36秒」「已通关」「已完成」等）。"""
    if not text or '未通关' in text:
        return False
    return any(kw in text for kw in _CLEARED_KEYWORDS) or _TIME_RECORD_RE.search(text) is not None


@dataclass
class CrushTabInfo:
    """祸首歼灭战列表页顶栏页签状态。"""

    active_tab: str | None
    tab_centers: dict[str, Point]


@dataclass
class CrushCardInfo:
    """祸首歼灭战列表页中单张可见角色卡片的解析结果。"""

    name: str
    center_x: int
    click_pos: Point
    progress_done: int | None
    progress_total: int | None
    difficulty_text: str
    status_text: str

    @property
    def has_uncleared_tag(self) -> bool:
        return '未通关' in self.status_text

    @property
    def is_definitely_cleared(self) -> bool:
        """
        判定卡片是否确定已全部通关（无需点入详情页二次确认）：
        1. 明确标示了「未通关」 -> 绝非已通关；
        2. 目标进度已满（如 6/6） -> 确定已通关；
        3. 显示「高活性」且「已通关/已完成」 -> 说明低/高活性均已通关。
        """
        if self.has_uncleared_tag:
            return False
        if (
            self.progress_done is not None
            and self.progress_total is not None
            and self.progress_total > 0
            and self.progress_done >= self.progress_total
        ):
            return True
        combined = f'{self.difficulty_text} {self.status_text}'
        return '高活性' in combined and _has_cleared_text(combined)

    @property
    def needs_check(self) -> bool:
        """是否需要进入该角色卡片详情页挑战或核验高活性。"""
        return not self.is_definitely_cleared


@dataclass
class CrushDetailInfo:
    """祸首歼灭战详情页（「歼灭行动·低/高活性」）的解析结果。"""

    active_diff: str | None
    is_cleared: bool | None
    status_text: str
    low_pos: Point
    high_pos: Point
    next_pos: Point


def _rect_yellow_ratio(screen_rgb: MatLike, rect: Rect) -> float:
    """计算指定区域内高亮黄色胶囊像素占比（用于识别选中的顶栏页签）。"""
    h, w = screen_rgb.shape[:2]
    x1 = max(0, min(w - 1, rect.x1))
    y1 = max(0, min(h - 1, rect.y1))
    x2 = max(x1 + 1, min(w, rect.x2))
    y2 = max(y1 + 1, min(h, rect.y2))
    patch = screen_rgb[y1:y2, x1:x2]
    if patch.size == 0:
        return 0.0
    hsv = cv2.cvtColor(patch, cv2.COLOR_RGB2HSV)
    mask = (
        (hsv[:, :, 0] >= 18)
        & (hsv[:, :, 0] <= 42)
        & (hsv[:, :, 1] >= 120)
        & (hsv[:, :, 2] >= 160)
    )
    return float(mask.mean())


def _rect_colorful_ratio(screen_rgb: MatLike, rect: Rect) -> float:
    """计算指定区域内有色高亮像素占比（用于区分激活态胶囊、已装代理人/邦布立绘与暗灰空槽）。"""
    h, w = screen_rgb.shape[:2]
    x1 = max(0, min(w - 1, rect.x1))
    y1 = max(0, min(h - 1, rect.y1))
    x2 = max(x1 + 1, min(w, rect.x2))
    y2 = max(y1 + 1, min(h, rect.y2))
    patch = screen_rgb[y1:y2, x1:x2]
    if patch.size == 0:
        return 0.0
    hsv = cv2.cvtColor(patch, cv2.COLOR_RGB2HSV)
    mask = (hsv[:, :, 1] >= 60) & (hsv[:, :, 2] >= 70)
    return float(mask.mean())


def _rect_bright_ratio(screen_rgb: MatLike, rect: Rect) -> float:
    """计算指定区域内高亮像素（V>=160）占比（用于识别右侧银白 SELECT 栏及已装槽位）。"""
    h, w = screen_rgb.shape[:2]
    x1 = max(0, min(w - 1, rect.x1))
    y1 = max(0, min(h - 1, rect.y1))
    x2 = max(x1 + 1, min(w, rect.x2))
    y2 = max(y1 + 1, min(h, rect.y2))
    patch = screen_rgb[y1:y2, x1:x2]
    if patch.size == 0:
        return 0.0
    hsv = cv2.cvtColor(patch, cv2.COLOR_RGB2HSV)
    return float((hsv[:, :, 2] >= 160).mean())


def find_crush_entry_click_pos(ctx: ZContext, screen: MatLike) -> Point | None:
    """在「迷失之地-入口-常规」中定位「祸首歼灭战 / CRUSH」卡片点击坐标。"""
    ocr_list = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_ENTRY_CRUSH,
        crop_first=True,
    )
    for mr in ocr_list:
        txt = (mr.data or '').strip().upper()
        if '祸首' in txt or '歼灭战' in txt or 'CRUSH' in txt:
            return mr.center
    return None


def is_crush_agent_select_screen(ctx: ZContext, screen: MatLike) -> bool:
    """判断当前画面是否为出战代理人选择页（左上角「代理人攻略」，右侧有「SELECT」确认栏）。"""
    ocr_list = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_AGENT_SELECT_TOP_LEFT,
        crop_first=True,
    )
    return any('代理人攻略' in (mr.data or '') for mr in ocr_list)


def is_crush_agent_card1_highlighted(screen: MatLike) -> bool:
    """判断代理人 / 邦布选择页第 1 张卡片（默认唯一可选试用角色/邦布）是否已处于黄色高亮选中态。"""
    return _rect_yellow_ratio(screen, RECT_AGENT_SELECT_CARD1) >= 0.06


def has_crush_select_edge_bar(screen: MatLike) -> bool:
    """判断右侧边缘是否存在银白色竖排「SELECT」确认栏（代理人与邦布选择页共用特征）。"""
    return (
        _rect_bright_ratio(screen, RECT_SELECT_EDGE) >= 0.40
        and _rect_colorful_ratio(screen, RECT_SELECT_EDGE) <= 0.08
    )


def is_crush_1p_equipped(screen: MatLike) -> bool:
    """在「通用-出战」编队画面判断 1P 主槽位是否已编入代理人（空槽 colorful=0/bright=0，已装 >=0.25）。"""
    return (
        _rect_colorful_ratio(screen, RECT_DEPLOY_1P_SLOT) >= 0.05
        or _rect_bright_ratio(screen, RECT_DEPLOY_1P_SLOT) >= 0.08
    )


def is_crush_bangboo_equipped(screen: MatLike) -> bool:
    """在「通用-出战」编队画面判断右下角圆形邦布槽位是否已装备邦布（空槽约 0，已装 >=0.22）。"""
    return (
        _rect_colorful_ratio(screen, RECT_DEPLOY_BANGBOO_SLOT) >= 0.06
        or _rect_bright_ratio(screen, RECT_DEPLOY_BANGBOO_SLOT) >= 0.08
    )


def is_crush_no_agent_modal(ctx: ZContext, screen: MatLike) -> bool:
    """判断是否弹出了「至少选择1位代理人出战」提示弹窗。"""
    ocr_list = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_NO_AGENT_MODAL,
        crop_first=True,
    )
    for mr in ocr_list:
        txt = (mr.data or '').replace(' ', '')
        if '至少选择' in txt or ('选择' in txt and '代理人出战' in txt):
            return True
    return False


def parse_crush_tabs(ctx: ZContext, screen: MatLike) -> CrushTabInfo:
    """解析祸首歼灭战列表页顶栏「战线巡查 / 特遣突袭」页签位置与激活状态。"""
    ocr_list = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_LIST_TABS,
        crop_first=True,
    )
    tab_centers: dict[str, Point] = {}
    tab_scores: dict[str, float] = {}

    for mr in ocr_list:
        txt = (mr.data or '').replace(' ', '')
        for tab_name in CRUSH_TABS:
            if tab_name in txt or (tab_name == '战线巡查' and '巡查' in txt) or (
                tab_name == '特遣突袭' and '突袭' in txt
            ):
                tab_centers[tab_name] = mr.center
                pill_rect = Rect(
                    mr.rect.x1 - 35,
                    max(15, mr.rect.y1 - 12),
                    mr.rect.x2 + 40,
                    min(85, mr.rect.y2 + 12),
                )
                tab_scores[tab_name] = _rect_yellow_ratio(screen, pill_rect)

    active_tab: str | None = None
    if tab_scores:
        best_tab, best_score = max(tab_scores.items(), key=lambda kv: kv[1])
        if best_score >= 0.25:
            active_tab = best_tab

    return CrushTabInfo(active_tab=active_tab, tab_centers=tab_centers)


def is_crush_list_screen(ctx: ZContext, screen: MatLike) -> bool:
    """判断当前画面是否为祸首歼灭战角色卡片列表页。"""
    tab_info = parse_crush_tabs(ctx, screen)
    return len(tab_info.tab_centers) >= 1


def _is_valid_card_name(text: str) -> bool:
    cleaned = text.strip()
    if not cleaned:
        return False
    if _PROGRESS_RE.search(cleaned):
        return False
    upper = cleaned.upper()
    return all(token not in upper for token in _NON_NAME_TOKENS)


def _extract_progress(text: str) -> tuple[int, int] | None:
    m = _PROGRESS_RE.search(text)
    if m is None:
        return None
    return int(m.group(1)), int(m.group(2))


def scan_crush_cards(ctx: ZContext, screen: MatLike) -> list[CrushCardInfo]:
    """
    扫描祸首歼灭战列表页当前可见的完整角色卡片，按从左到右排序返回。
    自动忽略屏幕左右边缘被截断的半张卡片。
    """
    ocr_list = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_LIST_CARDS_TEXT,
        crop_first=True,
    )
    if not ocr_list:
        return []

    # 1. 找到所有有效角色名锚点（位于卡片底部 Y=802..875 且横向未贴边截断）
    name_anchors: list[MatchResult] = []
    for mr in ocr_list:
        cy = mr.center.y
        cx = mr.center.x
        txt = (mr.data or '').strip()
        if (
            _CARD_NAME_Y[0] <= cy <= _CARD_NAME_Y[1]
            and _CARD_X_MIN_VALID <= cx <= _CARD_X_MAX_VALID
            and _is_valid_card_name(txt)
        ):
            name_anchors.append(mr)

    # 按 X 排序，并对极近的拆分文本合并（例如带符号的名字）
    name_anchors.sort(key=lambda m: m.center.x)
    merged_anchors: list[tuple[str, int]] = []
    for mr in name_anchors:
        txt = (mr.data or '').strip()
        cx = mr.center.x
        if merged_anchors and abs(cx - merged_anchors[-1][1]) < 120:
            prev_name, prev_x = merged_anchors[-1]
            merged_anchors[-1] = (prev_name + txt, (prev_x + cx) // 2)
        else:
            merged_anchors.append((txt, cx))

    cards: list[CrushCardInfo] = []
    for char_name, cx in merged_anchors:
        progress_done: int | None = None
        progress_total: int | None = None
        diff_parts: list[str] = []
        status_parts: list[str] = []

        for mr in ocr_list:
            if abs(mr.center.x - cx) > _CARD_CLUSTER_DX:
                continue
            cy = mr.center.y
            txt = (mr.data or '').strip()
            if not txt:
                continue

            if _CARD_PROGRESS_Y[0] <= cy <= _CARD_PROGRESS_Y[1]:
                parsed = _extract_progress(txt)
                if parsed is not None:
                    progress_done, progress_total = parsed
            elif _CARD_DIFF_Y[0] <= cy <= _CARD_DIFF_Y[1]:
                diff_parts.append(txt)
            elif _CARD_STATUS_Y[0] <= cy <= _CARD_STATUS_Y[1]:
                status_parts.append(txt)

        cards.append(
            CrushCardInfo(
                name=char_name,
                center_x=cx,
                click_pos=Point(cx, 540),
                progress_done=progress_done,
                progress_total=progress_total,
                difficulty_text=' '.join(diff_parts),
                status_text=' '.join(status_parts),
            )
        )

    return cards


def is_crush_detail_screen(ctx: ZContext, screen: MatLike) -> bool:
    """判断当前画面是否为祸首歼灭战单角色详情页（「歼灭行动·低/高活性」）。"""
    title_ocr = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_DETAIL_TITLE,
        crop_first=True,
    )
    if any('歼灭行动' in (mr.data or '') for mr in title_ocr):
        return True

    diff_ocr = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_DETAIL_DIFF_TABS,
        crop_first=True,
    )
    has_low = any('低活性' in (mr.data or '') for mr in diff_ocr)
    has_high = any('高活性' in (mr.data or '') for mr in diff_ocr)
    return has_low and has_high


def parse_crush_detail(ctx: ZContext, screen: MatLike) -> CrushDetailInfo:
    """
    解析祸首歼灭战详情页的当前活性、通关状态及关键按钮坐标。
    通关状态同时校验：
    1. 右侧副标题（未通关 / 已通关）
    2. 左侧目标列表「通关「歼灭行动·...」 0/1 或 1/1」
    """
    # 1. 识别右上角低/高活性切换按钮坐标
    low_pos = POS_DETAIL_LOW_FALLBACK
    high_pos = POS_DETAIL_HIGH_FALLBACK
    diff_ocr = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_DETAIL_DIFF_TABS,
        crop_first=True,
    )
    for mr in diff_ocr:
        txt = (mr.data or '').replace(' ', '')
        if '低活性' in txt:
            low_pos = mr.center
        elif '高活性' in txt:
            high_pos = mr.center

    # 2. 识别当前激活活性（优先看右侧标题「歼灭行动·低/高活性」，其次看胶囊高亮色彩）
    active_diff: str | None = None
    title_ocr = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_DETAIL_TITLE,
        crop_first=True,
    )
    for mr in title_ocr:
        txt = (mr.data or '').replace(' ', '')
        if '低活性' in txt:
            active_diff = '低活性'
            break
        if '高活性' in txt:
            active_diff = '高活性'
            break

    if active_diff is None:
        low_color = _rect_colorful_ratio(screen, RECT_DETAIL_LOW_PILL)
        high_color = _rect_colorful_ratio(screen, RECT_DETAIL_HIGH_PILL)
        if low_color > high_color and low_color >= 0.15:
            active_diff = '低活性'
        elif high_color > low_color and high_color >= 0.15:
            active_diff = '高活性'

    # 3. 识别右侧状态副标题（未通关 / 最佳时间 XX分XX秒 / 已通关）
    status_ocr = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_DETAIL_STATUS,
        crop_first=True,
    )
    status_text = ' '.join((mr.data or '').strip() for mr in status_ocr if mr.data).strip()
    is_cleared: bool | None = None
    if '未通关' in status_text:
        is_cleared = False
    elif _has_cleared_text(status_text):
        is_cleared = True

    # 4. 交叉验证左侧「通关「歼灭行动·...」 X/1」目标进度
    if is_cleared is None:
        obj_ocr = ctx.ocr_service.get_ocr_result_list(
            image=screen,
            rect=RECT_DETAIL_OBJECTIVES,
            crop_first=True,
        )
        clear_row_y: int | None = None
        for mr in obj_ocr:
            txt = (mr.data or '').replace(' ', '')
            if '通关' in txt and '歼灭行动' in txt:
                clear_row_y = mr.center.y
                parsed = _extract_progress(txt)
                if parsed is not None:
                    is_cleared = parsed[0] >= parsed[1] and parsed[1] > 0
                break
        if is_cleared is None and clear_row_y is not None:
            found_row_progress = False
            for mr in obj_ocr:
                if abs(mr.center.y - clear_row_y) <= 32:
                    parsed = _extract_progress(mr.data or '')
                    if parsed is not None:
                        found_row_progress = True
                        is_cleared = parsed[0] >= parsed[1] and parsed[1] > 0
                        break
            # 若已看到「通关「歼灭行动·...」」一行且右侧不再显示 0/1（达标后变为对勾图标），且无「未通关」，视为已通关
            if not found_row_progress and '未通关' not in status_text:
                is_cleared = True

    # 5. 识别右下角「下一步」按钮
    next_pos = POS_DETAIL_NEXT_FALLBACK
    next_ocr = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_DETAIL_NEXT_BTN,
        crop_first=True,
    )
    for mr in next_ocr:
        if '下一步' in (mr.data or '').replace(' ', ''):
            next_pos = mr.center
            break

    return CrushDetailInfo(
        active_diff=active_diff,
        is_cleared=is_cleared,
        status_text=status_text,
        low_pos=low_pos,
        high_pos=high_pos,
        next_pos=next_pos,
    )


class CrushDeploy(ZOperation):
    """
    祸首歼灭战专用出战操作：
    自动确保 1P 试用代理人与邦布均已编入后再点击「出战」。
    1. 代理人选择页（左上角「代理人攻略」+ 右侧 SELECT）或邦布选择页（右侧 SELECT 栏）：
       确认首位卡片高亮（未高亮先点首位卡片）-> 点击右侧 SELECT 确认加入编队；
    2. 「通用-出战」编队页：
       - 若 1P 槽位为空（或触发「至少选择1位代理人出战」弹窗）-> 点击 1P 槽位 (540, 380) 选入代理人；
       - 若邦布槽位为空 -> 点击右下角圆形邦布槽位 (1690, 775) 选入邦布（若点 2 次未跳转则视为无可用/锁定邦布，直接跳过）；
       - 代理人与邦布均就绪后点击「出战」，并自动处理「队员数量少 / 等级低」确认弹窗。
    """

    def __init__(self, ctx: ZContext):
        ZOperation.__init__(self, ctx, op_name=gt('祸首歼灭战-选人出战'))
        self._agent_selected: bool = False
        self._need_select_agent: bool = False
        self._bangboo_done: bool = False
        self._selecting_bangboo: bool = False
        self._bangboo_open_attempts: int = 0
        self._deploy_click_streak: int = 0
        self._slot_click_idx: int = 0
        self._no_deploy_btn_streak: int = 0

    @operation_node(name='选人并出战', is_start_node=True, node_max_retry_times=35, timeout_seconds=120)
    def select_and_deploy(self) -> OperationRoundResult:
        deploy_btn = self.round_by_find_area(self.last_screenshot, '通用-出战', '按钮-出战')

        # 1. 已经在代理人选择页或邦布选择页（右侧竖排银白「SELECT」确认栏）
        on_agent_select = is_crush_agent_select_screen(self.ctx, self.last_screenshot)
        on_bangboo_select = (
            not on_agent_select
            and not deploy_btn.is_success
            and has_crush_select_edge_bar(self.last_screenshot)
            and not is_crush_list_screen(self.ctx, self.last_screenshot)
            and not is_crush_detail_screen(self.ctx, self.last_screenshot)
        )
        if on_agent_select or on_bangboo_select:
            self._no_deploy_btn_streak = 0
            target_label = '邦布' if (on_bangboo_select or self._selecting_bangboo) else '代理人'
            if not is_crush_agent_card1_highlighted(self.last_screenshot):
                log.info('祸首歼灭战选%s: 点击首位可选卡片', target_label)
                self.ctx.controller.click(POS_AGENT_SELECT_CARD1)
                return self.round_wait(f'选中首位{target_label}', wait=0.6)

            log.info('祸首歼灭战选%s: 首位卡片已高亮，点击右侧 SELECT 加入出战编队', target_label)
            self.ctx.controller.click(POS_AGENT_SELECT_CONFIRM)
            if target_label == '邦布':
                self._bangboo_done = True
                self._selecting_bangboo = False
            else:
                self._agent_selected = True
                self._need_select_agent = False
            self._deploy_click_streak = 0
            return self.round_wait(f'点击SELECT确认选{target_label}', wait=1.0)

        # 2. 检测「至少选择1位代理人出战」弹窗：先点确认关闭，再标记需要进入选人页
        if is_crush_no_agent_modal(self.ctx, self.last_screenshot):
            log.info('祸首歼灭战出战: 识别到「至少选择1位代理人出战」弹窗，点确认后前往选人')
            self._need_select_agent = True
            self._agent_selected = False
            self._deploy_click_streak = 0
            self._no_deploy_btn_streak = 0
            self.ctx.controller.click(POS_NO_AGENT_MODAL_CONFIRM)
            return self.round_wait('关闭未选代理人提示弹窗', wait=0.8)

        # 3. 处理其他可能弹出的出战确认对话框
        if self.round_by_find_area(
            self.last_screenshot, '通用-出战', '标题-驱动盘数量已达到可拥有上限'
        ).is_success:
            return self.round_fail('驱动盘数量已达到可拥有上限')

        confirm_less = self.round_by_find_and_click_area(
            self.last_screenshot, '通用-出战', '按钮-队员数量少-确认', success_wait=1.0
        )
        if confirm_less.is_success:
            return self.round_wait(confirm_less.status, wait=1.0)

        confirm_low = self.round_by_find_and_click_area(
            self.last_screenshot, '通用-出战', '按钮-等级低-确定并出战', success_wait=1.0
        )
        if confirm_low.is_success:
            return self.round_wait(confirm_low.status, wait=1.0)

        # 4. 已直接进入战斗画面
        if self.round_by_find_area(self.last_screenshot, '战斗画面', '按键-普通攻击').is_success:
            return self.round_success('已进入战斗')

        # 5. 位于「通用-出战」编队画面
        if deploy_btn.is_success:
            self._no_deploy_btn_streak = 0
            self._selecting_bangboo = False

            # 5a. 优先检查 1P 代理人是否已编入
            agent_ready = self._agent_selected or is_crush_1p_equipped(self.last_screenshot)
            if self._need_select_agent or not agent_ready:
                slot_pos = POS_DEPLOY_AGENT_SLOTS[self._slot_click_idx % len(POS_DEPLOY_AGENT_SLOTS)]
                self._slot_click_idx += 1
                log.info(
                    '祸首歼灭战出战: 1P 槽位未编入代理人，点击编队槽位 %s 打开选人页',
                    slot_pos,
                )
                self.ctx.controller.click(slot_pos)
                return self.round_wait('打开代理人选择页', wait=1.0)

            # 5b. 代理人就绪后，检查右下角邦布槽位是否已装备邦布
            if not self._bangboo_done:
                if is_crush_bangboo_equipped(self.last_screenshot):
                    log.info('祸首歼灭战出战: 已检测到邦布就绪')
                    self._bangboo_done = True
                elif self._bangboo_open_attempts >= 2:
                    log.info('祸首歼灭战出战: 邦布槽位未打开选择页（可能不可选/未解锁），跳过邦布直接出战')
                    self._bangboo_done = True
                else:
                    self._bangboo_open_attempts += 1
                    self._selecting_bangboo = True
                    log.info(
                        '祸首歼灭战出战: 邦布槽位为空，点击邦布槽位 %s 选择邦布 (第 %d 次)',
                        POS_DEPLOY_BANGBOO_SLOT,
                        self._bangboo_open_attempts,
                    )
                    self.ctx.controller.click(POS_DEPLOY_BANGBOO_SLOT)
                    return self.round_wait('打开邦布选择页', wait=1.0)

            # 5c. 代理人与邦布均已处理完毕，点击出战
            clicked = self.round_by_find_and_click_area(
                self.last_screenshot, '通用-出战', '按钮-出战', success_wait=0.8
            )
            if clicked.is_success:
                self._deploy_click_streak += 1
                return self.round_wait('点击出战', wait=0.8)
            return self.round_retry('点击出战失败', wait=0.8)

        # 6. 出战按钮已消失：等待 3 轮确认无「至少选择1位代理人」等弹窗后判定出战成功
        if self._deploy_click_streak > 0:
            self._no_deploy_btn_streak += 1
            if self._no_deploy_btn_streak >= 3:
                return self.round_success('出战成功')
            return self.round_wait('等待出战确认', wait=0.8)

        # 7. 若处于邦布选择页但未命中右侧 SELECT 栏，兜底检查右下角「选择 / 确认 / 装备」按钮
        if self._selecting_bangboo:
            btn_ocr = self.ctx.ocr_service.get_ocr_result_list(
                image=self.last_screenshot,
                rect=Rect(1480, 950, 1890, 1070),
                crop_first=True,
            )
            for kw in ('选择', '装备', '确认', '确定'):
                for mr in btn_ocr:
                    if kw in (mr.data or '').replace(' ', ''):
                        self.ctx.controller.click(mr.center)
                        self._bangboo_done = True
                        self._selecting_bangboo = False
                        return self.round_wait(f'点击邦布确认-{kw}', wait=1.0)

        # 8. 兜底：若灰态「出战」按钮导致 OCR 暂未命中，尝试点击 1P 槽位打开选人页
        if not self._agent_selected and self.node_retry_times >= 2:
            slot_pos = POS_DEPLOY_AGENT_SLOTS[self._slot_click_idx % len(POS_DEPLOY_AGENT_SLOTS)]
            self._slot_click_idx += 1
            log.info('祸首歼灭战出战: 未识别到可点出战按钮，尝试点击编队槽位 %s 选择代理人', slot_pos)
            self.ctx.controller.click(slot_pos)
            return self.round_retry('尝试打开代理人选择页', wait=1.0)

        return self.round_retry('等待出战或选人界面加载', wait=1.0)


class CrushBattle(ZOperation):
    """祸首歼灭战单场战斗执行器：进场接敌 -> 自动战斗 -> 胜利/失败结算点击。"""

    STATUS_VICTORY: ClassVar[str] = '战斗胜利'
    STATUS_DEFEAT: ClassVar[str] = '战斗失败'
    STATUS_TIMEOUT: ClassVar[str] = '战斗超时'

    def __init__(self, ctx: ZContext):
        ZOperation.__init__(self, ctx, op_name=gt('祸首歼灭战-战斗'))
        self._battle_started_at: float = 0.0
        self._last_end_check_time: float = 0.0
        self._last_move_forward_time: float = 0.0
        self._not_in_battle_streak: int = 0
        self._no_boss_start_walk_done: bool = False

    def _detect_end_screen(self, screen: MatLike) -> str | None:
        """检测常见战斗结算 / 失败画面，返回状态标签。"""
        # 1. 迷失之地-挑战结果 或 普通战斗-完成 / 退出
        if self.round_by_find_area(screen, '迷失之地-挑战结果', '按钮-完成').is_success:
            return '胜利-完成'
        if self.round_by_find_area(screen, '战斗画面', '战斗结果-完成').is_success:
            return '胜利-完成'
        if self.round_by_find_area(screen, '迷失之地-挑战结果', '标题-挑战结果').is_success:
            return '胜利-完成'
        if self.round_by_find_area(screen, '迷失之地-挑战结果', '按钮-确定').is_success:
            return '胜利-确定'

        # 2. 战斗失败（迷失之地失败或普通战斗撤退）
        if self.round_by_find_area(screen, '迷失之地-战斗失败', '按钮-撤退').is_success:
            return '失败-撤退'
        if self.round_by_find_area(screen, '战斗画面', '战斗结果-撤退').is_success:
            return '失败-撤退'

        # 3. 右下角退出按钮（常见于部分独立首领战结算页）
        if self.round_by_find_area(screen, '战斗画面', '战斗结果-退出').is_success:
            return '胜利-退出'

        return None

    @operation_node(name='等待战斗加载', is_start_node=True, node_max_retry_times=60)
    def wait_battle_load(self) -> OperationRoundResult:
        # 兼容启动时已经在结算/失败/详情/列表页
        end_tag = self._detect_end_screen(self.last_screenshot)
        if end_tag is not None:
            return self.round_success(end_tag)
        if is_crush_detail_screen(self.ctx, self.last_screenshot) or is_crush_list_screen(
            self.ctx, self.last_screenshot
        ):
            return self.round_success('已在副本界面')

        # 若仍停留在出战确认弹窗则兜底点掉
        confirm = self.round_by_find_and_click_area(
            self.last_screenshot, '通用-出战', '按钮-队员数量少-确认'
        )
        if confirm.is_success:
            return self.round_wait(confirm.status, wait=1)
        confirm2 = self.round_by_find_and_click_area(
            self.last_screenshot, '通用-出战', '按钮-等级低-确定并出战'
        )
        if confirm2.is_success:
            return self.round_wait(confirm2.status, wait=1)

        if self.round_by_find_area(self.last_screenshot, '战斗画面', '按键-普通攻击').is_success:
            self._battle_started_at = time.time()
            self._last_end_check_time = 0.0
            self._last_move_forward_time = 0.0
            self._not_in_battle_streak = 0
            self._no_boss_start_walk_done = False
            return self.round_success('进入战斗')

        return self.round_retry('等待战斗画面加载', wait=1)

    @node_from(from_name='等待战斗加载', status='进入战斗')
    @operation_node(name='启动自动战斗')
    def start_auto_battle(self) -> OperationRoundResult:
        # 若开场与首领存在距离（显示距离标或未出现首领血条），先向前跑动接敌
        dist_mr = self.ctx.auto_battle_context.check_battle_distance(self.last_screenshot)
        if dist_mr is not None and isinstance(dist_mr.data, (int, float)) and dist_mr.data > 4:
            log.info('祸首歼灭战: 开场检测到目标距离 %.1fm，向前接敌', dist_mr.data)
            self.ctx.controller.move_w(press=True, press_time=1.2, release=True)
            time.sleep(0.3)
        elif not self.ctx.lost_void.is_boss_health_bar_present(self.last_screenshot):
            # 部分首领战需要向前走几步触发开战
            self.ctx.controller.move_w(press=True, press_time=1.0, release=True)
            time.sleep(0.3)

        self.ctx.auto_battle_context.init_battle_context()
        self.ctx.auto_battle_context.start_auto_battle()
        return self.round_success()

    @node_from(from_name='启动自动战斗')
    @operation_node(name='自动战斗中', mute=True, timeout_seconds=600)
    def in_battle(self) -> OperationRoundResult:
        now = self.last_screenshot_time

        # 检查 AutoBattleContext 内部识别到的战斗结束信号
        end_res = self.ctx.auto_battle_context.last_check_end_result
        if end_res is not None:
            self.ctx.auto_battle_context.stop_auto_battle()
            if '撤退' in end_res:
                return self.round_success('失败-撤退')
            return self.round_success('胜利-完成')

        in_combat = self.ctx.auto_battle_context.check_battle_state(
            self.last_screenshot,
            now,
            check_battle_end_normal_result=True,
            check_battle_end_hollow_result=True,
            check_distance=True,
        )

        # 如果战斗过程中与目标拉开较远距离（如转阶段/追怪），短暂前冲拉近
        if (
            in_combat
            and self.ctx.auto_battle_context.with_distance_times >= 3
            and self.ctx.auto_battle_context.last_check_distance > 8
            and now - self._last_move_forward_time >= 5.0
        ):
            self._last_move_forward_time = now
            self.ctx.auto_battle_context.stop_auto_battle()
            self.ctx.controller.move_w(press=True, press_time=1.2, release=True)
            self.ctx.auto_battle_context.with_distance_times = 0
            self.ctx.auto_battle_context.start_auto_battle()
            return self.round_wait(wait=self.ctx.battle_assistant_config.screenshot_interval)

        if in_combat:
            self._not_in_battle_streak = 0
        else:
            if now - self._last_end_check_time >= 0.6:
                self._last_end_check_time = now
                end_tag = self._detect_end_screen(self.last_screenshot)
                if end_tag is not None:
                    self._not_in_battle_streak += 1
                    if self._not_in_battle_streak >= 2:
                        self.ctx.auto_battle_context.stop_auto_battle()
                        return self.round_success(end_tag)
                elif is_crush_detail_screen(self.ctx, self.last_screenshot) or is_crush_list_screen(
                    self.ctx, self.last_screenshot
                ):
                    self.ctx.auto_battle_context.stop_auto_battle()
                    return self.round_success('已在副本界面')
                else:
                    self._not_in_battle_streak = 0

        return self.round_wait(wait_round_time=self.ctx.battle_assistant_config.screenshot_interval)

    def _is_back_on_crush_ui(self, screen: MatLike) -> bool:
        if is_crush_detail_screen(self.ctx, screen) or is_crush_list_screen(self.ctx, screen):
            return True
        landed = self.check_and_update_current_screen(
            screen,
            screen_name_list=['迷失之地-入口-常规', '迷失之地-入口-周期'],
        )
        return landed is not None

    @node_from(from_name='等待战斗加载', status='胜利-完成')
    @node_from(from_name='等待战斗加载', status='胜利-确定')
    @node_from(from_name='等待战斗加载', status='胜利-退出')
    @node_from(from_name='自动战斗中', status='胜利-完成')
    @node_from(from_name='自动战斗中', status='胜利-确定')
    @node_from(from_name='自动战斗中', status='胜利-退出')
    @operation_node(name='结算胜利退出', node_max_retry_times=20)
    def handle_victory(self) -> OperationRoundResult:
        if self._is_back_on_crush_ui(self.last_screenshot):
            return self.round_success(CrushBattle.STATUS_VICTORY)

        # 依次尝试点击结算页的「确定」「完成」「退出」
        for screen_name, area_name in (
            ('迷失之地-挑战结果', '按钮-确定'),
            ('迷失之地-挑战结果', '按钮-完成'),
            ('战斗画面', '战斗结果-完成'),
            ('战斗画面', '战斗结果-退出'),
            ('大世界', '对话框确认'),
        ):
            r = self.round_by_find_and_click_area(
                self.last_screenshot, screen_name, area_name, success_wait=1.2
            )
            if r.is_success:
                return self.round_wait(r.status, wait=1.0)

        # 兜底 OCR 查找底部「完成 / 退出 / 确定 / 返回」
        bottom_ocr = self.ctx.ocr_service.get_ocr_result_list(
            image=self.last_screenshot,
            rect=Rect(900, 840, 1890, 1070),
            crop_first=True,
        )
        for keyword in ('完成', '退出', '确定', '返回'):
            for mr in bottom_ocr:
                if keyword in (mr.data or '').replace(' ', ''):
                    self.ctx.controller.click(mr.center)
                    return self.round_wait(f'点击结算-{keyword}', wait=1.2)

        return self.round_retry('等待结算退出', wait=1.0)

    @node_from(from_name='等待战斗加载', status='失败-撤退')
    @node_from(from_name='自动战斗中', status='失败-撤退')
    @operation_node(name='结算失败撤退', node_max_retry_times=20)
    def handle_defeat(self) -> OperationRoundResult:
        if self._is_back_on_crush_ui(self.last_screenshot):
            return self.round_success(CrushBattle.STATUS_DEFEAT)

        for screen_name, area_name in (
            ('迷失之地-战斗失败', '按钮-撤退'),
            ('战斗画面', '战斗结果-撤退'),
            ('迷失之地-挑战结果', '按钮-完成'),
            ('战斗画面', '战斗结果-退出'),
            ('战斗画面', '战斗结果-完成'),
            ('大世界', '对话框确认'),
        ):
            r = self.round_by_find_and_click_area(
                self.last_screenshot, screen_name, area_name, success_wait=1.2
            )
            if r.is_success:
                return self.round_wait(r.status, wait=1.0)

        return self.round_retry('等待失败撤退', wait=1.0)

    @node_from(from_name='自动战斗中', success=False, status=Operation.STATUS_TIMEOUT)
    @operation_node(name='战斗超时退出')
    def handle_timeout(self) -> OperationRoundResult:
        self.ctx.auto_battle_context.stop_auto_battle()
        op = ExitInBattle(self.ctx, '战斗-挑战结果-失败', '按钮-退出')
        op.execute()
        return self.round_success(CrushBattle.STATUS_TIMEOUT, wait=1.5)

    @node_from(from_name='等待战斗加载', status='已在副本界面')
    @node_from(from_name='自动战斗中', status='已在副本界面')
    @operation_node(name='战斗已返回')
    def already_returned(self) -> OperationRoundResult:
        return self.round_success(CrushBattle.STATUS_VICTORY)

    def handle_pause(self) -> None:
        self.ctx.auto_battle_context.stop_auto_battle()
        ZOperation.handle_pause(self)

    def handle_resume(self) -> None:
        ZOperation.handle_resume(self)
        if self.current_node is not None and self.current_node.node is not None:
            if self.current_node.node.cn == '自动战斗中':
                self.ctx.auto_battle_context.resume_auto_battle()
