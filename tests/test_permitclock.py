import base64
import csv
import gzip
import hashlib
from io import BytesIO
import json
from pathlib import Path
import struct
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from scripts.analyze import analyze


class StudyTests(unittest.TestCase):
    def test_date_boundaries_and_denominator_reconcile(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive = root / "observations.csv.gz"
            with gzip.open(archive, "wt", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["permit_key", "source", "permit_type", "filed", "issued", "status"])
                writer.writerows([
                    ["a", "active", "Building", "2024-01-01", "2024-03-31", "Issued"],
                    ["a", "cleared", "Building", "2024-01-01", "2024-03-31", "Closed"],
                    ["b", "cleared", "Building", "2024-01-01", "2024-04-01", "Closed"],
                    ["c", "active", "Building", "2024-01-01", "", "Under Review"],
                    ["d", "cleared", "Building", "2024-01-01", "", "Cancelled"],
                    ["e", "active", "Building", "2024-01-01", "", "Inspection"],
                    ["f", "active", "Building", "2024-01-01", "2023-12-31", "Inspection"],
                    ["g", "active", "Building", "2024-08-01", "", "Under Review"],
                    ["", "active", "Building", "2024-01-01", "", "Under Review"],
                    ["h", "active", "Building", "2024-01-01", "", "Under Review"],
                    ["h", "cleared", "Plumbing", "2024-01-01", "", "Cancelled"],
                ])
            (root / "sources.json").write_text(json.dumps({
                "as_of": "2024-09-01", "artifact_sha256": hashlib.sha256(archive.read_bytes()).hexdigest()
            }))
            report = analyze(root, root / "output")
            audit = report["tables"]["audit"][0]
            totals = report["tables"]["totals"][0]
            self.assertEqual((totals["observed"], totals["within_90"], totals["after_90"], totals["unknown"]), (6, 1, 1, 2))
            self.assertEqual(totals["known_issued_by_90_pct"], 25.0)
            self.assertEqual((audit["duplicate_rows"], audit["missing_key_rows"], audit["identity_conflicts"], audit["immature"]), (2, 1, 1, 1))
            self.assertTrue((root / "output" / "index.html").is_file())

    def test_source_checksum_prevents_untracked_substitution(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "sources.json").write_text('{"artifact_sha256":"wrong"}')
            (root / "observations.csv.gz").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "checksum"):
                analyze(root, root / "output")

    def test_excel_package_contains_native_query_and_frozen_counts(self):
        root = Path(__file__).resolve().parents[1]
        expected = json.loads((root / "reports/report.json").read_text())["tables"]["cohorts"]
        with ZipFile(root / "reports/PermitClock.xlsx") as workbook:
            container = ET.fromstring(workbook.read("customXml/item1.xml"))
            raw = base64.b64decode(container.text)
            version, length = struct.unpack_from("<II", raw)
            self.assertEqual(version, 0)
            with ZipFile(BytesIO(raw[8:8 + length])) as package:
                source = package.read("Formulas/Section1.m").decode("utf-8-sig")
            self.assertEqual(source, (root / "power-query/native.pq").read_text())
            sheet_ns = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            bindings = ET.fromstring(workbook.read("xl/queryTables/queryTable1.xml"))
            self.assertEqual(bindings.get("connectionId"), "1")
            connection = ET.fromstring(workbook.read("xl/connections.xml")).find(".//x:dbPr", sheet_ns)
            self.assertIn("Location=CohortResults", connection.get("connection"))
            result = ET.fromstring(workbook.read("xl/worksheets/sheet2.xml"))
            cells = {cell.attrib["r"]: cell.findtext("x:v", namespaces=sheet_ns)
                     for cell in result.findall(".//x:c", sheet_ns)}
            for index, cohort in enumerate(expected, start=7):
                self.assertEqual(int(cells[f"D{index}"]), cohort["observed"])
                self.assertEqual(int(cells[f"K{index}"]), cohort["observed"] - cohort["unknown"])
                self.assertEqual(cells[f"O{index}"], "Yes")


if __name__ == "__main__":
    unittest.main()
