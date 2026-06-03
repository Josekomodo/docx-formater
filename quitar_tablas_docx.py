# -*- coding: utf-8 -*-
"""
Quita las tablas de un .docx preservando su contenido.

Casos especiales del documento de examenes:
- Reading Part 1: texto de la izquierda y opciones de la derecha debajo.
- Reading Part 5: preguntas 21-23 primero, despues 24-26.
- Listening Part 1: fila de A/B/C y debajo las tres imagenes en paralelo,
  sin dejar elementos de tabla en el documento.
"""

from __future__ import annotations

import argparse
import re
from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn


W_P = qn("w:p")
W_PPR = qn("w:pPr")
W_RPR = qn("w:rPr")
W_IND = qn("w:ind")
W_TABS = qn("w:tabs")
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"

OPTION_RE = re.compile(r"\bA:\s*\S.*\bB:\s*\S.*\bC:\s*\S", re.IGNORECASE | re.DOTALL)
QUESTION_RE = re.compile(r"^\s*(\d{1,2})\.")

# 3000/6000 twips put the second and third listening images at about
# 2.08 and 4.17 inches, which fits the existing image widths on the page.
LISTENING_TAB_POSITIONS = (3000, 6000)


def _normalizar(texto: str) -> str:
    return " ".join(texto.split())


def _texto_tc(tc) -> str:
    return "".join(tc.xpath('.//*[local-name()="t"]/text()'))


def _imagenes_tc(tc) -> int:
    return len(tc.xpath('.//*[local-name()="blip"]'))


def _imagenes_tbl(table) -> int:
    return sum(_imagenes_tc(tc) for row in _celdas(table) for tc in row)


def _celdas(table):
    return [list(tr.tc_lst) for tr in table._tbl.tr_lst]


def _dimensiones(table) -> tuple[int, int]:
    rows = _celdas(table)
    return len(rows), max((len(row) for row in rows), default=0)


def _parrafo_tiene_contenido(p) -> bool:
    texto = "".join(p.xpath('.//*[local-name()="t"]/text()')).strip()
    if texto:
        return True
    return bool(
        p.xpath(
            './/*[local-name()="drawing" or local-name()="pict" '
            'or local-name()="object" or local-name()="br"]'
        )
    )


def _parrafos_de_tc(tc):
    return [child for child in list(tc) if child.tag == W_P and _parrafo_tiene_contenido(child)]


def _extraer_parrafos(tcs):
    elementos = []
    for tc in tcs:
        elementos.extend(_parrafos_de_tc(tc))
    return elementos


def _es_reading_part1(table) -> bool:
    rows = _celdas(table)
    if len(rows) != 1 or len(rows[0]) != 2 or _imagenes_tbl(table):
        return False
    izquierda = _normalizar(_texto_tc(rows[0][0]))
    derecha = _normalizar(_texto_tc(rows[0][1]))
    if not izquierda or not derecha:
        return False
    if "WRITING, READING" in izquierda.upper() or izquierda.upper() in {"RESOURCES"}:
        return False
    return bool(OPTION_RE.search(derecha))


def _es_reading_part5(table) -> bool:
    rows = _celdas(table)
    if len(rows) != 3 or any(len(row) != 2 for row in rows) or _imagenes_tbl(table):
        return False

    numeros = []
    for col in (0, 1):
        for row in range(3):
            match = QUESTION_RE.match(_texto_tc(rows[row][col]))
            if not match:
                return False
            numeros.append(int(match.group(1)))
    return numeros == [21, 22, 23, 24, 25, 26]


def _es_listening_part1(table) -> bool:
    rows = _celdas(table)
    if len(rows) != 1 or len(rows[0]) != 3:
        return False
    letras = ("A:", "B:", "C:")
    return all(
        _imagenes_tc(tc) >= 1 and _normalizar(_texto_tc(tc)).upper().startswith(letra)
        for tc, letra in zip(rows[0], letras)
    )


def _primer_ppr(tc):
    for p in tc.iterchildren(tag=W_P):
        ppr = p.find(W_PPR)
        if ppr is not None:
            return ppr
    return None


def _primer_rpr_texto(tc):
    for r in tc.xpath('.//*[local-name()="r"]'):
        if r.xpath('./*[local-name()="t"]'):
            rpr = r.find(W_RPR)
            return deepcopy(rpr) if rpr is not None else None
    return None


def _crear_ppr_con_tabs(base_ppr=None):
    ppr = deepcopy(base_ppr) if base_ppr is not None else OxmlElement("w:pPr")

    for tabs in list(ppr.findall(W_TABS)):
        ppr.remove(tabs)
    for ind in list(ppr.findall(W_IND)):
        ppr.remove(ind)

    tabs = OxmlElement("w:tabs")
    for pos in LISTENING_TAB_POSITIONS:
        tab = OxmlElement("w:tab")
        tab.set(qn("w:val"), "left")
        tab.set(qn("w:pos"), str(pos))
        tabs.append(tab)
    ppr.append(tabs)
    return ppr


def _crear_run_texto(texto: str, rpr=None):
    run = OxmlElement("w:r")
    if rpr is not None:
        run.append(deepcopy(rpr))
    t = OxmlElement("w:t")
    if texto != texto.strip():
        t.set(XML_SPACE, "preserve")
    t.text = texto
    run.append(t)
    return run


def _crear_run_tab():
    run = OxmlElement("w:r")
    run.append(OxmlElement("w:tab"))
    return run


def _runs_con_imagenes(tc):
    return [
        r
        for r in tc.xpath('.//*[local-name()="r"]')
        if r.xpath(
            './/*[local-name()="drawing" or local-name()="pict" or local-name()="object"]'
        )
    ]


def _elementos_listening(table):
    cells = _celdas(table)[0]
    base_ppr = _primer_ppr(cells[0])

    label_p = OxmlElement("w:p")
    label_p.append(_crear_ppr_con_tabs(base_ppr))
    for idx, (tc, letra) in enumerate(zip(cells, ("A:", "B:", "C:"))):
        if idx:
            label_p.append(_crear_run_tab())
        label_p.append(_crear_run_texto(letra, _primer_rpr_texto(tc)))

    imagen_p = OxmlElement("w:p")
    imagen_p.append(_crear_ppr_con_tabs(base_ppr))
    for idx, tc in enumerate(cells):
        if idx:
            imagen_p.append(_crear_run_tab())
        runs = _runs_con_imagenes(tc)
        if runs:
            for run in runs:
                imagen_p.append(run)
        else:
            # Fallback improbable: si una celda no tiene run de imagen detectable,
            # preserva sus parrafos completos antes de retirar la tabla.
            for p in _parrafos_de_tc(tc):
                imagen_p.append(deepcopy(p))

    return [label_p, imagen_p]


def _elementos_reading_part1(table):
    izquierda, derecha = _celdas(table)[0]
    return _extraer_parrafos([izquierda, derecha])


def _elementos_reading_part5(table):
    rows = _celdas(table)
    orden = [rows[0][0], rows[1][0], rows[2][0], rows[0][1], rows[1][1], rows[2][1]]
    return _extraer_parrafos(orden)


def _elementos_genericos(table):
    elementos = []
    for row in _celdas(table):
        elementos.extend(_extraer_parrafos(row))
    return elementos


def _reemplazar_tabla(table, elementos):
    tbl = table._tbl
    parent = tbl.getparent()
    index = parent.index(tbl)
    for elemento in elementos:
        parent.insert(index, elemento)
        index += 1
    parent.remove(tbl)


def quitar_tablas(origen: Path, destino: Path) -> dict[str, int]:
    doc = Document(str(origen))
    stats = {
        "tablas": len(doc.tables),
        "reading_part1": 0,
        "reading_part5": 0,
        "listening_part1": 0,
        "genericas": 0,
    }

    for table in list(doc.tables):
        if _es_listening_part1(table):
            elementos = _elementos_listening(table)
            stats["listening_part1"] += 1
        elif _es_reading_part5(table):
            elementos = _elementos_reading_part5(table)
            stats["reading_part5"] += 1
        elif _es_reading_part1(table):
            elementos = _elementos_reading_part1(table)
            stats["reading_part1"] += 1
        else:
            elementos = _elementos_genericos(table)
            stats["genericas"] += 1
        _reemplazar_tabla(table, elementos)

    destino.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(destino))
    stats["tablas_resultado"] = len(Document(str(destino)).tables)
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Quita tablas de un .docx preservando contenido.")
    parser.add_argument("origen", nargs="?", default="doc_final.backup_con_esquinas.docx")
    parser.add_argument("destino", nargs="?", default="doc_final_sin_tablas.docx")
    args = parser.parse_args()

    origen = Path(args.origen)
    destino = Path(args.destino)
    if not origen.exists():
        raise SystemExit(f"No existe el archivo de origen: {origen}")

    stats = quitar_tablas(origen, destino)
    print(f"Guardado: {destino}")
    print(
        "Tablas procesadas: {tablas} "
        "(Reading P1: {reading_part1}, Reading P5: {reading_part5}, "
        "Listening P1: {listening_part1}, otras: {genericas})".format(**stats)
    )
    print(f"Tablas restantes: {stats['tablas_resultado']}")


if __name__ == "__main__":
    main()
