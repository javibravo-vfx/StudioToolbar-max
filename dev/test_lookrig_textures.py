"""Run from the repository with python dev/test_lookrig_textures.py."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/lookdev/studio_lookdev_max"))
from texture_publish import Collector, texture_param


class Textures(unittest.TestCase):
    def test_versions(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            folder = root / "pool"
            source = root / "chapa.<UDIM>.exr"
            a, b = root / "chapa.1001.exr", root / "chapa.1007.exr"
            a.write_bytes(b"one")
            b.write_bytes(b"two")
            old = Path(Collector(folder).collect(source))
            self.assertEqual(old.name, source.name)
            self.assertEqual(Path(Collector(folder).collect(a)).parent, old.parent)
            self.assertEqual(Path(Collector(folder).collect(root / "chapa.####.exr")).parent, old.parent)
            self.assertEqual(len(list(folder.iterdir())), 1)
            b.write_bytes(b"new")
            new = Path(Collector(folder).collect(source))
            self.assertNotEqual(old, new)
            self.assertEqual((old.parent / b.name).read_bytes(), b"two")
            self.assertEqual((new.parent / b.name).read_bytes(), b"new")
            self.assertEqual((new.parent / a.name).read_bytes(), b"one")
            self.assertEqual(Collector(folder).collect(new), str(new))

    def test_missing_and_names(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            pool = Collector(root / "pool")
            for name in ["no.jpg", "no.<udim>.tif", "no.1001.png"]:
                with self.assertRaises(FileNotFoundError):
                    pool.collect(root / name)
            for i in ["a", "b"]:
                (root / i).mkdir()
                file = root / i / "same.png"
                file.write_text(i)
                self.assertEqual(Path(pool.collect(file)).read_text(), i)
            self.assertEqual(pool.copied, 2)
            self.assertTrue(texture_param("materialList[1]/texmap/fileName", "ü.png"))
            self.assertTrue(texture_param("HDRIMapName", "sky.hdr"))
            self.assertFalse(texture_param("description", "a.png"))


if __name__ == "__main__":
    unittest.main()
