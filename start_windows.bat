@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo 未检测到 Python。请先安装 Python 3.10 或以上版本，然后重新双击本文件。
    echo 下载地址: https://www.python.org/downloads/
    pause
    exit /b 1
)

echo 正在安装或检查运行依赖，首次运行需要联网等待一会儿...
python -m pip install -r requirements-runtime.txt
if errorlevel 1 (
    echo 依赖安装失败，请检查网络或 Python/pip 是否可用。
    pause
    exit /b 1
)

echo 正在启动机播方案整理软件...
python -m streamlit run app_streamlit.py
pause
