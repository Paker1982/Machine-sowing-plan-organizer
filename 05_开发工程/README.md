# 田间机播规划软件 V0.5.1 开发工程

本目录包含 PySide6 桌面程序、矩形机播命令行、测试和平台构建配置。直接使用软件请从[软件首页](../README.md)下载 [V0.5.1 正式版](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.5.1)。旧版入口见 [V0.4.1 发布页](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.4.1)。

- [Mac 版完整图文手册](docs/user-guide/V0.5.1_完整图文操作手册.md) · [PDF](docs/user-guide/downloads/v051/Machine-sow-v0.5.1-Mac-Guide.pdf) · [Word](docs/user-guide/downloads/v051/Machine-sow-v0.5.1-Mac-Guide.docx) · [配套练习](docs/user-guide/示例文件/README.md)
- [新版界面与练习](docs/user-guide/V0.5.1_界面使用指引.md) · [试验设计与排布比较](docs/user-guide/V0.5.0_试验设计与排布比较.md) · [V0.5.1 更新记录](docs/release-notes/V0.5.1更新记录_2026-12-12.md) · [更新目录](docs/release-notes/README.md)
- [Linux amd64 与 arm64 命令行容器](packaging/container/README.md)使用 `ghcr.io/paker1982/machine-sow:0.5.1`，仅提供矩形机播模块。

## 当前开发树的验证方法

V0.5.1 沿用 SQLite 工程格式 1。新增的试验来源、缺种预留和方案选择依据保存在工程内，旧版界面无法展示这些新信息。升级前请备份工程与同名附件目录，再用副本验证保存、加载和导出。另存工程时请使用新文件名，备份文件（`.backup.sqlite`）通过“从备份另存恢复”打开。

- 重排、删除分区、撤销和重做保留已知的最大小区编号。旧工程此前已删除且未留记录的编号无法补回。重新导入仍按整区替换，确认框会列出清空数量和部分编号。
- 有横向附加走道时，小区表的作业块列使用与装种表相同的“块号.列号”文本。无附加走道的小区表保留原有数字值。矩形模式检查报告中的材料序号从 1 开始，不含表头与空行。
- 定稿以“导出完成.txt”为准。取消或失败时可能留下部分文件。定稿发生在工程数据库中，若之后未能写入完成标记，请重新导出同一冻结版本。
- 双平台构建前会检查解释器、固定依赖、安装版本及实际加载的源码目录。两端均需在各自的隔离环境重新执行当前工程的可编辑安装。Windows 构建产生 `Machine-sow-v<版本>-Windows-x64.zip` 及其 `.sha256` 文件。

在本目录运行完整测试。Mac 使用 `QT_QPA_PLATFORM=offscreen` 离屏运行，使用 `cocoa` 复查原生交互。若本地另有 V0.3.1 教学资料，可用以下命令对两套已关闭的教学工程进行只读复核。命令会读入真实底图，临时结果写入系统临时目录。第二次可加 `--compare 上次输出.json` 与同环境的基线摘要比较。

```bash
PYTHONPATH=src QT_QPA_PLATFORM=offscreen "$MACHINE_SOW_PYTHON" -B -m pytest -q -p no:cacheprovider
PYTHONPATH=src QT_QPA_PLATFORM=offscreen "$MACHINE_SOW_PYTHON" -B tools/check_teaching_projects.py '../01_当前软件_V0.3.1/使用说明/配套练习'
```

## Windows 开发与构建

使用 Python 3.11 x64，在仓库根目录建立 `.venv`。以下命令在本开发目录执行，前 3 条用于安装锁定依赖和当前项目。

```powershell
..\.venv\Scripts\python.exe -m pip install -r packaging/windows/build-tools-lock.txt
..\.venv\Scripts\python.exe -m pip install -r packaging/windows/runtime-lock.txt
..\.venv\Scripts\python.exe -m pip install --no-build-isolation -e ".[dev,build]"
..\.venv\Scripts\python.exe -m machine_sow.desktop_launcher
..\.venv\Scripts\python.exe -m pytest -q
.\packaging\windows\build_release.ps1 -SkipInstall
```

构建脚本会运行冻结包自检并生成 ZIP 和 SHA-256 校验文件。V0.5.1 Windows 版未做数字签名，在 Windows Server 2025 运行器上验证，尚未在全新 Windows 10/11 用户机上测试。Windows 的构建输出在本目录的 `build` 和 `dist`。历史 JUnit、发布清单和自检记录也保存在 `build`，清理时请保留这些验收资料。

## macOS 开发与构建

使用独立的 Python 3.12 arm64 环境。安装锁定依赖并安装当前项目后，可启动源码、运行离屏测试和构建独立应用。Mac 下载包仅面向 Apple 芯片，采用本地临时签名，尚未经过 Apple 公证。[Mac 启动与构建说明](packaging/macos/README.md)

两端的源码启动入口为 `python -m machine_sow.desktop_launcher`，矩形 CLI 的用法见 `python -m machine_sow --help`。保持完整仓库结构运行测试，历史兼容测试会读取上一级 `99_历史归档` 中的文档和旧打包配置。

## 资料与历史验证

- [图文操作手册与练习](docs/README.md)收录了 V0.5.1 的 Mac 版手册与 V0.3.1 的历史 Windows 手册。四步界面自 V0.4.0 引入。[V0.4.0 发布页](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.4.0)
- V0.3.1 的 Windows 发布验收记录为 319 项，随后 Mac 适配离屏回归为 339 项。原始平台、输入和验证范围见 [Windows 验收记录](docs/release-notes/V0.3.1_修复验收报告.md)和 [Mac 适配记录](docs/release-notes/V0.3.1_Mac适配_20261008.md)。
- 历史复验脚本 `tools/verify_v031.py` 需要本地基线工程和新的输出目录，`tools/verify_current_release.py` 对应 V0.3.0 包。完整地图、私人样表与各期试运行报告的本地位置见[项目入口](../00_先看这里.md)。
