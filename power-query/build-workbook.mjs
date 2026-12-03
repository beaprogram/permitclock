import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { Workbook, SpreadsheetFile } from "@oai/artifact-tool";

const [reportPath, outputPath] = process.argv.slice(2);
if (!reportPath || !outputPath) {
  throw new Error("Usage: node power-query/build-workbook.mjs reports/report.json build/base.xlsx");
}

const report = JSON.parse(await readFile(reportPath, "utf8"));
const rows = report.tables.cohorts;
if (!rows.length || rows.length > 990) throw new Error("Expected 1–990 cohort rows");
const dataKeys = ["cohort_year", "permit_type", "observed", "within_90", "after_90",
  "closed_without_issue", "open_without_issue", "unknown", "median_issued_days"];
const dataLabels = ["Year", "Permit type", "Observed", "By day 90", "After day 90",
  "Closed unissued", "Open unissued", "Uncertain", "Median days"];
const outputLabels = [...dataLabels, "Known outcomes", "Known 90-day share",
  "Minimum share", "Maximum share", "Counts agree"];
const sourceRows = rows.map(row => dataKeys.map(key => row[key]));
const resultRows = rows.map((row, index) => {
  const known = row.observed - row.unknown;
  return [...sourceRows[index], known, known ? row.within_90 / known : null,
    row.within_90 / row.observed, (row.within_90 + row.unknown) / row.observed,
    row.observed === row.within_90 + row.after_90 + row.closed_without_issue +
      row.open_without_issue + row.unknown ? "Yes" : "No"];
});

const wb = Workbook.create();
const findings = wb.worksheets.add("Findings");
const cohorts = wb.worksheets.add("Cohorts");
const snapshot = wb.worksheets.add("Snapshot");
const fontFamily = "Helvetica Neue";
const ink = "#233B50";
const pale = "#D9E8F0";
const font = { name: fontFamily, size: 10, color: "#182631" };

function title(sheet, text, endColumn, lastRow) {
  sheet.showGridLines = false;
  sheet.getRange(`A1:${endColumn}${lastRow}`).format.font = font;
  sheet.getRange(`A1:${endColumn}${lastRow}`).format.verticalAlignment = "center";
  sheet.getRange("A:A").format.columnWidth = 2.83203125;
  sheet.getRange("B2").values = [[text]];
  sheet.getRange("B2").format.font = { ...font, size: 14, bold: true, color: ink };
  sheet.getRange("B2").format.rowHeight = 23;
  sheet.getRange(`B2:${endColumn}2`).format.borders = {
    bottom: { style: "thin", color: "#96B5C7" },
  };
  sheet.getRange("B3").values = [[sheet.name]];
  sheet.getRange("B3").format.font = { ...font, color: "#526877" };
}

function header(range) {
  range.format.fill = "#F2F2F2";
  range.format.font = { ...font, bold: true, color: ink };
  range.format.horizontalAlignment = "center";
  range.format.rowHeight = 14;
}

function table(sheet, labels, values, right, name) {
  const last = values.length + 6;
  sheet.getRange(`B6:${right}${last}`).values = [labels, ...values];
  const native = sheet.tables.add(`B6:${right}${last}`, true, name);
  native.showBandedRows = true;
  native.style = "TableStyleLight9";
  sheet.getRange(`B7:${right}${last}`).format.rowHeight = 14;
  header(sheet.getRange(`B6:${right}6`));
  sheet.getRange("B:B").format.columnWidth = 10;
  sheet.getRange("C:C").format.columnWidth = 36;
  sheet.getRange(`D:${right}`).format.columnWidth = 18;
  sheet.getRange(`D7:I${last}`).setNumberFormat("#,##0");
  sheet.getRange(`D7:${right}${last}`).format.horizontalAlignment = "right";
  sheet.getRange(`J7:J${last}`).setNumberFormat("#,##0.0");
  sheet.freezePanes.freezeRows(6);
  return last;
}

title(findings, "Building permit issuance within 90 days", "E", 20);
findings.getRange("B:B").format.columnWidth = 40;
findings.getRange("C:C").format.columnWidth = 3;
findings.getRange("D:E").format.columnWidth = 27;
findings.getRange("B5").values = [["Permit type"]];
findings.getRange("D5").values = [["Fire/Security Upgrade"]];
findings.getRange("D5").format.fill = "#FFF0CF";
findings.getRange("D5").format.horizontalAlignment = "center";
findings.getRange("D5").dataValidation = {
  rule: { type: "list", formula1: "PermitTypes" },
};
findings.getRange("B7").values = [["Outcome and denominator"]];
findings.getRange("D7:E7").values = [[2024, 2025]];
header(findings.getRange("B7:E7"));
findings.getRange("B8:B16").values = [
  ["Observed applications"], ["Known outcomes"], ["Issued by day 90"], ["Known 90-day share"],
  ["Median days among issued"], ["Open without issuance"], ["Uncertain outcomes"],
  ["Minimum observed share"], ["Maximum observed share"],
];
findings.getRange("B8:E16").format.rowHeight = 14;
findings.getRange("D8:E16").format.horizontalAlignment = "right";
const range = (column) => `Cohorts!$${column}$7:$${column}$1000`;
function sumif(column, year) {
  return `SUMIFS(${range(column)},${range("B")},${year}$7,${range("C")},$D$5)`;
}
for (const year of ["D", "E"]) {
  const formulas = ["D", "K", "E"].map(column => "=" + sumif(column, year));
  formulas.push(
    `=IFERROR(${year}10/${year}9,"n.a.")`,
    `=IF(COUNTIFS(${range("B")},${year}$7,${range("C")},$D$5,${range("J")},"<>")=0,"n.a.",${sumif("J", year)})`,
    "=" + sumif("H", year), "=" + sumif("I", year),
    `=IFERROR(${year}10/${year}8,"n.a.")`, `=IFERROR((${year}10+${year}14)/${year}8,"n.a.")`,
  );
  findings.getRange(`${year}8:${year}16`).formulas = formulas.map(formula => [formula]);
}
findings.getRange("D8:E10").setNumberFormat("#,##0");
findings.getRange("D11:E11").setNumberFormat("0.00%");
findings.getRange("D12:E12").setNumberFormat("0.0");
findings.getRange("D13:E14").setNumberFormat("#,##0");
findings.getRange("D15:E16").setNumberFormat("0.00%");
findings.getRange("B11:E12").format.fill = pale;
findings.getRange("B11:E12").format.font = { ...font, bold: true, color: ink };
findings.getRange("B18").values = [["Bounds assign all uncertain outcomes to either extreme."]];
findings.getRange("B19").values = [[`Toronto active and cleared exports, snapshot ${report.as_of}`]];
findings.getRange("B18:E19").format.font = { ...font, italic: true, color: "#526877" };
findings.getRange("A7").values = [["x"]];
findings.getRange("A7").format.font = { ...font, color: "#7F949F" };

title(cohorts, "Permit outcomes by filing cohort", "O", rows.length + 6);
cohorts.getRange("B5").values = [["Filter by year or permit type. The reconciliation includes all five outcomes."]];
const last = table(cohorts, outputLabels, resultRows, "O", "CohortResults");
cohorts.getRange("L:O").format.columnWidth = 21;
cohorts.getRange(`K7:K${last}`).setNumberFormat("#,##0");
cohorts.getRange(`L7:N${last}`).setNumberFormat("0.00%");
title(snapshot, "City of Toronto cohort snapshot", "J", rows.length + 6);
snapshot.getRange("B5").values = [["Replace the data rows in this table with a workbook-input.csv data, then choose Data > Refresh All."]];
table(snapshot, dataLabels, sourceRows, "J", "PermitSource");
const types = [...new Set(rows.map(row => row.permit_type))].sort();
snapshot.getRange(`L6:L${types.length + 6}`).values = [["Permit types"], ...types.map(type => [type])];
snapshot.getRange("L:L").format.columnWidth = 35;

wb.recalculate();
const expected = rows.find(row => row.permit_type === "Fire/Security Upgrade" && row.cohort_year === 2024);
if (findings.getRange("D8").values[0][0] !== expected.observed ||
    Math.abs(findings.getRange("D11").values[0][0] - expected.within_90 / (expected.observed - expected.unknown)) > 1e-10) {
  throw new Error("Workbook results do not agree with the cohort report");
}
await mkdir(dirname(resolve(outputPath)), { recursive: true });
for (const [sheet, range] of [[findings, "A1:E20"], [cohorts, "A1:O12"], [snapshot, "A1:J12"]]) {
  const image = await wb.render({ sheetName: sheet.name, range, scale: 1.2, format: "png" });
  await writeFile(resolve(dirname(outputPath), `${sheet.name}.png`), new Uint8Array(await image.arrayBuffer()));
}
const xlsx = await SpreadsheetFile.exportXlsx(wb);
await xlsx.save(outputPath);
