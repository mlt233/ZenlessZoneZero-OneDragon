<!-- markdownlint-restore -->
<div align="center">

<img src="https://socialify.git.ci/DoctorReid/ZenlessZoneZero-OneDragon/image?description=1&font=Inter&language=1&logo=https%3A%2F%2Fgithub.com%2FDoctorReid%2FZenlessZoneZero-OneDragon%2Fblob%2Fmain%2F.github%2Fimage%2Fellen.png%3Fraw%3Dtrue&name=1&owner=1&pattern=Charlie+Brown&theme=Light" alt="ZenlessZoneZero-OneDragon"/>
<div>

---

</div>

__ZenlessZoneZero-OneDragon__


<div>
    <img alt="platform" src="https://img.shields.io/badge/platform-Windows-blueviolet">
    <img alt="commit" src="https://img.shields.io/github/commit-activity/m/DoctorReid/ZenlessZoneZero-OneDragon?color=blue">
</div>
<div>
    <img alt="stars" src="https://img.shields.io/github/stars/DoctorReid/ZenlessZoneZero-OneDragon?style=social">
    <img alt="GitHub all releases" src="https://img.shields.io/github/downloads/DoctorReid/ZenlessZoneZero-OneDragon/total?style=social">
</div>

[![Ask DeepWiki](https://deepwiki.com/badge.svg)](https://deepwiki.com/OneDragon-Anything/ZenlessZoneZero-OneDragon)

学习实践 __图像识别 & 自动化__ 的智能解决方案

✨ 如果喜欢本项目，欢迎右上角点亮`Star`支持 ✨

</div>

## 🔀 Fork 分支说明（基于原版 v2.6.2）

> 本仓库是官方原版 [OneDragon-Anything/ZenlessZoneZero-OneDragon](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon) **v2.6.2** 的个人维护 Fork 版本（当前发布版本 **v2.7.0**）。
> 普通用户可直接前往本仓库 [Releases](https://github.com/mlt233/ZenlessZoneZero-OneDragon/releases) 下载 `ZenlessZoneZero-OneDragon-v2.7.0-WithRuntime-Full.zip`，解压后运行 `OneDragon-RuntimeLauncher.exe` 即可开箱即用（无需安装 Python 或 Git）。

### ✨ 相比原版新增功能

- **委托助手 - 任务托管模式**：
  - 自动按 `V` 键呼出任务地图并识别前往传送；
  - 重构小地图 360° 轨迹寻路引擎（支持 Dijkstra 绕墙、主线红星识别、楼梯下楼策略、远距离直线自动 `Shift` 疾跑、近距/拐弯自动切回慢跑）；
  - 支持自动切换时间段与拍照任务全流程（`L` 呼出相机 + `F` 拍照）；
  - 支持任务完成自动暂停、遇到 HDD 任务自动暂停交接玩家、疑似卡死/原地打转自动暂停保护。
- **委托助手 - HDD 困难委托扫荡**：支持从序章·第一章起按顺序自动扫荡所有未完成的困难模式剧情委托（沿用游戏内默认编队，通关返回 HDD 面前直接按交互键续扫）。
- **委托助手 - 代理人秘闻托管**：支持自动进入录像店影像档案架，按顺序开启并完成所有未完成的代理人秘闻。
- **零号空洞 - 枯萎之都托管模式**：自动扫描并通关所有未初次通关的副本与难度，开启托管后自动禁用多余的副本/次数配置项。
- **零号空洞 - 迷失之地全模式托管**：
  - **战线肃清 & 特遣调查托管**：固定选择目标难度后，自动递进通关 `0-9` 所有未完成以太活性（保留默认已选周期增益，未选时自动选最后一个）；常规模式亦支持固定切换目标难度；
  - **祸首歼灭战扫荡**：自动通关战线巡查与特遣突袭所有未通关副本，出战前自动选择唯一可用试用代理人并自动装备邦布。
- **结束后自动执行动作**：应用运行页与委托助手页新增结束后自动关机、关闭游戏、休眠、睡眠选项。
- **独立运行与开箱即用打包**：移除启动器自动检查更新与应用内手动代码同步入口，避免覆盖本分支修改；`WithRuntime-Full.zip` 内置完整运行环境、源码、模板资源与识别模型。

### 🐛 相比原版修复问题

- **迷失之地**：
  - 修复双图标传送门合并自环导致所有混合入口消失的严重 Bug；
  - 支持从任意中间准备页与局内交互/结算画面直接续跑，消除入口死等；
  - 修复追新模式开局武备属性未置顶、战略点击偏边缘及跨局优先级残留问题；
  - 修复功能菜单对话框选项识别、轮询死锁与双按钮确认框问题；
  - 修复祸首歼灭战未满三星通关重查卡死、最佳时间通关状态识别及「至少选择1位代理人」弹窗拦截问题。
- **枯萎之都**：修复呼叫增援界面无法识别角色列表与新版本代理人选项导致的死循环问题。
- **任务托管与寻路**：修复交互按钮灰态误判死循环、主线沉浸大世界画面识别与右移小地图中心、近距寻路色系锁定与卡地形脱困等边界问题。
- **启动器与界面**：保护本地 Git `origin` 不被重置、支持自动 UAC 提权、修复快捷键跨线程触发，以及修复独立应用运行页覆盖顶部组件导致「结束后动作」选项未显示的问题。

---

## 🚀 功能介绍

<div align="left">

🤖 __自动战斗__：支持自定义逻辑、技能标记、条件、变量等进阶用法

🛡️ __闪避助手__：基于声音、图像一体化模型识别，轻占用，高准确

🧹 __日常清理__：影像店、刮刮乐、咖啡店、材料、奖励等全日常清理

☕ __空洞作战__：基于大模型训练的识别、事件、寻路的功能模块

⏲️ __更多功能__： 定时启动、多账号切换、定时任务、自动对话……

</div>

## 📸 页面预览

<div align="center">

![App Interface](./image/app.webp#gh-light-mode-only "操作界面")
*✨ 简洁直观的操作界面 ✨*

</div>

## ⚠️ 免责声明

📌 本项目仅供学习交流，开发者团队保留最终解释权

🎨 项目LOGO版权归[巡夜子](https://github.com/yokuminto)及全体开发者所有

⚖️ 使用本工具产生的一切风险需自行承担

🚫 本项目未授权任何个人、商家、自媒体账号等进行售卖

🚫 若您遇到商家使用本软件进行代练并收费，产生的任何问题及后果与本软件无关

🚫 开发者团队不会为您提供任何"售后"服务

## 🌟 贡献者们

<div>

感谢参与项目的所有贡献者 ([完整名单](https://github.com/DoctorReid/ZenlessZoneZero-OneDragon/graphs/contributors))：

![Contributors](https://contrib.rocks/image?repo=DoctorReid/ZenlessZoneZero-OneDragon&columns=12)

是你们的参与共同构建了这个项目，让这个项目越来越好♡
如果想要参与开发，欢迎查看 [贡献者招募](../docs/develop/RECRUITING.md)（技术栈 / 参与方式 / 成长故事），并按 [快速开始](../docs/develop/setup/quickstart.md) 把项目跑起来，期待你的加入 ✨

</div>

## 📢 官方渠道

<div>

🔗 [官方网站](https://one-dragon.com/)
> 项目简介 | 新手入门 | 功能说明 | 配置说明

💬 [官方频道](https://pd.qq.com/g/onedrag00n)
> 公告要闻 | 软件科研 | 游戏攻略 | 趣闻分享

❓ [官方文档](https://docs.qq.com/doc/p/7add96a4600d363b75d2df83bb2635a7c6a969b5)
> 常见问题 | 故障速查 | 疑难诊断 | 更新指南

👉 [官方议题](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon/issues)
> 故障反馈 | 问题讨论 | 优化建议 | 建言收集

👨‍👨‍👦‍👦 玩家社群
> 闲聊吹水 | 趣闻互动 | 交流同好 | 晒卡吸欧
>
> 见频道关联群聊，入群前先对该项目点个 ⭐star，入群问题的项目仓库的答案为ZenlessZoneZero-OneDragon，入群后需校验你的 Github 账号的 username
>
> 提示：推荐 GitHub 用户加入，并注意 username 和 Name 的区别，请遵守群规，友善交流

</div>

## 📝 签名策略 (Code Signing Policy)

免费代码签名由 [SignPath.io](https://signpath.io/) 提供，证书由 [SignPath Foundation](https://signpath.org/) 颁发

审批人：[DoctorReid](https://github.com/DoctorReid) [ShadowLemoon](https://github.com/ShadowLemoon)

Free code signing provided by [SignPath.io](https://signpath.io/), certificate by [SignPath Foundation](https://signpath.org/)

Approvers: [DoctorReid](https://github.com/DoctorReid) [ShadowLemoon](https://github.com/ShadowLemoon)

## 🔒 隐私政策 (Privacy Policy)

本程序的隐私政策详见：[隐私政策](PRIVACY.md)。

See the [Privacy Policy](PRIVACY.md).

## ☕ 支持我们

<div align="center">

如果本项目为您带来便利，欢迎支持服务器维护：

<img src="./image/sponsor.png" width = "480" alt="图片名称" align=center />

💖 查看[致谢名单](https://onedragon-anything.github.io/other/zh/like/thanks_2024.html)

</div>
