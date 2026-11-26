# 田间机播规划软件 V0.4.0

**[下载 Windows x64 版（ZIP）](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.4.0/Machine-sow-v0.4.0-Windows-x64.zip)** · **[下载 Mac 版（Apple 芯片，ZIP）](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.4.0/Machine-sow-v0.4.0-macOS-arm64.zip)**

这款离线桌面软件可用于规划田块和分区、排列小区、分配材料，并导出规划图与装种表。V0.4.0 采用四步规划界面。修改参数后，点击右下角“一键排列当前分区”即可应用并重排。

[发布说明](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.4.0) · [界面更新记录](05_开发工程/docs/dev-log/2026-11-26-ui-workflow-round1.md) · [V0.3.1 图文操作手册](05_开发工程/docs/user-guide/V0.3.1_完整图文操作手册_20260926.md) · [练习文件](05_开发工程/docs/user-guide/示例文件/README.md)

![V0.3.1 原生主窗口](05_开发工程/docs/user-guide/assets/v031/01_主窗口.png)

支持 GeoTIFF、普通图片尺度标定、控制点配准及无底图矩形；A/B 分区可采用不同行长、行距、行数和方向。每小区一份材料，保留前导零、缺种、空口和超量记录；支持双口、四口及原矩形机播模块。Windows 版直接运行 EXE，Mac 版使用原生应用；不启动网页服务。

## macOS Apple Silicon 适配（2026-10-08）

Mac 适配源码已进入 `main`，覆盖历史 Windows 工程附件路径、中文字体、Command 快捷键、原生菜单与触控板缩放。本机完整离屏回归为 339 项通过，原生窗口及打包自检通过。详见 [适配与验收记录](05_开发工程/docs/release-notes/V0.3.1_Mac适配_20261008.md) 和 [Mac 环境与构建方法](05_开发工程/packaging/macos/README.md)。

使用 Apple 芯片 Mac 时，解压页面顶部的 Mac 版 ZIP，打开其中的 `.app`。V0.4.0 使用临时签名，尚未经过 Apple 公证。

## Windows 开始使用

1. 从页面顶部下载 `Machine-sow-v0.4.0-Windows-x64.zip`，完整解压。
2. 保留 `_internal`，双击“机播方案整理软件.exe”。
3. 按手册第 3 章练习：20×10 米、5 米行长、0.5 米行距、双行区，得到 40 小区和 80 行。
4. 按现场条件预留道路和地头，核对材料、机具行距、口位和布局版本后导出。

V0.3.1 图文说明书：[Word](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.3.1/Machine-sow-v0.3.1-User-Guide-docs-20260926.docx) · [PDF](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.3.1/Machine-sow-v0.3.1-User-Guide-docs-20260926.pdf)。手册共 30 页、17 章，配套练习可从页面顶部获取。真实地图完整教学工程仅在本地 `01_当前软件_V0.3.1/使用说明/配套练习` 提供。

## 软件版本与文档修订

V0.3.1 修复长 WKT 撑宽面板、导出文字截断、PDF 留白过多和共边道路误报越界。完整坐标定义保持不变，PDF 使用 A3 横向。软件原发布验收为 319 项源码测试通过；真实地图副本复验得到 514 小区、1271 种植行、1514 装种事件。本机发布 EXE 完成导入、保存重开、取消与导出，内置验收覆盖 2000 小区，见 [修复验收报告](05_开发工程/docs/release-notes/V0.3.1_修复验收报告.md)。

2026 年 9 月 26 日更新完整手册、练习入口及发布附件。软件版本仍为 V0.3.1，EXE 与运行依赖复用原验收文件；正式 `v0.3.1` 标签仍指向 `be49fa2`，新版文档位于 `main`。变更与验收范围见 [文档修订与 GitHub 整理记录](05_开发工程/docs/release-notes/V0.3.1_文档修订与GitHub整理_20260926.md)。

另一台无 Python Windows、独立绝对定位精度和真实农机试播仍待验证。软件输出规划图与装种表，不输出农机自动导航文件。

## 仓库与本地目录

- [开发工程](05_开发工程/README.md)：源码、测试、依赖配置与构建方法。
- [文档索引](05_开发工程/docs/README.md)：当前手册、截图、示例与版本记录。
- [历史归档](99_历史归档/README.md)：历史项目文档和回归所需旧打包配置。
- [项目入口](00_先看这里.md)：在线下载和本地目录对应关系。

本地 `01_当前软件_V0.3.1`、`02_软著申请材料_可编辑`、`03_试运行报告`、`04_项目资料` 不随 Git 检出。原始大地图、私人材料、软著文件和完整本地清理记录不上传仓库。仓库保持私有，下载附件需要对应访问权限。
