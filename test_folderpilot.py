import tempfile
import unittest
from pathlib import Path
import folderpilot as fp


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def put(self, name="invoice-01.txt", data="hello"):
        p = self.root / name
        p.write_text(data, encoding="utf-8")
        return p

    def test_language(self):
        for name, label in [("增值税发票.pdf", "财务票据"), ("contract.docx", "合同协议"),
                            ("会议纪要.txt", "会议记录"), ("lecture.pdf", "学习资料"),
                            ("截图.png", "屏幕截图"), ("x.mov", "视频"), ("xx.xyz", "待确认")]:
            self.assertEqual(fp.Classifier().predict(Path(name))[0], label)

    def test_private_default(self):
        self.put("1.txt", "甲方 乙方 违约 合同")
        self.assertEqual(fp.plan(self.root)[0].target.parent.name, "文档")
        self.assertEqual(fp.plan(self.root, True)[0].target.parent.name, "合同协议")
        self.assertFalse((self.root / fp.OUTPUT).exists())

    def test_docx(self):
        with fp.zipfile.ZipFile(self.root / "1.docx", "w") as z:
            z.writestr("word/document.xml", "<doc>会议纪要</doc>")
        self.assertEqual(fp.plan(self.root, True)[0].target.parent.name, "会议记录")

    def test_duplicate(self):
        self.put("a.txt")
        self.put("b.txt")
        self.put("c.txt", "world")
        self.assertEqual([r.duplicate for r in fp.plan(self.root)], ["", "a.txt", ""])

    def test_skip(self):
        self.put(".hidden")
        self.put("abc.part")
        (self.root / "sub").mkdir()
        (self.root / "link.txt").symlink_to(self.root / ".hidden")
        self.assertEqual(fp.plan(self.root), [])

    def test_roundtrip(self):
        p = self.put()
        row, = fp.plan(self.root, rename=True)
        fp.apply([row])
        self.assertFalse(p.exists())
        self.assertIn("财务票据_", row.target.name)
        self.assertEqual(fp.undo(self.root), 1)
        self.assertEqual(p.read_text(), "hello")
        with self.assertRaises(ValueError):
            fp.undo(self.root)

    def test_changed(self):
        p = self.put()
        rows = fp.plan(self.root)
        p.write_text("edited content")
        with self.assertRaises(ValueError):
            fp.apply(rows)
        self.assertTrue(p.exists())

    def test_conflict(self):
        p = self.put()
        row, = fp.plan(self.root)
        row.target.parent.mkdir(parents=True)
        row.target.write_text("important")
        with self.assertRaises(FileExistsError):
            fp.apply([row])
        self.assertEqual(row.target.read_text(), "important")
        self.assertTrue(p.exists())
        self.assertIn("(2)", fp.plan(self.root)[0].target.name)

    def test_undo_conflict(self):
        p = self.put()
        rows = fp.plan(self.root)
        fp.apply(rows)
        p.write_text("new")
        with self.assertRaises(FileExistsError):
            fp.undo(self.root)
        self.assertEqual(p.read_text(), "new")
        self.assertTrue(rows[0].target.exists())

    def test_undo_modified(self):
        self.put()
        rows = fp.plan(self.root)
        fp.apply(rows)
        rows[0].target.write_text("new")
        with self.assertRaises(ValueError):
            fp.undo(self.root)

    def test_link_dir(self):
        self.put()
        (self.root / fp.OUTPUT).symlink_to(self.root)
        with self.assertRaises(ValueError):
            fp.apply(fp.plan(self.root))

    def test_partial(self):
        a = self.put("a.txt")
        b = self.put("b.txt", "xx")
        rows = fp.plan(self.root)
        b.write_text("changed")
        with self.assertRaises(ValueError):
            fp.apply(rows)
        self.assertEqual(fp.undo(self.root), 1)
        self.assertTrue(a.exists())
        self.assertTrue(b.exists())
