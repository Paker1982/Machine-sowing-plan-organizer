# Step 005：完整 Excel 工作簿与 CLI

日期：2026-06-24

## 覆盖任务

- 任务 7：输出单一完整 Excel 工作簿。
- 同步完善任务 1 的命令行入口迁移。

## 本步变更

- 新增 `machine_sow/plan.py`，统一生成计划结果：
  - 田间编号地图；
  - 机播编号地图；
  - 材料地图；
  - `master_layout_table`；
  - 对应表；
  - 机播装种顺序表；
  - 未安排材料；
  - 检查问题。
- 新增 `machine_sow/excel_io.py`，输出 `{out_prefix}_机播方案.xlsx` 单一工作簿。
- 新增 `machine_sow/cli.py`，支持基础参数、田间编号方式、双口/四口机播和可选材料清单。
- 将 `machine_sowing_plan_generator.py` 改为兼容入口，实际逻辑统一走 `machine_sow` 包。
- 新增 Excel/CLI 测试，验证 sheet 完整性、机播编号文本格式和命令行生成。

## 工作簿包含

- 参数说明
- 田间编号地图
- 机播编号地图
- 材料地图
- 田间-机播对应表
- 机播装种顺序表
- 总表 master_layout
- 检查报告
- 未安排材料

## 验证结果

运行：

```text
python -m pytest
python machine_sowing_plan_generator.py --help
python machine_sowing_plan_generator.py --field-start 左上 --field-mode serpentine --machine-start 左上 --port-count 2 --length 2 --width 3 --out-prefix tmp_cli_check
```

结果：

```text
26 passed
原脚本帮助入口可打开
原脚本可生成 tmp_cli_check_机播方案.xlsx
```

## 备注

生成的 Excel 文件匹配 `.gitignore`，不会进入 GitHub。机播编号单元格使用文本格式保存，避免 Excel 自动转换。
