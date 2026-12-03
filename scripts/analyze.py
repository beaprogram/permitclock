"""Build auditable cohort tables and a self-contained local report."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]

AGGREGATE = """
SELECT {group_columns}
    count(*) AS observed,
    count(*) FILTER (WHERE outcome = 'within_90') AS within_90,
    count(*) FILTER (WHERE outcome = 'after_90') AS after_90,
    count(*) FILTER (WHERE outcome = 'closed_without_issue') AS closed_without_issue,
    count(*) FILTER (WHERE outcome = 'open_without_issue') AS open_without_issue,
    count(*) FILTER (WHERE outcome = 'unknown') AS unknown,
    round(
        100.0 * count(*) FILTER (WHERE outcome = 'within_90') /
        nullif(count(*) FILTER (WHERE outcome <> 'unknown'), 0), 2
    ) AS known_issued_by_90_pct,
    round(100.0 * count(*) FILTER (WHERE outcome = 'within_90') / count(*), 2) AS observed_min_pct,
    round(100.0 * count(*) FILTER (WHERE outcome IN ('within_90', 'unknown')) / count(*), 2) AS observed_max_pct,
    round(median(date_diff('day', filed_date, issued_date))
          FILTER (WHERE outcome IN ('within_90', 'after_90')), 1) AS median_issued_days
FROM applications
WHERE outcome NOT IN ('immature', 'identity_conflict')
"""


def rows(connection, query):
    result = connection.execute(query)
    cols = [column[0] for column in result.description]
    return [dict(zip(cols, record)) for record in result.fetchall()]


def analyze(data: Path, out: Path):
    metadata = json.loads((data / "sources.json").read_text())
    archive = data / "observations.csv.gz"
    if hashlib.sha256(archive.read_bytes()).hexdigest() != metadata["artifact_sha256"]:
        raise ValueError("Dataset checksum differs from the source manifest")
    with duckdb.connect() as db:
        db.read_csv(str(archive), all_varchar=True, header=True).create_view("observations")
        db.execute("CREATE TEMP TABLE study(study_as_of DATE)")
        db.execute("INSERT INTO study VALUES (?)", [metadata["as_of"]])
        db.execute((ROOT / "analysis.sql").read_text())
        totals = rows(db, AGGREGATE.format(group_columns=""))[0]
        group = "year(filed_date) AS cohort_year, permit_type, "
        cohort = rows(db, AGGREGATE.format(group_columns=group)
                      + "GROUP BY year(filed_date), permit_type ORDER BY cohort_year, observed DESC, permit_type")
        outcomes = rows(db, "SELECT outcome, count(*) AS records FROM applications GROUP BY outcome ORDER BY outcome")
        walkthrough = rows(db, """
            SELECT permit_key, year(filed_date) AS cohort_year, cast(filed_date AS VARCHAR) AS filed,
                   cast(issued_date AS VARCHAR) AS issued,
                   CASE WHEN outcome IN ('within_90','after_90') THEN date_diff('day', filed_date, issued_date) END
                     AS days_among_issued, outcome, source_rows, sources
            FROM applications
            WHERE permit_type='Fire/Security Upgrade'
              AND outcome NOT IN ('immature','identity_conflict')
            ORDER BY cohort_year, filed_date, permit_key
        """)
        audit = rows(db, """
            SELECT (SELECT count(*) FROM normalized) AS source_rows,
                   (SELECT count(*) FROM normalized WHERE coalesce(permit_key, '') = '') AS missing_key_rows,
                   count(*) AS applications, sum(source_rows-1) AS duplicate_rows,
                   count(*) FILTER (WHERE sources > 1) AS matched_across_sources,
                   count(*) FILTER (WHERE outcome = 'identity_conflict') AS identity_conflicts,
                   count(*) FILTER (WHERE outcome = 'immature') AS immature
            FROM applications
        """)[0]
    assert audit["source_rows"] == audit["missing_key_rows"] + audit["applications"] + audit["duplicate_rows"]
    assert audit["applications"] == totals["observed"] + audit["identity_conflicts"] + audit["immature"]
    for report_row in [totals, *cohort]:
        assert report_row["observed"] == sum(report_row[key] for key in
            ("within_90", "after_90", "open_without_issue", "closed_without_issue", "unknown"))
    out.mkdir(parents=True, exist_ok=True)
    model = {"format": 1, "as_of": metadata["as_of"],
             "tables": {"cohorts": cohort, "totals": [totals], "audit": [audit], "outcomes": outcomes}}
    (out / "report.json").write_text(json.dumps(model, indent=2) + "\n")
    with (out / "cohorts.csv").open("w", newline="") as stream:
        export = csv.DictWriter(stream, fieldnames=list(cohort[0]), lineterminator="\n")
        export.writeheader()
        export.writerows(cohort)
    with (out / "workbook-input.csv").open("w", newline="") as stream:
        export = csv.writer(stream, lineterminator="\n")
        export.writerow(["Year", "Permit type", "Observed", "By day 90", "After day 90", "Closed unissued",
                         "Open unissued", "Uncertain", "Median days"])
        for group in cohort:
            export.writerow(group[key] for key in ("cohort_year", "permit_type", "observed", "within_90", "after_90",
                "closed_without_issue", "open_without_issue", "unknown", "median_issued_days"))
    if walkthrough:
        with (out / "fire-security-walkthrough.csv").open("w", newline="") as stream:
            export = csv.DictWriter(stream, fieldnames=list(walkthrough[0]), lineterminator="\n")
            export.writeheader()
            export.writerows(walkthrough)
    html = (ROOT / "scripts" / "dashboard.html").read_text()
    (out / "index.html").write_text(html.replace("__REPORT__", json.dumps(model).replace("<", "\\u003c")))
    return model


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--out", type=Path, default=ROOT / "build")
    options = parser.parse_args()
    report = analyze(options.data, options.out)
    print(json.dumps({"totals": report["tables"]["totals"], "audit": report["tables"]["audit"]}, indent=2))
