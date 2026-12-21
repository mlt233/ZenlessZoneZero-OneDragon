"""代理人秘闻自动托管辅助模块（影像档案架识别与选集）。

基于 1920x1080 实机截图（_1797828961993.png ~ _1797829025566.png）标定：
1. 录像店影像档案架前大世界画面（_1797828961993.png）：
   - 浮动提示「影像档案架」[1062, 226, 1164, 251] / 「video ARCHIVE」[1045, 262, 1177, 321]
2. 影像档案架货架页（_1797828968599.png / _1797829020981.png）：
   - 底部页签栏 [960, 990, 1860, 1065]：「代理人秘闻」「法厄同纪事」「独家视界」「未解锁」
   - 「代理人秘闻」激活胶囊 [975, 1000, 1215, 1055] 呈荧光黄绿色（green_yellow ~0.80 vs 未激活 0.00）
   - 右上角档案标题框 [1420, 20, 1850, 128]：「AGENT ARCHIVES」+ 当前选中录像带标题
   - 左右切换箭头：左 `<` (116, 558)，右 `>` (1802, 558)；中央录像带封面 (960, 540)
3. 代理人秘闻详情页（_1797829007717.png / _1797829025566.png）：
   - 左上角「街区」[230, 20, 395, 80] + 左卡底部「代理人秘闻」[100, 725, 320, 785]
   - 右侧 3 个篇章槽（上/中/下）：
     - 槽 1 标题 [960, 195, 1680, 270]、橙黄操作条 [990, 295, 1800, 355]（「开启代理人秘闻」）
     - 槽 2 标题 [960, 445, 1680, 520]、操作条 [990, 545, 1800, 610]
     - 槽 3 标题 [960, 695, 1680, 770]、操作条 [990, 800, 1800, 865]
   - 右下角「下一步」[1560, 990, 1840, 1065]
4. 剧情专注模式确认弹窗（_1797829014145.png）：
   - 居中提示「即将进入剧情专注模式，期间暂时不可推进其他类型任务，确认继续吗？」
   - 右侧「确认」按钮 (1129, 626)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import cv2
from cv2.typing import MatLike

from one_dragon.base.geometry.point import Point
from one_dragon.base.geometry.rectangle import Rect

if TYPE_CHECKING:
    from zzz_od.context.zzz_context import ZContext


AGENT_STORY_MAX_START_ATTEMPTS: int = 2

# 关键 UI 区域（1920x1080 基准）
RECT_ARCHIVE_WORLD_PROMPT = Rect(760, 160, 1380, 370)
POS_TOP_LEFT_BACK = Point(116, 52)

RECT_SHELF_BOTTOM_TABS = Rect(960, 990, 1860, 1065)
RECT_SHELF_AGENT_TAB_PILL = Rect(975, 1000, 1215, 1055)
POS_SHELF_AGENT_TAB = Point(1095, 1028)

RECT_SHELF_HEADER = Rect(1420, 20, 1855, 128)
RECT_SHELF_TITLE = Rect(1505, 68, 1845, 122)
RECT_SHELF_LEFT_ARROW = Rect(90, 520, 145, 590)
RECT_SHELF_RIGHT_ARROW = Rect(1775, 520, 1835, 590)
POS_SHELF_LEFT_ARROW = Point(116, 558)
POS_SHELF_RIGHT_ARROW = Point(1802, 558)
POS_SHELF_CENTER_TAPE = Point(960, 540)

RECT_DETAIL_DISTRICT = Rect(230, 20, 395, 80)
RECT_DETAIL_LEFT_LABEL = Rect(100, 725, 320, 785)
RECT_DETAIL_NEXT_BTN = Rect(1560, 990, 1840, 1065)
POS_DETAIL_NEXT_FALLBACK = Point(1715, 1028)

# 详情页右侧 上/中/下 3 张篇章卡片区域 (标题区, 按钮条区)
DETAIL_EPISODE_SLOTS: tuple[tuple[Rect, Rect], ...] = (
    (Rect(960, 195, 1680, 270), Rect(990, 295, 1800, 355)),
    (Rect(960, 445, 1680, 520), Rect(990, 545, 1800, 610)),
    (Rect(960, 695, 1680, 770), Rect(990, 800, 1800, 865)),
)

RECT_FOCUS_MODAL_TEXT = Rect(440, 475, 1480, 575)
RECT_FOCUS_MODAL_CONFIRM = Rect(1030, 590, 1225, 660)
POS_FOCUS_MODAL_CONFIRM = Point(1129, 626)

_PLAYABLE_KEYWORDS: tuple[str, ...] = (
    '开启代理人秘闻',
    '继续代理人秘闻',
    '开启秘闻',
    '继续秘闻',
    '追踪任务',
    '前往',
)
_LOCKED_EPISODE_KEYWORDS: tuple[str, ...] = ('后收录', '未解锁', '前置')


@dataclass
class AgentStoryEpisodeAction:
    """代理人秘闻详情页中识别到的首个可开启/可继续篇章。"""

    slot_idx: int  # 0=上, 1=中, 2=下
    episode_title: str
    action_text: str
    click_pos: Point


def _rect_green_yellow_ratio(screen_rgb: MatLike, rect: Rect) -> float:
    """计算区域内荧光黄绿色占比（识别底部「代理人秘闻」激活胶囊，实测 0.80 vs 0.00）。"""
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
        (hsv[:, :, 0] >= 25)
        & (hsv[:, :, 0] <= 55)
        & (hsv[:, :, 1] >= 120)
        & (hsv[:, :, 2] >= 150)
    )
    return float(mask.mean())


def _rect_orange_yellow_ratio(screen_rgb: MatLike, rect: Rect) -> float:
    """计算区域内橙黄色按钮占比（识别详情页「开启代理人秘闻」亮条，实测 0.83 vs 0.00）。"""
    h, w = screen_rgb.shape[:2]
    x1 = max(0, min(w - 1, rect.x1))
    y1 = max(0, min(h - 1, rect.y1))
    x2 = max(x1 + 1, min(w, rect.x2))
    y2 = max(y1 + 1, min(h, rect.y2))
    patch = screen_rgb[y1:y2, x1:x2]
    if patch.size == 0:
        return 0.0
    hsv = cv2.cvtColor(patch, cv2.COLOR_RGB2HSV)
    mask = (hsv[:, :, 0] <= 38) & (hsv[:, :, 1] >= 130) & (hsv[:, :, 2] >= 160)
    return float(mask.mean())


def _rect_white_arrow_present(screen_rgb: MatLike, rect: Rect) -> bool:
    """判断左右翻页白色箭头是否存在（实测存在时 V>=220 占比 ~0.13）。"""
    h, w = screen_rgb.shape[:2]
    x1 = max(0, min(w - 1, rect.x1))
    y1 = max(0, min(h - 1, rect.y1))
    x2 = max(x1 + 1, min(w, rect.x2))
    y2 = max(y1 + 1, min(h, rect.y2))
    patch = screen_rgb[y1:y2, x1:x2]
    if patch.size == 0:
        return False
    hsv = cv2.cvtColor(patch, cv2.COLOR_RGB2HSV)
    return float((hsv[:, :, 2] >= 220).mean()) >= 0.04


def is_video_archive_world_prompt(ctx: ZContext, screen: MatLike) -> bool:
    """判断大世界画面中人物是否正对录像店「影像档案架」可交互提示。"""
    ocr_list = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_ARCHIVE_WORLD_PROMPT,
        crop_first=True,
    )
    combined = ''.join((mr.data or '').replace(' ', '') for mr in ocr_list)
    upper = combined.upper()
    return '影像档案架' in combined or '档案架' in combined or 'ARCHIVE' in upper


def is_agent_story_focus_modal(ctx: ZContext, screen: MatLike) -> bool:
    """判断是否弹出了「即将进入剧情专注模式，期间暂时不可推进其他类型任务，确认继续吗？」弹窗。"""
    ocr_list = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_FOCUS_MODAL_TEXT,
        crop_first=True,
    )
    combined = ''.join((mr.data or '').replace(' ', '') for mr in ocr_list)
    return '剧情专注模式' in combined or ('专注模式' in combined and '确认继续' in combined)


def find_focus_modal_confirm_pos(ctx: ZContext, screen: MatLike) -> Point:
    """定位剧情专注模式弹窗的「确认」按钮坐标。"""
    ocr_list = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_FOCUS_MODAL_CONFIRM,
        crop_first=True,
    )
    for mr in ocr_list:
        if '确认' in (mr.data or '').replace(' ', ''):
            return mr.center
    return POS_FOCUS_MODAL_CONFIRM


def is_agent_story_shelf_screen(ctx: ZContext, screen: MatLike) -> bool:
    """判断当前是否处于影像档案架录像带货架页（底部含「代理人秘闻 / 法厄同纪事 / 独家视界」）。"""
    ocr_list = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_SHELF_BOTTOM_TABS,
        crop_first=True,
    )
    combined = ''.join((mr.data or '').replace(' ', '') for mr in ocr_list)
    hits = sum(1 for kw in ('代理人秘闻', '法厄同纪事', '独家视界', '未解锁') if kw in combined)
    return hits >= 2


def is_agent_story_tab_active(screen: MatLike) -> bool:
    """判断货架页底部「代理人秘闻」页签是否已选中（亮黄绿胶囊）。"""
    return _rect_green_yellow_ratio(screen, RECT_SHELF_AGENT_TAB_PILL) >= 0.30


def parse_shelf_current_title(ctx: ZContext, screen: MatLike) -> str:
    """读取货架页右上角「AGENT ARCHIVES」下方的当前录像带标题。"""
    ocr_list = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_SHELF_TITLE,
        crop_first=True,
    )
    title = ''.join((mr.data or '').strip() for mr in ocr_list if mr.data).strip()
    return title


def is_shelf_left_arrow_present(screen: MatLike) -> bool:
    return _rect_white_arrow_present(screen, RECT_SHELF_LEFT_ARROW)


def is_shelf_right_arrow_present(screen: MatLike) -> bool:
    return _rect_white_arrow_present(screen, RECT_SHELF_RIGHT_ARROW)


def is_agent_story_detail_screen(ctx: ZContext, screen: MatLike) -> bool:
    """判断当前是否处于单个代理人秘闻详情页（左上「街区」+ 左卡底部「代理人秘闻」）。"""
    if is_agent_story_focus_modal(ctx, screen):
        return False
    dist_ocr = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_DETAIL_DISTRICT,
        crop_first=True,
    )
    if not any('街区' in (mr.data or '') for mr in dist_ocr):
        return False

    label_ocr = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=RECT_DETAIL_LEFT_LABEL,
        crop_first=True,
    )
    combined = ''.join((mr.data or '').replace(' ', '') for mr in label_ocr)
    return '代理人秘闻' in combined


def find_next_playable_episode(ctx: ZContext, screen: MatLike) -> AgentStoryEpisodeAction | None:
    """
    扫描代理人秘闻详情页右侧 3 个篇章槽（上/中/下），返回首个可开启/可继续的篇章按钮。
    判定条件（任一命中即视为待完成可开启）：
    1. 操作条区域呈高亮橙黄色（实测开启条占比 ~0.83 vs 空/已录 ~0.00）；
    2. 操作条 OCR 包含「开启代理人秘闻 / 继续代理人秘闻 / 追踪任务 / 前往」等关键词。
    若 3 个槽位均无开启条且均非未收录状态，返回 None（表示该秘闻已全部完成）。
    """
    for idx, (title_rect, bar_rect) in enumerate(DETAIL_EPISODE_SLOTS):
        title_ocr = ctx.ocr_service.get_ocr_result_list(
            image=screen,
            rect=title_rect,
            crop_first=True,
        )
        ep_title = ''.join((mr.data or '').strip() for mr in title_ocr if mr.data).strip()
        if any(kw in ep_title for kw in _LOCKED_EPISODE_KEYWORDS):
            continue

        bar_ocr = ctx.ocr_service.get_ocr_result_list(
            image=screen,
            rect=bar_rect,
            crop_first=True,
        )
        bar_text = ''.join((mr.data or '').replace(' ', '') for mr in bar_ocr if mr.data).strip()
        has_orange_bar = _rect_orange_yellow_ratio(screen, bar_rect) >= 0.35
        has_keyword = any(kw in bar_text for kw in _PLAYABLE_KEYWORDS)

        if has_orange_bar or has_keyword:
            return AgentStoryEpisodeAction(
                slot_idx=idx,
                episode_title=ep_title or f'第{idx + 1}篇',
                action_text=bar_text or '开启代理人秘闻',
                click_pos=bar_rect.center,
            )

    return None
