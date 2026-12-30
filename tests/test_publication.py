"""Publication must never save the operator's parameter into the public project."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import export_public
from repository import EXAMPLE, PARAMETER, audit


class PublicationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.parameter = self.root / PARAMETER
        self.parameter.parent.mkdir(parents=True)
        self.source = b'expression WarehousePath = "private" meta [IsParameterQuery=true]\r\n'
        self.parameter.write_bytes(self.source)
        sources = patch.object(export_public, "SOURCES", (PARAMETER,))
        sources.start()
        self.addCleanup(sources.stop)

    def test_stable_public_copy_and_unchanged_source(self):
        output = self.root / "first"
        repeat = self.root / "second"
        self.assertEqual(export_public.export(self.root, output), [PARAMETER])
        export_public.export(self.root, repeat)
        self.assertEqual(self.parameter.read_bytes(), self.source)
        self.assertEqual((output / PARAMETER).read_bytes(), self.source.replace(b"private", EXAMPLE.encode()))
        self.assertEqual((output / PARAMETER).read_bytes(), (repeat / PARAMETER).read_bytes())

    def test_existing_export_is_preserved(self):
        with self.assertRaises(FileExistsError):
            export_public.export(self.root, self.root)
        self.assertEqual(self.parameter.read_bytes(), self.source)

    def test_reject_unknown_or_duplicate_parameter(self):
        for content in (b"", self.source * 2):
            self.parameter.write_bytes(content)
            with self.assertRaisesRegex(ValueError, "exactly one"):
                export_public.public_files(self.root)

    def test_reject_private_parameter(self):
        with self.assertRaisesRegex(ValueError, "Public WarehousePath"):
            audit(PARAMETER, self.source)

    def test_reject_sensitive_text(self):
        for marker in ("X" + ":/private", "password" + "=example", "user" + "@example.invalid"):
            with self.assertRaisesRegex(ValueError, "review possible"):
                audit("notes.md", marker.encode())
