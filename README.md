# 田间机播规划软件

离线规划田块、排布小区、分配材料，导出规划图与 Excel 装种表。

| 使用场景 | 版本与下载 |
| --- | --- |
| 在 Apple 芯片 Mac 上体验新界面和多点试验 | **[V0.5.1 Mac 试用版](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.5.1-preview.1/Machine-sow-v0.5.1-macOS-arm64.zip)** · [手册与练习 ZIP](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.5.1-preview.1/Machine-sow-v0.5.1-Mac-Guide-and-Examples.zip) · [校验文件](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.5.1-preview.1/SHA256SUMS.txt) |
| 下载 Windows 或 Mac 稳定版 | [V0.4.1 Windows x64](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.4.1/Machine-sow-v0.4.1-Windows-x64.zip) · [V0.4.1 Mac arm64](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.4.1/Machine-sow-v0.4.1-macOS-arm64.zip) |
| 在 Linux 容器内按行列数批量生成装种表 | [V0.5.1 命令行镜像](https://github.com/Paker1982/Machine-sowing-plan-organizer/pkgs/container/machine-sow) · [Docker 使用示例](05_开发工程/packaging/container/README.md) |

## V0.5.1 Mac 预发布版

[发布说明](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.5.1-preview.1) · 标签 `v0.5.1-preview.1`。用 Finder 完整解压应用。此版采用本地临时签名，未经 Apple 公证，macOS 可能阻止启动。请在副本上试用，保留原工程及同名附件目录。

**V0.5.1** 新增快速建田和可直接打开的双点示例。小区表与装种表可按材料、地点或小区编号查找，双击跳回地图。[新版界面与练习](05_开发工程/docs/user-guide/V0.5.1_界面使用指引.md) · [本版验证记录](05_开发工程/docs/release-notes/V0.5.1更新记录_2026-12-12.md)

### V0.5.1 使用说明

[完整图文手册](05_开发工程/docs/user-guide/V0.5.1_完整图文操作手册.md) · [PDF](05_开发工程/docs/user-guide/downloads/v051/Machine-sow-v0.5.1-Mac-Guide.pdf) · [Word](05_开发工程/docs/user-guide/downloads/v051/Machine-sow-v0.5.1-Mac-Guide.docx) · [配套练习](05_开发工程/docs/user-guide/示例文件/README.md)

手册按 Apple 芯片 Mac 界面编写，共 26 章、23 张实机图。初次练习从第 3 章开始，底图标定和分区从第 7 章开始，比较排布与多地点试验从第 14 章开始。打印现场核对表请用 PDF 第 29 页。离线阅读请保留 [HTML](05_开发工程/docs/user-guide/V0.5.1_完整图文操作手册.html)、同目录的 `assets` 和 `示例文件`。

以下 V0.4.1 安装包不含新版快速建田与试验设计。运行 V0.5.1 源码请看[开发工程](05_开发工程/README.md)。

**V0.5.0** 新增[田间试验设计和排布方案比较](05_开发工程/docs/user-guide/V0.5.0_试验设计与排布比较.md)。一份材料表可用于多个地点，按重复核对固定对照、缺种位置和装种条目。先在副本上比较方向和偏移，再决定采用哪套排布。[版本说明](05_开发工程/docs/release-notes/V0.5.0更新记录_2026-12-12.md)

## 命令行镜像

用 Docker 拉取 [GitHub Packages 上的公开镜像](https://github.com/Paker1982/Machine-sowing-plan-organizer/pkgs/container/machine-sow)。同一标签支持 Linux amd64 和 arm64。该镜像提供矩形机播命令行模块，桌面地图与试验设计请使用 Mac 应用。

```bash
docker pull ghcr.io/paker1982/machine-sow:0.5.1-preview.1
docker run --rm ghcr.io/paker1982/machine-sow:0.5.1-preview.1 --help
```

[导入材料并生成九张工作表](05_开发工程/packaging/container/README.md) · [双架构构建与验证](https://github.com/Paker1982/Machine-sowing-plan-organizer/actions/runs/48927392179)

## V0.4.1 双平台稳定版

V0.4.1 沿用四步规划界面，改进大工程的地图刷新、装种预览和 Excel 导出。可直接打开已有 SQLite 工程。[本版更新与验证范围](05_开发工程/docs/release-notes/V0.4.1更新记录_2026-12-01.md) · [发布页](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.4.1)

## 开始使用

1. **Windows 10/11 x64** 用户完整解压 ZIP，保留与 EXE 同目录的 `_internal`，双击“机播方案整理软件.exe”。**Apple 芯片 Mac** 用户解压 Mac 版 ZIP，打开其中的 `.app`。Mac 应用采用本地临时签名，尚未经过 Apple 公证。
2. 新建工程，载入 GeoTIFF 或普通图片，也可直接建立矩形田块。普通图片需要先标定尺度或配准控制点。初次练习可建 20 × 10 米矩形，选 5 米行长、0.5 米行距、每小区 2 行，排列后得到 40 个小区、80 条种植行。[图文手册与练习文件](05_开发工程/docs/README.md)
3. 按分区设置行数、行距、行长、方向及预留区，点“一键排列当前分区”。导入材料后核对编号、前导零、空口与超量记录，再生成装种顺序。软件支持双口、四口，也可从菜单进入原矩形机播模块。
4. 保存工程，并将 SQLite 与同目录的附件文件夹一起备份。定稿后可导出 Excel 装种表、坐标 CSV、PNG 与 PDF 规划图。图上的尺度和位置需结合现场测量核对，软件输出用于规划与装种。

## 版本和文档

- 查阅各版本变更、性能实测和测试环境，请从[更新目录](05_开发工程/docs/release-notes/README.md)进入。上一版为 [V0.4.0](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.4.0)，四步界面见[界面更新记录](05_开发工程/docs/dev-log/2026-11-26-ui-workflow-round1.md)。
- 历史手册对应 V0.3.1，截图来自该版 Windows 界面。可参考田块标定、材料映射、练习和导出章节。[在线手册](05_开发工程/docs/user-guide/V0.3.1_完整图文操作手册_20260926.md) · [Word](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.3.1/Machine-sow-v0.3.1-User-Guide-docs-20260926.docx) · [PDF](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.3.1/Machine-sow-v0.3.1-User-Guide-docs-20260926.pdf)
- 查看开发环境、平台构建和本地资料位置，请参阅[开发工程](05_开发工程/README.md)、[项目入口](00_先看这里.md)和[历史归档](99_历史归档/README.md)。完整教学工程、原始大图和私人材料保存在本地。
