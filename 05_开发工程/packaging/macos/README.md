# macOS Apple Silicon 启动与构建

基于 V0.3.1 的本机试用适配。已验证环境为 macOS 27.0.1、arm64、Python 3.12；其他 Mac / Intel Mac 尚未验证。本次提供源码与构建配置，Mac 二进制包尚未作为 Release 附件上传。

## 建立独立环境

在完整仓库根目录执行；保留 `99_历史归档`，旧版回归测试需要其中的文件。`python3.12` 必须为已安装的 Apple Silicon Python。

```bash
python3.12 -m venv local/macos-env
local/macos-env/bin/python -m pip install -r '05_开发工程/packaging/macos/requirements-lock.txt'
local/macos-env/bin/python -m pip install --no-build-isolation --no-deps -e './05_开发工程'
local/macos-env/bin/python -m pip check
```

依赖锁包含旧网页测试依赖。环境放在本地忽略目录，不覆盖旧 Windows 环境；首次安装需要访问依赖源。

## 启动与测试

在仓库根目录执行：

```bash
export MACHINE_SOW_PYTHON="$PWD/local/macos-env/bin/python"
'05_开发工程/packaging/macos/launch.command'
cd '05_开发工程'
QT_QPA_PLATFORM=offscreen "$MACHINE_SOW_PYTHON" -m pytest -q
```

快捷键使用 Command+N/O/S、Command+Shift+S、Command+Z 和 Command+Shift+Z。“工具”菜单提供原机播模块，“帮助”菜单提供操作说明。工程移动时，SQLite 文件与同名附件目录需要一起复制；Windows 相对附件路径可直接读取。

## 构建独立应用

在仓库根目录执行以下命令：

```bash
'05_开发工程/packaging/macos/build.sh' --python "$PWD/local/macos-env/bin/python" --output-root "$PWD/local/macos-build"
```

构建要求已有隔离环境及锁定依赖，不自动安装。每次构建生成独立时间目录；完整应用位于输出目录的 `dist/<时间>/机播方案整理软件_V0.3.1_macOS_arm64.app`。搬移时复制完整 `.app`，无需附带 Python 环境和源码。

构建包含本地临时签名校验和打包自检。临时签名不是 Apple Developer ID 签名或 Apple 公证；本机启动通过不等于可在其他 Mac 直接运行。尚无另一台 Mac、Intel Mac 或完整 Cocoa 回归全过证据，详见 [Mac 适配与验收记录](../../docs/release-notes/V0.3.1_Mac适配_20261008.md)。
