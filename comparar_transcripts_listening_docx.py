# -*- coding: utf-8 -*-
"""
Compara el TXT global de Listening con los transcripts de documento_unificado.docx.

La comparacion ignora:
- nombres/etiquetas de hablantes al principio de linea,
- lineas de Narrator,
- marcadores [[p...]],
- puntuacion, mayusculas, acentos y espacios.

Uso:
    python comparar_transcripts_listening_docx.py
"""

from __future__ import annotations

import argparse
import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from zipfile import ZipFile


DEFAULT_ROOT = Path(
    r"D:\Windows\Usuario\Documents\Examenes\IELTS\Academic"
    r"\IELTS Academic Practice Exams"
)
DEFAULT_TXT = DEFAULT_ROOT / "listening_transcripts_global.txt"
DEFAULT_DOCX = DEFAULT_ROOT / "documento_unificado.docx"

GLOBAL_PART_RE = re.compile(r"^\s*Test\s+(\d+)\s*-\s*Listening\s*-\s*Part\s+([1-4])\s*$")
DOCX_PART_RE = re.compile(r"^\s*Listening\s*[-–—]\s*Part\s+([1-4])\s*$", re.IGNORECASE)
SPEAKING_PART_RE = re.compile(r"^\s*Speaking\s*[-–—]\s*Part\s+\d+\s*$", re.IGNORECASE)
SPEAKER_LABEL_RE = re.compile(r"^\s*(?!Narrator\b)[A-Za-z][^:\d]{0,80}:\s*")
NARRATOR_RE = re.compile(r"^\s*Narrator\s*:", re.IGNORECASE)
PAUSE_RE = re.compile(r"\[\[p\d+\]\]")


@dataclass
class PartBlock:
    lines: list[str] = field(default_factory=list)
    start_ref: int | None = None
    end_ref: int | None = None


@dataclass
class TestBlock:
    number: int
    parts: dict[int, PartBlock] = field(default_factory=dict)


def _read_text(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def _docx_paragraphs(path: Path) -> list[str]:
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    w_t = f"{{{ns['w']}}}t"
    w_tab = f"{{{ns['w']}}}tab"
    w_br = f"{{{ns['w']}}}br"

    with ZipFile(path) as zf:
        xml = zf.read("word/document.xml")

    root = ET.fromstring(xml)
    paragraphs: list[str] = []
    for paragraph in root.findall(".//w:p", ns):
        chunks: list[str] = []
        for node in paragraph.iter():
            if node.tag == w_t:
                chunks.append(node.text or "")
            elif node.tag == w_tab:
                chunks.append("\t")
            elif node.tag == w_br:
                chunks.append("\n")
        text = "".join(chunks).strip()
        if text:
            paragraphs.append(text)
    return paragraphs


def extract_global_tests(path: Path) -> list[TestBlock]:
    tests: dict[int, TestBlock] = {}
    current_test: int | None = None
    current_part: int | None = None

    for line_number, line in enumerate(_read_text(path).splitlines(), start=1):
        match = GLOBAL_PART_RE.match(line)
        if match:
            current_test = int(match.group(1))
            current_part = int(match.group(2))
            test = tests.setdefault(current_test, TestBlock(number=current_test))
            test.parts[current_part] = PartBlock(start_ref=line_number)
            continue

        if current_test is not None and current_part is not None:
            part = tests[current_test].parts[current_part]
            part.lines.append(line)
            part.end_ref = line_number

    return [tests[number] for number in sorted(tests)]


def extract_docx_tests(path: Path) -> list[TestBlock]:
    paragraphs = _docx_paragraphs(path)
    tests: list[TestBlock] = []
    current_test: TestBlock | None = None
    current_part: int | None = None
    in_transcripts = False

    for paragraph_number, text in enumerate(paragraphs, start=1):
        if text.strip().lower() == "transcripts":
            current_test = TestBlock(number=len(tests) + 1)
            in_transcripts = True
            current_part = None
            continue

        if not in_transcripts or current_test is None:
            continue

        if SPEAKING_PART_RE.match(text):
            tests.append(current_test)
            current_test = None
            current_part = None
            in_transcripts = False
            continue

        part_match = DOCX_PART_RE.match(text)
        if part_match:
            current_part = int(part_match.group(1))
            current_test.parts[current_part] = PartBlock(start_ref=paragraph_number)
            continue

        if current_part is None:
            continue

        if text.strip().lower() == "transcript:":
            continue

        part = current_test.parts[current_part]
        part.lines.append(text)
        part.end_ref = paragraph_number

    if in_transcripts and current_test is not None:
        tests.append(current_test)

    return tests


def _strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(char for char in normalized if not unicodedata.combining(char))


def _should_ignore_line(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return True
    if stripped.startswith("[[p") and stripped.endswith("]]"):
        return True
    if stripped.startswith("="):
        return True
    if re.fullmatch(r"Test\s+\d+", stripped):
        return True
    if stripped.startswith("All the recordings will be played once only."):
        return True
    return False


def _line_without_ignored_labels(line: str) -> str:
    line = PAUSE_RE.sub(" ", line).strip()

    if NARRATOR_RE.match(line):
        narrator_body = NARRATOR_RE.sub("", line, count=1).strip()
        if ":" not in narrator_body:
            return ""
        return narrator_body.split(":", 1)[1].strip()

    return SPEAKER_LABEL_RE.sub("", line)


def normalize_lines(lines: list[str]) -> list[str]:
    tokens: list[str] = []
    for line in lines:
        if _should_ignore_line(line):
            continue

        line = _line_without_ignored_labels(line)
        if not line:
            continue

        line = line.replace("£", " pounds ").replace("Ł", " pounds ")
        line = _strip_accents(line).lower()
        tokens.extend(re.findall(r"[a-z0-9]+", line))
    return tokens


def _snippet(tokens: list[str], start: int, end: int, radius: int = 14) -> str:
    left = max(0, start - radius)
    right = min(len(tokens), end + radius)
    prefix = "... " if left > 0 else ""
    suffix = " ..." if right < len(tokens) else ""
    return prefix + " ".join(tokens[left:right]) + suffix


def diff_snippets(
    txt_tokens: list[str],
    docx_tokens: list[str],
    max_diffs: int,
) -> list[tuple[str, str, str]]:
    snippets: list[tuple[str, str, str]] = []
    matcher = SequenceMatcher(None, txt_tokens, docx_tokens, autojunk=False)

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        snippets.append(
            (
                tag,
                _snippet(txt_tokens, i1, i2),
                _snippet(docx_tokens, j1, j2),
            )
        )
        if len(snippets) >= max_diffs:
            break

    return snippets


def compare_tests(
    txt_tests: list[TestBlock],
    docx_tests: list[TestBlock],
    max_diffs: int,
) -> tuple[list[str], int, int]:
    report: list[str] = []
    ok_parts = 0
    bad_parts = 0

    max_tests = max(len(txt_tests), len(docx_tests))
    txt_by_number = {test.number: test for test in txt_tests}
    docx_by_number = {test.number: test for test in docx_tests}

    for test_number in range(1, max_tests + 1):
        txt_test = txt_by_number.get(test_number)
        docx_test = docx_by_number.get(test_number)

        if txt_test is None or docx_test is None:
            bad_parts += 4
            report.append(
                f"Test {test_number}: falta completo en "
                f"{'TXT' if txt_test is None else 'DOCX'}."
            )
            continue

        for part_number in range(1, 5):
            txt_part = txt_test.parts.get(part_number)
            docx_part = docx_test.parts.get(part_number)

            if txt_part is None or docx_part is None:
                bad_parts += 1
                report.append(
                    f"Test {test_number} Part {part_number}: falta en "
                    f"{'TXT' if txt_part is None else 'DOCX'}."
                )
                continue

            txt_tokens = normalize_lines(txt_part.lines)
            docx_tokens = normalize_lines(docx_part.lines)

            if txt_tokens == docx_tokens:
                ok_parts += 1
                continue

            bad_parts += 1
            ratio = SequenceMatcher(None, txt_tokens, docx_tokens, autojunk=False).ratio()
            report.append(
                f"Test {test_number} Part {part_number}: INCONSISTENCIA "
                f"(similitud {ratio:.4f}; TXT lineas {txt_part.start_ref}-{txt_part.end_ref}; "
                f"DOCX parrafos {docx_part.start_ref}-{docx_part.end_ref})."
            )
            for index, (tag, txt_snippet, docx_snippet) in enumerate(
                diff_snippets(txt_tokens, docx_tokens, max_diffs),
                start=1,
            ):
                report.append(f"  Diferencia {index} ({tag})")
                report.append(f"    TXT : {txt_snippet}")
                report.append(f"    DOCX: {docx_snippet}")

    return report, ok_parts, bad_parts


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compara contenido conversacional entre TXT global y DOCX unificado."
    )
    parser.add_argument("--txt", type=Path, default=DEFAULT_TXT, help="Ruta del TXT global.")
    parser.add_argument("--docx", type=Path, default=DEFAULT_DOCX, help="Ruta del DOCX unificado.")
    parser.add_argument(
        "--max-diffs",
        type=int,
        default=4,
        help="Maximo de diferencias de ejemplo por parte inconsistente.",
    )
    args = parser.parse_args()

    txt_path = args.txt.expanduser().resolve()
    docx_path = args.docx.expanduser().resolve()
    if not txt_path.exists():
        parser.error(f"No existe el TXT: {txt_path}")
    if not docx_path.exists():
        parser.error(f"No existe el DOCX: {docx_path}")

    txt_tests = extract_global_tests(txt_path)
    docx_tests = extract_docx_tests(docx_path)
    report, ok_parts, bad_parts = compare_tests(txt_tests, docx_tests, max(1, args.max_diffs))

    print(f"TXT: {txt_path}")
    print(f"DOCX: {docx_path}")
    print(f"Tests TXT: {len(txt_tests)}")
    print(f"Tests DOCX: {len(docx_tests)}")
    print(f"Partes OK: {ok_parts}")
    print(f"Partes con inconsistencias: {bad_parts}")
    print()

    if report:
        print("INFORME")
        print("-" * 60)
        print("\n".join(report))
        return 1

    print("INFORME")
    print("-" * 60)
    print("Sin inconsistencias de contenido detectadas.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
