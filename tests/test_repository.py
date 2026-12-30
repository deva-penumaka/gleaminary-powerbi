"""Public file policy and Microsoft schema bundle tests."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import repository
import schemas


class FilePolicyTests(unittest.TestCase):
    def test_artifacts_are_rejected(self):
        for name in ["archive.PBIX", "project/Foo/.pbi/cache.abf", "temp.ABF", ".env.prod",
                     ".venv/bin/python", "raw/train.parquet", "backups/x/report.json",
                     "x/.pbi/localSettings.json", "credentials.json", ".vscode/settings.json",
                     "scripts/__pycache__/test.pyc", "x/secret.pem", "file.sqlite",
                     "project/Example.SemanticModel/DAXQueries/Query 3.dax"]:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "local artifacts"):
                repository.check({name})

    def test_sources_are_allowed(self):
        for name in ["project/Report.pbip", "definition.pbir", "models/Table.tmdl", "scripts/verify.dax",
                     "project/F.SemanticModel/.pbi/editorSettings.json", "report/.platform", ".env.example",
                     "project/F.SemanticModel/DAXQueries/Query 1.dax", "themes/Brand.json", "assets/panel.png"]:
            with self.subTest(name=name):
                self.assertFalse(repository.forbidden(name))

    def test_forced_ignored_file_fails(self):
        with self.assertRaisesRegex(ValueError, "local artifacts"):
            repository.check({"new.file"}, {"new.file"})

    def test_schema_bundle(self):
        schemas.verify_bundle()

    def test_tampered_schema(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(schemas, "CACHE", Path(temp)):
            (Path(temp) / "SHA256SUMS").write_text("0  example.json")
            (Path(temp) / "example.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "checksum"):
                schemas.verify_bundle()
