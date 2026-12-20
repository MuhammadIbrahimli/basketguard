"""Verify the build fingerprints without compiling or starting IRIS."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest


spec = importlib.util.spec_from_file_location(
    "build_info", Path(__file__).with_name("build_info.py")
)
generator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generator)


class BuildInfoTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for rel in (*generator.APP_FILES, *generator.SEED_FILES):
            self.write(rel, b"bundled\n")
        for pattern in (*generator.APP_PATTERNS, *generator.SEED_PATTERNS):
            rel = pattern.replace("**/", "").replace("*", "example")
            self.write(rel, b"pattern input\n")

    def write(self, rel, data):
        path = self.root / rel
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)
        return path

    def test_determinism_and_allowlist(self):
        expected = generator.build_info(self.root)
        self.assertEqual(set(expected), {
            "schema", "status", "appInputsSha256", "seedInputsSha256"
        })
        os.utime(self.root / "module.xml", (1700000000, 1700000000))
        self.write(".env", b"secret=not-a-build-input\n")
        self.write("cloud/build-info.json", b"generated output\n")
        self.write("docs/build-provenance.md", b"documentation\n")
        self.write("python/__pycache__/example.pyc", b"runtime\n")
        self.assertEqual(expected, generator.build_info(self.root))

    def test_app_and_seed_changes_are_separate(self):
        baseline = generator.build_info(self.root)
        self.write("module.xml", b"changed app\n")
        app_only = generator.build_info(self.root)
        self.assertNotEqual(baseline["appInputsSha256"], app_only["appInputsSha256"])
        self.assertEqual(baseline["seedInputsSha256"], app_only["seedInputsSha256"])
        self.write("data/example.csv", b"changed seed\n")
        both = generator.build_info(self.root)
        self.assertEqual(app_only["appInputsSha256"], both["appInputsSha256"])
        self.assertNotEqual(app_only["seedInputsSha256"], both["seedInputsSha256"])

    def test_symbolic_input_is_rejected(self):
        target = self.write(".env", b"secret\n")
        path = self.root / "module.xml"
        path.unlink()
        path.symlink_to(target)
        with self.assertRaises(ValueError):
            generator.build_info(self.root)


if __name__ == "__main__":
    unittest.main()
