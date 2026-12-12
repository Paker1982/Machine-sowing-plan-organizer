# 开发文档与用户说明

## V0.5.1 正式版

[Windows x64 软件包](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.5.1/Machine-sow-v0.5.1-Windows-x64.zip) · [Apple 芯片 Mac 软件包](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.5.1/Machine-sow-v0.5.1-macOS-arm64.zip) · [Mac 版手册与练习 ZIP](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.5.1/Machine-sow-v0.5.1-Mac-Guide-and-Examples.zip) · [SHA-256 校验清单](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.5.1/SHA256SUMS.txt) · [正式发布页](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.5.1)

Windows 版未做数字签名，在 Windows Server 2025 运行器上验证，尚未在全新 Windows 10/11 用户机上测试。Mac 版采用本地临时签名，未经 Apple 公证。解压和启动方法见[软件首页](../../README.md)。仅需按行列数生成机播工作簿时，可使用 [Linux 命令行容器](../packaging/container/README.md)。

### Mac 版操作手册

[完整图文手册](user-guide/V0.5.1_完整图文操作手册.md) · [PDF](user-guide/downloads/v051/Machine-sow-v0.5.1-Mac-Guide.pdf) · [Word](user-guide/downloads/v051/Machine-sow-v0.5.1-Mac-Guide.docx) · [配套练习](user-guide/示例文件/README.md)

手册按 Apple 芯片 Mac 界面编写，覆盖快速建田、普通图片标定、底图分区、排布比较、材料与试验设计、装种复查、工程恢复、导出和现场交付。下载源码后，可直接在浏览器打开[离线版](user-guide/V0.5.1_完整图文操作手册.html)。保留相邻的 `assets` 和 `示例文件` 文件夹。

先看[新版界面使用指引](user-guide/V0.5.1_界面使用指引.md)，从首页进入双点示例，试一次建田、选方案、查小区和核对装种口。[本版改动与验证](release-notes/V0.5.1更新记录_2026-12-12.md)

## V0.5.0 的试验设计与比较方法

从[双点实例](user-guide/V0.5.0_试验设计与排布比较.md)开始，使用[八份材料样表](user-guide/示例文件/试验设计_8份材料.csv)练习。详见[改动与核验](release-notes/V0.5.0更新记录_2026-12-12.md)。

## 历史版 V0.4.1

- 下载历史 Windows x64 或 Apple 芯片 Mac 软件包。[V0.4.1 发布页](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.4.1)
- 查阅本版的性能优化、兼容性和验证范围。[V0.4.1 更新记录](release-notes/V0.4.1更新记录_2026-12-01.md) · [更新目录](release-notes/README.md)
- 搭建源码环境与构建桌面程序。[开发工程](../README.md) · [Mac 启动与构建](../packaging/macos/README.md)

## 历史版操作手册与练习

早期 Windows 手册编写于 V0.3.1，练习包括矩形田块、普通图片标定、控制点配准、材料分配和导出。图示来自该版 Windows 程序。从 V0.4.0 起，主窗口采用四步规划操作。[在线图文手册](user-guide/V0.3.1_完整图文操作手册_20260926.md) · [Word](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.3.1/Machine-sow-v0.3.1-User-Guide-docs-20260926.docx) · [PDF](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.3.1/Machine-sow-v0.3.1-User-Guide-docs-20260926.pdf) · [截图来源](user-guide/assets/v031/screenshots.json)

可从仓库下载轻量示例。带完整真实地图的教学工程保存在本地 `01_当前软件_V0.3.1/使用说明`，原始验收材料在 `03_试运行报告`。[轻量练习及使用方法](user-guide/示例文件/README.md)

## 历史版本

- V0.4.0 引入四步规划界面。[V0.4.0 发布页](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.4.0) · [界面变更记录](dev-log/2026-11-26-ui-workflow-round1.md)
- V0.3.1 留存了原 Windows 包、干净检出、文档修订及早期 Mac 适配记录。[修复验收报告](release-notes/V0.3.1_修复验收报告.md) · [原发布核验](release-notes/V0.3.1_干净检出与发布附件核验.md) · [手册修订记录](release-notes/V0.3.1_文档修订与GitHub整理_20260926.md) · [Mac 适配记录](release-notes/V0.3.1_Mac适配_20261008.md)
- 查更早的需求、实现与版本材料。[原生桌面实现记录](requirements/2026-09-16-native-desktop-implementation.md) · [历史项目文档](../../99_历史归档/历史项目文档/README.md)
