# -*- coding: utf-8 -*-
"""Genera un TXT global con los transcripts de Listening de Aptis General.

Uso:
    python generar_listening_global_aptis_general.py "D:\\ruta\\con\\los\\tests"

Se admiten TXT sueltos y ZIP generados por el creador de exámenes (se lee el
TXT que contiene cada ZIP sin extraerlo). Los tests se ordenan por el timestamp
de sus nombres. El resultado se guarda, por defecto, en la carpeta indicada.
"""

from __future__ import annotations

import argparse
import re
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


DEFAULT_OUTPUT_NAME = "listening_transcripts_global_aptis_general.txt"
PART_INTROS = {
    1: "",
    2: (
        "This part has 3 recordings. "
        "You can listen to each recording 2 times only."
    ),
    3: (
        "This part has 1 long recording. "
        "You can listen to the recording 1 time only."
    ),
    4: (
        "This part has 2 recordings. "
        "You can listen to each recording 1 time only."
    ),
}
PART_RE = re.compile(r"^\s*Part[_ ]?([1-4])\s*$", re.IGNORECASE)
SECTION_RE = re.compile(r"^\s*(Listening|Reading|Writing|Speaking)\s*$", re.IGNORECASE)
LISTENING_HEADING_RE = re.compile(
    r"^\s*Listening\s*[-–—]\s*Questions?\s+(\d+)(?:\s*[-–—]\s*(\d+))?\s*$",
    re.IGNORECASE,
)
QUESTION_RE = re.compile(r"^\s*Question\s+(\d+)\s*:?[ \t]*$", re.IGNORECASE)
TRANSCRIPT_RE = re.compile(r"^\s*Transcript\s*:\s*$", re.IGNORECASE)
ANSWER_KEY_RE = re.compile(r"^\s*Answer\s+Key\s*:", re.IGNORECASE)
NARRATOR_RE = re.compile(r"^(\s*Narrator\s*:\s*)(.*)$", re.IGNORECASE)
SPEAKER_RE = re.compile(r"^\s*[^:\r\n]{1,40}:\s*\S")
TIMESTAMP_RE = re.compile(
    r"(?<!\d)(20\d{2})(0[1-9]|1[0-2])([0-3]\d)[T_-]?"
    r"([0-2]\d)([0-5]\d)([0-5]\d)(?!\d)"
)
SEN_RE = re.compile(r"\bSEN\b")
PE_RE = re.compile(r"\bPE\b")
PE_EXCEPTIONS = (
    "On which day will PE now take place?",
    "pupils will have their PE on Friday now.",
)


@dataclass(frozen=True)
class Source:
    path: Path
    member: str | None = None

    @property
    def label(self) -> str:
        return f"{self.path}!{self.member}" if self.member else str(self.path)


@dataclass
class ListeningPart:
    number: int
    questions: list[tuple[int, list[str]]]


def _read_bytes(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def read_source(source: Source) -> str:
    if source.member is None:
        return _read_bytes(source.path.read_bytes())
    with zipfile.ZipFile(source.path) as archive:
        return _read_bytes(archive.read(source.member))


def _timestamp(name: str) -> datetime | None:
    match = TIMESTAMP_RE.search(name)
    if not match:
        return None
    try:
        return datetime(*(int(value) for value in match.groups()))
    except ValueError:
        return None


def _source_sort_key(source: Source) -> tuple[int, datetime, str]:
    stamp = _timestamp(source.path.name) or _timestamp(source.member or "")
    return (0 if stamp else 1, stamp or datetime.max, source.label.lower())


def find_sources(root: Path, output_path: Path) -> list[Source]:
    candidates: list[Source] = []
    for path in root.rglob("*.txt"):
        if path.resolve() != output_path.resolve():
            candidates.append(Source(path))

    for path in root.rglob("*.zip"):
        try:
            with zipfile.ZipFile(path) as archive:
                txt_members = sorted(
                    name for name in archive.namelist() if name.lower().endswith(".txt")
                )
            # Los paquetes Aptis contienen un único TXT fuente.
            candidates.extend(Source(path, name) for name in txt_members)
        except (OSError, zipfile.BadZipFile):
            continue

    # Es habitual conservar a la vez el ZIP y su carpeta extraída. Ambos
    # contienen el mismo test y comparten timestamp; preferimos el TXT suelto.
    unique: dict[str, Source] = {}
    for source in candidates:
        stamp = _timestamp(source.path.name) or _timestamp(source.member or "")
        key = stamp.isoformat() if stamp else source.label.lower()
        current = unique.get(key)
        if current is None or (current.member is not None and source.member is None):
            unique[key] = source
    return sorted(unique.values(), key=_source_sort_key)


def _trim(lines: list[str]) -> list[str]:
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def _part_blocks(lines: list[str]) -> list[tuple[int, list[str]]]:
    listening_start: int | None = None
    for index, line in enumerate(lines):
        match = SECTION_RE.match(line)
        if match and match.group(1).lower() == "listening":
            listening_start = index + 1
            break
    if listening_start is None:
        return []

    listening_end = len(lines)
    for index in range(listening_start, len(lines)):
        match = SECTION_RE.match(lines[index])
        if match and match.group(1).lower() != "listening":
            listening_end = index
            break

    headings: list[tuple[int, int]] = []
    for index in range(listening_start, listening_end):
        match = PART_RE.match(lines[index])
        if match:
            headings.append((index, int(match.group(1))))

    blocks: list[tuple[int, list[str]]] = []
    for position, (index, number) in enumerate(headings):
        end = headings[position + 1][0] if position + 1 < len(headings) else listening_end
        blocks.append((number, lines[index + 1 : end]))
    return blocks


def _extract_questions(block: list[str]) -> list[tuple[int, list[str]]]:
    heading_number: int | None = None
    for line in block:
        match = LISTENING_HEADING_RE.match(line)
        if match:
            heading_number = int(match.group(1))
            break

    markers: list[tuple[int, int]] = []
    for index, line in enumerate(block):
        match = QUESTION_RE.match(line)
        if match:
            markers.append((index, int(match.group(1))))

    # Part 3 suele tener "Listening - Question 9" pero no otra línea Question 9.
    if not markers and heading_number is not None:
        markers = [(0, heading_number)]

    questions: list[tuple[int, list[str]]] = []
    for position, (start, number) in enumerate(markers):
        end = markers[position + 1][0] if position + 1 < len(markers) else len(block)
        segment = block[start:end]
        transcript_at = next(
            (index for index, line in enumerate(segment) if TRANSCRIPT_RE.match(line)),
            None,
        )
        if transcript_at is None:
            continue

        transcript: list[str] = []
        found_intervention = False
        for line in segment[transcript_at + 1 :]:
            if ANSWER_KEY_RE.match(line) or line.strip() == "---":
                break
            if not line.strip():
                if found_intervention:
                    transcript.append("")
                continue
            if not SPEAKER_RE.match(line):
                # En Aptis, tras el bloque de intervenciones pueden aparecer
                # las preguntas y opciones. No forman parte del transcript.
                if found_intervention:
                    break
                continue
            found_intervention = True
            transcript.append(line.rstrip())
        transcript = _trim(transcript)
        if transcript:
            questions.append((number, transcript))
    return questions


def extract_parts(text: str) -> dict[int, ListeningPart]:
    parts: dict[int, ListeningPart] = {}
    for number, block in _part_blocks(text.splitlines()):
        questions = _extract_questions(block)
        if questions:
            parts[number] = ListeningPart(number, questions)
    return parts


def _number_narrator(lines: list[str], question: int) -> list[str]:
    result = list(lines)
    for index, line in enumerate(result):
        match = NARRATOR_RE.match(line)
        if not match:
            continue
        speech = match.group(2).strip()
        already_numbered = re.match(
            rf"Question\s+{question}(?:\s*[.:–—-]|\s*$)", speech, re.IGNORECASE
        )
        if not already_numbered:
            result[index] = f"{match.group(1)}Question {question}. {speech}"
        result[index] = f"{result[index].rstrip()} [[p700]]"
        break
    return result


def _append_to_last_intervention(lines: list[str], marker: str) -> list[str]:
    result = list(lines)
    for index in range(len(result) - 1, -1, -1):
        if result[index].strip():
            result[index] = f"{result[index].rstrip()} {marker}"
            break
    return result


def _normalize_for_tts(line: str) -> str:
    line = SEN_RE.sub("Special Educational Needs", line)
    if any(exception in line for exception in PE_EXCEPTIONS):
        return line
    return PE_RE.sub("physical education", line)


def render_test(test_number: int, parts: dict[int, ListeningPart]) -> str:
    output = [
        "=" * 60,
        f"Test {test_number}",
        "=" * 60,
        "",
    ]
    for part_number in range(1, 5):
        part = parts[part_number]
        intro = f"Narrator: Listening, Part {part_number}."
        part_lines = [f"{intro}[[p400]]"]
        if part_number == 1:
            part_lines.insert(
                0,
                (
                    "Narrator: Listening test. Listen to the recordings and answer the questions. "
                    "You can listen to each recording TWO TIMES ONLY.[[p1200]]"
                ),
            )
        for question_index, (question, transcript) in enumerate(part.questions):
            if question_index:
                part_lines = _append_to_last_intervention(part_lines, "[[p1200]]")
            part_lines.extend(
                ["", *(_normalize_for_tts(line) for line in _number_narrator(transcript, question))]
            )
        if part_number != 4:
            part_lines = _append_to_last_intervention(part_lines, "[[p2400]]")

        output.extend(
            [
                f"Test {test_number} - Listening - Part {part_number}",
                "",
                *part_lines,
            ]
        )
        output.extend(["", ""])
    return "\n".join(output).rstrip() + "\n"


def collect_tests(
    root: Path, output_path: Path
) -> tuple[list[tuple[Source, dict[int, ListeningPart]]], list[str]]:
    tests: list[tuple[Source, dict[int, ListeningPart]]] = []
    warnings: list[str] = []
    for source in find_sources(root, output_path):
        parts = extract_parts(read_source(source))
        if not parts:
            continue
        missing = [number for number in range(1, 5) if number not in parts]
        if missing:
            warnings.append(
                f"{source.label}: faltan las partes {', '.join(map(str, missing))}; se omite."
            )
            continue
        tests.append((source, parts))
    return tests, warnings


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extrae los transcripts de Listening Aptis General y los une en un TXT global."
    )
    parser.add_argument("ruta", type=Path, help="Carpeta que contiene los TXT o ZIP.")
    parser.add_argument(
        "-o", "--output", type=Path, default=Path(DEFAULT_OUTPUT_NAME),
        help=f"Nombre o ruta de salida (por defecto: {DEFAULT_OUTPUT_NAME}).",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    root = args.ruta.expanduser().resolve()
    if not root.is_dir():
        parser.error(f"La ruta no existe o no es una carpeta: {root}")
    output_path = args.output.expanduser()
    if not output_path.is_absolute():
        output_path = root / output_path
    output_path = output_path.resolve()

    tests, warnings = collect_tests(root, output_path)
    if args.dry_run:
        print(f"Tests completos encontrados: {len(tests)}")
        for index, (source, parts) in enumerate(tests, start=1):
            total = sum(len(part.questions) for part in parts.values())
            print(f"Test {index}: {source.label} ({total} preguntas)")
    else:
        output_path.write_text(
            "\n".join(render_test(index, parts) for index, (_, parts) in enumerate(tests, 1)),
            encoding="utf-8",
        )
        print(f"Tests escritos: {len(tests)}")
        print(f"Archivo global: {output_path}")
    for warning in warnings:
        print(f"AVISO: {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
