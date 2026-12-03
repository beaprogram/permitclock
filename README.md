# PermitClock

PermitClock is a reproducible study of how long observed Toronto building permit applications took to be issued. It uses both active and cleared exports, reconciles duplicates across sources, and keeps open, closed, and uncertain outcomes visible alongside issuance times.

**Finding.** Among observed New Houses applications with known outcomes, 90-day issuance fell from 63.45% in 2024 (552 of 870) to 54.91% in 2025 (481 of 876). Read the decision memo for the cohort counts, uncertainty bounds, and investigation priority. [Decision memo](reports/decision-memo.md)

## Run locally

With Python 3.12 and uv installed, run these commands from the repository root and open the generated dashboard in a browser.

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
uv run --locked python scripts/analyze.py
open build/index.html
```

The dashboard filters by application year and permit type, with reconciled denominators. The committed [CSV](reports/cohorts.csv) and [JSON](reports/report.json) contain the same study without a runtime.

## Excel or Power BI

Open [PermitClock.xlsx](reports/PermitClock.xlsx) in desktop Excel. The **Findings** tab compares the selected permit type across years. Open **Cohorts** for the outcome counts and bounds in the native query table. The workbook includes the frozen source rows and cached results so it opens without a source download.

To refresh the shipped snapshot, choose **Data > Refresh All** in Excel with Power Query. To use a new analysis, run the Python report builder and replace the rows in the **Snapshot** table with the rows from its `workbook-input.csv`. Paste below the table headers, expand or shrink the table to the new row count, and refresh. The workbook query recomputes the known denominator, both uncertainty bounds, and the outcome-count check. Add any new categories to the permit-type list on Snapshot if you need them in the selector.

[Excel input CSV](reports/workbook-input.csv) · [Embedded query source](power-query/native.pq)

For Power BI or a blank Power Query, create a text parameter called `ReportFolder` containing the absolute path to the output directory. Paste [cohorts.pq](power-query/cohorts.pq) into Advanced Editor and load the query.

## Scope and provenance

Contains information licensed under the Open Government Licence – Toronto.

The frozen sample uses original 2024–2025 applications from two December 2, 2026 source downloads. It retains pseudonymous record IDs, permit types, statuses, dates, and source labels. Files, row counts, and hashes are documented in [the source manifest](data/sources.json).

- `scripts/freeze.py` prepares a small, frozen, address-free study input from the municipal CSVs.
- `analysis.sql` reconciles identity, evaluates 90 days of follow-up, and assigns mutually exclusive outcomes.
- `scripts/analyze.py` verifies the snapshot checksum and reconciles source and cohort counts before writing the report.

The denominator is the included records observed in these exports. The cleared export has a bounded archive window, and conflicting identities are excluded. Outcome bounds account for classification uncertainty among observed records. The 90-day threshold is an analytical choice, and the observational study cannot establish a cause.

[City of Toronto active permits](https://open.toronto.ca/dataset/building-permits-active-permits/) · [Cleared permits](https://open.toronto.ca/dataset/building-permits-cleared-permits/) · [Open Government Licence Toronto](https://open.toronto.ca/open-data-licence/)
