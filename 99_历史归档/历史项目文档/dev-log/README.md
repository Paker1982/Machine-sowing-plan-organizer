# 开发日志索引与规范

本目录用于记录每一步开发过程，便于复核、回滚和继续开发。

## 最新日志（最新优先）

| 步骤 | 日期 | 内容 |
| --- | --- | --- |
| Step 016 | 2026-09-16 | [V0.3.0 原生桌面、分区规划与冻结 EXE 验收](2026-09-16-step-016-native-desktop.md) |
| Step 015 | 2026-07-15 | [V0.2.0 最终交付刷新与目录导航](2026-07-15-step-015-v0.2.0-delivery-refresh.md) |
| Step 014 | 2026-07-15 | [V0.2.0 首页打包修复](2026-07-15-step-014-v0.2.0-homepage-hotfix.md) |
| Step 013 | 2026-07-14 | [V0.2.0 软件著作权材料与最终交付（历史运行包证据）](2026-07-14-step-013-copyright-and-final-delivery.md) |
| Step 012 | 2026-07-13 | [V0.2.0 Windows 便携版（历史运行包证据）](2026-07-13-step-012-windows-release.md) |
| Step 011 | 2026-07-13 | [V0.2.0 `src/` 结构迁移](2026-07-13-step-011-src-migration-v0.2.0.md) |
| Step 010 | 2026-07-13 | [工作区整理](2026-07-13-step-010-workspace-reorganization.md) |
| Step 009 | 2026-07-06 | [V0.1.2 低成本发布包](2026-07-06-step-009-release-package.md) |
| Step 008 | 2026-06-25 | [V0.1.1 反馈完善](2026-06-25-step-008-v0.1.1-feedback-polish.md) |
| Step 007 | 2026-06-24 | [README 与最终检查](2026-06-24-step-007-readme-final-check.md) |
| Step 006 | 2026-06-24 | [Streamlit 界面](2026-06-24-step-006-streamlit-ui.md) |
| Step 005 | 2026-06-24 | [Excel 与 CLI](2026-06-24-step-005-excel-cli.md) |
| Step 004 | 2026-06-24 | [材料清单](2026-06-24-step-004-materials.md) |
| Step 003 | 2026-06-24 | [核心布局](2026-06-24-step-003-core-layout.md) |
| Step 002 | 2026-06-24 | [重新对齐 GitHub](2026-06-24-step-002-realign-github.md) |
| Step 001 | 2026-06-24 | [原始基线与日志制度](2026-06-24-step-001-baseline.md) |

> 当前运行版为 Step 016 的 V0.3.0 原生桌面包。Step 014 最终 `3f6c…` 包保留为 V0.2.0 历史可用版本；Step 012/013 的 `28a…` 包和 Step 014 中间 `ef5e…` 包仅用于历史审计。V0.2.0 软著交付证据仍见 Step 015。

## 文件命名

```text
YYYY-MM-DD-step-XXX-short-name.md
```

示例：

```text
2026-06-24-step-001-baseline.md
```

## 每步必须记录

每个开发日志至少包含以下内容：

```markdown
# Step XXX：标题

## 目标

本步骤要完成什么。

## 需求来源

引用需求文档、用户指令或上一阶段计划。

## 修改文件

- `path/to/file`

## 执行记录

说明实际做了什么，以及是否偏离计划。

## 验证

列出运行过的命令、结果和重要输出。

## 回滚方式

说明可回退到哪个 commit 或 tag，并优先给出非破坏性回滚方式。
```

## Git 规则

- 每一步开发完成后必须提交一个独立 commit。
- 重要阶段必须打 `step-XXX-*` 标签。
- 不要把生成的 Excel 输出文件作为常规开发产物提交。
- 业务逻辑改动、测试改动和文档记录必须在日志中说明。

## 推荐回滚方式

优先使用非破坏性方式查看旧状态：

```bash
git switch -c restore-step-XXX step-XXX-tag-name
```

如果确实需要把当前分支强制回到某个标签，先确认没有未保存工作，再执行：

```bash
git reset --hard step-XXX-tag-name
```
