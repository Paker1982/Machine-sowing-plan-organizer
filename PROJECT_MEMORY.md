# Machine_sow 项目记忆

本文件是本项目的固定工程上下文入口。后续继续开发、排查问题或交接给其他会话时，先读本文件，再读 `README.md`、`docs/requirements/机播方案整理软件_需求文档.md` 和 `docs/dev-log/`。

如果本文件和 Codex 长期记忆冲突，以本文件和当前仓库事实为准。

## 当前定位

- 唯一工作根：`X:\Dropbox\个人工作\Machine_sow`。
- GitHub 仓库：`Paker1982/Machine-sowing-plan-organizer`。
- 当前已发布版本：`V0.1.2`。
- V0.1.2 发布基线、Step 010 开始时的 `HEAD`：`3575481f1deaf3f96c883ac0670bf88b0abc3253`。
- 最新已发布标签：`step-009-v0.1.2-release-package`。
- 当前实施分支：`codex/v0.2.0-release-copyright`。
- 当前分支目标：完成 V0.2.0 即点即用发布与软著申请材料；Step 010 只整理工作区边界，未来版本构建、测试、发布和软著材料尚未完成验证。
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

- `machine_sow/plan.py`：统一编排入口，`generate_plan()` 生成 `PlanResult`。
- `machine_sow/core.py`：田间编号、机播编号、虚拟列、投种口方向规则。
- `machine_sow/layout.py`：`master_layout_table` 及对应表、装种顺序表、地图矩阵派生。
- `machine_sow/materials.py`：材料清单读取、`sequential` 和 `by_field_id` 挂接、异常材料归集。
- `machine_sow/excel_io.py`：单一 Excel 工作簿导出，`machine_id` 以文本格式保存。
- `machine_sow/cli.py`：命令行入口。
- `machine_sowing_plan_generator.py`：兼容入口，只转调 `machine_sow.cli.main()`。
- `app_streamlit.py`：本地 Streamlit 界面，只负责输入、预览和下载，不承载业务规则。

后续新增功能优先复用 `generate_plan()` 和 `save_workbook()`，不要在 CLI 或 Streamlit 中另写一套业务逻辑。

## 已完成能力

- 从原始 `machine_sowing_plan_generator.py` 拆出 Python 包 `machine_sow`。
- 保留原脚本作为兼容入口。
- 支持四个田间编号起点：左上、右上、左下、右下。
- 支持田间编号模式：`serpentine`、`row_restart`。
- 支持双口和四口机播。
- 支持最后一趟不足完整投种口组时的虚拟列推导。
- 支持不导入材料、`sequential` 材料导入、`by_field_id` 材料导入。
- 支持材料不足、超量、重复、缺失、非法、超范围的检查报告。
- 输出单一 `{out_prefix}_机播方案.xlsx`。
- 提供 `app_streamlit.py` 本地界面。
- 提供 V0.1.2 低成本发布包所需的最小运行依赖、Windows/Mac 启动脚本和普通用户说明。
- 建立 `docs/dev-log/` 开发日志和 `docs/release-notes/` 更新记录。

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
python -m machine_sow.cli --help
```

V0.1.2 / Step 009 最近一次完整验证记录：

- `python -m pytest`：`33 passed`。
- 兼容入口 help：正常。
- `python -m machine_sow.cli --help`：正常。
- 源码目录和 V0.1.2 发布包目录的 Streamlit HTTP 访问均返回 200。

核心算法或材料逻辑改动后，不能只靠人工看 Excel，必须补充或更新自动测试。

## 当前目录与 Git 边界

- `local/` 整体只在本地保存并被 Git 忽略。
- `local/samples/` 保存真实业务样表，不上传 GitHub。
- `local/legal/software-copyright/V0.1.2_历史底稿/` 是冻结的历史软著底稿，不上传 GitHub，也不要直接改写；后续版本另建材料目录。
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

## V0.2.0 实施目标（尚未完成）

- 让非开发用户收到分享包后可直接启动，减少或消除手动安装 Python 与依赖的步骤。
- 在最终 V0.2.0 源码和发布形态冻结、验证后，重新生成软著申请材料，不修改 V0.1.2 历史底稿。
- 版本号、源程序清单、说明书、发布包和软著材料必须以同一已验证提交为准。
- 在构建、完整测试、实际启动检查和软著材料验收完成前，不把这些目标描述为已交付。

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
