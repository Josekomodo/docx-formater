# -*- coding: utf-8 -*-
"""
Busca apariciones de numeros con punto decimal en el TXT global de transcripts.

Ejemplos:
    python buscar_numeros_punto_transcripts.py
    python buscar_numeros_punto_transcripts.py "D:\\ruta\\listening_transcripts_global.txt"
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path


DEFAULT_GLOBAL_TXT = Path(
    r"D:\Windows\Usuario\Documents\Examenes\IELTS\Academic"
    r"\IELTS Academic Practice Exams\listening_transcripts_global.txt"
)
NUMBER_DOT_NUMBER_RE = re.compile(r"(?<!\d)(\d+\.\d+)(?!\d)")


def _read_text(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def _context(line: str, start: int, end: int, radius: int) -> str:
    left = max(0, start - radius)
    right = min(len(line), end + radius)
    prefix = "..." if left > 0 else ""
    suffix = "..." if right < len(line) else ""
    return f"{prefix}{line[left:right].strip()}{suffix}"


def buscar(path: Path, context_radius: int) -> list[tuple[int, int, str, str]]:
    matches: list[tuple[int, int, str, str]] = []
    text = _read_text(path)

    for line_number, line in enumerate(text.splitlines(), start=1):
        for match in NUMBER_DOT_NUMBER_RE.finditer(line):
            column = match.start(1) + 1
            value = match.group(1)
            matches.append(
                (
                    line_number,
                    column,
                    value,
                    _context(line, match.start(1), match.end(1), context_radius),
                )
            )

    return matches


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Lista los lugares donde aparece un patron tipo 8.30 o 10.10."
    )
    parser.add_argument(
        "txt",
        nargs="?",
        type=Path,
        default=DEFAULT_GLOBAL_TXT,
        help="Ruta del TXT global. Si se omite, usa la ruta generada anteriormente.",
    )
    parser.add_argument(
        "--context",
        type=int,
        default=60,
        help="Caracteres de contexto a cada lado. Por defecto: 60.",
    )
    args = parser.parse_args()

    path = args.txt.expanduser().resolve()
    if not path.exists() or not path.is_file():
        parser.error(f"No existe el archivo TXT: {path}")

    matches = buscar(path, max(0, args.context))
    if not matches:
        print("No se encontraron patrones tipo numero.numero.")
        return 0

    print(f"Archivo: {path}")
    print(f"Coincidencias: {len(matches)}")
    print()

    for line_number, column, value, context in matches:
        print(f"Linea {line_number}, columna {column}: {value}")
        print(f"  {context}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
