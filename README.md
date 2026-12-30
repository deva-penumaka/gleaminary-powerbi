# Gleaminary | Fresh retail demand forecasting

How accurately can a planner forecast the next seven days of sales when products spend part of the day out of stock? This five-page Power BI report compares four forecasting methods across **50,000 store–product combinations** and lets planners trace errors to individual dates, products, stores and availability groups.

Gradient boosting achieved **35.548% weighted absolute percentage error (WAPE)** against **39.007%** for the four-week weekday average. That is a **3.459 percentage point improvement** and an **8.87% relative reduction** in this historical backtest.

[Portfolio](https://gleaminary.com/projects/demand-forecasting) · [Forecasting pipeline](https://github.com/deva-penumaka/gleaminary-demand-forecasting) · [Desktop verification](docs/runtime-verification.md) · [Repository guide](docs/repository.md)

## Planning questions

| Report page | What to investigate |
| --- | --- |
| Overview | Compare weekly WAPE and signed bias with the selected week's KPIs. The trend charts retain the five-week context. |
| Performance | Compare all four models, evaluate the benchmark and inspect lead times from one to seven days. |
| Stockouts | Compare recorded availability, outage hours and error rates by store or product. |
| Stores & products | Rank absolute error alongside bias, WAPE and stockout hours. Drill into cities and product categories. |
| Exceptions | Inspect daily signed errors. The demonstration rules flag absolute bias of at least 10% as high priority, 5% to under 10% for review, and below 5% as routine. |

## Historical backtest

The historical panel spans March 28 to July 2, 2024. Each Wednesday from May 29 through June 26, the [upstream pipeline](https://github.com/deva-penumaka/gleaminary-demand-forecasting/blob/main/build.py) uses the previous 28 completed days to forecast Wednesday through Tuesday.

Three baselines repeat last week's sales, average four matching weekdays or average matching in-stock weekdays. The fourth method uses histogram gradient boosting with sales, availability and calendar features. It was fitted once on **10,000 sampled series** across four May training weeks. Each subsequent origin refreshed the inputs while keeping the fitted parameters fixed. **Evaluation covered all 50,000 series** across five weeks, yielding **1,750,000 evaluated observations per model**. Realized availability groups are assigned after prediction.

WAPE divides the sum of individual absolute errors by total recorded sales. Signed bias divides the sum of forecast minus recorded sales by the same denominator. Negative bias indicates underforecasting. The report pools errors before division so large and small sales days contribute according to volume.

### Availability and forecast horizon

During evaluation, **720,716 observations** had a recorded outage, a **41.18% stockout rate**. The **4,984,995 recorded stockout hours** average **6.92 hours per affected observation**. A sales decline on an outage day deserves an availability check before a planner reduces an order.

| Horizon | 1 · Wed | 2 · Thu | 3 · Fri | 4 · Sat | 5 · Sun | 6 · Mon | 7 · Tue |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Gradient boosting WAPE | 36.949% | 35.162% | 34.737% | 33.614% | 34.240% | 37.240% | 37.661% |

Error was lowest on day 4 and highest on day 7. Every origin was a Wednesday, so each horizon always falls on the same weekday. Isolating a lead-time effect would require forecasts issued on different weekdays. [Calculation and evidence](docs/runtime-verification.md)

## Architecture

```mermaid
flowchart LR
  A[FreshRetailNet-50K] --> B[Python backtest]
  B --> C[Validated Parquet warehouse]
  C --> D[Power Query import]
  D --> E[TMDL semantic model]
  E --> F[30 DAX measures]
  F --> G[PBIR report]
  H[PBIP project] --> G
  G -. relative model link .-> E
  I[Python checks in GitHub Actions] -. validates .-> G
  I -. validates .-> E
```

The [PBIP project](project/GleaminaryForecast.pbip) opens the editable report and its local model together. The [enhanced PBIR definition](project/GleaminaryForecast.Report/definition) stores pages, visuals and bookmarks in separate JSON files. [TMDL](project/GleaminaryForecast.SemanticModel/definition) describes the imported tables, Power Query partitions, relationships and DAX.

| Table | Grain | Purpose |
| --- | --- | --- |
| FactSales | One store, product and day | 4,850,000 historical sales observations, availability and activity |
| FactForecast | One store, product, target day and model | 7,000,000 forecast records with paired actuals, errors and horizon |
| DimDate | One calendar date | Evaluation flags and Wednesday forecast weeks |
| DimStore | One store | Anonymized store and city |
| DimProduct | One product | Product label and three category levels |
| DimAvailability | One realized availability class | No recorded outage, 1–3 hours or 4+ hours |
| DimModel | One forecasting method | Four methods and the benchmark flag |
| _Measures | Disconnected measure host | 30 explicit measures in seven folders |

Nine active, single-direction relationships carry filters from dimensions to facts. Date, store, product and availability filter both facts. Model filters only forecasts. The facts have no direct relationship. Each forecast actual is repeated for four models, so paired sales and error measures require a single model. Comparison rows supply that context individually. The baseline measure selects the four-week average independently.

The [measure definitions](project/GleaminaryForecast.SemanticModel/definition/tables/_Measures.tmdl) cover sales, forecast performance, forecast errors, benchmarking, stockout intelligence, planning exceptions and rankings.

## Reproduce the report

### 1. Generate the warehouse

In a separate working directory, use Python 3.12 and PowerShell. The upstream pipeline needs internet access for dependencies and the first data download. The report's own tests need only Python's standard library.

```powershell
git clone https://github.com/deva-penumaka/gleaminary-demand-forecasting.git
Set-Location gleaminary-demand-forecasting
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe build.py
.\.venv\Scripts\python.exe -m warehouse.build_warehouse
```

Follow the [upstream warehouse guide](https://github.com/deva-penumaka/gleaminary-demand-forecasting/blob/main/docs/power-bi-model.md). Confirm a successful build, a current `manifest.json` and a passing `quality-report.json` in `output/powerbi`. Expect one Parquet file per fact and dimension, named after the table. Record the upstream revision for repeat runs.

### 2. Connect Desktop

The public project uses **`C:\Data\Gleaminary\powerbi`** as an example only. A fresh checkout contains no imported data. Set the existing text parameter to the directory that directly contains the seven Parquet files.

1. On Windows, open `project/GleaminaryForecast.pbip` in Power BI Desktop. The reference version is **2.161.851.0**. If the example path is unavailable, dismiss the refresh error and set the parameter before retrying.
2. Choose **Home → Transform data** to open Power Query Editor. On its **Home** ribbon, choose **Manage Parameters → Manage Parameters**.
3. Select **WarehousePath**. In **Current Value**, replace the example with the absolute path to your forecasting checkout's `output\powerbi` folder. Omit quotes, file names and the trailing backslash. Keep the type **Text** and the parameter required.
4. Choose **OK → Close & Apply**. In Desktop, choose **Home → Refresh**. Confirm all seven imports complete, then save your local working copy. After upstream changes, rebuild the warehouse before refreshing.
5. Ctrl+click the native navigator and **Reset filters** in Desktop edit mode. Check Gradient boosting, all five weeks and the [acceptance results](docs/runtime-verification.md). Use [verify.dax](scripts/verify.dax) in a temporary DAX query tab.

Saving the project writes the parameter into `expressions.tmdl`. For publication, run `python -B scripts/export_public.py` from the working root. Share only the [sanitized copy](docs/repository.md#prepare-a-release) under `publication/`. The exporter leaves the working refresh configuration intact.

## BI as code and CI

Run from this repository's root with Python 3.12. No installation, warehouse or Desktop session is needed.

```console
python -m compileall -q scripts tests
python -B -m unittest discover -s tests -v
python -B scripts/validate.py --schemas
```

[GitHub Actions](.github/workflows/ci.yml) runs these checks plus a tracked-file audit on pull requests to `main`, pushes to `main` and manual dispatch. Temporary fixtures exercise invalid JSON, model references, relationships, bookmarks, navigation and geometry. The [pinned Microsoft schemas](vendor/microsoft/README.md) support offline checks. Four definition types require older compatibility schemas.

[generate.py](scripts/generate.py) contains the original reusable visual templates. Desktop's accepted files are authoritative. Running the generator without arguments previews differences. Its write mode stops on schema mismatches. CI never regenerates the report. See [AGENTS.md](AGENTS.md) for recovery and contribution procedures.

## Interpretation and attribution

This is a historical evaluation of normalized recorded sales. Outages can censor observed sales. The data cannot establish unconstrained demand, recoverable revenue, inventory savings or causal impact. The five weeks provide limited evidence about seasonality and future performance.

[FreshRetailNet-50K](https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K) by Yangyang Wang et al. (2025), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Research paper](https://arxiv.org/abs/2505.16319). Gleaminary derived forecasts, warehouse tables, measures and visual analysis from the dataset. No endorsement is implied.

Related work includes the [forecasting repository](https://github.com/deva-penumaka/gleaminary-demand-forecasting) and [Gleaminary website](https://github.com/deva-penumaka/gleaminary-web).

## Licensing

- Original project code and report definitions are licensed under the [MIT License](LICENSE), copyright © 2026 Deva Penumaka.
- FreshRetailNet-50K and the derived data presented here are covered by [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Retain the dataset attribution and identify changes when reusing these data. The source distribution excludes raw files, imported datasets and caches.
- Microsoft schema files retain their [separate MIT notice](vendor/microsoft/LICENSE) and [upstream provenance](vendor/microsoft/README.md). The Desktop-generated Fluent2 base theme remains a Microsoft resource in the PBIR project. The project's MIT grant covers original work only.
