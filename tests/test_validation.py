"""Inject synthetic faults into disposable source-only fixtures."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import validate
import schemas
import generate


class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.root = Path(temporary.name)
        source = ROOT / "project"
        # Copy only the editable definition trees and public resources.
        for pattern in ("*.pbip", "*.Report/definition.pbir", "*.SemanticModel/definition.pbism",
                        "*/.platform", "*.Report/definition/**/*.json", "*.Report/StaticResources/**/*.json",
                        "*.Report/StaticResources/**/*.png", "*.SemanticModel/definition/**/*.tmdl"):
            for path in source.glob(pattern):
                target = cls.root / path.relative_to(ROOT)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
        cls.report = cls.root / "project/GleaminaryForecast.Report/definition"
        cls.model = cls.root / "project/GleaminaryForecast.SemanticModel/definition"
        cls.pages = cls.report / "pages"
        cls.home = cls.pages / "7206cac20e0cc31978dd"
        cls.measures = cls.model / "tables/_Measures.tmdl"
        with redirect_stdout(StringIO()):
            validate.validate(cls.root)

    def replace(self, path, content):
        self.assertTrue(path.resolve().is_relative_to(self.root.resolve()))
        self.addCleanup(path.write_bytes, path.read_bytes())
        if content is None:
            path.unlink()
        else:
            path.write_text(content, encoding="utf-8")

    def edit(self, path, change):
        obj = validate.read_json(path)
        change(obj)
        self.replace(path, json.dumps(obj))

    def visual(self, kind):
        return next(p for p in self.home.glob("visuals/*/visual.json")
                    if validate.read_json(p)["visual"]["visualType"] == kind)

    def fails(self, reason):
        with redirect_stdout(StringIO()), self.assertRaisesRegex((ValueError, OSError), reason):
            validate.validate(self.root)

    def test_saved_page_and_formatting_may_change(self):
        self.edit(self.pages / "pages.json", lambda x: x.update(activePageName=x["pageOrder"][-1]))
        path = self.visual("textbox")
        self.edit(path, lambda x: x["position"].update(z=999999))
        with redirect_stdout(StringIO()):
            validate.validate(self.root)

    def exceptions_model(self):
        page = self.pages / "3ccf2828033a5b05b6bc"
        return next(p for p in page.glob("visuals/*/visual.json")
                    if validate.roles(validate.read_json(p)["visual"]).get("Values") == [generate.MODEL])

    def test_missing_model_selection_flag(self):
        self.edit(self.exceptions_model(), lambda v: v["visual"]["objects"]["selection"][0]["properties"].clear())
        self.fails("strictSingleSelect")

    def test_disabled_model_selection_flag(self):
        def change(v):
            props = v["visual"]["objects"]["selection"][0]["properties"]
            props["strictSingleSelect"] = generate.prop(False)
        self.edit(self.exceptions_model(), change)
        self.fails("strictSingleSelect")

    def test_changed_model_default(self):
        def change(v):
            selection = v["visual"]["objects"]["general"][0]["properties"]["filter"]["filter"]
            selection["Where"][0]["Condition"]["In"]["Values"] = [[generate.literal("Last week")]]
        self.edit(self.exceptions_model(), change)
        self.fails("Unexpected model default")

    def test_template_model_slicers_are_deterministic(self):
        first = generate.generate()
        self.assertEqual(first, generate.generate())
        models = {p: v for p, v in first.items() if p.name == "visual.json" and
                  validate.roles(v["visual"]).get("Values") == [generate.MODEL]}
        self.assertEqual({p.parents[2].name for p in models}, set(validate.EXPECTED))
        for path, item in models.items():
            objects = item["visual"]["objects"]
            self.assertEqual(validate.literal(objects, "selection", "strictSingleSelect"), "true")
            self.assertEqual(objects["general"], validate.read_json(path)["visual"]["objects"]["general"])

    def test_json_syntax(self):
        self.replace(self.report / "report.json", '{"settings":')
        self.fails("report.json")

    def test_duplicate_json_key(self):
        self.replace(self.report / "report.json", '{"a":1,"a":2}')
        self.fails("Duplicate JSON key")

    def test_missing_required_file(self):
        self.replace(self.report / "version.json", None)
        self.fails("Missing required")

    def test_missing_visual_file(self):
        self.replace(self.visual("slicer"), None)
        self.fails("Missing visual.json")

    def test_report_link(self):
        self.edit(self.report.parent / "definition.pbir",
                  lambda x: x["datasetReference"]["byPath"].update(path="../Wrong"))
        self.fails("PBIR model link")

    def test_missing_resource(self):
        self.replace(next(self.report.parent.glob("StaticResources/**/*.png")), None)
        self.fails("invalid resource")

    def test_page_name(self):
        self.edit(self.home / "page.json", lambda x: x.update(displayName="Other"))
        self.fails("Unexpected page")

    def test_page_id(self):
        self.edit(self.pages / "pages.json", lambda x: x["pageOrder"].append("missing"))
        self.fails("page identifiers")

    def test_navigation(self):
        self.edit(self.pages / "pages.json", lambda x: x.update(activePageName="missing"))
        self.fails("activePageName")

    def test_missing_navigator(self):
        self.edit(self.visual("pageNavigator"), lambda x: x["visual"].update(visualType="textbox"))
        self.fails("Missing navigation")

    def test_duplicate_visual(self):
        other = self.pages / "62bd21606158a08a03c5"
        path = self.visual("textbox")
        duplicate = other / "visuals" / path.parent.name
        duplicate.mkdir()
        self.addCleanup(duplicate.rmdir)
        self.addCleanup((duplicate / path.name).unlink)
        shutil.copyfile(path, duplicate / path.name)
        self.fails("Duplicate or mismatched visual")

    def test_bad_interaction(self):
        self.edit(self.home / "page.json", lambda x: x["visualInteractions"][0].update(target="missing"))
        self.fails("Invalid visual interaction")

    def test_bad_reset_target(self):
        path = next((self.report / "bookmarks").glob("*.bookmark.json"))
        self.edit(path, lambda x: x["options"]["targetVisualNames"].append("missing"))
        self.fails("Unknown bookmark target")

    def test_bookmark_action(self):
        def change(x):
            props = x["visual"]["visualContainerObjects"]["visualLink"][0]["properties"]
            props["bookmark"]["expr"]["Literal"]["Value"] = "'missing'"
        self.edit(self.visual("actionButton"), change)
        self.fails("Unknown bookmark link")

    def test_canvas(self):
        self.edit(self.visual("cardVisual"), lambda x: x["position"].update(x=-2))
        self.fails("Off canvas")

    def test_unknown_column(self):
        def change(x):
            field = x["visual"]["query"]["queryState"]["Values"]["projections"][0]["field"]
            field["Column"]["Property"] = "Missing"
        self.edit(self.visual("slicer"), change)
        self.fails("Unknown binding")

    def test_unknown_measure(self):
        def change(x):
            field = x["visual"]["query"]["queryState"]["Data"]["projections"][0]["field"]
            field["Measure"]["Property"] = "Broken"
        self.edit(self.visual("cardVisual"), change)
        self.fails("Unknown binding")

    def test_broken_dax_dependency(self):
        text = self.measures.read_text(encoding="utf-8")
        self.replace(self.measures, text.replace("[Total Absolute Error]", "[Missing Measure]"))
        self.fails("Unknown DAX reference")

    def test_measure_count(self):
        self.replace(self.measures, self.measures.read_text(encoding="utf-8") + "\n\tmeasure Extra = 1\n")
        self.fails("Expected 30 measures")

    def test_missing_table(self):
        self.replace(self.model / "tables/DimStore.tmdl", None)
        self.fails("Missing or extra tables")

    def test_wrong_relationship(self):
        path = self.model / "relationships.tmdl"
        self.replace(path, path.read_text(encoding="utf-8").replace("DimModel.ModelKey", "DimStore.StoreKey"))
        self.fails("Unexpected relationship")

    def test_inactive_relationship(self):
        path = self.model / "relationships.tmdl"
        self.replace(path, path.read_text(encoding="utf-8") + "\n\tisActive: false\n")
        self.fails("Invalid isActive")

    def test_unrecognized_schema(self):
        with self.assertRaisesRegex(FileNotFoundError, "Missing pinned schema"):
            schemas.validate({Path("page.json"): {"$schema": schemas.PREFIX + "page/999.0.0/schema.json"}})

    def test_full_schema_checks(self):
        log = StringIO()
        with redirect_stdout(log):
            validate.validate(self.root, check_schemas=True)
        self.assertIn("compatibility only:", log.getvalue())
        self.assertIn("exact: pagesMetadata", log.getvalue())
