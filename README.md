# 机播方案整理软件

本项目面向田间试验与育种材料播种计划整理，用于把田间编号、机播路径、投种口编号和材料清单整理成可复核的 Excel 输出。

当前阶段为从原型脚本向产品化工具重构。现有业务入口仍是：

- 需求文档：`机播方案整理软件_需求文档.md`
- 原型脚本：`machine_sowing_plan_generator.py`

## 当前状态

- 已保留原始脚本功能：根据田间编号起点、机播起点、地块长宽生成田间编号地图、机播编号地图和对应表。
- 暂未开始包结构重构。
- 暂未接入材料清单。
- 暂未实现四口机播、统一总表或 Streamlit 界面。

## 开发顺序

后续开发按需求文档中的 Codex 开发建议任务清单推进：

1. 重构项目结构。
2. 新增田间编号方式。
3. 新增四口机播。
4. 构建 `master_layout_table`。
5. 接入材料清单 sequential 模式。
6. 接入材料清单 by_field_id 模式。
7. 整合 Excel 输出。
8. 构建 Streamlit 界面。

## 开发记录和回滚

每一步开发都必须写入 `docs/dev-log/`，并形成独立 Git commit。重要阶段额外创建 `step-XXX-*` 标签。

原始导入状态标签：

```bash
git switch -c restore-original step-000-original-import
```

查看当前开发记录：

```bash
git log --oneline --decorate
```
