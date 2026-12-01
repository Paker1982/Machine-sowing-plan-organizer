# 田间机播规划软件 V0.4.1 开发工程

本目录保存原生 PySide6 桌面程序、矩形机播 CLI、测试和双平台构建配置。用户可从[软件首页](../README.md)下载应用。版本变更与实际验证环境见 [V0.4.1 更新记录](docs/release-notes/V0.4.1更新记录_2026-12-01.md)和[更新目录](docs/release-notes/README.md)。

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

构建脚本会运行冻结包自检并生成 ZIP 和 SHA256 校验文件。Windows 的构建输出在本目录的 `build` 和 `dist`。历史 JUnit、发布清单和自检记录也保存在 `build`，清理时请保留这些验收资料。

## macOS 开发与构建

使用独立的 Python 3.12 arm64 环境。安装锁定依赖并安装当前项目后，可启动源码、运行离屏测试和构建独立应用。Mac 下载包仅面向 Apple 芯片，采用本地临时签名，尚未经过 Apple 公证。[Mac 启动与构建说明](packaging/macos/README.md)

两端的源码启动入口为 `python -m machine_sow.desktop_launcher`，矩形 CLI 的用法见 `python -m machine_sow --help`。保持完整仓库结构运行测试，历史兼容测试会读取上一级 `99_历史归档` 中的文档和旧打包配置。

## 资料与历史验证

- 在线资料含[图文操作手册与练习](docs/README.md)。手册对应 V0.3.1，四步界面自 V0.4.0 引入。[V0.4.0 发布页](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.4.0)
- V0.3.1 的 Windows 发布验收记录为 319 项，随后 Mac 适配离屏回归为 339 项。原始平台、输入和验证范围见 [Windows 验收记录](docs/release-notes/V0.3.1_修复验收报告.md)和 [Mac 适配记录](docs/release-notes/V0.3.1_Mac适配_20261008.md)。
- 历史复验脚本 `tools/verify_v031.py` 需要本地基线工程和新的输出目录，`tools/verify_current_release.py` 对应 V0.3.0 包。完整地图、私人样表与各期试运行报告的本地位置见[项目入口](../00_先看这里.md)。
