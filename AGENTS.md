# Working on Gleaminary Power BI

## Architecture and boundaries

- Start with `project/GleaminaryForecast.pbip`. The report uses enhanced PBIR under `project/GleaminaryForecast.Report/definition`. Its relative model link resolves to `GleaminaryForecast.SemanticModel`. The TMDL model contains five dimensions, two facts, nine relationships and a disconnected host for 30 measures.
- Treat the Desktop-accepted files as authoritative. Power BI Desktop 2.161.851.0 is the verified version. Review any newer Desktop save as a potential schema migration.
- Keep model changes separate from presentation work. Obtain explicit authorization before changing DAX, Power Query, source connections, `WarehousePath`, relationships or model metadata. Keep actuals and errors in single-model context. Preserve the Wednesday evaluation calendar and recorded-sales interpretation.
- Keep changes local to this repository. Do not read caches, private settings, credentials, imported data or PBIX contents during source work. Do not copy them into fixtures, logs, screenshots or backups. Keep data generation in the upstream project.

## Editing and recovery

1. Read the relevant definitions and inspect the working tree. Close Desktop before external edits. Confirm there are no unsaved edits. Run `python -B scripts/backup.py` before report changes and record the timestamped path. This snapshot covers the report and static resources. It only records hashes for the model. For separately authorized model work, preserve the editable model definitions separately before editing.
2. Preserve the existing page IDs, visual references, schemas, resource registrations and native navigator behavior. Check bookmark targets and interactions when replacing a visual. Never copy a schema version from an unrelated example. Follow [the schema guide](vendor/microsoft/README.md) for upgrades.
3. Prefer small, reviewable UTF-8 changes. Keep Python maintenance tools under `scripts/` and tests under `tests/`. Prefer the standard library. Obtain approval before installing dependencies.
4. `python -B scripts/generate.py` is a preview of the original templates. The accepted Desktop save differs, including bookmark 2.3.0. Do not bypass the schema guard or use regeneration as formatting cleanup. Align templates with the intended Desktop behavior and review a disposable copy before any authorized write.
5. To recover, close Desktop, preserve the current report in a separate recovery folder and restore the snapshot's complete `definition/` and `StaticResources/` trees plus `definition.pbir` and `.platform`. Avoid merging stale visual folders. Leave local state and the semantic model in place. Validate and reopen the PBIP.

## Acceptance and Git workflow

- Run `python -m compileall -q scripts tests`, `python -B -m unittest discover -s tests -v` and `python -B scripts/validate.py --schemas`. In an initialized checkout, also run `python -B scripts/repository.py` to inspect the index. Add negative cases using temporary fixtures. Never corrupt a working report to demonstrate a test.
- Review any structural warning. Keep exact and compatibility schema checks distinct. Recheck visuals, slicers, buttons, DAX and numerical results in Desktop after report or model changes. Record who performed the checks in [runtime verification](docs/runtime-verification.md). Never infer rendering from JSON validation.
- Review the proposed file inventory, local paths, attribution and diff before sharing. Use focused branches and Conventional Commits. Keep generated data and local settings ignored. Never force-add excluded files.
- For a release, follow [the export procedure](docs/repository.md#prepare-a-release). Only the generated source copy has a neutral warehouse default. Check its inventory, run the full suite there, and preserve the separate Microsoft license and CC BY 4.0 attribution. Never publish the local working tree.
- Obtain explicit authorization before initializing Git, staging, committing, pushing, merging, publishing or deploying. Permission for a local edit does not authorize any of these actions.
