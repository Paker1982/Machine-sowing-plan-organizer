# 机播方案整理软件 V0.3.1 开发工程

本目录为当前源码、测试及打包配置。软件为 PySide6 原生桌面，旧矩形核心功能和 CLI 保留。

## 开发和测试

在本目录执行，使用项目根目录已有的 `.venv`：

```powershell
..\.venv\Scripts\python.exe -m pip install --no-build-isolation --no-deps -e .
..\.venv\Scripts\python.exe -m machine_sow.desktop_launcher
..\.venv\Scripts\python.exe -m pytest -q
.\packaging\windows\build_release.ps1 -SkipInstall
```

新环境使用 Python 3.11 x64，在上一级创建 `.venv`，先安装 `packaging/windows/build-tools-lock.txt`、`runtime-lock.txt`，再安装 `.[dev,build,legacy-web]`。历史网页测试需要可选 `legacy-web` 依赖，发布 EXE 不包含网页运行环境。

当前说明见 [V0.3.1 使用说明](docs/user-guide/V0.3.1_完整图文使用说明.md)。历史文档和旧打包契约集中于上一级 `99_历史归档`；相关测试直接读取归档副本，不复制第二套。

开发构建输出在本目录 `build`、`dist`；只有验收过的发布版进入上一级 `01_当前软件_V0.3.1`。试运行证据在 `03_试运行报告`。真实样表、软著和交付目录已加入 Git 忽略规则。

完整测试目前为 319 项。干净检出后应保留上一级 `99_历史归档` 中的历史配置与文档；缺少这些文件会使旧版兼容性测试失败。

真实地图复验工具为 `tools/verify_v031.py`，需传入本地基线工程和新的输出目录。历史 `tools/verify_current_release.py` 仅对应 V0.3.0 包核验；V0.3.1 的最终发布清单和校验位于 `docs/release-notes/v031-evidence`。
