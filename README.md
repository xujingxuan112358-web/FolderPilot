# FolderPilot · 本地文件整理助手

[![Tests](https://github.com/xujingxuan112358-web/FolderPilot/actions/workflows/check.yml/badge.svg)](https://github.com/xujingxuan112358-web/FolderPilot/actions/workflows/check.yml)

把下载目录里的发票、合同和会议纪要分开。先看整理结果，再决定移动哪些文件。无需账号、云端模型或 API 密钥。

**Offline file organizer for macOS and Linux.** Preview bilingual classification, flag exact duplicates, optionally prefix names, and undo the latest batch. No telemetry. The desktop interface is in Chinese.

## 先用样本试一遍

需要 Python 3.10+。图形界面需要 Tk，macOS 可用 python.org 的 Python 安装包。

```sh
git clone https://github.com/xujingxuan112358-web/FolderPilot.git
cd FolderPilot
python3 folderpilot.py
```

Mac 也可以双击「启动整理助手.command」。如果系统不允许直接打开，请在终端使用上面的 Python 命令。

1. 选择仓库中的 [demo](demo) 文件夹，勾选「读取正文摘要」，点击「扫描预览」。
2. 下表展示演示文件的预期结果。点第一列可切换勾选。选中一行后，可在底部修改分类。
3. 点击「整理勾选项」并确认。结果位于原目录中的 `FolderPilot-整理/`。如需恢复，选择同一个原目录，点击「撤销上次」。
4. 换成你的下载目录，先从少量有备份的文件开始。整理样本后可撤销以恢复演示文件。

| 样本 | 预览结果 | 判断依据 |
|---|---|---|
| 001.txt | 财务票据 | 正文出现“增值税电子发票”“价税合计” |
| 002.txt | 默认保留在原处 | 与 001.txt 内容完全相同 |
| contract-2026.txt | 合同协议 | 英文文件名 |
| 会议纪要.md | 会议记录 | 中文文件名 |
| course.csv | 学习资料 | 正文含 lecture、assignment |

## 命令行

```sh
python3 folderpilot.py demo --content --rename
python3 folderpilot.py demo --content --rename --apply
python3 folderpilot.py demo --undo
```

不带 `--apply` 的扫描只打印计划。命令行执行时会重新扫描并直接移动，需逐项确认时请用窗口。重复副本和「待确认」默认跳过。日期前缀来自文件最后修改时间，保留原文件名。

可选 PDF 支持可在虚拟环境安装：

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-pdf.txt
.venv/bin/python folderpilot.py
```

## 工作原理与限制

- 中文切成相邻双字，英文切成单词。七类内置示例词表建立 TF-IDF 向量，文件名词频加倍，计算余弦相似度。最高分低于 0.14 或领先不足 0.045 时按扩展名归类。分数不是准确率。这是轻量文本分类，未使用大语言模型，不会自动学习手动修正。
- 正文分析默认关闭。开启后读取 UTF-8 TXT、MD、CSV 前 32 KiB、DOCX 主文档的文本片段，以及安装 pypdf 后的 PDF 首页。DOCX 主 XML 超过 2 MB、PDF 超过 16 MB、扫描件和加密文件可能无法解析。没有 OCR。仅对可信文档开启解析。
- 即使关闭正文分析，查重仍会在本地对同大小的文件流式计算 SHA-256。仅比较本次扫描的文件，按文件名排序保留第一个为整理候选。不会自动删除副本。超大文件可能需要等待。
- 仅处理所选目录第一层的常规文件，跳过隐藏项、符号链接和部分下载临时文件。避免选择项目、应用、同步盘或系统目录。不会自动监控后台变化。
- 文件移动使用同一文件系统上的硬链接再移除原路径。请使用支持硬链接的本地磁盘。写入前检查设备、inode、大小和修改时间。重名自动编号，预览后新增冲突会停止。请勿在操作过程中并发编辑文件。
- 每批的文件名和元数据保存在输出目录下的 `.history`。撤销依赖该日志和原文件，原路径被占用或目标被修改时会停止。恢复时保留空目录和日志。操作中断可能留下部分已移动文件，撤销并核对两个目录。撤销不能替代备份。

## 参与开发

`python3 -m unittest -v` 使用独立临时目录。反馈误分类时请附脱敏后的示例文件名、期望分类和实际分类，勿上传私人账单或合同。

[MIT License](LICENSE)
