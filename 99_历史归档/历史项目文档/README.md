# 历史项目文档索引

本目录保存历史需求、更新记录、开发日志和旧版说明。真实样表、软著正式申请文件、个人材料和本地 QA 结果不在仓库中；历史日志正文保留记录当时的版本、路径和标签。

## 当前版本入口

- [V0.3.1 完整图文操作手册](../../05_开发工程/docs/user-guide/V0.3.1_完整图文操作手册_20260926.md)
- [V0.3.1 下载与正式 Word/PDF](https://github.com/Paker1982/Machine-sowing-plan-organizer/releases/tag/v0.3.1)
- [2026-09-26 文档修订记录](../../05_开发工程/docs/release-notes/V0.3.1_文档修订与GitHub整理_20260926.md)
- [项目入口与本地目录对应](../../00_先看这里.md)

## V0.3.0 历史记录

- [V0.3.0 更新记录](../../05_开发工程/docs/release-notes/V0.3.0更新记录_2026-09-16.md)
- [Step 016：原生桌面实现与验收](../../05_开发工程/docs/dev-log/2026-09-16-step-016-native-desktop.md)
- [原生桌面组件与验收边界](../../05_开发工程/docs/requirements/2026-09-16-native-desktop-implementation.md)
- [历史开发日志索引](dev-log/README.md)

V0.3.0 日常说明书已由当前手册替代。历史正文中的旧包校验值及交付状态仅描述当时版本，不作为当前下载依据。

## V0.2.0 历史交付

- [V0.2.0 更新记录](release-notes/V0.2.0更新记录_2026-07-13.md)
- [Step 015：最终交付刷新与目录导航](dev-log/2026-07-15-step-015-v0.2.0-delivery-refresh.md)
- [Step 014：首页打包修复](dev-log/2026-07-15-step-014-v0.2.0-homepage-hotfix.md)

V0.2.0 历史公开基线为 Step 014 最终提交 `87c673a95c164e09e7dd3bffab74f305395a6e29`；其运行包 SHA256 为 `3f6cdb49d5d68b320c303431a37b21be6620c65a75fbb6b92992525bee53b5ba`。

## 分目录说明

| 目录 | 内容 |
| --- | --- |
| `requirements/` | 历史需求和功能边界 |
| `release-notes/` | 历史版本更新与当时交付信息 |
| `dev-log/` | 各步修改、验证、提交和回滚记录 |
| `feedback/` | 已处理的历史反馈原文和决策背景 |
| `user-guide/` | 回归测试依赖的旧版说明 |

## 关键历史入口

- [机播方案整理软件需求文档](requirements/机播方案整理软件_需求文档.md)
- [V0.1.1 更新记录](release-notes/V0.1.1更新记录_2026-06-25.md)
- [V0.1.2 更新记录](release-notes/V0.1.2更新记录_2026-07-06.md)
- [V0.1.0 历史修改建议](feedback/v0.1.0/修改建议_2026-06-25.md)
- [V0.1.2 旧版低成本发布包使用说明](user-guide/V0.1.2_旧版低成本发布包使用说明.txt)

`step-000` 至 `step-015` 过程标签已纳入本次清理；对应提交仍在 main 历史中。查阅 [标签—提交映射](../../05_开发工程/docs/release-notes/step-tags-20260926.json) 后，使用 `git show <SHA>` 或 GitHub 的 `/commit/<SHA>` 页面访问。正式 `v0.3.1` 标签保持原位。
