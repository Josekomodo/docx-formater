# -*- coding: utf-8 -*-
"""
Compresion de imagenes para "doc_final - fisico.docx".

- Crea copia de seguridad.
- Reoptimiza JPEG.
- Convierte PNG sin transparencia a JPEG si el resultado pesa menos.
- Conserva PNG con transparencia, aplicando optimize si reduce peso.
- Actualiza relaciones y tipos de contenido cuando cambia una extension.
"""

from __future__ import annotations

import argparse
import os
import posixpath
import shutil
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree
from PIL import Image, ImageOps


CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
RELS_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
JPEG_QUALITY = 85


def _unique_backup_path(path: Path) -> Path:
    base = path.with_name(f"{path.stem}.backup_antes_compresion_imagenes{path.suffix}")
    if not base.exists():
        return base

    counter = 1
    while True:
        candidate = path.with_name(
            f"{path.stem}.backup_antes_compresion_imagenes_{counter}{path.suffix}"
        )
        if not candidate.exists():
            return candidate
        counter += 1


def _has_alpha(image: Image.Image) -> bool:
    if image.mode in {"RGBA", "LA"}:
        return True
    if image.mode == "P" and "transparency" in image.info:
        return True
    return False


def _jpeg_bytes(image: Image.Image) -> bytes:
    image = ImageOps.exif_transpose(image)
    if image.mode not in {"RGB", "L"}:
        image = image.convert("RGB")

    output = BytesIO()
    image.save(
        output,
        format="JPEG",
        quality=JPEG_QUALITY,
        optimize=True,
        progressive=True,
    )
    return output.getvalue()


def _png_bytes(image: Image.Image) -> bytes:
    output = BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def _compress_media(name: str, data: bytes) -> tuple[str, bytes, str]:
    try:
        image = Image.open(BytesIO(data))
        image.load()
    except Exception:
        return name, data, "skipped-unreadable"

    original_format = (image.format or "").upper()
    extension = Path(name).suffix.lower()

    if original_format in {"JPEG", "JPG"} or extension in {".jpg", ".jpeg"}:
        compressed = _jpeg_bytes(image)
        if len(compressed) < len(data):
            return name, compressed, "jpeg-optimized"
        return name, data, "kept"

    if original_format == "PNG" or extension == ".png":
        if _has_alpha(image):
            compressed = _png_bytes(image)
            if len(compressed) < len(data):
                return name, compressed, "png-optimized"
            return name, data, "kept"

        compressed = _jpeg_bytes(image)
        if len(compressed) < len(data):
            new_name = str(Path(name).with_suffix(".jpg")).replace("\\", "/")
            return new_name, compressed, "png-to-jpeg"
        return name, data, "kept"

    return name, data, "skipped-unsupported"


def _source_dir_for_rels(rels_path: str) -> str:
    source_part = rels_path.replace("/_rels/", "/")
    if source_part.endswith(".rels"):
        source_part = source_part[:-5]
    return posixpath.dirname(source_part)


def _resolve_target(source_dir: str, target: str) -> str:
    if target.startswith("/") or "://" in target:
        return target
    return posixpath.normpath(posixpath.join(source_dir, target))


def _relative_target(source_dir: str, target_path: str) -> str:
    return posixpath.relpath(target_path, source_dir)


def _update_relationships(rels_xml: bytes, rels_path: str, rename_map: dict[str, str]) -> bytes:
    root = etree.fromstring(rels_xml)
    changed = False
    source_dir = _source_dir_for_rels(rels_path)

    for rel in root.findall(f"{{{RELS_NS}}}Relationship"):
        target = rel.get("Target")
        if not target:
            continue
        resolved = _resolve_target(source_dir, target)
        new_resolved = rename_map.get(resolved)
        if new_resolved is None:
            continue
        rel.set("Target", _relative_target(source_dir, new_resolved))
        changed = True

    if not changed:
        return rels_xml
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _ensure_content_types(content_xml: bytes) -> bytes:
    root = etree.fromstring(content_xml)
    default_tag = f"{{{CONTENT_TYPES_NS}}}Default"

    defaults = {node.get("Extension"): node for node in root.findall(default_tag)}
    changed = False
    for extension in ("jpg", "jpeg"):
        node = defaults.get(extension)
        if node is None:
            node = etree.Element(default_tag)
            node.set("Extension", extension)
            node.set("ContentType", "image/jpeg")
            root.insert(0, node)
            changed = True
        elif node.get("ContentType") != "image/jpeg":
            node.set("ContentType", "image/jpeg")
            changed = True

    if not changed:
        return content_xml
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def comprimir(path: Path) -> dict[str, int | str]:
    if not path.exists():
        raise FileNotFoundError(f"No existe el documento: {path}")

    backup = _unique_backup_path(path)
    shutil.copy2(path, backup)

    temp = path.with_name(f".{path.stem}.imagenes.tmp{path.suffix}")
    original_size = path.stat().st_size
    new_media: dict[str, bytes] = {}
    rename_map: dict[str, str] = {}
    old_media_names: set[str] = set()
    stats = {
        "backup": str(backup),
        "original_size": original_size,
        "final_size": 0,
        "media_files": 0,
        "converted_png_to_jpeg": 0,
        "optimized_jpeg": 0,
        "optimized_png": 0,
        "kept": 0,
        "skipped": 0,
        "media_original_bytes": 0,
        "media_final_bytes": 0,
    }

    with ZipFile(path, "r") as zin:
        for name in zin.namelist():
            if not name.startswith("word/media/"):
                continue
            data = zin.read(name)
            stats["media_files"] += 1
            stats["media_original_bytes"] += len(data)

            new_name, compressed, action = _compress_media(name, data)
            old_media_names.add(name)
            new_media[new_name] = compressed
            stats["media_final_bytes"] += len(compressed)

            if new_name != name:
                rename_map[name] = new_name

            if action == "png-to-jpeg":
                stats["converted_png_to_jpeg"] += 1
            elif action == "jpeg-optimized":
                stats["optimized_jpeg"] += 1
            elif action == "png-optimized":
                stats["optimized_png"] += 1
            elif action == "kept":
                stats["kept"] += 1
            else:
                stats["skipped"] += 1

        with ZipFile(temp, "w", ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                if item.filename in old_media_names:
                    continue

                data = zin.read(item.filename)
                if item.filename.endswith(".rels"):
                    data = _update_relationships(data, item.filename, rename_map)
                elif item.filename == "[Content_Types].xml":
                    data = _ensure_content_types(data)
                zout.writestr(item, data)

            for name, data in new_media.items():
                zout.writestr(name, data)

    os.replace(temp, path)
    stats["final_size"] = path.stat().st_size
    return stats


def _mb(value: int) -> str:
    return f"{value / (1024 * 1024):.2f} MB"


def main() -> None:
    parser = argparse.ArgumentParser(description="Comprime imagenes internas de un DOCX.")
    parser.add_argument("docx", nargs="?", default="doc_final - fisico.docx")
    args = parser.parse_args()

    stats = comprimir(Path(args.docx))
    print(f"Guardado: {args.docx}")
    print(f"Backup: {stats['backup']}")
    print(f"Tamaño DOCX: {_mb(stats['original_size'])} -> {_mb(stats['final_size'])}")
    print(
        "Imagenes: {media_files}, PNG->JPEG: {converted_png_to_jpeg}, "
        "JPEG optimizadas: {optimized_jpeg}, PNG optimizadas: {optimized_png}, "
        "sin cambios: {kept}, omitidas: {skipped}".format(**stats)
    )
    print(
        f"Peso multimedia: {_mb(stats['media_original_bytes'])} "
        f"-> {_mb(stats['media_final_bytes'])}"
    )


if __name__ == "__main__":
    main()
