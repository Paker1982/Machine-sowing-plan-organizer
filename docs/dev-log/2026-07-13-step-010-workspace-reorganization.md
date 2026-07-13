# Step 010：工作区重组

## 目标

- 在不修改业务源码、不改变 V0.1.2 运行基线的前提下，分离跟踪文档、本地业务数据、软著历史底稿和可再生成产物。
- 为 `local/`、构建目录、缓存目录、工具目录和任意层级私密材料目录建立稳定 Git 边界。
- 保留并校正 Step 010 开始前已经暂存的 `.gitignore`、`PROJECT_MEMORY.md`、旧 Step 010 日志和历史反馈文档内容。

## 需求来源

- 2026-07-13 用户确认的 Step 010 工作区重组规格。
- V0.1.2 已发布基线：commit `3575481f1deaf3f96c883ac0670bf88b0abc3253`，tag `step-009-v0.1.2-release-package`，完整测试基线为 33 项。
- 本步骤实施分支：`codex/v0.2.0-release-copyright`。V0.2.0 构建、发布和软著材料属于后续步骤，本日志不把它们记录为已完成。

## 修改文件

- `.gitignore`
- `README.md`
- `PROJECT_MEMORY.md`
- `docs/requirements/机播方案整理软件_需求文档.md`（由根目录移动）
- `docs/release-notes/V0.1.1更新记录_2026-06-25.md`（由 `版本更新记录/` 移动）
- `docs/release-notes/V0.1.2更新记录_2026-07-06.md`（由 `版本更新记录/` 移动）
- `docs/feedback/v0.1.0/修改建议_2026-06-25.md`（由 `版本反馈文档/` 移动并补充历史附件缺失说明）
- `docs/dev-log/2026-07-13-step-010-workspace-reorganization.md`
- `docs/dev-log/2026-07-13-step-010-local-migration-sha256.txt`

运行源码、测试、启动脚本、`requirements.txt`、`requirements-runtime.txt` 和根目录 `发布包使用说明.txt` 均保持原位且内容未改。

## 执行记录

### 本地材料移动

所有移动前都将源、目标解析为绝对路径，并确认二者位于 `X:\Dropbox\个人工作\Machine_sow` 内；目标在移动前不存在。

| 移动前 | 移动后 | 文件数 | 字节数 |
| --- | --- | ---: | ---: |
| `样表/*` | `local/samples/` | 2 | 348,162 |
| `软著申请材料_V0.1.2/` | `local/legal/software-copyright/V0.1.2_历史底稿/` | 7 | 67,401 |
| 合计 |  | 9 | 415,563 |

V0.1.2 软著目录按完整目录移动，旧底稿正文未编辑。移动前 SHA-256 记录见 `2026-07-13-step-010-local-migration-sha256.txt`。

### 跟踪文档移动

| 移动前 | 移动后 |
| --- | --- |
| `机播方案整理软件_需求文档.md` | `docs/requirements/机播方案整理软件_需求文档.md` |
| `版本更新记录/*.md` | `docs/release-notes/` |
| `版本反馈文档/v0.1.0机播软件修改建议_6_25.md` | `docs/feedback/v0.1.0/修改建议_2026-06-25.md` |
| `docs/dev-log/2026-07-06-step-010-workspace-cleanup.md` | `docs/dev-log/2026-07-13-step-010-workspace-reorganization.md` |

`docs/dev-log/README.md` 当前只定义日志规范，没有维护日志索引，因此本步骤无需更新索引。

### Git 边界与缓存

- `.gitignore` 使用根目录锚定规则忽略 `/local/`、`/build/`、`/dist/`、`/.superpowers/`、`/.agents/`、`/.codex/`、`/.worktrees/`；Python/pytest 缓存继续在任意层级忽略，并保留已有虚拟环境、日志和生成 Excel 规则。
- 不再忽略 `*.spec`，后续可跟踪 `packaging/windows/` 下受控的 PyInstaller spec 文件。
- 使用 `**/05_私密材料_*/` 保护任意层级、任意后缀的私密材料目录，不再依赖某个软著版本目录名。
- 在确认绝对路径和目录名后，删除 4 个可再生成缓存目录：根目录 `.pytest_cache/`、根目录 `__pycache__/`、`machine_sow/__pycache__/`、`tests/__pycache__/`。
- 没有删除 `.agents/`、`.codex/`、业务数据、历史附件或其他内容。

## 哈希结果

- 移动前后逐文件比较相对清单、大小和 SHA-256：`9/9` 完全一致。
- 移动前后总字节数均为 `415,563`，差异数为 `0`。
- 旧顶层 `样表/` 与 `软著申请材料_V0.1.2/` 均已消失，新目标目录完整存在。
- 哈希清单只记录工作区内相对路径和 SHA-256，不包含文件正文或个人身份信息。

## 历史反馈附件缺口

历史反馈文档引用的以下 5 个 JPG 均未在当前仓库工作区或 Git 历史中找到：

- `d6ff1ee28d534820a6b42a2c2088679f.jpg`
- `a49131b228d44975ac327602be377eee.jpg`
- `7825e6ad1c3a49d188d145b5b724316f.jpg`
- `75d825def58947ee8dc43286f35cf41b.jpg`
- `28771a3330d94645a9a74ca340a3cd6c.jpg`

本步骤没有伪造或替换这些历史附件。反馈文档链接已改为 `assets/<原文件名>`；如果从 Dropbox 版本历史找回，应放入 `docs/feedback/v0.1.0/assets/`。

## 验证

- `git status --short --ignored`：只显示预期文档/忽略规则变更，`local/` 显示为忽略项。
- `git check-ignore -v`：实际 `/local/` 样表、软著底稿和私密材料路径，以及根目录 `/build/`、`/dist/` 和任意层级 `05_私密材料_测试/占位.txt` 均命中预期规则。
- 反向边界检查：`nested/local/example.txt` 不会被根锚定 `/local/` 误忽略，`packaging/windows/example.spec` 也不被忽略，可在后续打包步骤纳入 Git。
- `git ls-files`：`local/`、`build/`、`dist/`、`.xlsx` 和 `05_私密材料_*` 的已跟踪文件数均为 0。
- 旧顶层 `样表/`、`软著申请材料_V0.1.2/`、`版本更新记录/`、`版本反馈文档/` 和根目录需求文档均不存在；新路径全部存在。
- 迁移清单、大小、SHA-256 全等复核：9 个文件、415,563 字节、0 个差异。
- 缓存清理后复核：`.pytest_cache` 和 `__pycache__` 数量为 0。
- `git diff HEAD` 对运行源码、测试、启动脚本、依赖和根目录发布说明的差异数为 0。
- 首次运行 `python -m pytest -p no:cacheprovider -q` 时，README 更新记录链接改变了测试要求保留的精确版本句，结果为 `32 passed, 1 failed`；保留原句并将链接移到句后后，定向回归测试 `1 passed`。
- 最终完整运行 `python -m pytest -p no:cacheprovider -q`：`33 passed in 15.08s`。
- `python machine_sowing_plan_generator.py --help`：退出码 0。
- `python -m machine_sow.cli --help`：退出码 0。
- 验证时设置 `PYTHONDONTWRITEBYTECODE=1` 并关闭 pytest 缓存，未重新生成已清理目录。

## 回滚方式

- 在 checkout 或 revert Step 010 之前，必须先将 `/local/` 和 `**/05_私密材料_*/` 写入仓库本地的 `.git/info/exclude`。该文件不提交 Git，可保证切换到旧 `.gitignore` 后当前本地归档和任意层级私密材料仍被保护。
- 仅查看 Step 009 时，优先使用独立 worktree 检出 `step-009-v0.1.2-release-package`，避免在当前工作区切换版本而暴露 `local/` 归档。
- 撤回已提交的跟踪文件变更时，在上述本地排除规则生效后使用 `git revert step-010-workspace-reorganization` 非破坏性撤回。
- `local/` 中的本地材料移动不会由 Git 自动回滚。若确需反向恢复旧顶层布局，必须先在 `.git/info/exclude` 额外加入 `/样表/` 和 `/软著申请材料_*/`，再确认源、目标都在工作区且旧目标不存在，然后反向移动并用本清单重新核对 9 个文件的相对清单、大小和 SHA-256；不得通过删除重建旧底稿。
- 缓存目录无需恢复，后续工具会按需重新生成。
