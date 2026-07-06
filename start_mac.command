#!/bin/sh
cd "$(dirname "$0")" || exit 1

if ! command -v python3 >/dev/null 2>&1; then
  echo "未检测到 Python 3。请先安装 Python 3.10 或以上版本，然后重新打开本文件。"
  echo "下载地址: https://www.python.org/downloads/"
  printf "按回车退出..."
  read -r _
  exit 1
fi

echo "正在安装或检查运行依赖，首次运行需要联网等待一会儿..."
if ! python3 -m pip install -r requirements-runtime.txt; then
  echo "依赖安装失败，请检查网络或 Python/pip 是否可用。"
  printf "按回车退出..."
  read -r _
  exit 1
fi

echo "正在启动机播方案整理软件..."
python3 -m streamlit run app_streamlit.py
