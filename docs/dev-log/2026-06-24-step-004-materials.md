# Step 004：材料清单接入

日期：2026-06-24

## 覆盖任务

- 任务 5：材料清单 `sequential` 模式。
- 任务 6：材料清单 `by_field_id` 模式。

## 本步变更

- 新增 `machine_sow/models.py`，定义检查问题结构 `CheckIssue`。
- 新增 `machine_sow/materials.py`：
  - 读取 `.xlsx` / `.csv` 材料清单；
  - 按清单顺序填入材料；
  - 按田间编号匹配材料；
  - 材料不足时标记 `empty_no_material`；
  - 材料超出时列入未安排材料；
  - 重复、缺失、非法、超范围田间编号均不中断生成，统一进入未安排材料和检查问题。
- 新增材料单元测试，覆盖材料等于、少于、多于容量，以及 `by_field_id` 的异常场景。

## 验证结果

运行：

```text
python -m pytest tests/test_materials.py
```

结果：

```text
8 passed
```

## 备注

材料逻辑保持与地图生成逻辑解耦。没有材料或材料存在问题时，基础 `master_layout_table` 仍可正常生成。
