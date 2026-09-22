# Step 002：纠偏真实工程和 GitHub 备份范围

日期：2026-06-24

## 目标

将后续开发固定在真实工程目录 `X:\Dropbox\个人工作\Machine_sow`，停止使用此前误建的网页工具目录，并准备把真实工程覆盖到 GitHub 仓库 `Paker1982/Machine-sowing-plan-organizer`。

## 本步变更

- 明确 `样表/` 为本地真实业务样表目录，不进入 GitHub。
- 扩展 `.gitignore`，排除虚拟环境、缓存、`.superpowers/`、日志、真实样表和生成的 Excel 输出。
- 扩展 Python 依赖到核心开发所需的 `openpyxl`、`pandas`、`pytest`、`streamlit`。

## 验证计划

- 检查 Git 工作区，确认 `样表/` 被忽略。
- 安装依赖后运行原始脚本 `--help`，确认基线入口仍可用。
- 后续完成核心重构后，再绑定远程并用真实工程历史覆盖 GitHub 错误内容。

## 备注

GitHub 只保存源码、文档、测试和配置；真实样表、运行输出和生成的 Excel 均保留在本地。
