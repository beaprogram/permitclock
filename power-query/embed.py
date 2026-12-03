"""Attach an Excel Power Query and bind it to the pre-populated cohort table."""

import argparse
import base64
import io
import json
import re
import struct
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"
RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CUSTOM = "http://schemas.openxmlformats.org/officeDocument/2006/customXml"
MASHUP = "http://schemas.microsoft.com/DataMashup"
SHEET_CONTENT = "application/vnd.openxmlformats-officedocument.spreadsheetml."
QUERY = "CohortResults"

ET.register_namespace("r", OFFICE)
ET.register_namespace("ds", CUSTOM)


def node(namespace, tag, **attrs):
    return ET.Element(f"{{{namespace}}}{tag}" if namespace else tag, attrs)


def child(parent, namespace, tag, **attrs):
    item = node(namespace, tag, **attrs)
    parent.append(item)
    return item


def xml(root):
    if root.tag.startswith("{"):
        namespace = root.tag[1:].split("}", 1)[0]
        ET.register_namespace("" if namespace != CUSTOM else "ds", namespace)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def frame(*parts):
    return struct.pack("<I", 0) + b"".join(struct.pack("<I", len(part)) + part for part in parts)


def mashup(labels, rows):
    config = node("", "Package")
    for key, value in {"Version": "2.130.0.0", "MinVersion": "2.21.0.0", "Culture": "en-CA"}.items():
        child(config, "", key).text = value
    types = node(TYPES, "Types")
    child(types, TYPES, "Default", Extension="xml", ContentType="text/xml")
    child(types, TYPES, "Default", Extension="m", ContentType="application/x-ms-m")
    recipe = Path(__file__).with_name("native.pq").read_text()
    nested = io.BytesIO()
    with ZipFile(nested, "w", ZIP_DEFLATED) as stream:
        stream.writestr("Config/Package.xml", xml(config))
        stream.writestr("[Content_Types].xml", xml(types))
        stream.writestr("Formulas/Section1.m", recipe.encode("utf-8-sig"))
    permissions = node("", "PermissionList")
    child(permissions, "", "CanEvaluateFuturePackages").text = "false"
    child(permissions, "", "FirewallEnabled").text = "true"
    metadata = node("", "LocalPackageMetadataFile")
    items = child(metadata, "", "Items")
    entries = {
        "": {"Relationships": "sAAAAAA=="},
        QUERY: {
            "IsPrivate": "l0", "FillEnabled": "l1", "FillObjectType": "sTable",
            "FillToDataModelEnabled": "l0", "ResultType": "sTable", "FillTarget": f"s{QUERY}",
            "FillCount": f"l{rows}", "FillColumnNames": "s" + json.dumps(labels, separators=(",", ":")),
            "FillStatus": "sComplete", "FillErrorCount": "l0",
            "FilledCompleteResultToWorksheet": "l1", "BufferNextRefresh": "l1",
            "QueryID": "s2a4087c9-b370-4374-8ebe-90d3e179712d",
        },
    }
    for name, values in entries.items():
        item = child(items, "", "Item")
        address = child(item, "", "ItemLocation")
        child(address, "", "ItemType").text = "Formula" if name else "AllFormulas"
        child(address, "", "ItemPath").text = "Section1/" + name if name else None
        stable = child(item, "", "StableEntries")
        for key, value in values.items():
            child(stable, "", "Entry", Type=key, Value=value)
    root = node(MASHUP, "DataMashup")
    root.text = base64.b64encode(frame(nested.getvalue(), xml(permissions), frame(xml(metadata), b""), b"\0")).decode()
    ET.register_namespace("", MASHUP)
    return ET.tostring(root, encoding="utf-16", xml_declaration=True)


def relationship(root, identifier, kind, target):
    child(root, RELS, "Relationship", Id=identifier, Type=f"{OFFICE}/{kind}", Target=target)


def embed(base, report, output):
    rows = json.loads(report.read_text())["tables"]["cohorts"]
    with ZipFile(base) as source:
        parts = {name: source.read(name) for name in source.namelist()}
    book = ET.fromstring(parts["xl/workbook.xml"])
    book_rels = ET.fromstring(parts["xl/_rels/workbook.xml.rels"])
    types = ET.fromstring(parts["[Content_Types].xml"])
    sheets = book.find(f"{{{MAIN}}}sheets")
    sheet_names = [sheet.get("name") for sheet in sheets]
    names = book.find(f"{{{MAIN}}}definedNames")
    if names is None:
        names = node(MAIN, "definedNames")
        book.insert(list(book).index(sheets) + 1, names)
    categories = "'Snapshot'!$L$7:$L$1000"
    child(names, MAIN, "definedName", name="PermitTypes").text = (
        f"'Snapshot'!$L$7:INDEX({categories},MAX(1,COUNTA({categories})))"
    )

    connections = node(MAIN, "connections")
    connection = child(connections, MAIN, "connection", id="1", name="Query - " + QUERY,
                       type="5", refreshedVersion="6", background="1", keepAlive="1", saveData="1")
    child(connection, MAIN, "dbPr",
          connection=f'Provider=Microsoft.Mashup.OleDb.1;Data Source=$Workbook$;Location={QUERY};Extended Properties=""',
          command=f"SELECT * FROM [{QUERY}]")
    relationship(book_rels, "rIdPermitQueries", "connections", "connections.xml")
    relationship(book_rels, "rIdPermitMashup", "customXml", "../customXml/item1.xml")
    for name, kind in {
        "xl/connections.xml": SHEET_CONTENT + "connections+xml",
        "xl/queryTables/queryTable1.xml": SHEET_CONTENT + "queryTable+xml",
        "customXml/itemProps1.xml": "application/vnd.openxmlformats-officedocument.customXmlProperties+xml",
    }.items():
        child(types, TYPES, "Override", PartName="/" + name, ContentType=kind)

    table_name, table = next((name, ET.fromstring(parts[name])) for name in parts
                             if re.fullmatch(r"xl/tables/[^/]+\.xml", name)
                             and ET.fromstring(parts[name]).get("name") == QUERY)
    table.set("tableType", "queryTable")
    if table.find(f"{{{MAIN}}}autoFilter") is None:
        table.insert(0, node(MAIN, "autoFilter", ref=table.get("ref")))
    query_name = "ExternalData_1"
    absolute = re.sub(r"([A-Z]+)([0-9]+)", r"$\1$\2", table.get("ref"))
    child(names, MAIN, "definedName", name=query_name, hidden="1",
          localSheetId=str(sheet_names.index("Cohorts"))).text = "'Cohorts'!" + absolute
    query_table = node(MAIN, "queryTable", name=query_name, connectionId="1",
                       adjustColumnWidth="0", backgroundRefresh="0", preserveFormatting="1")
    columns = list(table.find(f"{{{MAIN}}}tableColumns"))
    query_refresh = child(query_table, MAIN, "queryTableRefresh", nextId=str(len(columns) + 1))
    query_fields = child(query_refresh, MAIN, "queryTableFields", count=str(len(columns)))
    for index, column in enumerate(columns, start=1):
        column.set("uniqueName", str(index))
        column.set("queryTableFieldId", str(index))
        child(query_fields, MAIN, "queryTableField", id=str(index),
              name=column.get("name"), tableColumnId=column.get("id"))
    table_rels = node(RELS, "Relationships")
    relationship(table_rels, "rIdPermitQueryTable", "queryTable", "../queryTables/queryTable1.xml")

    props = node(CUSTOM, "datastoreItem")
    props.set(f"{{{CUSTOM}}}itemID", "{65F5F284-2B77-4A7D-A31D-DCB3301D10CB}")
    schema = child(child(props, CUSTOM, "schemaRefs"), CUSTOM, "schemaRef")
    schema.set(f"{{{CUSTOM}}}uri", MASHUP)
    prop_rels = node(RELS, "Relationships")
    relationship(prop_rels, "rId1", "customXmlProps", "itemProps1.xml")
    parts.update({
        "[Content_Types].xml": xml(types),
        "xl/workbook.xml": xml(book),
        "xl/_rels/workbook.xml.rels": xml(book_rels),
        "xl/connections.xml": xml(connections),
        table_name: xml(table),
        f"xl/tables/_rels/{Path(table_name).name}.rels": xml(table_rels),
        "xl/queryTables/queryTable1.xml": xml(query_table),
        "customXml/item1.xml": mashup([column.get("name") for column in columns], len(rows)),
        "customXml/itemProps1.xml": xml(props),
        "customXml/_rels/item1.xml.rels": xml(prop_rels),
    })
    with ZipFile(output, "w", ZIP_DEFLATED) as target:
        for name, value in parts.items():
            target.writestr(name, value)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "report", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    embed(args.base, args.report, args.output)
