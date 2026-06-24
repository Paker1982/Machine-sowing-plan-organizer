# 开发日志规范

本目录用于记录每一步开发过程，便于复核、回滚和继续开发。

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
