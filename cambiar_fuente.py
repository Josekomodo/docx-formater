# -*- coding: utf-8 -*-
"""
cambiar_fuente.py
-----------------
Recibe un archivo .docx como argumento, busca todo el texto con fuente
Calibri tamaño 11 y lo cambia a tamaño 10.

Uso:
    python cambiar_fuente.py <archivo.docx>

El archivo modificado se guarda en el mismo directorio con el sufijo
'_modificado' antes de la extensión, para no sobreescribir el original.
"""

import sys
from pathlib import Path

from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn


# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

FUENTE_OBJETIVO = "Calibri"
TAMAÑO_ORIGEN = 11      # pt
TAMAÑO_DESTINO = 10     # pt


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_run_font_name(run) -> str | None:
    """
    Devuelve el nombre de fuente explícito del run mirando la API y el XML.
    Devuelve None si no hay valor explícito (hereda del estilo/tema).
    """
    if run.font.name:
        return run.font.name

    rpr = run._r.find(qn("w:rPr"))
    if rpr is not None:
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is not None:
            for attr in (qn("w:ascii"), qn("w:hAnsi"), qn("w:cs")):
                val = rfonts.get(attr)
                if val:
                    return val
    return None


def _get_run_size_emu(run):
    """
    Devuelve el tamaño del run en EMUs, o None si no está definido
    explícitamente en el run (hereda del estilo/tema).
    """
    if run.font.size is not None:
        return int(run.font.size)

    rpr = run._r.find(qn("w:rPr"))
    if rpr is not None:
        sz = rpr.find(qn("w:sz"))
        if sz is not None:
            val = sz.get(qn("w:val"))
            if val:
                # w:sz está en medios de punto → convertir a EMU
                return int(val) * 635   # 1 half-pt = 635 EMU
    return None


def _resolve_effective_size_emu(run, paragraph) -> int | None:
    """
    Resuelve el tamaño efectivo del run en EMUs recorriendo la cadena de herencia:
      run → estilo del párrafo → estilo base → estilo Normal → tema (11pt por defecto).
    """
    # 1. Tamaño explícito en el run
    size = _get_run_size_emu(run)
    if size is not None:
        return size

    # 2. Recorrer la cadena de estilos del párrafo
    style = paragraph.style
    while style is not None:
        if style.font.size is not None:
            return int(style.font.size)
        style = style.base_style

    # 3. Sin definición explícita → Word usa el tamaño del tema (Calibri 11pt)
    return int(Pt(TAMAÑO_ORIGEN))


def _resolve_effective_font_name(run, paragraph) -> str | None:
    """
    Resuelve el nombre de fuente efectivo del run recorriendo la cadena de herencia.
    Si ningún nivel lo define, Word usa la fuente minor del tema (Calibri por defecto).
    """
    # 1. Nombre explícito en el run
    nombre = _get_run_font_name(run)
    if nombre is not None:
        return nombre

    # 2. Cadena de estilos del párrafo
    style = paragraph.style
    while style is not None:
        if style.font.name:
            return style.font.name
        style = style.base_style

    # 3. Sin definición → Word usa la fuente minor del tema (Calibri)
    return FUENTE_OBJETIVO


def run_es_calibri_11(run, paragraph) -> bool:
    """
    True si el tamaño efectivo del run es 11pt y la fuente efectiva es Calibri,
    ya sea por valor explícito o por herencia del estilo/tema.
    """
    nombre = _resolve_effective_font_name(run, paragraph)
    if nombre is None or nombre.lower() != FUENTE_OBJETIVO.lower():
        return False
    tamaño = _resolve_effective_size_emu(run, paragraph)
    if tamaño is None:
        return False
    return tamaño == int(Pt(TAMAÑO_ORIGEN))


def cambiar_tamaño(run):
    """Fija el tamaño del run a TAMAÑO_DESTINO pt de forma explícita."""
    run.font.size = Pt(TAMAÑO_DESTINO)


# ---------------------------------------------------------------------------
# Procesado del documento
# ---------------------------------------------------------------------------

def _procesar_parrafos(parrafos, cambios: int) -> int:
    """Procesa una lista de párrafos y devuelve el total de cambios acumulado."""
    for parrafo in parrafos:
        for run in parrafo.runs:
            if run_es_calibri_11(run, parrafo):
                cambiar_tamaño(run)
                cambios += 1
    return cambios


def procesar_documento(ruta: Path):
    """
    Abre el documento, modifica los runs que cumplan el criterio y guarda
    una copia con sufijo '_modificado'. Devuelve (nº de runs cambiados, ruta destino).
    """
    doc = Document(str(ruta))
    cambios = 0

    # --- Párrafos del cuerpo principal ---
    cambios = _procesar_parrafos(doc.paragraphs, cambios)

    # --- Tablas ---
    for tabla in doc.tables:
        for fila in tabla.rows:
            for celda in fila.cells:
                cambios = _procesar_parrafos(celda.paragraphs, cambios)

    # --- Encabezados y pies de página ---
    for seccion in doc.sections:
        for zona in (
            seccion.header,
            seccion.footer,
            seccion.even_page_header,
            seccion.even_page_footer,
            seccion.first_page_header,
            seccion.first_page_footer,
        ):
            if zona is not None:
                cambios = _procesar_parrafos(zona.paragraphs, cambios)

    # Guardar con sufijo _modificado
    destino = ruta.parent / f"{ruta.stem}_modificado{ruta.suffix}"
    doc.save(str(destino))
    return cambios, destino


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print("=" * 60)
    print("  Cambiar Calibri 11 → Calibri 10 en .docx")
    print("=" * 60)

    if len(sys.argv) < 2:
        print("\n  Uso: python cambiar_fuente.py <archivo.docx>")
        sys.exit(1)

    ruta = Path(sys.argv[1].strip().strip('"').strip("'"))

    if not ruta.exists():
        print(f"\n  ⚠  El archivo '{ruta}' no existe.")
        sys.exit(1)

    if ruta.suffix.lower() != ".docx":
        print(f"\n  ⚠  El archivo debe ser .docx (recibido: '{ruta.suffix}').")
        sys.exit(1)

    print(f"\n  📄 Procesando: {ruta.name}")
    print(f"  🔍 Buscando texto Calibri {TAMAÑO_ORIGEN}pt...")

    cambios, destino = procesar_documento(ruta)

    if cambios == 0:
        print(f"\n  ℹ  No se encontró ningún run con Calibri {TAMAÑO_ORIGEN}pt.")
    else:
        print(f"\n  ✅ {cambios} run(s) cambiado(s) de {TAMAÑO_ORIGEN}pt → {TAMAÑO_DESTINO}pt.")

    print(f"  💾 Guardado en: {destino}")


if __name__ == "__main__":
    main()
