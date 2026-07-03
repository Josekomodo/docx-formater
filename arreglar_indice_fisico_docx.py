# -*- coding: utf-8 -*-
"""
Arreglo puntual para "doc_final - fisico.docx".

El documento tiene tres paginas iniciales de indice numeradas 1, 2 y 3.
La seccion siguiente reinicia la numeracion en 1, pero debe continuar en 4.

Este script:
- crea una copia de seguridad;
- cambia el inicio de numeracion de la primera seccion del cuerpo de 1 a 4;
- actualiza las tablas manuales del indice con las paginas reales validadas;
- activa la actualizacion de campos al abrir el documento.
"""

from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree


NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
}
W = f"{{{NS['w']}}}"

TOC_PAGES = {
    "TEST 1": "4",
    "TEST 1|Reading Parts 1-7": "5",
    "TEST 1|Writing Parts 1-2": "15",
    "TEST 1|Listening Parts 1-4": "19",
    "TEST 1|Speaking Parts 1-4": "24",
    "TEST 1|Answer Keys Reading, Writing and Listening": "32",
    "TEST 1|Transcripts Listening scripts": "33",
    "TEST 2": "37",
    "TEST 2|Reading Parts 1-7": "38",
    "TEST 2|Writing Parts 1-2": "48",
    "TEST 2|Listening Parts 1-4": "52",
    "TEST 2|Speaking Parts 1-4": "56",
    "TEST 2|Answer Keys Reading, Writing and Listening": "64",
    "TEST 2|Transcripts Listening scripts": "65",
    "TEST 3": "70",
    "TEST 3|Reading Parts 1-7": "71",
    "TEST 3|Writing Parts 1-2": "81",
    "TEST 3|Listening Parts 1-4": "85",
    "TEST 3|Speaking Parts 1-4": "89",
    "TEST 3|Answer Keys Reading, Writing and Listening": "97",
    "TEST 3|Transcripts Listening scripts": "98",
    "TEST 4": "102",
    "TEST 4|Reading Parts 1-7": "103",
    "TEST 4|Writing Parts 1-2": "113",
    "TEST 4|Listening Parts 1-4": "117",
    "TEST 4|Speaking Parts 1-4": "121",
    "TEST 4|Answer Keys Reading, Writing and Listening": "129",
    "TEST 4|Transcripts Listening scripts": "130",
    "TEST 5": "134",
    "TEST 5|Reading Parts 1-7": "135",
    "TEST 5|Writing Parts 1-2": "145",
    "TEST 5|Listening Parts 1-4": "149",
    "TEST 5|Speaking Parts 1-4": "152",
    "TEST 5|Answer Keys Reading, Writing and Listening": "161",
    "TEST 5|Transcripts Listening scripts": "162",
    "TEST 6": "166",
    "TEST 6|Reading Parts 1-7": "167",
    "TEST 6|Writing Parts 1-2": "177",
    "TEST 6|Listening Parts 1-4": "181",
    "TEST 6|Speaking Parts 1-4": "186",
    "TEST 6|Answer Keys Reading, Writing and Listening": "194",
    "TEST 6|Transcripts Listening scripts": "195",
    "TEST 7": "199",
    "TEST 7|Reading Parts 1-7": "200",
    "TEST 7|Writing Parts 1-2": "210",
    "TEST 7|Listening Parts 1-4": "214",
    "TEST 7|Speaking Parts 1-4": "218",
    "TEST 7|Answer Keys Reading, Writing and Listening": "226",
    "TEST 7|Transcripts Listening scripts": "227",
    "TEST 8": "231",
    "TEST 8|Reading Parts 1-7": "232",
    "TEST 8|Writing Parts 1-2": "242",
    "TEST 8|Listening Parts 1-4": "246",
    "TEST 8|Speaking Parts 1-4": "251",
    "TEST 8|Answer Keys Reading, Writing and Listening": "259",
    "TEST 8|Transcripts Listening scripts": "260",
    "TEST 9": "264",
    "TEST 9|Reading Parts 1-7": "265",
    "TEST 9|Writing Parts 1-2": "275",
    "TEST 9|Listening Parts 1-4": "279",
    "TEST 9|Speaking Parts 1-4": "284",
    "TEST 9|Answer Keys Reading, Writing and Listening": "292",
    "TEST 9|Transcripts Listening scripts": "293",
    "TEST 10": "297",
    "TEST 10|Reading Parts 1-7": "298",
    "TEST 10|Writing Parts 1-2": "308",
    "TEST 10|Listening Parts 1-4": "312",
    "TEST 10|Speaking Parts 1-4": "316",
    "TEST 10|Answer Keys Reading, Writing and Listening": "324",
    "TEST 10|Transcripts Listening scripts": "325",
    "Resources": "329",
}


def _unique_backup_path(path: Path) -> Path:
    base = path.with_name(f"{path.stem}.backup_antes_indice{path.suffix}")
    if not base.exists():
        return base

    counter = 1
    while True:
        candidate = path.with_name(f"{path.stem}.backup_antes_indice_{counter}{path.suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def _set_update_fields(settings_xml: bytes | None) -> bytes:
    if settings_xml is None:
        root = etree.Element(W + "settings", nsmap={"w": NS["w"]})
    else:
        root = etree.fromstring(settings_xml)

    update = root.find("w:updateFields", NS)
    if update is None:
        update = etree.Element(W + "updateFields")
        root.insert(0, update)
    update.set(W + "val", "true")
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _cell_text(cell) -> str:
    return " ".join("".join(cell.xpath(".//w:t/text()", namespaces=NS)).split())


def _replace_cell_text(cell, value: str) -> None:
    text_nodes = cell.xpath(".//w:t", namespaces=NS)
    if not text_nodes:
        return
    text_nodes[0].text = value
    for node in text_nodes[1:]:
        node.text = ""


def _update_manual_toc(document_root) -> int:
    body = document_root.find("w:body", NS)
    if body is None:
        return 0

    changed = 0
    current_test = ""

    for block in list(body)[:40]:
        if block.tag != W + "tbl":
            continue

        for row in block.xpath("./w:tr", namespaces=NS):
            cells = row.xpath("./w:tc", namespaces=NS)
            if len(cells) != 2:
                continue

            label = _cell_text(cells[0])
            if label.startswith("TEST "):
                current_test = label
                key = label
            elif label == "Resources":
                key = label
            elif current_test:
                key = f"{current_test}|{label}"
            else:
                continue

            expected = TOC_PAGES.get(key)
            if expected is None:
                continue

            current = _cell_text(cells[1])
            if current != expected:
                _replace_cell_text(cells[1], expected)
                changed += 1

    return changed


def arreglar(path: Path) -> dict[str, str | int]:
    if not path.exists():
        raise FileNotFoundError(f"No existe el documento: {path}")

    backup = _unique_backup_path(path)
    shutil.copy2(path, backup)

    temp = path.with_name(f".{path.stem}.indice.tmp{path.suffix}")
    changed_sections = 0
    changed_toc_cells = 0
    old_start = ""
    new_start = "4"
    wrote_settings = False

    with ZipFile(path, "r") as zin, ZipFile(temp, "w", ZIP_DEFLATED) as zout:
        names = zin.namelist()
        document_xml = zin.read("word/document.xml")
        document_root = etree.fromstring(document_xml)
        sections = document_root.xpath(".//w:sectPr", namespaces=NS)

        if len(sections) < 4:
            raise RuntimeError(f"Se esperaban al menos 4 secciones y solo hay {len(sections)}.")

        body_start_section = sections[3]
        pg_num = body_start_section.find("w:pgNumType", NS)
        if pg_num is None:
            pg_num = etree.Element(W + "pgNumType")
            body_start_section.insert(0, pg_num)

        old_start = pg_num.get(W + "start", "")
        pg_num.set(W + "start", new_start)
        changed_sections = 1 if old_start != new_start else 0
        changed_toc_cells = _update_manual_toc(document_root)

        updated_document_xml = etree.tostring(
            document_root,
            xml_declaration=True,
            encoding="UTF-8",
            standalone=True,
        )

        settings_xml = zin.read("word/settings.xml") if "word/settings.xml" in names else None
        updated_settings_xml = _set_update_fields(settings_xml)

        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "word/document.xml":
                data = updated_document_xml
            elif item.filename == "word/settings.xml":
                data = updated_settings_xml
                wrote_settings = True
            zout.writestr(item, data)

        if not wrote_settings:
            zout.writestr("word/settings.xml", updated_settings_xml)

    os.replace(temp, path)
    return {
        "backup": str(backup),
        "sections_updated": changed_sections,
        "toc_cells_updated": changed_toc_cells,
        "old_start": old_start or "(sin valor)",
        "new_start": new_start,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Corrige la numeracion inicial del DOCX fisico.")
    parser.add_argument("docx", nargs="?", default="doc_final - fisico.docx")
    args = parser.parse_args()

    stats = arreglar(Path(args.docx))
    print(f"Guardado: {args.docx}")
    print(f"Backup: {stats['backup']}")
    print(f"Secciones actualizadas: {stats['sections_updated']}")
    print(f"Celdas del indice actualizadas: {stats['toc_cells_updated']}")
    print(f"Inicio anterior: {stats['old_start']}")
    print(f"Inicio nuevo: {stats['new_start']}")


if __name__ == "__main__":
    main()
