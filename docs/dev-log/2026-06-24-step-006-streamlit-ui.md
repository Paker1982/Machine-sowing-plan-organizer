# Step 006：Streamlit 本地界面

日期：2026-06-24

## 覆盖任务

- 任务 8：构建 Streamlit 本地界面。

## 本步变更

- 新增 `app_streamlit.py`：
  - 地块长宽和输出前缀输入；
  - 田间编号起点和编号方式选择；
  - 机播起点和投种口数量选择；
  - 可选上传材料清单；
  - 支持 `sequential` 和 `by_field_id` 导入模式；
  - 支持选择材料名称列和田间编号列；
  - 提供田间编号地图、机播编号地图和检查摘要预览；
  - 生成并下载完整 Excel 工作簿。
- 新增界面入口测试，确认 `app_streamlit.py` 可正常导入并暴露 `main()`。

## 验证结果

运行：

```text
python -m pytest tests/test_streamlit_app.py
python -m pytest
```

结果：

```text
1 passed
27 passed
Streamlit http://localhost:8501 返回 200
```

## 备注

界面只负责输入、预览和下载；核心算法、材料挂接和 Excel 输出继续复用已有包内函数，避免界面与业务规则耦合。
