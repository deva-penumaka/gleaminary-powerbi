# Microsoft schema sources

The twelve JSON files are byte-for-byte copies from two Microsoft repositories. Both repositories use the [MIT license](LICENSE).

| Files | Pinned source | Upstream license |
| --- | --- | --- |
| Eleven PBIR schemas and dependencies | [microsoft/json-schemas at 9466033](https://github.com/microsoft/json-schemas/tree/9466033818aa238128c918ea1082d5421a2d92d8/fabric/item/report/definition) | [License](https://github.com/microsoft/json-schemas/blob/9466033818aa238128c918ea1082d5421a2d92d8/LICENSE) |
| Desktop 2.161 theme catalog | [microsoft/powerbi-desktop-samples at 6f90467](https://github.com/microsoft/powerbi-desktop-samples/blob/6f90467ca56e9e9eee26d9413496ac3caafcc98e/Report%20Theme%20JSON%20Schema/reportThemeSchema-2.161.json) | [License](https://github.com/microsoft/powerbi-desktop-samples/blob/6f90467ca56e9e9eee26d9413496ac3caafcc98e/LICENSE) |

To recover each upstream PBIR path, replace the first two hyphens of its local file name with slashes. For example, `page-2.1.0-schema.json` maps to `page/2.1.0/schema.json`.

## What the checker verifies

[schemas.py](../../scripts/schemas.py) verifies [SHA256SUMS](SHA256SUMS) before resolving local references. It implements the draft-07 keywords used by this bundle. The theme catalog checks native visual property names and selected enumerations. These checks cannot validate every visual property value or runtime behavior.

| PBIR definition | Saved | Checked against |
| --- | --- | --- |
| Pages, bookmarks and version metadata | 1.1.0, 1.0.0, 1.0.0 | Same versions |
| Report | 3.5.0 | 3.3.0 |
| Page | 2.2.0 | 2.1.0 |
| Visual container | 2.16.0 | 2.13.0 |
| Bookmark | 2.3.0 | 2.1.0 |

The last four exact files returned HTTP 404 from Microsoft and were absent at the pinned revision. Compatibility checks substitute the older schema URI in memory. The older report schema also lacks `linguisticSchemaSyncVersion`. The checker explicitly reports and omits that field in the comparison copy. Source files remain intact.

For upgrades, verify upstream licenses, review the new schemas and transitive references, pin the source commits, replace the unmodified JSON, update hashes and remove obsolete compatibility mappings. Update tests for newly supported keywords and run the complete suite. Unknown versions fail closed.
