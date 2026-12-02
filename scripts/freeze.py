"""Freeze the 2024–2025 cohort extracts from the city's public CSV exports."""
import argparse
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path

URLS = {
    "active": "https://ckan0.cf.opendata.inter.prod-toronto.ca/datastore/dump/6d0229af-bc54-46de-9c2b-26759b01dd05",
    "cleared": "https://ckan0.cf.opendata.inter.prod-toronto.ca/datastore/dump/a96c0ba4-3026-402b-b09d-5b1268b8f810",
}
FIELDS = ("permit_key", "source", "permit_type", "filed", "issued", "status")


def freeze(raw_directory: Path, output: Path, as_of: str):
    source_stats = {}
    temporary = output / "observations.csv.gz"
    output.mkdir(parents=True, exist_ok=True)
    with temporary.open("wb") as stream, gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0) as packed:
        with io.TextIOWrapper(packed, encoding="utf-8", newline="") as dest:
            writer = csv.writer(dest, lineterminator="\n")
            writer.writerow(FIELDS)
            for source, url in URLS.items():
                raw = raw_directory / f"{source}.csv"
                with raw.open("rb") as binary:
                    digest = hashlib.file_digest(binary, "sha256").hexdigest()
                seen = kept = 0
                with raw.open(encoding="utf-8-sig", newline="") as inp:
                    for row in csv.DictReader(inp):
                        seen += 1
                        filed = row["APPLICATION_DATE"].strip()
                        revision = row["REVISION_NUM"].strip()
                        if not filed.startswith(("2024-", "2025-")) or not revision or revision.strip("0"):
                            continue
                        identifier = row["PERMIT_NUM"].strip()
                        key = hashlib.sha256(("PermitClock Cohort:" + identifier).encode()).hexdigest() if identifier else ""
                        writer.writerow([key, source, row["PERMIT_TYPE"].strip(), filed,
                                         row["ISSUED_DATE"].strip(), row["STATUS"].strip()])
                        kept += 1
                source_stats[source] = {"url": url, "raw_sha256": digest, "raw_rows": seen, "selected_rows": kept}
    (output / "sources.json").write_text(json.dumps({
        "as_of": as_of, "cohort_years": [2024, 2025], "sources": source_stats,
        "artifact_sha256": hashlib.sha256(temporary.read_bytes()).hexdigest(),
    }, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("--output", type=Path, default=Path("data"))
    parser.add_argument("--as-of", required=True)
    options = parser.parse_args()
    freeze(options.raw, options.output, options.as_of)
