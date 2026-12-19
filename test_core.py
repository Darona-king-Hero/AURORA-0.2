import os
import shutil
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

    @unittest.skipUnless(
        os.environ.get("CFR_JAR") and Path(os.environ["CFR_JAR"]).is_file()
        and shutil.which("java") and shutil.which("javac"),
        "Real CFR integration requires CFR_JAR, java, and javac",
    )
    def test_decompile_with_real_cfr(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source_dir = root / "src"
            classes_dir = root / "classes"
            source_dir.mkdir()
            classes_dir.mkdir()
            java_source = source_dir / "Hello.java"
            java_source.write_text(
                "public class Hello { public static String message() { return \"AURORA\"; } }",
                encoding="utf-8",
            )
            import subprocess
            subprocess.run(
                ["javac", "-d", str(classes_dir), str(java_source)],
                check=True, capture_output=True, text=True,
            )
            jar_path = root / "hello.jar"
            with zipfile.ZipFile(jar_path, "w") as archive:
                archive.write(classes_dir / "Hello.class", "Hello.class")

            store = Store(root / "data")
            project = store.create_project("hello.jar", jar_path.read_bytes())
            job = {
                "id": "1234567890abcdef",
                "project_id": project["id"],
                "action": "decompile",
                "options": {},
                "logs": [],
                "status": "running",
            }
            store._json_write(store.jobs / f'{job["id"]}.json', job)
            result = store.run_job(job)

            self.assertTrue(result["ok"], result)
            self.assertTrue(result["source_recovered"])
            self.assertGreaterEqual(result["source_file_count"], 1)
            _, artifact_path = store.get_artifact(result["artifacts"][1]["id"])
            with zipfile.ZipFile(artifact_path) as archive:
                java_files = [name for name in archive.namelist() if name.endswith(".java")]
            self.assertIn("Hello.java", java_files)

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
