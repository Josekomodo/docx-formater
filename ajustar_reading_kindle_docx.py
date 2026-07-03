# -*- coding: utf-8 -*-
"""
Ajustes puntuales para "doc_final - kindle.docx".

- Reading Part 1: elimina las tablas de opciones de dos columnas y coloca
  las opciones 5-8 debajo de las opciones 1-4, conservando los parrafos.
- Reading Part 3: quita los guiones bajos finales de las lineas de Words.
- Reading Part 7: quita los espacios y guiones bajos finales de las preguntas.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn


W_P = qn("w:p")
W_TBL = qn("w:tbl")
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"

READING_PART_RE = re.compile(r"\bReading\s*-\s*Part\s+([1-7])\b", re.IGNORECASE)
WORD_LINE_RE = re.compile(r"^\s*(1[7-9]|2[0-4])\s*[–-]\s*\S+")
PART7_QUESTION_RE = re.compile(r"^\s*(4[3-9]|5[0-2])\.")
TRAILING_FILL_RE = re.compile(r"\s*_+\s*$")


def _text(element) -> str:
    return "".join(t.text or "" for t in element.xpath('.//*[local-name()="t"]'))


def _normalizar(texto: str) -> str:
    return " ".join(texto.split())


def _table_rows(tbl):
    return [
        list(tr.xpath('./*[local-name()="tc"]'))
        for tr in tbl.xpath('./*[local-name()="tr"]')
    ]


def _paragraph_has_content(p) -> bool:
    if _text(p).strip():
        return True
    return bool(
        p.xpath(
            './/*[local-name()="drawing" or local-name()="pict" '
            'or local-name()="object" or local-name()="br" or local-name()="tab"]'
        )
    )


def _cell_paragraphs(tc):
    return [
        child
        for child in list(tc)
        if child.tag == W_P and _paragraph_has_content(child)
    ]


def _cell_starts_with_number(tc, number: int) -> bool:
    return bool(re.match(rf"^\s*{number}\.", _text(tc)))


def _is_part1_options_table(tbl) -> bool:
    rows = _table_rows(tbl)
    if len(rows) != 4 or any(len(row) != 2 for row in rows):
        return False

    for row_index, row in enumerate(rows):
        if not _cell_starts_with_number(row[0], row_index + 1):
            return False
        if not _cell_starts_with_number(row[1], row_index + 5):
            return False
    return True


def _replace_part1_table(tbl) -> int:
    rows = _table_rows(tbl)
    ordered_cells = [rows[index][0] for index in range(4)]
    ordered_cells.extend(rows[index][1] for index in range(4))

    paragraphs = []
    for cell in ordered_cells:
        paragraphs.extend(_cell_paragraphs(cell))

    parent = tbl.getparent()
    insert_at = parent.index(tbl)
    for paragraph in paragraphs:
        parent.insert(insert_at, paragraph)
        insert_at += 1
    parent.remove(tbl)
    return len(paragraphs)


def _set_text_node(t, value: str) -> None:
    t.text = value
    if value and value != value.strip():
        t.set(XML_SPACE, "preserve")
    elif XML_SPACE in t.attrib:
        del t.attrib[XML_SPACE]


def _truncate_paragraph_after(p, cut_at: int) -> None:
    position = 0
    for t in p.xpath('.//*[local-name()="t"]'):
        value = t.text or ""
        next_position = position + len(value)

        if next_position <= cut_at:
            position = next_position
            continue

        if position < cut_at:
            _set_text_node(t, value[: cut_at - position])
        else:
            _set_text_node(t, "")
        position = next_position


def _strip_trailing_fill(p) -> bool:
    texto = _text(p)
    match = TRAILING_FILL_RE.search(texto)
    if not match:
        return False
    _truncate_paragraph_after(p, match.start())
    return True


def _resets_reading_context(norm_text: str) -> bool:
    if READING_PART_RE.search(norm_text):
        return False
    return (
        norm_text in {"Answer Keys", "Writing", "Listening", "WRITING", "LISTENING"}
        or norm_text.startswith("Writing - Part")
        or norm_text.startswith("Listening - Part")
        or norm_text.startswith("Listening — Part")
        or norm_text.startswith("Reading — Part")
    )


def procesar(ruta: Path, dry_run: bool = False) -> dict[str, int | str | None]:
    doc = Document(str(ruta))
    body = doc.element.body
    current_part: int | None = None
    in_part3_words = False

    stats: dict[str, int | str | None] = {
        "part1_tables_removed": 0,
        "part1_paragraphs_inserted": 0,
        "part3_word_lines_cleaned": 0,
        "part7_question_lines_cleaned": 0,
        "backup": None,
    }

    for child in list(body.iterchildren()):
        if child.tag == W_P:
            raw_text = _text(child)
            norm = _normalizar(raw_text)

            part_match = READING_PART_RE.search(norm)
            if part_match:
                current_part = int(part_match.group(1))
                in_part3_words = False
                continue

            if _resets_reading_context(norm):
                current_part = None
                in_part3_words = False
                continue

            if current_part == 3:
                if norm == "Words:":
                    in_part3_words = True
                    continue
                if in_part3_words and WORD_LINE_RE.match(norm):
                    if _strip_trailing_fill(child):
                        stats["part3_word_lines_cleaned"] += 1

            elif current_part == 7 and PART7_QUESTION_RE.match(norm):
                if _strip_trailing_fill(child):
                    stats["part7_question_lines_cleaned"] += 1

        elif child.tag == W_TBL and current_part == 1 and _is_part1_options_table(child):
            stats["part1_paragraphs_inserted"] += _replace_part1_table(child)
            stats["part1_tables_removed"] += 1

    if dry_run:
        return stats

    backup = _unique_backup_path(ruta)
    shutil.copy2(ruta, backup)
    stats["backup"] = str(backup)

    temporal = ruta.with_name(f".{ruta.stem}.ajustes_reading.tmp{ruta.suffix}")
    doc.save(str(temporal))
    os.replace(str(temporal), str(ruta))
    return stats


def _unique_backup_path(ruta: Path) -> Path:
    base = ruta.with_name(f"{ruta.stem}.backup_antes_ajustes_reading{ruta.suffix}")
    if not base.exists():
        return base

    counter = 1
    while True:
        candidate = ruta.with_name(
            f"{ruta.stem}.backup_antes_ajustes_reading_{counter}{ruta.suffix}"
        )
        if not candidate.exists():
            return candidate
        counter += 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Ajusta Reading Part 1, 3 y 7 en el DOCX Kindle.")
    parser.add_argument("docx", nargs="?", default="doc_final - kindle.docx")
    parser.add_argument("--dry-run", action="store_true", help="Cuenta cambios sin guardar.")
    args = parser.parse_args()

    ruta = Path(args.docx)
    if not ruta.exists():
        raise SystemExit(f"No existe el documento: {ruta}")

    stats = procesar(ruta, dry_run=args.dry_run)
    modo = "Simulacion" if args.dry_run else "Guardado"
    print(f"{modo}: {ruta}")
    print(f"Tablas Reading Part 1 eliminadas: {stats['part1_tables_removed']}")
    print(f"Parrafos de opciones insertados: {stats['part1_paragraphs_inserted']}")
    print(f"Lineas Reading Part 3 limpiadas: {stats['part3_word_lines_cleaned']}")
    print(f"Lineas Reading Part 7 limpiadas: {stats['part7_question_lines_cleaned']}")
    if stats["backup"]:
        print(f"Backup: {stats['backup']}")


if __name__ == "__main__":
    main()
