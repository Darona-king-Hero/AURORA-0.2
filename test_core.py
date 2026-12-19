import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from core import Store, inspect_jar, parse_manifest, safe_member, class_version


class CoreTests(unittest.TestCase):
    def test_manifest(self):
        self.assertEqual(
            parse_manifest(b"Manifest-Version: 1.0\r\nMIDlet-Name: Demo\r\nMIDlet-1: Demo,,a.Main\r\n"),
            {"Manifest-Version": "1.0", "MIDlet-Name": "Demo", "MIDlet-1": "Demo,,a.Main"},
        )

    def test_safe_path(self):
        with self.assertRaises(ValueError):
            safe_member("../evil.class")
        self.assertEqual(safe_member("res/a.png"), "res/a.png")

    def test_class_version(self):
        self.assertEqual(
            class_version(b"\xca\xfe\xba\xbe\x00\x00\x00\x2d"),
            {"minor": 0, "major": 45},
        )

    def test_inspect(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "demo.jar"
            with zipfile.ZipFile(p, "w") as z:
                z.writestr(
                    "META-INF/MANIFEST.MF",
                    "Manifest-Version: 1.0\r\nMIDlet-1: Demo,,a.Main\r\n",
                )
                z.writestr("a/Main.class", b"\xca\xfe\xba\xbe\x00\x00\x00\x2d")
            r = inspect_jar(p)
            self.assertTrue(r["valid_zip"])
            self.assertTrue(r["is_likely_midlet"])
            self.assertEqual(r["class_version_counts"], {"45": 1})

    def _run_decompile_with_mock_cfr(self, produce_source):
        with tempfile.TemporaryDirectory() as td:
            store = Store(Path(td) / "data")
            sample = Path(td) / "sample.jar"
            cfr = Path(td) / "cfr.jar"
            cfr.write_bytes(b"mock")
            with zipfile.ZipFile(sample, "w") as z:
                z.writestr(
                    "META-INF/MANIFEST.MF",
                    "Manifest-Version: 1.0\\r\\nMIDlet-1: Demo,,a.Main\\r\\n",
                )
                z.writestr("a/Main.class", b"\\xca\\xfe\\xba\\xbe\\x00\\x00\\x00\\x2d")
            project = store.create_project("sample.jar", sample.read_bytes())
            job = {
                "id": "fedcba9876543210",
                "project_id": project["id"],
                "action": "decompile",
                "options": {},
                "logs": [],
                "status": "running",
            }
            store._json_write(store.jobs / f'{job["id"]}.json', job)

            def fake_cfr(cmd, **kwargs):
                out = Path(cmd[cmd.index("--outputdir") + 1])
                if produce_source:
                    (out / "a").mkdir(parents=True, exist_ok=True)
                    (out / "a" / "Main.java").write_text("class Main {}")
                return type("Proc", (), {"returncode": 0, "stdout": "", "stderr": ""})()

            with patch.dict(os.environ, {"CFR_JAR": str(cfr)}):
                with patch("core.subprocess.run", side_effect=fake_cfr):
                    return store.run_job(job)

    def test_decompile_requires_java_source_output(self):
        result = self._run_decompile_with_mock_cfr(True)
        self.assertTrue(result["ok"])
        self.assertTrue(result["source_recovered"])
        self.assertEqual(result["source_file_count"], 1)
        self.assertEqual(len(result["artifacts"]), 2)

    def test_decompile_zero_exit_without_source_is_failure(self):
        result = self._run_decompile_with_mock_cfr(False)
        self.assertFalse(result["ok"])
        self.assertFalse(result["source_recovered"])
        self.assertEqual(result["source_file_count"], 0)
        self.assertEqual(len(result["artifacts"]), 1)

    def test_decompile_without_cfr_fails_truthfully(self):
        with tempfile.TemporaryDirectory() as td:
            store = Store(Path(td) / "data")
            sample = Path(td) / "sample.jar"
            with zipfile.ZipFile(sample, "w") as z:
                z.writestr(
                    "META-INF/MANIFEST.MF",
                    "Manifest-Version: 1.0\r\nMIDlet-1: Demo,,a.Main\r\n",
                )
                z.writestr("a/Main.class", b"\xca\xfe\xba\xbe\x00\x00\x00\x2d")

            project = store.create_project("sample.jar", sample.read_bytes())
            job = {
                "id": "0123456789abcdef",
                "project_id": project["id"],
                "action": "decompile",
                "options": {},
                "logs": [],
                "status": "running",
            }
            store._json_write(store.jobs / f'{job["id"]}.json', job)

            with patch.dict(os.environ, {}, clear=True):
                result = store.run_job(job)

            self.assertFalse(result["ok"])
            self.assertEqual(result["decompile_status"], "not_configured")
            self.assertFalse(result["source_recovered"])
            self.assertEqual(result["decompiler"], "not_configured")
            self.assertTrue(result["inspection"]["valid_zip"])
            self.assertEqual(len(result["artifacts"]), 1)

            saved = store.get_job(job["id"])
            self.assertTrue(
                any("chưa tạo mã nguồn" in item["message"] for item in saved["logs"])
            )


if __name__ == "__main__":
    unittest.main()
