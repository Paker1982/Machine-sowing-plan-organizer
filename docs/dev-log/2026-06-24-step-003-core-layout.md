# Step 003：核心算法包与 master_layout_table

日期：2026-06-24

## 覆盖任务

- 任务 1：建立 `machine_sow` Python 包结构。
- 任务 2：新增 `field_traversal_mode=serpentine|row_restart`。
- 任务 3：新增 `port_count=2|4`，并泛化虚拟列推导。
- 任务 4：构建 `master_layout_table`。

## 本步变更

- 新增 `machine_sow/core.py`：
  - 起点标准化；
  - 田间编号矩阵；
  - 行进方向；
  - 虚拟列；
  - 双口/四口机播编号；
  - `machine_id` 解析。
- 新增 `machine_sow/layout.py`：
  - 由田间编号矩阵和机播编号矩阵构建统一总表；
  - 派生田间-机播对应表、机播装种顺序表；
  - 从总表还原地图矩阵。
- 新增核心单元测试，覆盖需求文档列出的田间编号、虚拟列、双口/四口机播和总表字段。

## 验证结果

运行：

```text
python -m pytest tests/test_core_layout.py
```

结果：

```text
15 passed
```

## 备注

本步先完成不依赖材料和界面的核心规则。原始脚本入口仍保留，完整 Excel 输出和新 CLI 统一在后续任务 7 中整合。
