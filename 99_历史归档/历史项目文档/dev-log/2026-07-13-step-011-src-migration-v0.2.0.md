# Step 011：迁移到 src 布局并建立 V0.2.0 运行基线

## 目标

- 将运行源码迁移到 `src/machine_sow/`，保留薄兼容入口。
- 用 `pyproject.toml` 统一版本、依赖、包发现和命令入口。
- 新增同进程 Streamlit 桌面启动器并清理弃用 UI 参数。
- 保留既有业务和 Excel 行为，为 Step 012 独立发布包构建提供可验证基线。

## 需求来源

2026-07-13 用户确认的 Step 011 实施规格。工作基线为分支 `codex/v0.2.0-release-copyright`、commit `5d924b37f0e7289717d4b6e75f1a70bcdf0c4792`。

## 修改文件

- `pyproject.toml`
- `machine_sowing_plan_generator.py`
- `src/machine_sow/*.py`
- `tests/test_core_layout.py`
- `tests/test_excel_cli.py`
- `tests/test_release_package.py`
- `tests/test_streamlit_app.py`
- `tests/test_desktop_launcher.py`
- `tests/test_step011_src_layout.py`
- `README.md`
- `PROJECT_MEMORY.md`
- `docs/release-notes/V0.2.0更新记录_2026-07-13.md`
- `docs/user-guide/V0.1.2_旧版低成本发布包使用说明.txt`
- 本日志

删除旧根包、`app_streamlit.py`、`requirements*.txt`、`start_windows.bat`、`start_mac.command` 和根目录旧使用说明路径。

## 执行记录

### TDD 红灯

第一项文件操作仅新增结构迁移测试，随后立即运行：

```text
python -m pytest tests/test_step011_src_layout.py::test_runtime_is_moved_to_src_layout -q
```

结果：`1 failed in 1.27s`。失败断言为 `src/machine_sow` 不存在，符合迁移尚未实施的预期，不是测试语法或环境错误。

### 迁移与实现

- 移动前将旧包、旧 UI 和旧说明的源/目标解析为绝对路径，确认全部位于 `X:\Dropbox\个人工作\Machine_sow` 内、源存在且目标不存在后再移动。
- 业务模块原样迁移到 `src/machine_sow/`；Streamlit 页面改名为 `web_app.py`。
- 根兼容脚本只加入根目录 `src/` 并调用 `machine_sow.cli.main()`；`__main__.py` 同样只调用 CLI。
- `desktop_launcher.py` 使用标准库和 Streamlit：回环地址、8501 优先/碰撞换端口、无代理健康检查、就绪后浏览器、禁浏览器环境变量、源码和 PyInstaller 路径。
- `pyproject.toml` 固定 V0.2.0 运行/开发/构建依赖并配置 setuptools src 发现、两个命令脚本和 pytest `pythonpath=src`。
- UI 保留业务流程，显示运行时版本，并把四处弃用宽度参数改为 `width="stretch"`。
- V0.1.2 低成本说明只做历史归档；Step 012 独立发布包未构建。

### 绿灯与中间问题

首次定向回归时，三个入口本身均退出码 0，但 Windows 父进程按 GBK 解码被要求输出 UTF-8 的子进程，产生 `UnicodeDecodeError`，结果为 `14 passed, 1 failed`。根因是测试捕获编码不一致；为子进程断言显式指定 `encoding="utf-8"` 后，同一定向集结果为：

```text
15 passed in 21.28s
```

首次完整无缓存回归结果：

```text
234 passed in 30.60s
```

其中参数化属性测试覆盖 3 组尺寸 × 4 个田间起点 × 2 种田间模式 × 4 个机播起点 × 2 种投种口数量，共 192 种组合。

### 规格审查修复

首次 Step 011 规格审查发现两项遗漏：

1. `desktop_launcher.main()` 只处理 `KeyboardInterrupt`，普通 Streamlit 启动异常会向用户暴露原始 traceback，没有清楚的中文错误提示和退出码 1。
2. 需求文档第 13 节的三个命令行示例仍使用迁移前的 `python -m machine_sowing.cli`。

先新增启动失败回归测试，让 `bootstrap.run()` 抛出 `RuntimeError("端口绑定失败")`，要求 stderr 包含 `软件启动失败：端口绑定失败`、以 `SystemExit(1)` 退出且不含 `Traceback`。首次运行结果：

```text
1 failed in 3.52s
```

失败原因符合预期：`RuntimeError` 从启动器原样穿透并显示 traceback。最小修复只在 `bootstrap.run()` 边界捕获 `Exception`，向 stderr 写中文提示并执行 `raise SystemExit(1) from None`；不捕获 `KeyboardInterrupt` 或 `SystemExit`。同一测试转绿：

```text
1 passed in 1.73s
```

随后把需求文档第 925、938、954 行的三个示例统一改为现行 `python -m machine_sow`。

## 验证

- 首次提交前完整 pytest 使用 `-p no:cacheprovider` 且设置 `PYTHONDONTWRITEBYTECODE=1`：`234 passed in 37.70s`。
- 192 组合定向复核：`192 passed in 4.48s`。
- Streamlit AppTest 定向复核：`1 passed in 19.18s`；页面无异常，源码无 `use_container_width`。
- 根兼容桥、`python -m machine_sow --help`、`python -m machine_sow.desktop_launcher --help` 和 `python -m machine_sow.cli --help` 均为退出码 0。
- 启动器测试使用真实本地 HTTP 服务证明健康检查不受错误代理环境变量影响。
- 规格审查修复后，启动器定向套件为 `6 passed in 2.57s`，最终完整无缓存回归为 `235 passed in 32.99s`。
- 异常捕获结构复核确认 `main()` 仅捕获 `Exception`；实测 `KeyboardInterrupt` 和 `SystemExit` 均向上传播。
- 重新扫描活动源码和现行文档中的旧启动指引为 0；历史日志、历史更新记录和 V0.1.2 归档说明中的 17 处旧指引按历史证据保留。
- `git diff --check` 通过；Git 已跟踪的 `local/`、`build/`、`dist/`、缓存和私密材料为 0，工作区缓存目录为 0。

## 回滚方式

本步骤完成后由轻量标签 `step-011-v0.2.0-src-migration` 标记。优先在独立 worktree 中查看旧基线，或用 `git revert` 非破坏性撤回本步骤；不要使用会覆盖本地材料的强制重置。
