# Step 013：V0.2.0 软件著作权材料与最终交付

## 目标

以 Step 012 冻结的 V0.2.0 源码和 Windows x64 便携版为唯一基线，生成刘禹林个人署名的软件著作权申请材料，完成 DOCX/PDF/源码/版本/官方依据/隐私边界验收，并在项目根目录建立普通用户和申请人都能直接找到的本地最终交付入口。

## 需求来源

- 用户要求完整整理项目文件，让软件分享后可直接运行，并集中保存软件运行所需文件。
- 用户要求基于刘禹林个人署名编制完整软件著作权申请文件。
- 用户确认项目发展文档和 GitHub 公开内容需要随版本更新。
- 软件主体开发语言必须如实记录为 Python 3.11；PyInstaller 生成的 Windows EXE 只是交付封装，不改变开发语言。

## 修改文件

公开 Git 文件：

- `.gitignore`
- `README.md`
- `PROJECT_MEMORY.md`
- `docs/release-notes/V0.2.0更新记录_2026-07-13.md`
- `docs/dev-log/2026-07-13-step-012-windows-release.md`
- `docs/dev-log/2026-07-14-step-013-copyright-and-final-delivery.md`

本地忽略文件和目录：

- `local/legal/software-copyright/机播方案整理软件_V0.2.0_软件著作权申请材料_刘禹林/`
- `local/legal/software-copyright/机播方案整理软件_V0.2.0_软件著作权申请材料_刘禹林.zip`
- `local/qa/step013-copyright/`
- `00_最终交付_打开这里/`

## 执行记录

### 1. 申请材料内容与冻结基线

- 申请材料以 Step 012 提交 `ad82bf905a66770ebc734bf88354dc9e8699e586` 和标签 `step-012-v0.2.0-windows-release` 为源码冻结点。
- 生成 5 份 DOCX：材料总览与官方依据、在线申请表填报底稿、完整源程序鉴别材料、操作说明书、提交与补正检查清单。
- 同步生成 5 份对应 PDF，页数依次为 3、3、25、10、3，共 44 页。
- 源程序材料固定读取 12 个发布相关源码文件，原始物理行 1,207 行；加入 12 条 FILE 编排标记后为 1,219 个可见 packet rows。行号和 FILE 标记不属于源码，验收时反向去除并逐文件核对原始行和 SHA256。
- 操作说明书固定为 10 页、320 条正文，覆盖便携版启动、界面参数、编号算法、材料导入、Excel 输出、异常处理、CLI、本地数据与已知限制。
- 开发语言在填报底稿和说明书中统一为 Python 3.11，未写成 C++、Java 或其他语言。
- 申请目录采用固定 29 文件契约，真实身份证明、联系方式、签名、平台流水和补正文件只保留占位说明，不虚构、不进入 Git。

### 2. DOCX、PDF 和办公软件导出边界

- 5 份 DOCX 先完成结构、页面、字段、密度、占位符、旧版本残留、绝对路径和隐私扫描。
- 本机 Word COM 导出首份小文档持续 60 分钟没有产生 PDF；移除显式分页并切换本地 PDF 驱动后仍超时。两次只结束本步骤启动的专属导出进程，DOCX 哈希均未改变，默认打印机恢复为原设备。
- 改用本机已安装的 WPS COM 隐藏导出。探针 13.43 秒生成 3 页 A4 PDF；正式导出先写入同卷暂存目录，逐份确认 PDF 可读、页数正确且 DOCX 哈希不变后统一发布。
- 最终办公软件导出记录为 `07_版本源码与交付证据/office_export_record.json`；导出后无 WPS 或 Word 残留进程。

### 3. PDF 逐页复核与最终归档

- 5 份 PDF 使用 150 DPI 重新渲染为 44 张 PNG，逐页检查裁切、重叠、乱码、异常空白、页眉和连续页码。
- 机器复核结果：`PDF_COUNT=5`、`TOTAL_PDF_PAGES=44`、`TOTAL_PNG_PAGES=44`、`VIOLATION_COUNT=0`。
- 最终 ZIP 连续两次重新生成，SHA256 均为 `9256d9d3a25b156a9dcf3926c04342f1eb01865bf1c8e4983dea4e736ae2892c`。
- 首次重复最终化暴露出脚本只接受 `pre_visual` 目录的问题；先添加失败回归，再让最终化脚本只删除并重建自身生成的三项索引文件，保留额外文件和缺失文件的严格拒绝规则。

### 4. 顶层交付入口和 Git 边界

- 新建本地 `00_最终交付_打开这里/`，并加入 `.gitignore`。
- `01_软件运行版/` 直接包含 EXE、`_internal/`、普通用户说明、发布 ZIP 和 SHA256；普通用户可直接双击 EXE。
- `02_软件著作权申请文件_刘禹林/` 包含完整 29 文件申请目录、软著 ZIP 和 SHA256。
- 顶层入口说明明确 Python 3.11、Streamlit、EXE 打包关系、分享方式、私密材料边界和软著提交前本人确认项。
- GitHub 只允许源码、测试、非私密文档和配置；`local/`、真实样表、软著材料、构建产物和最终交付副本均不提交。

### 5. GitHub 发布收尾

- 本地 `main` 以 `--ff-only` 从 V0.1.2 基线快进到 Step 013 公开基线 `7ecfdcac9810355a3f338ee7519900c13cc42e3f`，没有强推或改写远端历史。
- GitHub `main` 已包含 Step 010 至 Step 013 的公开源码、测试、非私密文档和配置；同步发布 `step-010-workspace-reorganization`、`step-011-v0.2.0-src-migration`、`step-012-v0.2.0-windows-release` 和 `step-013-v0.2.0-copyright-delivery`。
- 推送前审计 48 个已跟踪文件，`local/`、`build/`、`dist/`、`00_最终交付_打开这里/`、Excel 和私密目录命中均为 0。
- Dropbox 将 261/278 个 loose Git objects 标为重解析文件，导致本地 pack 阶段长时间等待。将 `.git/objects` 标为本地保留，并复制 1.1 MB Git 元数据到本机临时目录后，临时副本 `git fsck --full --no-reflogs` 通过、pack 耗时 0.633 秒；从该副本执行普通 push 成功，远端核对后安全删除临时目录。
- 独立 `ls-remote` 核对确认远端 `main` 和四个新标签均指向预期提交。

## 验证

- 软著 PDF 集成检查：5 份 PDF、44 页、44 张 PNG、0 个违规项。
- 重复最终化回归：修复前按预期失败；修复后定向测试通过，连续两次 ZIP SHA256 一致。
- `acceptance_test.py --phase final`：`STEP013_DOCX_ACCEPTANCE=PASS`、`STEP013_FINAL_ACCEPTANCE=PASS`。
- `python -m unittest -v test_step013.py`：19 项全部通过，耗时 496.212 秒。
- `python -m pytest -p no:cacheprovider -q`：244 项全部通过，耗时 234.10 秒。
- 兼容脚本、模块 CLI、模块桌面入口和两个已安装命令入口共 5 个 help 检查全部退出码 0。
- 实际 CLI 生成 13,321-byte XLSX：9 个工作表、参数说明含 `v0.2.0`、`总表 master_layout.max_row == 16`。
- 从 `00_最终交付_打开这里/01_软件运行版/` 实际启动 EXE；在坏代理、空 `NO_PROXY` 和禁止自动打开浏览器条件下，`127.0.0.1:8501/_stcore/health` 返回 200，停止后目标进程和测试端口监听均为 0。
- 顶层运行版 2,082 个产品文件与 `dist/` 逐文件 SHA256 一致；顶层软著申请目录 29 个文件与正式目录逐文件 SHA256 一致，两个 ZIP 副本哈希也分别一致。
- Git 忽略检查确认 `local/` 和 `00_最终交付_打开这里/` 均被忽略，二者被跟踪文件数为 0；公开文档陈旧状态语句扫描为 0，`git diff --check` 通过。
- GitHub 远端引用核对：`main=7ecfdcac9810355a3f338ee7519900c13cc42e3f`，Step 010–013 四个标签全部存在且提交号正确。

## 回滚方式

Step 012 冻结点为：

```bash
git switch -c restore-step-012 step-012-v0.2.0-windows-release
```

Step 013 完成后使用标签 `step-013-v0.2.0-copyright-delivery`。软著材料和 `00_最终交付_打开这里/` 是被 Git 忽略的本地交付文件，Git 回滚不会删除或恢复这些目录；如需重建，应使用当前 Step 013 本地 QA 脚本并重新执行全部验收。
