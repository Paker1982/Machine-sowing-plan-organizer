# 机播方案整理软件 V0.4.0 开发工程

本目录为当前源码、测试及打包配置。软件为 PySide6 原生桌面，旧矩形核心功能和 CLI 保留。

## Windows 开发和测试

在本目录执行，使用项目根目录已有的 `.venv`：

```powershell
..\.venv\Scripts\python.exe -m pip install --no-build-isolation --no-deps -e .
..\.venv\Scripts\python.exe -m machine_sow.desktop_launcher
..\.venv\Scripts\python.exe -m pytest -q
.\packaging\windows\build_release.ps1 -SkipInstall
```

新环境使用 Python 3.11 x64，在上一级创建 `.venv`，先安装 `packaging/windows/build-tools-lock.txt`、`runtime-lock.txt`，再安装 `.[dev,build,legacy-web]`。历史网页测试需要可选 `legacy-web` 依赖，发布 EXE 不包含网页运行环境。

`build_release.ps1` 构建并自检运行包，不自动生成或装入完整手册。正式手册和已验收的软件包从 [V0.3.1 Release](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.3.1) 下载。2026-09-26 发布附件复用已验收 EXE 及运行依赖，只修订文档与配套文件。

## macOS Apple Silicon 开发和测试

使用独立 Python 3.12 arm64 环境，安装 Mac 锁定依赖，再安装本项目。安装、启动、离屏测试和应用构建命令见 [Mac 构建说明](packaging/macos/README.md)。不要复用从 Windows 复制的 `.venv`。

验证范围见 [Mac 适配记录](docs/release-notes/V0.3.1_Mac适配_20261008.md)。当前 Mac 应用为本机试用构建，未公证；原 Windows Release 与 `v0.3.1` 标签保留。

## 文档与数据

- [完整图文操作手册](docs/user-guide/V0.3.1_完整图文操作手册_20260926.md)：当前在线源稿。
- [轻量练习文件](docs/user-guide/示例文件/README.md)：40 小区材料表、标定图、控制点及合成 A/B 材料。
- [文档索引](docs/README.md)：当前说明、截图来源和版本记录。
- [2026-09-26 文档修订与 GitHub 整理](docs/release-notes/V0.3.1_文档修订与GitHub整理_20260926.md)：修订内容与发布附件约定。
- [历史归档](../99_历史归档/README.md)：历史文档和旧打包配置。相关测试直接读取归档副本，不复制第二套。

Word/PDF 与完整真实地图教学工程在本地 `01_当前软件_V0.3.1/使用说明`；试运行及整理证据在 `03_试运行报告`，原图在 `04_项目资料/开源测试地图`。这些本地目录不随 Git 检出。大地图、真实样表、私人材料、软著文件和一次性清理脚本不纳入本次提交。

## 验证与构建输出

原 Windows 发布验收为 319 项；Mac 适配增加 20 项，本机 Qt offscreen 完整回归为 339 项通过。干净检出时须保留上一级 `99_历史归档` 中的历史配置与文档；缺少这些文件会使旧版兼容性测试失败。

真实地图复验工具为 `tools/verify_v031.py`，需传入本地基线工程和新的输出目录。历史 `tools/verify_current_release.py` 仅对应 V0.3.0 包核验；V0.3.1 原发布证据位于 `docs/release-notes/v031-evidence`。

开发构建输出在本目录 `build`、`dist`；只有验收过的发布版进入本地 `01_当前软件_V0.3.1`。build 内历史发布清单、JUnit、暂存审计和 frozen-acceptance 证据按保留清单管理，不能整目录当缓存删除。

本轮界面更新的源码版本为 V0.4.0，工程数据库格式保持不变；正式 `v0.3.1` 标签保持原提交 `be49fa2`，新版文档位于 `main`。历史过程标签映射见 [step-tags-20260926.json](docs/release-notes/step-tags-20260926.json)。
