# Public source inventory

The report has 93 native visual containers, five reset bookmarks and five pages. Desktop saved Stockouts as the active page. Page identity and navigation references are validated independently of the last page viewed.

## Intended files

| Path | Contents |
| --- | --- |
| `project/` | 132 files including the PBIP, PBIR, PBISM, both `.platform` files, 107 report definition JSON files, registered resources, 13 TMDL files, diagram, shared editor settings, original store-ranking DAX and project ignore rules |
| `assets/`, `themes/`, `references/` | Canvas, Gleaminary theme and design reference. The reference illustrates the design direction and is not a Desktop capture. |
| `scripts/` | Public exporter, backup, generator, model checks, artifact audit, schema checker, structural validator, optional numerical reconciliation and DAX checks |
| `tests/` | Standard-library regression tests using temporary source fixtures |
| `vendor/microsoft/` | [Pinned Microsoft JSON definitions and license](../vendor/microsoft/README.md) |
| Root, `docs/` and `.github/` | MIT license, Git settings, usage and engineering guides, verification record and CI workflow |

The root ignore rules retain the semantic model's shared `.pbi/editorSettings.json`, which Microsoft [documents as portable](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-dataset). Local settings, imported caches, unapplied changes and query editor state stay excluded. So do PBIX/ABF binaries, raw datasets, warehouse outputs, backups, environments, Python caches, local credentials and machine-specific editor files.

The model's `DAXQueries` directory contains three local scratch tabs. The ignore rules name them individually. Query 2 is empty, Query 3 contains machine-specific PowerShell pasted into a query tab, and Query 4 duplicates `scripts/verify.dax`. Query 1 remains shareable. Revisit these exclusions if the tabs are repurposed.

## Prepare a release

Keep your local refresh path in the working project. Close Desktop after saving. Run from the working root using Python 3.12.

```powershell
python -B scripts/export_public.py
Get-Content .\publication\gleaminary-powerbi.txt
Set-Location .\publication\gleaminary-powerbi
python -B scripts/repository.py
python -m compileall -q scripts tests
python -B -m unittest discover -s tests -v
python -B scripts/validate.py --schemas
```

The [exporter](../scripts/export_public.py) selects source files from an explicit list of locations, checks their names and scans text for common sensitive values. It replaces only the quoted `WarehousePath` value in the exported `definition/expressions.tmdl` with the example `C:\Data\Gleaminary\powerbi`. The original parameter, DAX and relationships stay intact. Refresh a separate test copy using [the Desktop steps](../README.md#2-connect-desktop).

Only the folder `publication/gleaminary-powerbi` is a release candidate. Its sibling text file lists every exported file in sorted order. Review that inventory and the source before sharing. The exporter never merges into an existing directory. To prepare another release, pass a fresh folder name, for example `python -B scripts/export_public.py release-02`, and use its matching directory and inventory. Review the export list if new assets or queries are added.

Preserve Fabric logical IDs, TMDL lineage tags and the relative PBIR model link. Automated scans cannot identify every possible secret. Keep the [original project license](../LICENSE), [Microsoft notices](../vendor/microsoft/README.md) and [data attribution](../README.md#interpretation-and-attribution) together.

## Continuous integration

The [workflow](../.github/workflows/ci.yml) uses Ubuntu 24.04, Python 3.12, read-only contents access, no persisted checkout credentials and a ten-minute timeout. The two official actions are pinned by commit. Pull requests targeting `main`, pushes to `main` and manual dispatch run the same checks.

1. `python -B scripts/repository.py` checks tracked filenames, including forced additions that match ignore rules, scans their working copies and requires the public warehouse example. With no Git index, run it on a clean export. A private working directory intentionally fails this release check.
2. `python -m compileall -q scripts tests` checks syntax.
3. `python -B -m unittest discover -s tests -v` injects synthetic faults only inside temporary directories.
4. `python -B scripts/validate.py --schemas` checks saved report and model definitions, links, navigation, bookmarks, geometry, analytical constraints and offline schemas. The TMDL and DAX checks recognize this project's declaration and reference conventions. They are not a language compiler.

Use `python -B scripts/validate.py` for a quick structural pass. Validation does not require byte-for-byte equality with the original generator. Current template differences are expected after a Desktop save. See [runtime verification](runtime-verification.md) for checks that need Windows and loaded data.
