# 机播方案整理软件

本项目用于把田间空间位置、田间编号、机播行走路径、投种口编号和可选材料清单整理成可复核的机播方案 Excel 工作簿。

第一次打开项目根目录时，请先看 [`01_项目导航_日志在这里.md`](01_项目导航_日志在这里.md)。全部项目文档入口见 [`docs/README.md`](docs/README.md)。

当前源码版本：`V0.2.0`。[查看 V0.2.0 更新记录](docs/release-notes/V0.2.0更新记录_2026-07-13.md)。

V0.2.0 已完成 `src/` 布局迁移、桌面启动入口和 Windows x64 便携版。源码开发仍需 Python 3.11 或以上版本；普通 Windows 使用者可直接使用便携版，不需要安装 Python。

## 开发语言与软件著作权填写

- 软件主体开发语言是 `Python 3.11`，界面框架是 Streamlit。
- Windows EXE 是由 Python 项目经 PyInstaller 打包形成的便携运行版，不代表开发语言变成 C++、Java 或其他语言。
- 软件著作权申请中的开发语言应填写 `Python 3.11`；便携版是否要求用户安装 Python，属于交付形态，不改变开发语言。

当前 MVP 已按 [《机播方案整理软件需求文档》](docs/requirements/机播方案整理软件_需求文档.md) 完成核心闭环：

- 田间编号：支持四个起点、蛇形编号、单向逐行编号。
- 机播编号：支持四个起点、双口和四口播种机、最后一趟虚拟列推导。
- 总表：生成统一 `master_layout_table`。
- 材料：支持不导入材料、按清单顺序填入、按田间编号匹配。
- 输出：生成单一 `{out_prefix}_机播方案.xlsx`。
- 界面：提供 Streamlit 本地网页界面和只监听 `127.0.0.1` 的桌面启动入口。
- 命令行：提供 `machine-sow`、`python -m machine_sow`，并保留根目录兼容入口。

## Windows x64 便携版

交付文件：

- `机播方案整理软件_V0.2.0_Windows_x64.zip`
- `机播方案整理软件_V0.2.0_Windows_x64_SHA256.txt`

适用于 Windows 10/11 x64。完整解压 ZIP 后，双击目录内的 `机播方案整理软件.exe`；不要只复制 EXE，必须保留同目录的 `_internal/` 和 `普通用户使用说明.txt`。便携版不需要安装 Python、不需要联网、不需要管理员权限，关闭控制台窗口即停止软件。

本版未进行数字签名，Windows 可能显示“未知发布者”或 Microsoft Defender SmartScreen 提示。运行前可先核对 SHA256：

```powershell
Get-FileHash -Algorithm SHA256 .\机播方案整理软件_V0.2.0_Windows_x64.zip
```

当前有效 V0.2.0 运行包 SHA256 为 `3f6cdb49d5d68b320c303431a37b21be6620c65a75fbb6b92992525bee53b5ba`。旧哈希 `28a02444b4a79109481d82f7f4880726b447cfcc599fcf77c7ee80296400e44b` 对应缺少 Streamlit 首页资源的历史缺陷包；旧哈希 `ef5e11764e8d2b91670982fc7d9c6a01fd35eba1a5b6a2a584bc8225795834ee` 对应缺少 Streamlit 动态运行模块的中间修复包。二者均已失效，不得继续分发。

本地工作区另提供统一入口 `00_最终交付_打开这里/`：`01_软件运行版/` 可直接双击 EXE，`02_软件著作权申请文件_刘禹林/` 保存完整申请材料。该入口是本地交付副本，被 Git 忽略，不上传 GitHub。

当前软著申请材料以 Step 014 最终修复提交 `87c673a95c164e09e7dd3bffab74f305395a6e29` 和有效运行包为基线，著作权人署名刘禹林；包含 5 份 DOCX、5 份 PDF、29 文件申请目录和固定清单。软著 ZIP SHA256 为 `0a19582191389a3a58dafac06857cc0421aff4d98981d1f8f2a4ae454d9d4ec6`。身份证明、地址、电话、邮箱、签名和平台流水等信息仍须由刘禹林本人据实补充。

## 安装依赖

```bash
python -m pip install -e .
```

开发和测试环境：

```bash
python -m pip install -e ".[dev]"
```

项目版本号、Python 要求以及运行、开发、构建依赖均以 `pyproject.toml` 为声明来源；Windows 构建脚本另核对本次发布的 Python 3.11 x64 环境和六项顶层运行、开发、构建包版本。传递依赖仍由构建时解析，未使用完整锁文件，因此不能保证后续重建与当前产物位级完全一致。V0.1.2 的低成本发布脚本已经退出当前运行结构，旧说明仅在 [历史使用说明](docs/user-guide/V0.1.2_旧版低成本发布包使用说明.txt) 中归档。

## 命令行使用

不导入材料：

```bash
machine-sow --field-start 左上 --field-mode serpentine --machine-start 左上 --port-count 2 --length 55 --width 99 --out-prefix S50
```

按清单顺序导入材料：

```bash
python -m machine_sow --field-start 左上 --field-mode row_restart --machine-start 右上 --port-count 2 --length 55 --width 99 --material-file materials.xlsx --material-mode sequential --material-name-col 材料名称 --out-prefix S50
```

按田间编号匹配材料：

```bash
python -m machine_sow --field-start 左上 --field-mode serpentine --machine-start 右上 --port-count 4 --length 55 --width 99 --material-file materials.xlsx --material-mode by_field_id --field-id-col 田间编号 --material-name-col 材料名称 --out-prefix S50
```

兼容入口：

```bash
python machine_sowing_plan_generator.py --help
```

## 桌面启动与本地网页界面

安装项目后可使用桌面入口：

```bash
machine-sow-desktop
```

也可直接运行模块：

```bash
python -m machine_sow.desktop_launcher
```

启动器优先使用 `127.0.0.1:8501`；端口被占用时自动选择空闲端口。服务就绪后自动打开浏览器，关闭进程即停止软件。如需禁止自动打开浏览器：

```powershell
$env:MACHINE_SOW_NO_BROWSER = "1"
python -m machine_sow.desktop_launcher
```

开发时也可直接启动 Streamlit：

```bash
python -m streamlit run src/machine_sow/web_app.py
```

打开 Streamlit 显示的本地地址后，可输入地块参数、上传材料清单、预览地图并下载 Excel 工作簿。

界面中的地块参数含义：

- 地块行数：沿机播方向的材料数。
- 地块列数：垂直机播方向的材料数。

## 输出工作簿

生成的工作簿包含：

- 参数说明
- 田间编号地图
- 机播编号地图
- 材料地图
- 田间-机播对应表
- 机播装种顺序表
- 总表 master_layout
- 检查报告
- 未安排材料

`V0.1.1` 起，地图 sheet 带 1-based 行列头，`总表 master_layout` 导出为面向使用者的简化中文列。异常状态集中记录在检查报告和未安排材料表。

## 测试

```bash
python -m pytest
```

当前完整回归为 247 项，覆盖 192 种受支持的布局属性组合，以及材料导入、Excel 输出、CLI、Streamlit AppTest、桌面启动器端口/代理/路径边界、Windows 冻结包静态契约、真实首页资源契约和 Streamlit 动态运行模块契约；发布包另完成了真实 EXE 启动、真实首页、受限代理、端口碰撞、解压副本和真实样表验收。

## 数据管理

- `local/samples/` 保存本地真实业务样表；整个 `local/` 默认不上传 GitHub。
- `local/legal/software-copyright/` 保存本地软著历史底稿；历史底稿只归档，不在后续版本中直接改写。
- 生成的 Excel 输出默认不上传 GitHub。
- `build/` 和 `dist/` 只保存可再生成的构建、发布产物，默认不上传 GitHub；最终交付验收后会清理，需要时通过构建脚本重建。
- `00_最终交付_打开这里/` 集中保存可分享运行版和个人软著申请副本，只在本地工作区保留。
- GitHub 只保存源码、测试、文档和配置。

## 开发记录

每一步开发和回滚记录见 [开发日志索引](docs/dev-log/README.md)，全部文档见 [项目文档总索引](docs/README.md)，版本说明见 [更新记录](docs/release-notes/)，历史反馈见 [反馈归档](docs/feedback/)。关键阶段使用 `step-XXX-*` Git 标签标记。
