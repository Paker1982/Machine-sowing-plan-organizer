# 田间机播规划软件

离线规划田块、排布小区、分配材料，生成装种表和田间规划图。支持双口、四口机具，也可用一份材料清单安排多地点试验。

## 下载 V0.5.1 正式版

按电脑选择一个软件包。手册和练习文件单独下载。

| 下载 | 打开方法 |
| --- | --- |
| **[Windows 10 / 11 x64 软件包](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.5.1/Machine-sow-v0.5.1-Windows-x64.zip)** | 完整解压 ZIP，保留同目录的 `_internal` 文件夹，双击“机播方案整理软件.exe”。 |
| **[Apple 芯片 Mac 软件包](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.5.1/Machine-sow-v0.5.1-macOS-arm64.zip)** | 用 Finder 解压 ZIP，打开“机播方案整理软件_V0.5.1_macOS_arm64.app”。 |
| **[Mac 版图文手册与练习 ZIP](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.5.1/Machine-sow-v0.5.1-Mac-Guide-and-Examples.zip)** | 解压到可写目录，按手册练习建田、导入材料和核对装种顺序。 |

[正式发布页](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.5.1) · [SHA-256 校验清单](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.5.1/SHA256SUMS.txt) · [Linux 命令行容器](05_开发工程/packaging/container/README.md)

**运行前请留意**　Mac 版采用本地临时签名，未经 Apple 公证，系统可能阻止启动。Windows 版未做数字签名，在 Windows Server 2025 运行器上验证，尚未在全新 Windows 10/11 用户机上测试。首次使用建议先打开内置示例。升级前请同时备份 `.sqlite` 工程和同名的 `_附件` 文件夹。

## 第一次使用

1. 想先看完整布局，在首页点“体验双点示例”。在“小区与材料”中输入 `#28`，双击匹配记录即可回到地图。
2. 想自己建田，点“快速建田”。填入长 20 米、宽 10 米，行长 5 米、行距 0.5 米、每小区 2 行，点“创建田块与分区”。
3. 选中 A 分区，保持方向 0°，走道、退让和偏移均为 0。点“一键排列当前分区”，应得到 **40 个小区、80 条种植行**。
4. 按清单顺序导入[40 份材料样表](05_开发工程/docs/user-guide/示例文件/材料清单_40小区.csv)，核对未安排记录为 0，再预览装种顺序。
5. 保存工程，核对作业起点、投种口和缺种位置后再定稿。导出结果包括 Excel 装种表、坐标 CSV、PNG 和 PDF 规划图。图上位置和尺度仍需现场实测核对。

## Mac 版手册与练习

[在线图文手册](05_开发工程/docs/user-guide/V0.5.1_完整图文操作手册.md) · [PDF](05_开发工程/docs/user-guide/downloads/v051/Machine-sow-v0.5.1-Mac-Guide.pdf) · [Word](05_开发工程/docs/user-guide/downloads/v051/Machine-sow-v0.5.1-Mac-Guide.docx) · [配套练习](05_开发工程/docs/user-guide/示例文件/README.md) · [界面速览](05_开发工程/docs/user-guide/V0.5.1_界面使用指引.md)

手册按 Apple 芯片 Mac 界面编写。第 3 章开始建田，第 7 章开始底图标定和分区，第 14 章开始比较排布、设计多地点试验。PDF 第 29 页是可单独打印的现场核对表。离线阅读请保留 [HTML](05_开发工程/docs/user-guide/V0.5.1_完整图文操作手册.html)、同目录的 `assets` 和 `示例文件`。

## Linux 命令行容器

[GitHub Packages 镜像](https://github.com/Paker1982/Machine-sowing-plan-organizer/pkgs/container/machine-sow)支持 Linux amd64 和 arm64，可按行列数生成矩形机播九表工作簿。地图、排布比较和试验设计请使用桌面版。

```bash
docker pull ghcr.io/paker1982/machine-sow:0.5.1
docker run --rm ghcr.io/paker1982/machine-sow:0.5.1 --help
```

[导入材料并生成九张工作表](05_开发工程/packaging/container/README.md) · [开发环境与构建方法](05_开发工程/README.md)

## 历史下载和版本记录

- [版本更新目录](05_开发工程/docs/release-notes/README.md) · [V0.5.1 更新记录](05_开发工程/docs/release-notes/V0.5.1更新记录_2026-12-12.md) · [V0.5.0 试验设计与排布比较](05_开发工程/docs/user-guide/V0.5.0_试验设计与排布比较.md)
- V0.4.1 使用四步规划界面，不含快速建田和试验设计。[Windows x64](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.4.1/Machine-sow-v0.4.1-Windows-x64.zip) · [Mac arm64](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.4.1/Machine-sow-v0.4.1-macOS-arm64.zip) · [发布页](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.4.1) · [验证范围](05_开发工程/docs/release-notes/V0.4.1更新记录_2026-12-01.md)
- [V0.4.0 发布页](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.4.0) · [四步界面更新记录](05_开发工程/docs/dev-log/2026-11-26-ui-workflow-round1.md)
- V0.3.1 历史手册采用当时的 Windows 界面。[在线手册](05_开发工程/docs/user-guide/V0.3.1_完整图文操作手册_20260926.md) · [Word](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.3.1/Machine-sow-v0.3.1-User-Guide-docs-20260926.docx) · [PDF](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.3.1/Machine-sow-v0.3.1-User-Guide-docs-20260926.pdf)
- [开发文档与用户说明](05_开发工程/docs/README.md) · [项目入口](00_先看这里.md) · [历史归档](99_历史归档/README.md)。完整教学工程、原始大图和私人材料保存在本地。
