# -*- coding: utf-8 -*-
"""
Anade una portada como primera pagina de un .docx.

La portada se crea como una seccion nueva con margenes a 0. Las secciones
existentes se dejan intactas y empiezan despues de la portada.
"""

from __future__ import annotations

import argparse
import os
import shutil
from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn


def _backup_unico(ruta: Path) -> Path:
    base = ruta.with_name(f"{ruta.stem}.backup_antes_portada{ruta.suffix}")
    if not base.exists():
        return base

    contador = 1
    while True:
        candidato = ruta.with_name(
            f"{ruta.stem}.backup_antes_portada_{contador}{ruta.suffix}"
        )
        if not candidato.exists():
            return candidato
        contador += 1


def _primer_sectpr(doc: Document):
    sectprs = doc._element.body.xpath('.//*[local-name()="sectPr"]')
    if not sectprs:
        raise ValueError("El documento no contiene propiedades de seccion.")
    return sectprs[0]


def _localname(elemento) -> str:
    return elemento.tag.rsplit("}", 1)[-1]


def _quitar_headers_y_footers(sectpr) -> None:
    for child in list(sectpr):
        if _localname(child) in {"headerReference", "footerReference"}:
            sectpr.remove(child)


def _pgmar(sectpr):
    pgmar = sectpr.find(qn("w:pgMar"))
    if pgmar is None:
        pgmar = OxmlElement("w:pgMar")
        pgsz = sectpr.find(qn("w:pgSz"))
        if pgsz is not None:
            sectpr.insert(list(sectpr).index(pgsz) + 1, pgmar)
        else:
            sectpr.append(pgmar)
    return pgmar


def _crear_sectpr_portada(doc: Document):
    sectpr = deepcopy(_primer_sectpr(doc))
    _quitar_headers_y_footers(sectpr)

    pgmar = _pgmar(sectpr)
    for attr in ("top", "right", "bottom", "left", "header", "footer", "gutter"):
        pgmar.set(qn(f"w:{attr}"), "0")

    # La ausencia de w:type ya equivale a salto de seccion en pagina nueva,
    # pero lo dejamos explicito para que Word no lo interprete como continuo.
    if sectpr.find(qn("w:type")) is None:
        tipo = OxmlElement("w:type")
        tipo.set(qn("w:val"), "nextPage")
        sectpr.insert(0, tipo)

    return sectpr


def _get_or_add_ppr(paragraph_element):
    ppr = paragraph_element.find(qn("w:pPr"))
    if ppr is None:
        ppr = OxmlElement("w:pPr")
        paragraph_element.insert(0, ppr)
    return ppr


def _set_parrafo_portada(paragraph_element, sectpr) -> None:
    ppr = _get_or_add_ppr(paragraph_element)

    for child in list(ppr):
        if _localname(child) == "sectPr":
            ppr.remove(child)

    spacing = OxmlElement("w:spacing")
    spacing.set(qn("w:before"), "0")
    spacing.set(qn("w:after"), "0")
    ppr.append(spacing)

    ind = OxmlElement("w:ind")
    ind.set(qn("w:left"), "0")
    ind.set(qn("w:right"), "0")
    ind.set(qn("w:firstLine"), "0")
    ppr.append(ind)

    ppr.append(sectpr)


def anadir_portada(ruta_docx: Path, ruta_imagen: Path, salida: Path | None = None) -> Path:
    if not ruta_docx.exists():
        raise FileNotFoundError(f"No existe el documento: {ruta_docx}")
    if not ruta_imagen.exists():
        raise FileNotFoundError(f"No existe la imagen: {ruta_imagen}")

    salida = salida or ruta_docx
    doc = Document(str(ruta_docx))
    secciones_antes = len(doc.sections)
    page_width = doc.sections[0].page_width
    page_height = doc.sections[0].page_height

    sectpr_portada = _crear_sectpr_portada(doc)

    doc.add_picture(str(ruta_imagen), width=page_width, height=page_height)
    portada_p = doc.paragraphs[-1]._p
    _set_parrafo_portada(portada_p, sectpr_portada)

    body = doc._element.body
    body.remove(portada_p)
    body.insert(0, portada_p)

    if salida.resolve() == ruta_docx.resolve():
        backup = _backup_unico(ruta_docx)
        shutil.copy2(ruta_docx, backup)
        temporal = ruta_docx.with_name(f".{ruta_docx.stem}.con_portada.tmp{ruta_docx.suffix}")
        doc.save(str(temporal))
        os.replace(str(temporal), str(ruta_docx))
        destino = ruta_docx
        print(f"Backup: {backup}")
    else:
        doc.save(str(salida))
        destino = salida

    doc_final = Document(str(destino))
    if len(doc_final.sections) != secciones_antes + 1:
        raise RuntimeError("La portada no ha generado exactamente una seccion nueva.")

    return destino


def main() -> None:
    parser = argparse.ArgumentParser(description="Anade Portada.png como primera pagina.")
    parser.add_argument("docx", nargs="?", default="doc_final_sin_tablas.docx")
    parser.add_argument("imagen", nargs="?", default="Portada.png")
    parser.add_argument("--salida")
    args = parser.parse_args()

    destino = anadir_portada(
        Path(args.docx),
        Path(args.imagen),
        Path(args.salida) if args.salida else None,
    )
    print(f"Guardado: {destino}")


if __name__ == "__main__":
    main()
