"""FolderPilot — local, reversible folder organization (Python 3.10+)."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import unicodedata
import uuid
import zipfile
from xml.etree import ElementTree

OUTPUT = "FolderPilot-整理"
SEEDS = {
    "财务票据": "发票 收据 报销 增值税 开票 价税合计 购买方 销售方 税额 账单 付款凭证 invoice receipt billing reimbursement subtotal vat",
    "合同协议": "合同 协议 签约 甲方 乙方 违约 保密协议 租赁 劳动合同 有效期限 contract agreement nda lease supplier",
    "学习资料": "课程 作业 讲义 复习 考试 课堂 论文 教材 实验报告 lecture assignment homework syllabus thesis research",
    "会议记录": "会议 纪要 周会 议程 参会人 待办事项 参会人员 meeting minutes agenda standup retrospective",
    "简历招聘": "简历 求职 应聘 招聘 教育经历 工作经历 面试 resume cv recruitment interview",
    "旅行出行": "机票 航班 车票 火车票 行程单 登机牌 酒店预订 itinerary flight boarding hotel reservation",
    "屏幕截图": "截屏 截图 屏幕快照 screenshot screencapture",
}
TYPES = {'.' + ext: label for label, exts in {
    "图片": "png jpg jpeg heic webp gif avif svg tif tiff raw",
    "视频": "mp4 mov mkv avi webm m4v",
    "音频": "mp3 m4a wav aac flac ogg",
    "压缩包": "zip rar gz 7z tar xz bz2",
    "安装包": "dmg pkg exe msi apk",
    "表格": "xlsx xls csv numbers ods",
    "演示文稿": "pptx ppt key odp",
    "文档": "pdf txt md doc docx rtf pages odt",
}.items() for ext in exts.split()}
SKIP = {'.part', '.crdownload', '.download', '.tmp'}
LIMIT = 32768


def terms(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    for chunk in re.findall(r"[a-z]+|[一-鿿]+", text):
        if chunk.isascii():
            yield chunk
        else:
            for i in range(len(chunk) - 1):
                yield chunk[i:i + 2]


class Classifier:
    """TF-IDF cosine similarity against short category descriptions."""
    def __init__(self, examples=None):
        docs = {k: Counter(terms(v)) for k, v in SEEDS.items()}
        for label, text in (examples or {}).items():
            docs[label].update(terms(text))
        freq = Counter(word for doc in docs.values() for word in doc)
        self.idf = {w: 1 + math.log((1 + len(docs)) / (1 + n)) for w, n in freq.items()}
        self.vectors = {k: self.vector(v) for k, v in docs.items()}

    def vector(self, counts):
        values = {w: (1 + math.log(n)) * self.idf[w] for w, n in counts.items() if w in self.idf}
        norm = math.sqrt(sum(n*n for n in values.values())) or 1
        return {w: n/norm for w, n in values.items()}

    def predict(self, path, content=""):
        counts = Counter(terms(path.stem))
        scores = self.vector(counts + counts + Counter(terms(content)))
        ranking = sorted(((sum(x * scores.get(w, 0) for w, x in v.items()), label)
                          for label, v in self.vectors.items()), reverse=True)
        score, label = ranking[0]
        if score >= .14 and score - ranking[1][0] >= .045:
            return label, f"文本相似度 {score:.2f}"
        return TYPES.get(path.suffix.lower(), "待确认"), "按扩展名"


def extract(path):
    ext = path.suffix.lower()
    if ext in {".txt", ".csv", ".md"}:
        with path.open("rb") as f:
            return f.read(LIMIT).decode("utf-8-sig", "ignore")
    if ext == ".docx":
        with zipfile.ZipFile(path) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > 2_000_000:
                raise ValueError("DOCX too large")
            return " ".join(ElementTree.fromstring(z.read(info)).itertext())[:LIMIT]
    if ext == ".pdf":
        if path.stat().st_size > 16_000_000:
            raise ValueError("PDF too large")
        from pypdf import PdfReader
        return (PdfReader(path).pages[0].extract_text() or "")[:LIMIT]
    return ""


def stamp(path):
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode):
        raise ValueError(f"非常规文件 {path.name}")
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)


def digest(path):
    with path.open("rb") as f:
        return stream_digest(f)


def stream_digest(f):
    h = hashlib.sha256()
    for block in iter(lambda: f.read(1048576), b""):
        h.update(block)
    return h.hexdigest()


@dataclass
class Row:
    source: Path
    target: Path
    signature: tuple
    reason: str
    duplicate: str = ""


def plan(folder, content=False, rename=False, examples=None):
    root = Path(folder).resolve(strict=True)
    if root == Path(root.anchor) or root == Path.home() or root.name == OUTPUT:
        raise ValueError("请选择具体子目录，例如下载文件夹")
    if root == Path(__file__).resolve().parent or (root / ".git").exists():
        raise ValueError("请勿整理程序目录或 Git 仓库根目录")
    model = Classifier(examples)
    sizes = defaultdict(list)
    rows = []
    used = set()
    for p in sorted(root.iterdir()):
        if (p.name.startswith((".", "~$")) or p.suffix.lower() in SKIP
                or p.is_symlink() or not p.is_file()):
            continue
        sig = stamp(p)
        body, note = "", ""
        if content:
            try:
                body = extract(p)
                if not body and p.suffix.lower() in {".docx", ".pdf"}:
                    note = " · 无可读文本"
            except Exception:
                note = " · 正文未读取"
        category, why = model.predict(p, body)
        name = p.name
        if rename:
            date = datetime.fromtimestamp(sig[3] / 1e9).strftime("%Y-%m-%d")
            name = f"{date}_{category}_{name}"
            if len(os.fsencode(name)) > 230:
                name = p.name
                note += " · 保留长文件名"
        dest = root / OUTPUT / category / name
        i = 1
        while os.path.lexists(dest) or dest in used:
            i += 1
            dest = dest.with_name(f"{Path(name).stem} ({i}){p.suffix}")
        used.add(dest)
        row = Row(p, dest, sig, why + note)
        sizes[sig[2]].append(row)
        rows.append(row)
    for group in sizes.values():
        if len(group) < 2:
            continue
        seen = {}
        for row in group:
            key = digest(row.source)
            first = seen.setdefault(key, row.source.name)
            if first != row.source.name:
                row.duplicate = first
    return rows


def directory(p):
    p.mkdir(exist_ok=True)
    if p.is_symlink() or not p.is_dir():
        raise ValueError(f"不支持链接目录 {p}")


def move(src, dst, expected):
    if stamp(src) != tuple(expected):
        raise ValueError(f"文件已改变 {src.name}")
    os.link(src, dst, follow_symlinks=False)
    try:
        src.unlink()
    except OSError:
        dst.unlink()
        raise


def apply(rows):
    if not rows:
        raise ValueError("没有选中的文件")
    root = rows[0].source.parent
    out = root / OUTPUT
    directory(out)
    history = out / ".history"
    directory(history)
    journal = history / (datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8] + ".jsonl")
    with journal.open("x", encoding="utf-8") as f:
        for row in rows:
            dest = row.target
            if (row.source.parent != root or dest.parent.parent != out
                    or dest.parent.name not in categories()):
                raise ValueError("无效的目标路径")
            directory(dest.parent)
            if os.path.lexists(dest):
                raise FileExistsError(str(dest))
            if stamp(row.source) != row.signature:
                raise ValueError(f"文件已改变 {row.source.name}")
            f.write(json.dumps([row.source.name, dest.parent.name, dest.name, row.signature]) + "\n")
            f.flush()
            os.fsync(f.fileno())
            move(row.source, dest, row.signature)
    return journal


def categories():
    return set(SEEDS) | set(TYPES.values()) | {"待确认"}


def undo(folder):
    root = Path(folder).resolve(strict=True)
    out = root / OUTPUT
    history = out / ".history"
    if out.is_symlink() or history.is_symlink():
        raise ValueError("无效的历史目录")
    journals = sorted(history.glob("*.jsonl"), key=lambda p: p.lstat().st_mtime_ns)
    if not journals or journals[-1].is_symlink():
        raise ValueError("没有可撤销记录")
    journal = journals[-1]
    count = 0
    for line in reversed(journal.read_text(encoding="utf-8").splitlines()):
        name, label, dest, sig = json.loads(line)
        if (label not in categories() or (out / label).is_symlink()
                or any(Path(n).name != n or n in {"", ".", ".."} for n in (name, dest))):
            raise ValueError("无效的记录")
        original = root / name
        current = out / label / dest
        if os.path.lexists(original) and (not os.path.lexists(current) or stamp(original) == tuple(sig)):
            continue
        move(current, original, sig)
        count += 1
    journal.rename(journal.with_suffix(".undone"))
    return count


def gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    from concurrent.futures import ThreadPoolExecutor

    win = tk.Tk()
    win.title("FolderPilot  /  本地文件整理")
    win.geometry("1040x660")
    win.minsize(800, 490)
    box = ttk.Frame(win, padding=22)
    box.pack(fill="both", expand=True)
    folder = tk.StringVar()
    status = tk.StringVar(value="先选择一个文件夹。仅扫描第一层，所有操作均在本机完成。")
    content = tk.BooleanVar()
    rename = tk.BooleanVar()
    rows, selected = [], set()
    pool = ThreadPoolExecutor(1)

    def bar():
        line = ttk.Frame(box)
        line.pack(fill="x", pady=6)
        return line

    def button(parent, title, action, right=False):
        b = ttk.Button(parent, text=title, command=action)
        b.pack(side="right" if right else "left", padx=3)
        return b

    def reset():
        rows.clear()
        selected.clear()
        table.delete(*table.get_children())
        status.set("请重新预览，确认文件和目标位置。")

    def choose():
        chosen = filedialog.askdirectory(mustexist=True)
        if chosen:
            reset()
            folder.set(chosen)

    def summary():
        status.set(f"{len(rows)} 个文件  ·  {sum(bool(r.duplicate) for r in rows)} 个重复副本  ·  已选 {len(selected)} 个")

    def paint(i):
        r = rows[i]
        values = ("✓" if i in selected else "—", r.source.name,
                  str(r.target.relative_to(r.source.parent / OUTPUT)),
                  "重复于 " + r.duplicate if r.duplicate else r.reason)
        if table.exists(str(i)):
            table.item(str(i), values=values)
        else:
            table.insert("", "end", iid=str(i), values=values,
                         tags=("dup",) if r.duplicate else ())

    def toggle(event):
        key = table.identify_row(event.y)
        if key and table.identify_column(event.x) == "#1":
            selected.symmetric_difference_update([int(key)])
            paint(int(key))
            summary()

    def change():
        for key in table.selection():
            i = int(key)
            r = rows[i]
            old = r.target.parent.name
            label = category.get()
            name = r.target.name
            if rename.get() and name != r.source.name:
                name = name.replace("_" + old + "_", "_" + label + "_", 1)
            dest = r.source.parent / OUTPUT / label / name
            if os.path.lexists(dest) or any(x is not r and x.target == dest for x in rows):
                messagebox.showwarning("同名冲突", str(dest))
                continue
            r.target = dest
            r.reason = "手动分类"
            paint(i)

    def run(action):
        if not folder.get():
            return choose()
        path = folder.get()
        if action == "apply":
            chosen = [rows[i] for i in sorted(selected)]
            if not chosen or not messagebox.askokcancel("确认整理", f"移动 {len(chosen)} 个文件到\n{path}/{OUTPUT}？"):
                return
            task = pool.submit(apply, chosen)
        elif action == "undo":
            if not messagebox.askokcancel("撤销上次整理", f"恢复此目录最近一批文件？\n{path}"):
                return
            task = pool.submit(undo, path)
        else:
            task = pool.submit(plan, path, content.get(), rename.get())
        reset()
        status.set("正在处理，请稍候…")
        for w in controls:
            w.state(["disabled"])

        def finish():
            if not task.done():
                return win.after(120, finish)
            for w in controls:
                w.state(["!disabled"])
            try:
                result = task.result()
                if action == "scan":
                    rows.extend(result)
                    for i, row in enumerate(rows):
                        if not row.duplicate and row.target.parent.name != "待确认":
                            selected.add(i)
                        paint(i)
                    summary()
                elif action == "undo":
                    status.set(f"已恢复 {result} 个文件。")
                else:
                    status.set(f"已整理 {len(chosen)} 个文件。可点击「撤销上次」恢复。")
            except Exception as e:
                status.set("操作停止。若部分文件已移动，请撤销上次整理。")
                messagebox.showerror("操作停止", str(e))
        finish()

    ttk.Label(box, text="FolderPilot", font=("Helvetica", 25, "bold")).pack(anchor="w")
    top = bar()
    controls = [button(top, "选择文件夹", choose)]
    ttk.Label(top, textvariable=folder).pack(side="left", padx=10)
    opts = bar()
    for title, variable in [("读取正文摘要（仅可信文件）", content), ("添加修改日期和分类前缀", rename)]:
        widget = ttk.Checkbutton(opts, text=title, variable=variable, command=reset)
        widget.pack(side="left", padx=4)
        controls.append(widget)
    controls.append(button(opts, "扫描预览", lambda: run("scan"), True))
    ttk.Label(box, text="点击第一列切换勾选。重复副本与未知类型默认留在原处。").pack(anchor="w", pady=6)
    frame = ttk.Frame(box)
    frame.pack(fill="both", expand=True)
    table = ttk.Treeview(frame, columns=("check", "src", "dest", "reason"), show="headings", height=12)
    for col, title, width in zip(table["columns"], ("移动", "原文件", "目标位置", "判断依据"), (55, 260, 355, 210)):
        table.heading(col, text=title)
        table.column(col, width=width, stretch=col != "check")
    table.tag_configure("dup", foreground="#ab5411")
    scroll = ttk.Scrollbar(frame, command=table.yview)
    scroll.pack(side="right", fill="y")
    table.configure(yscrollcommand=scroll.set)
    table.pack(fill="both", expand=True)
    table.bind("<ButtonRelease-1>", toggle)
    tools = bar()
    category = ttk.Combobox(tools, values=sorted(categories()), state="readonly", width=13)
    category.current(0)
    category.pack(side="left")
    controls += [button(tools, "修改高亮行分类", change), button(tools, "整理勾选项", lambda: run("apply"), True),
                 button(tools, "撤销上次", lambda: run("undo"), True)]
    ttk.Label(box, textvariable=status).pack(anchor="w", pady=6)
    win.mainloop()
    pool.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?")
    parser.add_argument("--content", action="store_true")
    parser.add_argument("--rename", action="store_true")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--apply", action="store_true")
    group.add_argument("--undo", action="store_true")
    args = parser.parse_args()
    if not args.folder:
        return gui()
    if args.undo:
        print("恢复文件数", undo(args.folder))
        return
    rows = plan(args.folder, args.content, args.rename)
    chosen = []
    for row in rows:
        skip = row.duplicate or row.target.parent.name == "待确认"
        print("保留" if skip else "移动", repr(row.source.name), "→",
              repr(str(row.target.relative_to(row.source.parent))), row.reason,
              "重复于 " + repr(row.duplicate) if row.duplicate else "")
        if not skip:
            chosen.append(row)
    if args.apply and chosen:
        print("整理日志", apply(chosen))
    else:
        print("未移动文件")


if __name__ == "__main__":
    main()
