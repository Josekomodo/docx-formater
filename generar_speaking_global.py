# -*- coding: utf-8 -*-
"""
Genera un TXT global con los transcripts de Speaking de varios tests IELTS.

Uso:
    python generar_speaking_global.py
    python generar_speaking_global.py "D:\\ruta\\con\\tests"

El script recorre la ruta indicada, ordena los .txt por los timestamps que
encuentre en nombres de carpetas o archivos, extrae los transcripts de
Speaking Part 1, Part 2 y Part 3, y crea speaking_transcripts_global.txt en la
ruta de busqueda.
"""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


DEFAULT_ROOT = Path(
    r"D:\Windows\Usuario\Documents\Examenes\IELTS\Academic"
    r"\IELTS Academic Practice Exams"
)
DEFAULT_OUTPUT_NAME = "speaking_transcripts_global.txt"
BETWEEN_PARTS_PAUSE_MARKER = "[[p2400]]"

SPEAKING_SECTION_RE = re.compile(r"^\s*Speaking\s*$", re.IGNORECASE)
PART_MARKER_RE = re.compile(r"^\s*Part_?\s*([1-3])\s*$", re.IGNORECASE)
SPEAKING_PART_RE = re.compile(
    r"^\s*Speaking\s*[-–—]\s*Part\s+([1-3])\s*$",
    re.IGNORECASE,
)
TRANSCRIPT_RE = re.compile(r"^\s*Transcript\s*:?\s*$", re.IGNORECASE)
NEXT_SECTION_RE = re.compile(
    r"^\s*(Reading|Listening|Writing|Answer Keys?)\s*$",
    re.IGNORECASE,
)
TIMESTAMP_RE = re.compile(
    r"(?<!\d)"
    r"(20\d{2})[-_]?(0[1-9]|1[0-2])[-_]?(0[1-9]|[12]\d|3[01])"
    r"(?:[T _-]?([01]\d|2[0-3])[-_]?([0-5]\d)[-_]?([0-5]\d))?"
    r"(?!\d)"
)


@dataclass
class SpeakingPart:
    number: int
    transcript_lines: list[str]


@dataclass
class TestSource:
    path: Path
    parts: dict[int, SpeakingPart]


def _read_text(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def _trim_blank_edges(lines: list[str]) -> list[str]:
    start = 0
    end = len(lines)
    while start < end and not lines[start].strip():
        start += 1
    while end > start and not lines[end - 1].strip():
        end -= 1
    return lines[start:end]


def _extract_timestamp(value: str) -> datetime | None:
    match = TIMESTAMP_RE.search(value)
    if not match:
        return None

    year, month, day, hour, minute, second = match.groups()
    try:
        return datetime(
            int(year),
            int(month),
            int(day),
            int(hour or 0),
            int(minute or 0),
            int(second or 0),
        )
    except ValueError:
        return None


def _sort_key(path: Path, root: Path) -> tuple[int, tuple[datetime, ...], str]:
    rel_parts = path.relative_to(root).parts
    folder_timestamps = [
        timestamp
        for part in rel_parts[:-1]
        if (timestamp := _extract_timestamp(part)) is not None
    ]
    file_timestamp = _extract_timestamp(path.name)

    timestamps = folder_timestamps or ([file_timestamp] if file_timestamp else [])
    return (0 if timestamps else 1, tuple(timestamps), str(path).lower())


def _find_part_headings(lines: list[str]) -> list[tuple[int, int]]:
    headings: list[tuple[int, int]] = []
    in_speaking = False

    for index, line in enumerate(lines):
        if SPEAKING_SECTION_RE.match(line):
            in_speaking = True
            continue

        if not in_speaking:
            match = SPEAKING_PART_RE.match(line)
            if match:
                in_speaking = True
                headings.append((index, int(match.group(1))))
            continue

        if NEXT_SECTION_RE.match(line):
            in_speaking = False
            continue

        match = PART_MARKER_RE.match(line) or SPEAKING_PART_RE.match(line)
        if match:
            headings.append((index, int(match.group(1))))

    return headings


def extract_speaking_parts(text: str) -> dict[int, SpeakingPart]:
    lines = text.splitlines()
    headings = _find_part_headings(lines)
    parts: dict[int, SpeakingPart] = {}

    for pos, (heading_index, number) in enumerate(headings):
        next_heading_index = headings[pos + 1][0] if pos + 1 < len(headings) else len(lines)
        block = lines[heading_index + 1 : next_heading_index]

        transcript_index = next(
            (index for index, line in enumerate(block) if TRANSCRIPT_RE.match(line)),
            None,
        )
        if transcript_index is None:
            continue

        transcript_lines = _trim_blank_edges(block[transcript_index + 1 :])
        if transcript_lines:
            parts[number] = SpeakingPart(number=number, transcript_lines=transcript_lines)

    return parts


def render_part(test_number: int, part: SpeakingPart) -> list[str]:
    return [
        f"Narrator: Test {test_number} - Speaking[[p400]]",
        f"Narrator: This is a speaking Test Part {part.number} example[[p1200]]",
        "",
        *_trim_blank_edges(part.transcript_lines),
    ]


def render_test(test_number: int, source: TestSource) -> str:
    rendered: list[str] = [
        "=" * 60,
        f"Test {test_number}",
        "=" * 60,
        "",
    ]

    for part_number in range(1, 4):
        part = source.parts.get(part_number)
        if part is None:
            continue
        rendered.extend(render_part(test_number, part))
        if part_number < 3:
            rendered.extend(["", BETWEEN_PARTS_PAUSE_MARKER, ""])
        else:
            rendered.extend(["", ""])

    return "\n".join(rendered).rstrip() + "\n"


def find_test_sources(root: Path, output_path: Path) -> tuple[list[TestSource], list[str]]:
    warnings: list[str] = []
    txt_files = sorted(
        (
            path
            for path in root.rglob("*.txt")
            if path.resolve() != output_path.resolve()
        ),
        key=lambda path: _sort_key(path, root),
    )

    sources: list[TestSource] = []
    for path in txt_files:
        parts = extract_speaking_parts(_read_text(path))
        if not parts:
            continue

        missing = [number for number in range(1, 4) if number not in parts]
        if missing:
            warnings.append(
                f"{path}: tiene Speaking, pero faltan transcripts de las partes "
                f"{', '.join(str(number) for number in missing)}."
            )

        sources.append(TestSource(path=path, parts=parts))

    return sources, warnings


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extrae transcripts de Speaking IELTS y los une en un TXT global."
    )
    parser.add_argument(
        "ruta",
        nargs="?",
        type=Path,
        default=DEFAULT_ROOT,
        help="Ruta base que contiene las carpetas/txt.",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path(DEFAULT_OUTPUT_NAME),
        help=f"Nombre o ruta del TXT global. Por defecto: {DEFAULT_OUTPUT_NAME}",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Muestra cuantos tests encontraria sin escribir el TXT global.",
    )
    args = parser.parse_args()

    root = args.ruta.expanduser().resolve()
    if not root.exists() or not root.is_dir():
        parser.error(f"La ruta no existe o no es una carpeta: {root}")

    output_path = args.output.expanduser()
    if not output_path.is_absolute():
        output_path = root / output_path
    output_path = output_path.resolve()

    sources, warnings = find_test_sources(root, output_path)

    if args.dry_run:
        print(f"Tests con Speaking encontrados: {len(sources)}")
        for index, source in enumerate(sources, start=1):
            found = ", ".join(str(part) for part in sorted(source.parts))
            print(f"Test {index}: {source.path} (partes {found})")
        for warning in warnings:
            print(f"AVISO: {warning}")
        return 0

    output_path.write_text(
        "\n".join(
            render_test(test_number, source)
            for test_number, source in enumerate(sources, start=1)
        ),
        encoding="utf-8",
    )

    print(f"Tests escritos: {len(sources)}")
    print(f"Archivo global: {output_path}")
    for warning in warnings:
        print(f"AVISO: {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
