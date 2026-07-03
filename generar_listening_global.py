# -*- coding: utf-8 -*-
"""
Genera un TXT global con los transcripts de Listening de varios tests IELTS.

Uso:
    python generar_listening_global.py "D:\\ruta\\con\\tests"

El script recorre la ruta indicada, ordena los .txt por los timestamps que
encuentre en nombres de carpetas o archivos, extrae las 4 partes de Listening
y crea listening_transcripts_global.txt dentro de la ruta de busqueda.
"""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


DEFAULT_OUTPUT_NAME = "listening_transcripts_global.txt"
LONG_PAUSE_MARKER = "[[p20000]]"
SHORT_PAUSE_MARKER = "[[p1200]]"
END_PART_PAUSE_MARKER = "[[p2400]]"

PART_HEADING_RE = re.compile(
    r"^\s*(?:Test\s+\d+\s*[-:]\s*)?"
    r"Listening\s*[-–—]\s*Part\s+([1-4])"
    r"(?:\s*[-–—]\s*Questions\s+(\d+)\s*[-–—]\s*(\d+))?\s*$",
    re.IGNORECASE,
)
TRANSCRIPT_RE = re.compile(r"^\s*Transcript\s*:?\s*$", re.IGNORECASE)
QUESTION_GROUP_RE = re.compile(
    r"^\s*Questions\s+(\d+)\s*(?:-|–|—|to)\s*(\d+)\s*$",
    re.IGNORECASE,
)
ANSWER_KEY_RE = re.compile(r"^\s*Answer\s+Key\s*:", re.IGNORECASE)
LISTENING_SECTION_RE = re.compile(r"^\s*Listening\s*$", re.IGNORECASE)
PART_MARKER_RE = re.compile(r"^\s*Part_?\s*[1-4]\s*$", re.IGNORECASE)
PART_ONLY_RE = re.compile(r"^\s*Part_?\s*([1-4])\s*$", re.IGNORECASE)
SECTION_MARKER_RE = re.compile(r"^\s*(Reading|Writing|Speaking)\s*$", re.IGNORECASE)
TIMESTAMP_RE = re.compile(
    r"(?<!\d)"
    r"(20\d{2})[-_]?(0[1-9]|1[0-2])[-_]?(0[1-9]|[12]\d|3[01])"
    r"(?:[T _-]?([01]\d|2[0-3])[-_]?([0-5]\d)[-_]?([0-5]\d))?"
    r"(?!\d)"
)

FALLBACK_GROUPS: dict[int, list[tuple[int, int]]] = {
    1: [(1, 5), (6, 10)],
    2: [(11, 14), (15, 20)],
    3: [(21, 25), (26, 30)],
    4: [(31, 40)],
}


@dataclass
class ListeningPart:
    number: int
    transcript_lines: list[str]
    question_groups: list[tuple[int, int]]
    heading_range: tuple[int, int] | None = None


@dataclass
class TestSource:
    path: Path
    parts: dict[int, ListeningPart]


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


def _find_part_headings(lines: list[str]) -> list[tuple[int, int, tuple[int, int] | None]]:
    headings: list[tuple[int, int, tuple[int, int] | None]] = []
    in_listening = False

    for index, line in enumerate(lines):
        if LISTENING_SECTION_RE.match(line):
            in_listening = True
            continue

        if in_listening and SECTION_MARKER_RE.match(line):
            in_listening = False
            continue

        match = PART_HEADING_RE.match(line)
        if match:
            number = int(match.group(1))
            heading_range = None
            if match.group(2) and match.group(3):
                heading_range = (int(match.group(2)), int(match.group(3)))
            headings.append((index, number, heading_range))
            in_listening = True
            continue

        if in_listening:
            part_match = PART_ONLY_RE.match(line)
            if part_match:
                headings.append((index, int(part_match.group(1)), None))

    return headings


def _extract_question_groups(lines: list[str]) -> list[tuple[int, int]]:
    groups: list[tuple[int, int]] = []
    for line in lines:
        if (
            ANSWER_KEY_RE.match(line)
            or PART_MARKER_RE.match(line)
            or SECTION_MARKER_RE.match(line)
        ):
            break

        match = QUESTION_GROUP_RE.match(line)
        if match:
            groups.append((int(match.group(1)), int(match.group(2))))
    return groups


def extract_listening_parts(text: str) -> dict[int, ListeningPart]:
    lines = text.splitlines()
    headings = _find_part_headings(lines)
    parts: dict[int, ListeningPart] = {}

    for pos, (heading_index, number, heading_range) in enumerate(headings):
        next_heading_index = headings[pos + 1][0] if pos + 1 < len(headings) else len(lines)
        block = lines[heading_index + 1 : next_heading_index]

        transcript_index = next(
            (index for index, line in enumerate(block) if TRANSCRIPT_RE.match(line)),
            None,
        )
        if transcript_index is None:
            continue

        after_transcript = block[transcript_index + 1 :]
        first_questions_index = next(
            (
                index
                for index, line in enumerate(after_transcript)
                if QUESTION_GROUP_RE.match(line)
            ),
            len(after_transcript),
        )

        transcript_lines = _trim_blank_edges(after_transcript[:first_questions_index])
        question_lines = after_transcript[first_questions_index:]
        question_groups = _extract_question_groups(question_lines)

        parts[number] = ListeningPart(
            number=number,
            transcript_lines=transcript_lines,
            question_groups=question_groups,
            heading_range=heading_range,
        )

    return parts


def _groups_for_part(part: ListeningPart) -> list[tuple[int, int]]:
    groups = part.question_groups or FALLBACK_GROUPS[part.number]
    if part.number == 4:
        if groups:
            return [(groups[0][0], groups[-1][1])]
        if part.heading_range:
            return [part.heading_range]
    return groups


def _first_group(part: ListeningPart) -> tuple[int, int]:
    groups = _groups_for_part(part)
    return groups[0]


def _second_group(part: ListeningPart) -> tuple[int, int] | None:
    groups = _groups_for_part(part)
    if len(groups) >= 2:
        return groups[1]

    if part.heading_range and groups:
        start = groups[0][1] + 1
        end = part.heading_range[1]
        if start <= end:
            return (start, end)
    return None


def _part_intro(test_number: int) -> str:
    return (
        f"Test {test_number}. You will hear a number of different recordings, "
        "and you will have to answer questions on what you hear. There will be "
        "time for you to read the instructions and questions, and you will have "
        "a chance to check your work.\n"
        "All the recordings will be played once only. The test is in four "
        "parts. At the end of the test, you will be given 10 minutes to "
        "transfer your answers to an answer sheet. Now turn to Part 1. "
        "Part 1."
    )


def _first_prompt(part: ListeningPart) -> str:
    start, end = _first_group(part)
    if part.number == 1:
        return f"First, you have some time to look at questions {start} to {end}."
    return f"First, you have some time to look at questions {start} to {end}."


def _split_prompt_lines(part: ListeningPart) -> list[str] | None:
    second = _second_group(part)
    if second is None:
        return None

    start, end = second
    topic = "talk" if part.number == 2 else "conversation"
    return [
        SHORT_PAUSE_MARKER,
        (
            f"Narrator: Before you hear the rest of the {topic}, you have some "
            f"time to look at questions {start} to {end}."
        ),
        LONG_PAUSE_MARKER,
        f"Narrator: Now listen and answer questions {start} to {end}.",
        SHORT_PAUSE_MARKER,
    ]


def _insert_after_first_narrator(
    lines: list[str],
    inserted_lines: list[str],
    fallback_at_start: bool = True,
) -> list[str]:
    output: list[str] = []
    inserted = False

    for line in lines:
        output.append(line)
        if not inserted and line.strip().lower().startswith("narrator:"):
            output.extend(inserted_lines)
            inserted = True

    if not inserted and fallback_at_start:
        return [*inserted_lines, *lines]
    return output


def _append_marker_to_last_intervention(lines: list[str], marker: str) -> list[str]:
    updated = list(lines)
    for index in range(len(updated) - 1, -1, -1):
        if not updated[index].strip():
            continue
        if updated[index].rstrip().endswith(marker):
            return updated
        updated[index] = f"{updated[index].rstrip()} {marker}"
        return updated
    return updated


def render_part(test_number: int, part: ListeningPart) -> list[str]:
    lines = list(part.transcript_lines)

    if part.number == 1:
        first_narrator = next(
            (
                index
                for index, line in enumerate(lines)
                if line.strip().lower().startswith("narrator:")
            ),
            None,
        )
        first_prompt_lines = [f"Narrator: {_first_prompt(part)}", LONG_PAUSE_MARKER]
        intro = f"Narrator: {_part_intro(test_number)}"

        if first_narrator is None:
            lines = [intro, *first_prompt_lines, *lines]
        else:
            lines = [
                *lines[:first_narrator],
                intro,
                lines[first_narrator],
                *first_prompt_lines,
                *lines[first_narrator + 1 :],
            ]
    else:
        lines = _insert_after_first_narrator(
            lines,
            [f"Narrator: {_first_prompt(part)}", LONG_PAUSE_MARKER],
        )

    split_prompt_lines = _split_prompt_lines(part) if part.number in {1, 2, 3} else None
    if split_prompt_lines:
        updated_lines: list[str] = []
        for line in lines:
            if line.strip() == "---":
                updated_lines.extend(split_prompt_lines)
            else:
                updated_lines.append(line)
        lines = updated_lines

    if part.number in {1, 2, 3}:
        lines = _append_marker_to_last_intervention(lines, END_PART_PAUSE_MARKER)

    return [
        f"Test {test_number} - Listening - Part {part.number}",
        "",
        *_trim_blank_edges(lines),
    ]


def render_test(test_number: int, source: TestSource) -> str:
    rendered: list[str] = [
        "=" * 60,
        f"Test {test_number}",
        "=" * 60,
        "",
    ]

    for part_number in range(1, 5):
        rendered.extend(render_part(test_number, source.parts[part_number]))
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
        parts = extract_listening_parts(_read_text(path))
        if not parts:
            continue

        missing = [number for number in range(1, 5) if number not in parts]
        if missing:
            warnings.append(
                f"{path}: tiene Listening, pero faltan las partes "
                f"{', '.join(str(number) for number in missing)}; se omite."
            )
            continue

        sources.append(TestSource(path=path, parts=parts))

    return sources, warnings


def build_global_transcript(root: Path, output_path: Path) -> tuple[int, list[str]]:
    sources, warnings = find_test_sources(root, output_path)
    content = "\n".join(
        render_test(test_number, source)
        for test_number, source in enumerate(sources, start=1)
    )
    output_path.write_text(content, encoding="utf-8")
    return len(sources), warnings


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extrae transcripts de Listening IELTS y los une en un TXT global."
    )
    parser.add_argument("ruta", type=Path, help="Ruta base que contiene las carpetas/txt.")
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
        print(f"Tests completos encontrados: {len(sources)}")
        for index, source in enumerate(sources, start=1):
            print(f"Test {index}: {source.path}")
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
