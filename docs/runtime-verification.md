# Runtime verification

## Evidence and scope

The project owner reported successful rendering, filtering, reset behavior and benchmark verification in Power BI Desktop 2.161.851.0 before repository hardening. That acceptance predates the explicit Exceptions single-select setting and the public warehouse example. The checks on those changes were structural. No Desktop session or DAX query was run during hardening.

| Evidence | What it supports |
| --- | --- |
| Owner's Desktop acceptance | Rendering and interactive behavior, plus the supplied numerical benchmarks below |
| Independent Python calculation | Pooled metrics, horizon groups, affected observation counts and daily exceptions reconstructed from published aggregates |
| Automated source checks | File integrity, schema compatibility, declared bindings, model structure, references and canvas rectangles |
| Desktop retest required after relevant changes | Effective slicer modes, bookmark behavior, chart colors, text fit, drill-down, refresh, DAX execution and data-dependent performance |

## Reference population and results

Use Gradient boosting, no city, product or store restrictions and the full May 29–July 2, 2024 evaluation period unless specified. Reset the current page first. Stockouts is the saved active page.

| Measure | Reference | Evidence |
| --- | ---: | --- |
| Store–product combinations | 50,000 | Supplied |
| Historical sales observations | 4,850,000 | Supplied, consistent with 97 × 50,000 |
| Forecast records | 7,000,000 | Supplied, consistent with four model populations |
| Observations per model | 1,750,000 | Supplied and reconciled |
| Gradient boosting WAPE | 35.548% | Supplied and reconciled |
| Four-week average WAPE | 39.007% | Supplied and reconciled |
| Relative WAPE reduction | 8.87% | Supplied and reconciled |
| WAPE improvement | 3.459 percentage points | Supplied and reconciled |
| Affected observations | 720,716 | Reconciled against the supplied reference |
| Stockout rate | 41.18% | Supplied and reconciled |
| Total stockout hours | 4,984,995 | Supplied only |
| Average hours per affected observation | 6.92 | Supplied, consistent with 4,984,995 ÷ 720,716 |

## Independent arithmetic

From this repository with the upstream checkout beside it, run the optional command below. This input is outside the Power BI repository and CI.

```console
python -B scripts/reconcile.py ../gleaminary-demand-forecasting/output/forecast.csv
```

The [420 published aggregate rows](https://github.com/deva-penumaka/gleaminary-demand-forecasting/blob/main/output/forecast.csv) cover 35 dates, three outage groups and four models. The calculation sums individual absolute errors carried by the aggregates and divides by summed actuals per model. It calculates differences before rounding. Pooled gradient boosting bias is −1.045% at three decimals and −1.04% at the card's two decimals. The affected count is 159,244 observations in the 1–3 hour class plus 561,472 in the 4+ hour class. These groups cannot recover exact hours, product ranks or store ranks. No raw data were reprocessed and no models were retrained.

Each horizon contains 250,000 observations. Wednesday through Tuesday WAPE was 36.949%, 35.162%, 34.737%, 33.614%, 34.240%, 37.240% and 37.661%, respectively. A fixed Wednesday origin confounds horizon with weekday.

## Repeat the Desktop checks

1. Follow [the setup guide](../README.md#reproduce-the-report). Ctrl+click each navigator entry in edit mode. Change filters and Ctrl+click **Reset filters**. Check that the current page remains active, Gradient boosting returns and the other slicers clear.
2. On Overview, select the June 19 evaluation week. Verify the KPIs respond while the two charts retain five weeks. Check that both WAPE lines share a scale and that signed bias bars use zero as the reference.
3. On Performance, change models. Check that both comparisons retain four methods and that the horizon chart covers days 1–7. On Stockouts, check the counts above and slice by store and product.
4. On Stores & products, verify the original benchmark examples of Product 4 at error rank 1 with 99.04% WAPE and Store 263 at error rank 1 with 31.81% WAPE. Check ranking changes after city or category selection. These remain supplied reference examples.
5. On Exceptions, select June 19–25. Independent aggregation reproduces the supplied −9.598% bias, four high-priority days, one review day, two routine days, 9,985.88 largest daily underforecast and 1,689.35 largest daily overforecast. Verify colors and daily detail against [verify.dax](../scripts/verify.dax) in an unsaved DAX query tab.
6. On Exceptions, switch from Gradient boosting to another model. Try Ctrl+selecting a second model and clearing the selection. Confirm exactly one model stays selected. Ctrl+click **Reset filters** and verify Gradient boosting returns, the week clears and the page stays active. All five model slicers now explicitly set `strictSingleSelect` to true.
7. In a disposable copy of the public export, set **WarehousePath** as described in the setup guide and refresh. Confirm that the Overview numbers match the reference. Keep the release folder free of local settings and data after the test.

A standard hosted Linux runner cannot run Power BI Desktop or exercise this local import model. Record the Desktop version, input revision, page, filter state, expected and observed values, tester and date when updating acceptance evidence.
