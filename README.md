# 机播方案整理软件

本项目用于把田间空间位置、田间编号、机播行走路径、投种口编号和可选材料清单整理成可复核的机播方案 Excel 工作簿。

当前版本：`V0.1.2`。[查看 V0.1.2 更新记录](docs/release-notes/V0.1.2更新记录_2026-07-06.md)。

当前 MVP 已按 [《机播方案整理软件需求文档》](docs/requirements/机播方案整理软件_需求文档.md) 完成核心闭环：

- 田间编号：支持四个起点、蛇形编号、单向逐行编号。
- 机播编号：支持四个起点、双口和四口播种机、最后一趟虚拟列推导。
- 总表：生成统一 `master_layout_table`。
- 材料：支持不导入材料、按清单顺序填入、按田间编号匹配。
- 输出：生成单一 `{out_prefix}_机播方案.xlsx`。
- 界面：提供 Streamlit 本地网页界面。
- 命令行：保留 `machine_sowing_plan_generator.py` 兼容入口，并新增 `python -m machine_sow.cli`。

## 安装依赖

```bash
python -m pip install -r requirements.txt
```

## 低成本发布包使用方式

如果只是给使用者试用，不需要安装开发依赖。发布包内包含：

- `start_windows.bat`：Windows 双击启动。
- `start_mac.command`：Mac 双击启动。
- `requirements-runtime.txt`：运行软件需要的最小依赖。
- `发布包使用说明.txt`：面向普通使用者的说明。

使用者需要先安装 Python 3.10 或以上版本。首次运行需要联网安装依赖，之后双击启动脚本会打开本地网页界面。关闭启动脚本所在的命令窗口或终端窗口，软件也会停止运行。

## 命令行使用

不导入材料：

```bash
python -m machine_sow.cli --field-start 左上 --field-mode serpentine --machine-start 左上 --port-count 2 --length 55 --width 99 --out-prefix S50
```

按清单顺序导入材料：

```bash
python -m machine_sow.cli --field-start 左上 --field-mode row_restart --machine-start 右上 --port-count 2 --length 55 --width 99 --material-file materials.xlsx --material-mode sequential --material-name-col 材料名称 --out-prefix S50
```

按田间编号匹配材料：

```bash
python -m machine_sow.cli --field-start 左上 --field-mode serpentine --machine-start 右上 --port-count 4 --length 55 --width 99 --material-file materials.xlsx --material-mode by_field_id --field-id-col 田间编号 --material-name-col 材料名称 --out-prefix S50
```

兼容入口：

```bash
python machine_sowing_plan_generator.py --help
```

## 本地网页界面

```bash
python -m streamlit run app_streamlit.py
```

打开 Streamlit 显示的本地地址后，可输入地块参数、上传材料清单、预览地图并下载 Excel 工作簿。

界面中的地块参数含义：

- 地块行数：沿机播方向的材料数。
- 地块列数：垂直机播方向的材料数。

## 输出工作簿

生成的工作簿包含：

- 参数说明
- 田间编号地图
- 机播编号地图
- 材料地图
- 田间-机播对应表
- 机播装种顺序表
- 总表 master_layout
- 检查报告
- 未安排材料

`V0.1.1` 起，地图 sheet 带 1-based 行列头，`总表 master_layout` 导出为面向使用者的简化中文列。异常状态集中记录在检查报告和未安排材料表。

## 测试

```bash
python -m pytest
```

当前测试覆盖核心编号、虚拟列、双口/四口机播、材料导入、Excel 输出、CLI 和 Streamlit 入口。

## 数据管理

- `local/samples/` 保存本地真实业务样表；整个 `local/` 默认不上传 GitHub。
- `local/legal/software-copyright/` 保存本地软著历史底稿；历史底稿只归档，不在后续版本中直接改写。
- 生成的 Excel 输出默认不上传 GitHub。
- `build/` 和 `dist/` 只保存可再生成的构建、发布产物，默认不上传 GitHub。
- GitHub 只保存源码、测试、文档和配置。

## 开发记录

每一步开发和回滚记录见 [开发日志规范](docs/dev-log/README.md)，版本说明见 [更新记录](docs/release-notes/)，历史反馈见 [反馈归档](docs/feedback/)。关键阶段使用 `step-XXX-*` Git 标签标记。
