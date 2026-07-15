# Machine_sow 项目记忆

本文件是本项目的固定工程上下文入口。后续继续开发、排查问题或交接给其他会话时，先读本文件，再读 `README.md`、`docs/requirements/机播方案整理软件_需求文档.md` 和 `docs/dev-log/`。

如果本文件和 Codex 长期记忆冲突，以本文件和当前仓库事实为准。

## 当前定位

- 唯一工作根：`X:\Dropbox\个人工作\Machine_sow`。
- GitHub 仓库：`Paker1982/Machine-sowing-plan-organizer`。
- 当前源码版本：`V0.2.0`；主体开发语言为 Python 3.11，Streamlit 提供本地网页界面，Windows EXE 是 PyInstaller 便携封装。
- V0.1.2 发布基线、Step 010 开始时的 `HEAD`：`3575481f1deaf3f96c883ac0670bf88b0abc3253`。
- Step 012 冻结提交：`ad82bf905a66770ebc734bf88354dc9e8699e586`；标签：`step-012-v0.2.0-windows-release`。
- Step 013 公开基线：`7ecfdcac9810355a3f338ee7519900c13cc42e3f`；标签：`step-013-v0.2.0-copyright-delivery`。
- Step 014 最终首页修复提交：`87c673a95c164e09e7dd3bffab74f305395a6e29`；标签：`step-014-v0.2.0-homepage-hotfix`。
- 当前有效运行包 SHA256：`3f6cdb49d5d68b320c303431a37b21be6620c65a75fbb6b92992525bee53b5ba`；旧运行包只作历史审计，不得分发。
- Step 015 软著 ZIP SHA256：`0a19582191389a3a58dafac06857cc0421aff4d98981d1f8f2a4ae454d9d4ec6`。
- 当前分支：`main`；GitHub `main` 已包含 V0.2.0 源码、测试和非私密项目文档。
- 当前状态：V0.2.0 首页缺陷已修复，运行包、刘禹林软件著作权申请材料、最终交付副本、根目录导航和公开项目文档已统一刷新；`local/`、真实样表、软著材料和最终交付副本始终不进入 Git。
- 项目目标：把田间空间位置、田间编号、机播路径、投种口编号和可选材料清单统一整理成可复核的 Excel 工作簿，并提供本地 Streamlit 界面和 CLI。

核心不是“上传 Excel 预览”，而是稳定生成和导出：

- 田间编号地图
- 机播编号地图
- 材料地图
- 田间-机播对应表
- 机播装种顺序表
- 简化总表 `master_layout`
- 检查报告
- 未安排材料表

## 工程入口

- `src/machine_sow/plan.py`：统一编排入口，`generate_plan()` 生成 `PlanResult`。
- `src/machine_sow/core.py`：田间编号、机播编号、虚拟列、投种口方向规则。
- `src/machine_sow/layout.py`：`master_layout_table` 及对应表、装种顺序表、地图矩阵派生。
- `src/machine_sow/materials.py`：材料清单读取、`sequential` 和 `by_field_id` 挂接、异常材料归集。
- `src/machine_sow/excel_io.py`：单一 Excel 工作簿导出，`machine_id` 以文本格式保存。
- `src/machine_sow/cli.py` 与 `src/machine_sow/__main__.py`：命令行入口。
- `src/machine_sow/web_app.py`：本地 Streamlit 界面，只负责输入、预览和下载，不承载业务规则。
- `src/machine_sow/desktop_launcher.py`：同进程启动 Streamlit、选择回环端口、健康检查并按需打开浏览器。
- `machine_sowing_plan_generator.py`：兼容入口，只把根目录的 `src/` 加入模块路径并转调 `machine_sow.cli.main()`。
- `packaging/windows/machine_sow.spec`：PyInstaller onedir/console 冻结入口和显式数据、元数据清单。
- `packaging/windows/build_release.ps1`：Windows x64 构建、六项顶层包版本核对、根目录校验、ZIP 和 SHA256 生成入口。
- `packaging/windows/普通用户使用说明.txt`：便携版交付说明、未签名边界和运行步骤。

后续新增功能优先复用 `generate_plan()` 和 `save_workbook()`，不要在 CLI 或 Streamlit 中另写一套业务逻辑。

## 已完成能力

- 运行包已迁移到标准 `src/machine_sow/` 布局。
- 保留原脚本作为兼容入口。
- 支持四个田间编号起点：左上、右上、左下、右下。
- 支持田间编号模式：`serpentine`、`row_restart`。
- 支持双口和四口机播。
- 支持最后一趟不足完整投种口组时的虚拟列推导。
- 支持不导入材料、`sequential` 材料导入、`by_field_id` 材料导入。
- 支持材料不足、超量、重复、缺失、非法、超范围的检查报告。
- 输出单一 `{out_prefix}_机播方案.xlsx`。
- 提供 `src/machine_sow/web_app.py` 本地界面和 `machine-sow-desktop` 桌面入口。
- 提供 PyInstaller onedir Windows x64 便携包；发布根严格只有 EXE、`_internal/` 和普通用户说明三项。
- 本地 `00_最终交付_打开这里/` 集中提供可直接运行的软件副本、发布 ZIP、完整软著申请材料和校验值；该目录被 Git 忽略。
- V0.2.0 软件著作权包以刘禹林个人署名，含 5 份 DOCX、5 份 PDF、官方依据、版本证据、私密材料占位目录、清单和 SHA256；最终目录固定为 29 个文件，PDF 共 44 页。
- `pyproject.toml` 是项目版本号、Python 要求、依赖、打包发现和命令入口的声明来源；构建脚本另核对本次发布的六项顶层直接依赖版本。传递依赖由构建时解析，未使用完整锁文件，因此不保证后续重建与当前产物位级完全一致。
- V0.1.2 低成本脚本已从当前运行结构移除，其普通用户说明已移入 `docs/user-guide/` 作为历史归档。
- 建立 `docs/dev-log/` 开发日志和 `docs/release-notes/` 更新记录。
- 根目录提供 `01_项目导航_日志在这里.md`，`docs/README.md` 提供全部公开文档索引，`docs/dev-log/README.md` 按最新优先列出 Step 001–015。

## V0.1.2 已发布基线

- 参数说明 sheet 显示 `v0.1.2`。
- Streamlit 文案使用：
  - 地块行数：沿机播方向的材料数。
  - 地块列数：垂直机播方向的材料数。
- 预览地图行列号从 1 开始。
- 最后一趟说明使用现场人员容易理解的说法，不直接强调“虚拟列推导”。
- Excel 三个地图带 1-based 行列头。
- 地图 sheet 第一行不做深色表头。
- `总表 master_layout` 导出为简化中文列。
- `田间-机播对应表` 和 `机播装种顺序表` 不暴露 `status`、`note`。
- 异常信息集中保留在 `检查报告` 和 `未安排材料`。
- 低成本发布包仍要求使用者预先安装 Python；即点即用打包属于 V0.2.0 分支目标，不能写成 V0.1.2 已具备能力。

## 验证入口

常规验证：

```bash
python -m pytest
python machine_sowing_plan_generator.py --help
python -m machine_sow --help
python -m machine_sow.desktop_launcher --help
```

V0.2.0 / Step 012 历史验证记录（运行包已被 Step 014 替代）：

- `python -m pytest -p no:cacheprovider -q`：`244 passed`，其中布局属性组合为 192 项。
- 兼容脚本、模块 CLI、模块桌面入口和两个已安装命令入口的 help 均正常。
- Streamlit AppTest 使用默认参数“是否导入材料：否”，未上传真实样表；点击生成后出现下载按钮，565,162-byte payload 可重新打开为 9-sheet `v0.2.0` 工作簿，`总表 master_layout.max_row == 5446`。
- 8501 冲突验收中，冻结 EXE 在坏代理、空 `NO_PROXY` 和禁浏览器条件下改用 `127.0.0.1:61033`，健康检查为 200。另一次受限环境复验将 `PATH` 置空，确认 `python`、`pip`、`py` 均不可见；四个大小写 HTTP/HTTPS 代理变量均为坏地址，`NO_PROXY`、`no_proxy` 均为空。两次清理后进程和端口均为 0，且只请求回环健康端点，不声称真实浏览器访问成功。
- 历史失效 ZIP SHA256：`28a02444b4a79109481d82f7f4880726b447cfcc599fcf77c7ee80296400e44b`；当时展开目录与 ZIP 均为 2,082 个文件，缺失、额外和大小不一致均为 0。
- 最终 ZIP 未泄漏仓库测试、`local/`、真实样表、软著材料、Git 元数据或项目文档；Authenticode 为 `NotSigned`。
- 两个本地真实样表均按默认 `header=0` 和 `材料名` 列读取为 5,244 条：sequential 全部安排；by_field_id 只在内存构造数值田间编号 `1..5244` 后全部安排。两次均为 201 个空位、0 条未安排、9-sheet、`v0.2.0`、`总表 master_layout.max_row == 5446`；原文件和结果均保持 Git 忽略。

V0.2.0 / Step 013 历史验证记录（软著与最终交付已被 Step 015 替代）：

- 软著最终验收：`STEP013_DOCX_ACCEPTANCE=PASS`、`STEP013_FINAL_ACCEPTANCE=PASS`；Step 013 专项回归 19 项全部通过。
- 项目完整回归：244 项全部通过；五个 help 入口退出码均为 0。
- 实际 CLI 生成的工作簿为 9-sheet、`v0.2.0`；从顶层最终交付目录启动冻结 EXE 后，本机健康端点返回 200，停止后进程和端口残留均为 0。
- 顶层运行版 2,082 个文件与 `dist/` 逐文件哈希一致；顶层软著目录 29 个文件与正式材料逐文件哈希一致。

V0.2.0 / Step 014–015 当前验证记录：

- 项目完整回归更新为 `247 passed`；新增冻结包必须收集 `streamlit/static/**/*`、访问真实首页并包含 `streamlit.runtime.scriptrunner.magic_funcs`。
- 当前有效运行 ZIP SHA256 为 `3f6cdb49d5d68b320c303431a37b21be6620c65a75fbb6b92992525bee53b5ba`；展开目录 2,277 个产品文件，Streamlit `static/` 195 个文件。
- 中间包 `ef5e11764e8d2b91670982fc7d9c6a01fd35eba1a5b6a2a584bc8225795834ee` 虽已补齐首页静态资源，但缺少 Streamlit AST 注入的动态运行模块，已失效。
- 冻结 EXE 在空 `PATH`、失效代理、空 `NO_PROXY` 和禁止自动打开浏览器条件下，`/`、`/index.html`、`/_stcore/health`、`/_stcore/host-config` 均返回 200；首页 HTML 包含 `<div id="root"></div>`，引用的 JS/CSS 均存在。
- Step 015 软著最终验收为 `STEP013_DOCX_ACCEPTANCE=PASS`、`STEP013_FINAL_ACCEPTANCE=PASS`；专项 QA 22 项全部通过。
- 软著包含 5 份 DOCX、5 份 PDF、29 个固定文件；PDF 为 3/3/25/10/3，共 44 页，44 张 150 DPI PNG 逐页复核通过，机器违规项为 0。
- 冻结源码证据从 Step 014 最终提交 Git blob 读取，固定为 12 个文件、1,207 个原始物理行和 1,219 个鉴别材料可见行；回归证据为 Step 014 的 `247 passed`。
- Step 015 软著 ZIP SHA256 为 `0a19582191389a3a58dafac06857cc0421aff4d98981d1f8f2a4ae454d9d4ec6`，重复最终化哈希一致。

核心算法或材料逻辑改动后，不能只靠人工看 Excel，必须补充或更新自动测试。

## 当前目录与 Git 边界

- `local/` 整体只在本地保存并被 Git 忽略。
- `local/samples/` 保存真实业务样表，不上传 GitHub。
- `local/legal/software-copyright/V0.1.2_历史底稿/` 是冻结的历史软著底稿，不上传 GitHub，也不要直接改写；后续版本另建材料目录。
- `local/legal/software-copyright/机播方案整理软件_V0.2.0_软件著作权申请材料_刘禹林/` 是当前申请包；可在本地重建和核验，但不上传 GitHub。
- `00_最终交付_打开这里/` 是本地便捷入口和交付副本，不上传 GitHub。
- 任意层级的 `05_私密材料_*` 目录都有额外忽略保护。
- `build/`、`dist/`、Python/pytest 缓存、`.agents/`、`.codex/`、`.worktrees/` 均为本地可再生成或工具目录，不上传 GitHub。
- 真实业务 Excel 和生成结果 Excel 不上传 GitHub。
- 需求、更新记录和历史反馈分别位于 `docs/requirements/`、`docs/release-notes/`、`docs/feedback/`。
- GitHub 只备份源码、测试、非私密文档和配置。
- 不要从旧误建目录或旧网页工具目录继续开发；本项目只使用 `X:\Dropbox\个人工作\Machine_sow`。

## 开发流程

- 需求文档优先于早期误建网页工具规划。
- 每个阶段必须写 `docs/dev-log/YYYY-MM-DD-step-XXX-short-name.md`。
- 每个阶段单独 commit。
- 关键阶段打 `step-XXX-*` 标签。
- 重要用户可见变更同步更新 `README.md`、`docs/release-notes/`，必要时同步本文件。
- 工作区可能有未跟踪本地材料或截图，提交前先检查 `git status --short --ignored`。

## 关键设计决策

- 核心算法与材料清单逻辑解耦。
- 材料问题不应阻断基础地图生成。
- `machine_id` 在 Excel 中必须保存为文本。
- 内部可保留完整字段，普通用户导出表尽量简化。
- 检查报告承担异常解释，不把技术状态字段塞进普通业务表。
- Streamlit 和 CLI 都应该复用包内函数。
- Windows 发布采用 PyInstaller onedir + console，不做安装器；发布包不数字签名，必须同时交付 SHA256 记录并如实提示 SmartScreen 边界。
- 冻结启动必须显式关闭 Streamlit 开发模式、先加载启动配置，再只监听 `127.0.0.1`；健康检查不得受系统代理影响。
- 不为“以后可能需要”提前引入复杂抽象、数据库、账号系统或云同步。

## 禁止回退的错误路径

- 不要回到旧的网页上传预览工具思路。
- 不要把旧误建目录当工作根。
- 不要上传 `local/`、真实业务 Excel、软著历史底稿、生成结果 Excel 或任意 `05_私密材料_*` 目录。
- 不要把材料数量不匹配当致命错误。
- 不要只改界面，不同步 CLI、参数说明 sheet、README、更新记录。
- 不要在没有测试的情况下改核心算法。
- 不要把 `status`、`note` 等技术字段重新暴露到普通业务表。
- 不要直接依赖人工看 Excel，必须保留自动测试。

## V0.2.0 实施状态

- Step 011 已完成 `src/` 布局、版本单一来源、顶层运行依赖版本固定、CLI/桌面入口和 UI 兼容清理。
- Step 012 已完成 Windows x64 便携包、内容审计、冻结实启、真实样表和下载工作簿验收；非开发用户可以免 Python 使用完整解压后的便携目录。
- Step 012 已提交为 `ad82bf905a66770ebc734bf88354dc9e8699e586`，并创建标签 `step-012-v0.2.0-windows-release`。
- Step 013 已基于 Step 012 冻结源码重新生成 V0.2.0 软件著作权申请材料，不修改 V0.1.2 历史底稿；5 份 PDF 共 44 页并完成逐页复核。
- Step 013 最终软著 ZIP SHA256 为 `9256d9d3a25b156a9dcf3926c04342f1eb01865bf1c8e4983dea4e736ae2892c`；重复最终化两次哈希一致。
- 公开 Git 只发布源码、测试、非私密文档和配置；Step 013 的本地材料、QA 记录、运行包和 `00_最终交付_打开这里/` 均由忽略规则隔离。
- GitHub `main` 已从 V0.1.2 基线安全快进并发布 Step 010 至 Step 013；远端 `main` 和四个新标签均通过 `ls-remote` 逐项核对。
- 版本号、源程序清单、说明书、发布包和软著材料必须以同一已验证提交为准。
- Step 014 已修复缺失 Streamlit 首页静态资源和动态运行模块的问题；当前运行包不得回退到 `28a…` 或 `ef5e…` 旧哈希。
- Step 015 已以 Step 014 提交、标签和新运行包哈希重新生成软著材料，并新增根目录导航、文档总索引和最新优先日志索引。
- Step 013 软著哈希和 Step 012/013 运行包哈希仅作历史记录；当前交付必须使用 Step 014/015 记录。

## 后续版本候选

- 更完善的使用说明或图文教程。
- 示例脱敏样表。
- 打印版核查表。
- 每个投种口单独装种清单。
- 过道、保护行、对照自动插入。
- 多地块或多组计划批量处理。
- 更完整的真实样表适配规则，尤其是业务型“田间编号”不是纯数字时的处理策略。

## 维护规则

每次关键版本发布后更新本文件的版本、标签、验证状态和新决策。小修小补不必扩写本文件，除非它改变了后续开发者需要先知道的事实。
