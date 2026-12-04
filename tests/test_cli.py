import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import eses

class Installer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.docs = {".eses/CONSTITUTION.md": b"rules", ".eses/index.json": b"{}"}
        self.src = patch("eses.source", return_value=("a"*40,"1.1.0",self.docs))
        self.src.start()
        self.addCleanup(self.src.stop)

    def install(self):
        eses.apply(self.root, eses.plan(self.root,"init",None))

    def test_roundtrip(self):
        p = self.root / "AGENTS.md"
        p.write_bytes(b"original\n")
        self.install()
        eses.verify(self.root, eses.manifest(self.root))
        self.assertEqual(eses.plan(self.root,"init",None), {})
        eses.apply(self.root, eses.plan(self.root,"uninstall",None))
        self.assertEqual(p.read_bytes(),b"original\n")
        self.assertFalse((self.root/".eses").exists())
        self.assertFalse((self.root/"CLAUDE.md").exists())

    def test_drift(self):
        self.install()
        (self.root/".eses/CONSTITUTION.md").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            eses.plan(self.root,"uninstall",None)

    def test_unmanaged(self):
        (self.root/".eses").mkdir()
        with self.assertRaises(ValueError):
            eses.plan(self.root,"init",None)

    def test_symlink(self):
        (self.root/"AGENTS.md").symlink_to(self.root/"outside")
        with self.assertRaises(ValueError):
            eses.plan(self.root,"init",None)

    def test_update(self):
        self.install()
        with patch("eses.source",return_value=("b"*40,"1.2.0",{**self.docs,".eses/CONSTITUTION.md":b"new"})):
            with self.assertRaises(ValueError):
                eses.plan(self.root,"init",None)
            eses.apply(self.root,eses.plan(self.root,"update",None))
        self.assertEqual(eses.manifest(self.root)["version"],"1.2.0")
        eses.verify(self.root,eses.manifest(self.root))

    def test_plan_read_only(self):
        eses.plan(self.root,"init",None)
        self.assertEqual(list(self.root.iterdir()),[])

if __name__ == "__main__":
    unittest.main()
