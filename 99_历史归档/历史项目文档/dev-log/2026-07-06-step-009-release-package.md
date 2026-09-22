# Step 009：低成本发布包

## 目标

为 V0.1.2 增加低成本发布包能力，让使用者在已安装 Python 的前提下，通过双击脚本启动本地网页界面。

## 需求来源

用户要求继续迭代当前基于网页运行的软件，并按“低成本发布包”方案实施，同时完善更新日志并更新 Git。

## 修改文件

- `machine_sow/__init__.py`
- `requirements-runtime.txt`
- `start_windows.bat`
- `start_mac.command`
- `发布包使用说明.txt`
- `README.md`
- `版本更新记录/V0.1.2更新记录_2026-07-06.md`
- `tests/test_excel_cli.py`
- `tests/test_release_package.py`

## 执行记录

新增运行依赖文件、Windows/Mac 启动脚本和普通用户说明。启动脚本只检查 Python、安装运行依赖并启动 Streamlit，不自带 Python，也不制作正式安装包。

生成发布包目录 `dist/Machine_sow_V0.1.2_release/` 和压缩包 `dist/Machine_sow_V0.1.2_release.zip`。发布包只包含运行必需文件，不包含 `.git/`、测试、软著材料、反馈文档、真实样表和历史图片。

## 验证

发布包回归检查：

```bash
python -m pytest tests\test_release_package.py -q
```

结果：`4 passed in 0.12s`。

运行依赖检查：

```bash
python -m pip install -r requirements-runtime.txt
```

结果：`streamlit`、`pandas`、`openpyxl` 均已满足。

完整自动测试：

```bash
python -m pytest
```

结果：`33 passed in 24.20s`。

本地网页启动试验：

- 源码目录：8501 端口，HTTP 200。
- 发布包目录：8502 端口，HTTP 200。
- 验证后未发现残留 Streamlit 进程。

发布包清单检查：

```text
app_streamlit.py
machine_sow\__init__.py
machine_sow\cli.py
machine_sow\core.py
machine_sow\excel_io.py
machine_sow\layout.py
machine_sow\materials.py
machine_sow\models.py
machine_sow\plan.py
requirements-runtime.txt
start_mac.command
start_windows.bat
发布包使用说明.txt
```

## 回滚方式

本步骤完成后使用 Git 标签 `step-009-v0.1.2-release-package` 标记。需要查看旧版本时可使用：

```bash
git switch -c restore-step-008 step-008-v0.1.1-feedback-polish
```
