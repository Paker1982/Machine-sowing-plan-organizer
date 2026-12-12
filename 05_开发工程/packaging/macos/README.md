# V0.5.1 macOS Apple 芯片版启动与构建

本页命令针对 V0.5.1 源码。新版入口见[界面使用指引](../../docs/user-guide/V0.5.1_界面使用指引.md)。试验设置沿用 V0.5.0，参阅[双点练习](../../docs/user-guide/V0.5.0_试验设计与排布比较.md)和[核验记录](../../docs/release-notes/V0.5.0更新记录_2026-12-12.md)。[本版试用下载](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.5.1-preview.1) · [手册与练习](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.5.1-preview.1/Machine-sow-v0.5.1-Mac-Guide-and-Examples.zip) · [SHA-256 校验文件](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/download/v0.5.1-preview.1/SHA256SUMS.txt)。V0.4.1 仍是双平台稳定版。

普通用户可下载 Mac 版 ZIP，解压后打开其中的 `.app`。本构建面向 Apple 芯片（arm64），采用本地临时签名，尚未经过 Apple 公证。Intel Mac 和其他 Mac 系统版本的运行情况需要分别验证。[V0.4.1 发布页](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.4.1) · [V0.4.1 验证记录](../../docs/release-notes/V0.4.1更新记录_2026-12-01.md)

## 建立独立环境

先安装 Apple 芯片版 Python 3.12，在完整仓库根目录执行下列命令。环境放在本地的 `local` 目录，首次安装需要访问依赖源。锁定清单包含桌面程序、测试、构建工具及图文手册使用的 Pillow。

```bash
python3.12 -m venv local/macos-env
local/macos-env/bin/python -m pip install -r '05_开发工程/packaging/macos/requirements-lock.txt'
local/macos-env/bin/python -m pip install --no-build-isolation --no-deps -e './05_开发工程'
local/macos-env/bin/python -m pip check
```

## 启动与测试

在仓库根目录设置解释器。源码启动器关闭后可继续运行测试。测试会读取 `99_历史归档` 下的兼容资料。

```bash
export MACHINE_SOW_PYTHON="$PWD/local/macos-env/bin/python"
'05_开发工程/packaging/macos/launch.command'
(cd '05_开发工程' && QT_QPA_PLATFORM=offscreen "$MACHINE_SOW_PYTHON" -m pytest -q)
```

文件操作支持 Command+N/O/S 和 Command+Shift+S，撤销、重做使用 Command+Z 和 Command+Shift+Z。“工具”菜单提供原机播模块，“帮助”菜单提供操作说明。跨平台移动工程时，SQLite 与同目录的附件文件夹需要一起复制。

## 构建独立应用

在仓库根目录执行构建。版本升级后需先重装当前项目，使环境中安装的项目元数据与 `pyproject.toml` 一致。

```bash
'05_开发工程/packaging/macos/build.sh' --python "$PWD/local/macos-env/bin/python" --output-root "$PWD/local/macos-build"
```

当前开发树的构建脚本核对架构、版本、实际源码目录和依赖，生成 `dist/<时间>/机播方案整理软件_V0.5.1_macOS_arm64.app`，校验临时签名，并运行冻结包自检。自检包含矩形九表、排布比较、双点试验与十表回读。通过后，同目录会生成 `Machine-sow-v<版本>-macOS-arm64.zip` 及其 `.sha256` 文件。对外交付前仍需另行解压 ZIP 并复验。每次运行的构建日志和验收输出保存在指定输出目录的 `evidence` 子目录。

V0.3.1 的早期 Mac 适配和 V0.4.0 的四步界面发布资料可分别查阅。[V0.3.1 Mac 适配记录](../../docs/release-notes/V0.3.1_Mac适配_20261008.md) · [V0.4.0 发行页](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.4.0)
