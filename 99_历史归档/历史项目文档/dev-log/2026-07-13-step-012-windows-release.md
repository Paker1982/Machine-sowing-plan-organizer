# Step 012：V0.2.0 Windows x64 便携版

## 目标

在 Step 011 的 `src/` 运行基线上生成无需 Python 的 Windows 10/11 x64 便携包，完成内容审计、受限环境启动、真实样表、下载工作簿和解压副本验收，并保留构建环境、产物哈希与回滚记录。

## 需求来源

- V0.2.0 发布计划：PyInstaller onedir、console 应用，不制作安装器。
- 发布名固定为 `机播方案整理软件_V0.2.0_Windows_x64`。
- 发布根只允许 EXE、`_internal/`、普通用户说明三项。
- 构建与发布只使用 `X:\Dropbox\个人工作\Machine_sow`，不得把 `local/`、真实样表、软著材料、测试或 Git 元数据打入发布包。
- 完成后更新 README、版本记录和项目记忆；Step 012 只在本地冻结，公开推送留到 Step 013 文档收尾后统一进行。

## 修改文件

- `packaging/windows/machine_sow.spec`
- `packaging/windows/build_release.ps1`
- `packaging/windows/普通用户使用说明.txt`
- `tests/test_windows_release.py`
- `src/machine_sow/desktop_launcher.py`
- `tests/test_desktop_launcher.py`
- `README.md`
- `PROJECT_MEMORY.md`
- `docs/release-notes/V0.2.0更新记录_2026-07-13.md`
- `docs/dev-log/2026-07-13-step-012-windows-release.md`

`build/`、`dist/`、`local/` 和真实样表验收结果均为本地忽略项，不纳入 Git。

## 执行记录

### 1. 最小发布结构

- spec 以 `src/machine_sow/desktop_launcher.py` 为入口，显式收集 `web_app.py`、`machine-sow` 元数据、Streamlit 元数据和 `machine_sow.web_app` 隐式导入。
- 使用 onedir、console、`upx=False`，不递归复制仓库，不使用 `Tree()` 或 `collect_all()`。
- 构建脚本使用根目录 `.venv`，核对 Python 3.11 x64 和六项顶层运行、开发、构建包版本；可从仓库外当前目录调用。
- 构建后移除 `direct_url.json`，校验根目录三项，再生成 ZIP 和 UTF-8 SHA256 记录。

### 2. TDD 与真实冻结缺陷

最初的 8 个静态检查通过并不等于真实发布可用。构建和实启继续发现以下缺口：

1. SHA256 记录原用 ASCII，中文 ZIP 名变成问号。新增回归后红灯 `1 failed in 1.58s`；改为 PowerShell 5.1 兼容 `-Encoding utf8`，绿灯 `1 passed in 0.20s`。
2. 首次冻结 EXE 报 `PackageNotFoundError: No package metadata was found for streamlit`。根因是 spec 只复制项目元数据；新增断言红灯 `1 failed in 2.67s`，加入 `copy_metadata("streamlit")` 后绿灯 `1 passed in 0.11s`。
3. 8501 被占用时，启动器打印了备用端口，但 Streamlit 仍使用默认配置。Streamlit 1.58 的 `bootstrap.run()` 只安装配置 watcher，不负责初次载入 flags。顺序/对象同一性测试红灯 `1 failed in 4.53s`；在 `run()` 前调用 `load_config_options(options)` 后绿灯 `1 passed in 2.14s`。
4. 冻结环境随后报 `server.port does not work when global.developmentMode is true`。启动选项测试红灯 `1 failed in 6.09s`；明确 `global.developmentMode=False` 后绿灯 `1 passed in 2.87s`。
5. 只读审查发现 `pip install -e ".[dev,build]"` 依赖调用者当前目录。静态回归红灯 `1 failed in 1.34s`；安装目标改为 `${RepoRoot}[dev,build]` 后绿灯 `1 passed in 0.11s`，最终从仓库外目录完整构建成功。

这些修复均为根因处的最小改动，没有加入安装器、签名流程、自动更新或新依赖。

### 3. 最终构建与内容审计

- 构建环境：Python 3.11.2 x64；`machine-sow 0.2.0`、`streamlit 1.58.0`、`pandas 2.3.2`、`openpyxl 3.1.5`、`pytest 9.1.1`、`pyinstaller 6.21.0`。
- 上述版本核对只覆盖六项顶层包；传递依赖由构建时解析，未使用完整锁文件，因此不能保证后续重建与当前产物位级完全一致。最终 ZIP 的 SHA256 只用于验证当前交付产物完整性。
- 从仓库外目录调用 `packaging/windows/build_release.ps1`，PyInstaller 输出 `Build complete!`，退出码 0。
- 最终 ZIP SHA256：`28a02444b4a79109481d82f7f4880726b447cfcc599fcf77c7ee80296400e44b`。
- SHA 文件为带 BOM 的 UTF-8，记录中的中文 ZIP 名与实算文件名、哈希完全一致。
- ZIP 为 2,114 个条目、2,082 个文件；唯一顶层目录正确，发布根严格为三项。
- 展开目录与 ZIP：缺失 0、额外 0、大小不一致 0。
- `streamlit 1.58.0` 和 `machine-sow 0.2.0` 元数据各一份；`direct_url.json=0`、`web_app.py=1`。
- 21 个 tests 字样命中全部属于 NumPy/PyArrow 依赖内部；仓库式测试和 packaging 命中为 0。
- `local/`、真实样表、软著材料、`.git`、README、PROJECT_MEMORY 和 `pyproject.toml` 泄漏为 0；本地 9 个私密文件与 ZIP 的字节哈希匹配为 0。
- Authenticode 为 `NotSigned`，普通用户说明与此一致。

### 4. 实际启动、样表和下载验收

- 最小冻结启动实际监听 `127.0.0.1:8501`，健康检查为 200。
- 8501 被占用、HTTP/HTTPS 代理指向失效地址、`NO_PROXY` 为空、`MACHINE_SOW_NO_BROWSER=1` 时，EXE 改用 `127.0.0.1:61033`，无代理健康检查为 200，新浏览器进程为 0；停止后 EXE、8501、61033 均为 0。
- 受限环境复验把 `PATH` 设为空，确认 `python`、`pip`、`py` 均不可见；`HTTP_PROXY`、`http_proxy`、`HTTPS_PROXY`、`https_proxy` 均设为 `http://127.0.0.1:1`，`NO_PROXY`、`no_proxy` 均为空。设置 `MACHINE_SOW_NO_BROWSER=1` 后冻结 EXE 健康检查为 200，停止后进程和端口均无残留；本验收只访问回环健康端点，未尝试真实浏览器访问。
- 二次解压验收先复制最终 ZIP 并确认复制件与原件 SHA256 相同，再解压到带中文和空格的忽略路径；启动前删除复制 ZIP，然后在同一空 `PATH`、坏代理、空 `NO_PROXY`/`no_proxy` 和禁浏览器条件下从解压副本成功启动，`127.0.0.1:8501` 健康检查为 200，停止后无残留。未尝试真实浏览器访问。
- 两份本地真实文件均按默认 `header=0` 读取，得到 5,244 行、3 列，材料名称列均明确指定为 `材料名`；原文件不修改，也不落地中间清单。
- `Li&Chen播种计划.xlsx` 使用 sequential + 四口/蛇形；`标签打印.xlsx` 使用 by_field_id + 双口/单向逐行，并只在内存构造数值田间编号 `1..5244`。两次均安排 5,244 条、产生 201 个空位、0 条未安排；工作簿均为 9 个 sheet、`v0.2.0`，`总表 master_layout.max_row == 5446`。
- Streamlit AppTest 使用默认参数“是否导入材料：否”，未上传真实样表；点击生成后异常为 0，出现 1 个下载按钮。下载 payload 为 565,162 bytes 的有效 XLSX，可重新打开并核对 9 个 sheet、`v0.2.0` 和 `总表 master_layout.max_row == 5446`。AppTest 不等同于真实浏览器访问，本次未声称浏览器成功访问页面。

## 验证

- `python -m pytest tests/test_windows_release.py tests/test_desktop_launcher.py -p no:cacheprovider -q`：`15 passed in 6.06s`。
- `python -m pytest -p no:cacheprovider -q`：`244 passed in 49.81s`。
- 兼容脚本、`python -m machine_sow`、`python -m machine_sow.desktop_launcher`、`machine-sow`、`machine-sow-desktop` 五个 help 入口：全部退出码 0。
- Streamlit AppTest：默认参数“是否导入材料：否”，初次运行异常 0；点击生成后异常 0、下载按钮 1；下载 payload 为 565,162 bytes、9 个 sheet、`v0.2.0`、总表 5,446 行（含表头）。
- `639,339 bytes` 仅是此前一次直接生成真实样表工作簿的文件大小，不是 AppTest 下载证据，也不是浏览器下载结果；下载验收的权威记录为 `local/qa/step012-ui/AppTest_download_acceptance.json` 中的 565,162 bytes。
- 最终内容审计总断言：`FINAL_AUDIT_ASSERTIONS=PASS`。
- 活动旧指引精确扫描：陈旧结论 0、旧运行文件指引 0。
- `git diff --check`：通过；被 Git 跟踪的 `.venv/`、`build/`、`dist/`、`local/` 和 Excel 文件为 0；意外未跟踪文件为 0。
- PowerShell 构建脚本保留 UTF-8 BOM，所列修改文件行尾无多余空白。
- Step 012 最终提交为 `ad82bf905a66770ebc734bf88354dc9e8699e586`，轻量标签为 `step-012-v0.2.0-windows-release`。

## 回滚方式

提交前基线为 `99bfd3f0439ab9d076f982fc36d8ace0d9df45e5`，标签 `step-011-v0.2.0-src-migration`。可非破坏性查看旧状态：

```bash
git switch -c restore-step-011 step-011-v0.2.0-src-migration
```

Step 012 已冻结为本地轻量标签 `step-012-v0.2.0-windows-release`，指向提交 `ad82bf905a66770ebc734bf88354dc9e8699e586`。可非破坏性查看该发布状态：

```bash
git switch -c restore-step-012 step-012-v0.2.0-windows-release
```

`build/` 和 `dist/` 为可再生成忽略项，可由构建脚本重新产生。
