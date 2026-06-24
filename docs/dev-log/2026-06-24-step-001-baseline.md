# Step 001：建立项目基线、开发日志和回滚机制

## 目标

建立 Git 版本库、原始状态标签、开发日志规范和最小依赖记录。此步骤不修改业务脚本，不改变命令行接口和 Excel 输出行为。

## 需求来源

用户要求基于 `X:\Dropbox\个人工作\Machine_sow` 继续长期开发，并要求每一步都有相关 log 记录，方便开发回滚。

## 修改文件

- `.gitignore`
- `README.md`
- `requirements.txt`
- `docs/dev-log/README.md`
- `docs/dev-log/2026-06-24-step-001-baseline.md`

## 执行记录

1. 确认目标目录初始文件只有 `machine_sowing_plan_generator.py` 和 `机播方案整理软件_需求文档.md`。
2. 初始化 Git 仓库。
3. 将两个原始文件提交为原始基线。
4. 创建原始基线标签 `step-000-original-import`。
5. 添加开发说明、日志规范、第一步日志、忽略规则和最小依赖记录。
6. 本步骤未修改 `machine_sowing_plan_generator.py`。

## 验证

已执行以下命令：

```bash
python machine_sowing_plan_generator.py --help
python -c "import openpyxl; print(openpyxl.__version__)"
git status --short
git log --oneline --decorate -3
```

结果：

- `python machine_sowing_plan_generator.py --help`：退出码 0，正常输出命令行帮助。
- `python -c "import openpyxl; print(openpyxl.__version__)"`：退出码 0，输出 `3.1.5`。
- `git status --short`：退出码 0，无输出，表示工作区干净。
- `git log --oneline --decorate -3`：显示 `step-001-baseline-and-log-policy` 和 `step-000-original-import` 两个标签。

## 回滚方式

查看原始导入状态：

```bash
git switch -c restore-original step-000-original-import
```

查看第一步完成状态：

```bash
git switch -c restore-step-001 step-001-baseline-and-log-policy
```

如需强制将当前分支回到原始状态，先确认没有未保存工作，再执行：

```bash
git reset --hard step-000-original-import
```
