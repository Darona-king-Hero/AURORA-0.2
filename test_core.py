import tempfile, unittest, zipfile
from pathlib import Path
from aurora_server.core import inspect_jar, parse_manifest, safe_member, class_version

class CoreTests(unittest.TestCase):
    def test_manifest(self):
        self.assertEqual(parse_manifest(b"Manifest-Version: 1.0\r\nMIDlet-Name: Demo\r\nMIDlet-1: Demo,,a.Main\r\n"),
                         {"Manifest-Version":"1.0","MIDlet-Name":"Demo","MIDlet-1":"Demo,,a.Main"})
    def test_safe_path(self):
        with self.assertRaises(ValueError): safe_member("../evil.class")
        self.assertEqual(safe_member("res/a.png"), "res/a.png")
    def test_class_version(self):
        self.assertEqual(class_version(b"\xca\xfe\xba\xbe\x00\x00\x00\x2d"), {"minor":0,"major":45})
    def test_inspect(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"demo.jar"
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("META-INF/MANIFEST.MF","Manifest-Version: 1.0\r\nMIDlet-1: Demo,,a.Main\r\n")
                z.writestr("a/Main.class",b"\xca\xfe\xba\xbe\x00\x00\x00\x2d")
            r=inspect_jar(p)
            self.assertTrue(r["valid_zip"])
            self.assertTrue(r["is_likely_midlet"])
            self.assertEqual(r["class_version_counts"],{"45":1})

if __name__=="__main__": unittest.main()
