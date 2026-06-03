# -*- coding: utf-8 -*-
"""
unificar_docx.py
----------------
Recorre una ruta dada, busca archivos .docx en subcarpetas (ignora comprimidos),
los ordena por el timestamp del nombre de la carpeta contenedora (más antiguo primero)
y los copia en la raíz de esa ruta renombrados como 01.docx, 02.docx, 03.docx...

Opcionalmente copia también una portada como 00_portada.docx al inicio.
"""

import os
import re
import sys
import shutil
import warnings
import tempfile
import zipfile
from copy import deepcopy
from io import BytesIO
from pathlib import Path, PurePosixPath

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).parent.resolve()
PORTADAS_DIR = SCRIPT_DIR / "portadas"

TIMESTAMP_RE = re.compile(
    r"(\d{4}[-_]?\d{2}[-_]?\d{2}(?:[-_T]?\d{2}[-_:]?\d{2}(?:[-_:]?\d{2})?)?)"
)

EXTENSIONES_IGNORAR = {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"}
NOMBRE_UNIFICADO = "documento_unificado.docx"
NUMERO_INICIAL_RE = re.compile(r"^(\d+)")
COMPRIMIR_IMAGENES = True
CALIDAD_JPEG = 85
MAX_LADO_IMAGEN = 2200
EXTENSIONES_IMAGEN_COMPRIMIBLES = {".jpg", ".jpeg", ".png"}

# ---------------------------------------------------------------------------
# Utilidades de entrada
# ---------------------------------------------------------------------------

def normalizar(texto: str) -> str:
    reemplazos = str.maketrans("áéíóúÁÉÍÓÚàèìòùÀÈÌÒÙ", "aeiouAEIOUaeiouAEIOU")
    return texto.strip().translate(reemplazos).lower()


def es_afirmativo(texto: str) -> bool:
    return normalizar(texto) in ("si", "s", "yes", "y")


# ---------------------------------------------------------------------------
# Portadas
# ---------------------------------------------------------------------------

def listar_portadas() -> list:
    if not PORTADAS_DIR.exists():
        return []
    return sorted(PORTADAS_DIR.glob("*.docx"))


def seleccionar_portada():
    portadas = listar_portadas()
    if not portadas:
        print("  ⚠  No hay archivos .docx en 'portadas/'. Continuando sin portada.")
        return None

    print("\n  Portadas disponibles:")
    for i, p in enumerate(portadas, 1):
        print(f"    [{i}] {p.name}")

    while True:
        eleccion = input("\n  Introduce el número de la portada: ").strip()
        if eleccion.isdigit() and 1 <= int(eleccion) <= len(portadas):
            return portadas[int(eleccion) - 1]
        print("  Opción no válida. Inténtalo de nuevo.")


# ---------------------------------------------------------------------------
# Búsqueda y ordenación de .docx
# ---------------------------------------------------------------------------

def extraer_timestamp(nombre: str) -> str:
    match = TIMESTAMP_RE.search(nombre)
    if match:
        return re.sub(r"[-_T: ]", "", match.group(1))
    return nombre


def buscar_docx(ruta_base: Path) -> list:
    """
    Devuelve lista de (clave_orden, Path) ordenada por timestamp
    de la carpeta de primer nivel (más antiguo primero).
    """
    resultados = []

    for root, dirs, files in os.walk(ruta_base):
        root_path = Path(root)
        if root_path == ruta_base:
            continue

        try:
            relativa = root_path.relative_to(ruta_base)
            carpeta_nivel1 = relativa.parts[0]
        except ValueError:
            carpeta_nivel1 = root_path.name

        clave = extraer_timestamp(carpeta_nivel1)

        for archivo in files:
            sufijo = Path(archivo).suffix.lower()
            if sufijo in EXTENSIONES_IGNORAR:
                continue
            if sufijo == ".docx":
                resultados.append((clave, root_path / archivo))

    resultados.sort(key=lambda x: (x[0], str(x[1])))
    return resultados


def ordenar_docx_numerados(rutas: list[Path]) -> list[Path]:
    """
    Ordena documentos por el numero inicial de su nombre:
      00_portada.docx, 01.docx, 02.docx, ...
    Los nombres sin numero van al final.
    """
    def clave(ruta: Path):
        match = NUMERO_INICIAL_RE.match(ruta.stem)
        if match:
            return (0, int(match.group(1)), ruta.name.lower())
        return (1, ruta.name.lower())

    return sorted(rutas, key=clave)


def buscar_docx_numerados_en_raiz(ruta_base: Path, salida: Path | None = None) -> list[Path]:
    """
    Devuelve los .docx que ya estan en la raiz y empiezan por numero.
    Excluye el documento de salida para evitar unir un resultado anterior.
    """
    salida_resuelta = salida.resolve() if salida else None
    documentos = []

    for ruta in ruta_base.glob("*.docx"):
        if salida_resuelta and ruta.resolve() == salida_resuelta:
            continue
        if NUMERO_INICIAL_RE.match(ruta.stem):
            documentos.append(ruta)

    return ordenar_docx_numerados(documentos)


# ---------------------------------------------------------------------------
# Copia y renombrado
# ---------------------------------------------------------------------------

def copiar_archivos(portada, archivos: list, ruta_base: Path):
    """
    Copia los archivos en ruta_base renombrados por orden:
      00_portada.docx  (si hay portada)
      01.docx, 02.docx, 03.docx...
    """
    # Calcular ancho del número según total de archivos
    total = len(archivos)
    ancho = len(str(total))

    copiados = []

    # Portada → 00_portada.docx
    if portada:
        destino = ruta_base / "00_portada.docx"
        if destino.exists():
            print(f"  ⚠  '{destino.name}' ya existe, se sobreescribirá.")
        shutil.copy2(str(portada), str(destino))
        print(f"  📄 00_portada.docx  ←  {portada.name}")
        copiados.append(destino)

    # Documentos ordenados → 01.docx, 02.docx...
    for idx, (clave, ruta) in enumerate(archivos, start=1):
        nombre_destino = f"{str(idx).zfill(ancho)}.docx"
        destino = ruta_base / nombre_destino
        if destino.exists():
            print(f"  ⚠  '{nombre_destino}' ya existe, se sobreescribirá.")
        shutil.copy2(str(ruta), str(destino))
        try:
            rel = ruta.relative_to(ruta_base)
        except ValueError:
            rel = ruta
        print(f"  [{str(idx).zfill(ancho)}] {nombre_destino}  ←  {rel}  (orden: {clave})")
        copiados.append(destino)

    return copiados


# ---------------------------------------------------------------------------
# Compresion de imagenes
# ---------------------------------------------------------------------------

def _redimensionar_si_es_necesario(imagen, max_lado: int, filtro_remuestreo):
    ancho, alto = imagen.size
    lado_mayor = max(ancho, alto)
    if lado_mayor <= max_lado:
        return imagen

    escala = max_lado / lado_mayor
    nuevo_tamano = (max(1, int(ancho * escala)), max(1, int(alto * escala)))
    return imagen.resize(nuevo_tamano, filtro_remuestreo)


def _imagen_tiene_transparencia(imagen) -> bool:
    if imagen.mode in {"RGBA", "LA"}:
        return imagen.getchannel("A").getextrema()[0] < 255
    if imagen.mode == "P" and "transparency" in imagen.info:
        return True
    return False


def _nombre_jpeg_unico(nombre: str, nombres_existentes: set[str], nombres_usados: set[str]) -> str:
    ruta = PurePosixPath(nombre)
    candidato = str(ruta.with_suffix(".jpeg"))
    contador = 1

    while candidato in nombres_existentes or candidato in nombres_usados:
        candidato = str(ruta.with_name(f"{ruta.stem}_comprimida_{contador}.jpeg"))
        contador += 1

    nombres_usados.add(candidato)
    return candidato


def _comprimir_imagen_docx(
    nombre: str,
    datos: bytes,
    calidad_jpeg: int,
    max_lado: int,
    nombres_existentes: set[str],
    nombres_usados: set[str],
) -> tuple[str, bytes, bool]:
    extension = PurePosixPath(nombre).suffix.lower()
    if extension not in EXTENSIONES_IMAGEN_COMPRIMIBLES:
        return nombre, datos, False

    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError(
            "Falta Pillow para comprimir imagenes. Ejecuta: pip install -r requirements.txt"
        ) from exc

    try:
        with Image.open(BytesIO(datos)) as imagen_original:
            imagen_original.load()
            imagen = _redimensionar_si_es_necesario(
                imagen_original,
                max_lado,
                Image.Resampling.LANCZOS,
            )

            salida = BytesIO()
            convertido_a_jpeg = False
            if extension in {".jpg", ".jpeg"} or not _imagen_tiene_transparencia(imagen):
                if imagen.mode not in {"RGB", "L"}:
                    imagen = imagen.convert("RGB")
                imagen.save(
                    salida,
                    format="JPEG",
                    quality=calidad_jpeg,
                    optimize=True,
                    progressive=True,
                )
                convertido_a_jpeg = extension == ".png"
            else:
                imagen.save(salida, format="PNG", optimize=True, compress_level=9)

            datos_comprimidos = salida.getvalue()
            if len(datos_comprimidos) < len(datos):
                nuevo_nombre = nombre
                if convertido_a_jpeg:
                    nuevo_nombre = _nombre_jpeg_unico(nombre, nombres_existentes, nombres_usados)
                return nuevo_nombre, datos_comprimidos, convertido_a_jpeg
    except Exception:
        # Si una imagen no se puede procesar, se conserva tal cual.
        return nombre, datos, False

    return nombre, datos, False


def _copiar_zipinfo(item: zipfile.ZipInfo, nuevo_nombre: str) -> zipfile.ZipInfo:
    nuevo_item = zipfile.ZipInfo(nuevo_nombre, date_time=item.date_time)
    nuevo_item.comment = item.comment
    nuevo_item.extra = item.extra
    nuevo_item.internal_attr = item.internal_attr
    nuevo_item.external_attr = item.external_attr
    nuevo_item.create_system = item.create_system
    nuevo_item.compress_type = item.compress_type
    return nuevo_item


def _actualizar_referencias_imagen(datos: bytes, conversiones: dict[str, str]) -> bytes:
    for origen, destino in conversiones.items():
        nombre_origen = PurePosixPath(origen).name.encode("utf-8")
        nombre_destino = PurePosixPath(destino).name.encode("utf-8")
        datos = datos.replace(nombre_origen, nombre_destino)
    return datos


def _asegurar_content_type_jpeg(datos: bytes, hay_jpeg_nuevo: bool) -> bytes:
    if not hay_jpeg_nuevo or b'Extension="jpeg"' in datos:
        return datos

    nuevo_default = b'<Default Extension="jpeg" ContentType="image/jpeg"/>'
    return datos.replace(b"</Types>", nuevo_default + b"</Types>")


def comprimir_imagenes_docx(
    ruta_docx: Path,
    calidad_jpeg: int = CALIDAD_JPEG,
    max_lado: int = MAX_LADO_IMAGEN,
) -> dict:
    """
    Reescribe el .docx comprimiendo imagenes JPEG/PNG internas.
    Actualiza relaciones internas si convierte PNG opacos a JPEG.
    """
    total_original = 0
    total_final = 0
    imagenes = 0
    comprimidas = 0
    convertidas = 0
    conversiones = {}
    imagenes_procesadas = {}

    temp = tempfile.NamedTemporaryFile(
        delete=False,
        dir=str(ruta_docx.parent),
        prefix=f".{ruta_docx.stem}_",
        suffix=".docx",
    )
    temp.close()
    ruta_temporal = Path(temp.name)

    try:
        with zipfile.ZipFile(ruta_docx, "r") as entrada:
            nombres_existentes = set(entrada.namelist())
            nombres_usados = set()

            for item in entrada.infolist():
                if not item.filename.startswith("word/media/"):
                    continue

                extension = PurePosixPath(item.filename).suffix.lower()
                if extension not in EXTENSIONES_IMAGEN_COMPRIMIBLES:
                    continue

                datos = entrada.read(item.filename)
                imagenes += 1
                total_original += len(datos)
                nuevo_nombre, nuevos_datos, convertida = _comprimir_imagen_docx(
                    item.filename,
                    datos,
                    calidad_jpeg,
                    max_lado,
                    nombres_existentes,
                    nombres_usados,
                )
                total_final += len(nuevos_datos)

                if len(nuevos_datos) < len(datos):
                    comprimidas += 1
                if nuevo_nombre != item.filename:
                    conversiones[item.filename] = nuevo_nombre
                    convertidas += 1
                imagenes_procesadas[item.filename] = (nuevo_nombre, nuevos_datos)

            with zipfile.ZipFile(ruta_temporal, "w", zipfile.ZIP_DEFLATED) as salida:
                for item in entrada.infolist():
                    if item.filename in imagenes_procesadas:
                        nuevo_nombre, nuevos_datos = imagenes_procesadas[item.filename]
                        nuevo_item = item
                        if nuevo_nombre != item.filename:
                            nuevo_item = _copiar_zipinfo(item, nuevo_nombre)
                        salida.writestr(nuevo_item, nuevos_datos)
                        continue

                    datos = entrada.read(item.filename)
                    if item.filename.endswith(".rels"):
                        datos = _actualizar_referencias_imagen(datos, conversiones)
                    elif item.filename == "[Content_Types].xml":
                        datos = _asegurar_content_type_jpeg(datos, convertidas > 0)

                    salida.writestr(item, datos)

        os.replace(str(ruta_temporal), str(ruta_docx))
    finally:
        if ruta_temporal.exists():
            ruta_temporal.unlink()

    return {
        "imagenes": imagenes,
        "comprimidas": comprimidas,
        "convertidas": convertidas,
        "bytes_antes": total_original,
        "bytes_despues": total_final,
        "bytes_ahorrados": total_original - total_final,
    }


# ---------------------------------------------------------------------------
# Secciones
# ---------------------------------------------------------------------------

def _localname(elemento) -> str:
    return elemento.tag.rsplit("}", 1)[-1]


def _quitar_headers_y_footers(sectpr) -> None:
    for child in list(sectpr):
        if _localname(child) in {"headerReference", "footerReference"}:
            sectpr.remove(child)


def _get_or_add_ppr(paragraph_element):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    ppr = paragraph_element.find(qn("w:pPr"))
    if ppr is None:
        ppr = OxmlElement("w:pPr")
        paragraph_element.insert(0, ppr)
    return ppr


def _copiar_sectpr_final_a_ultimo_parrafo(doc) -> None:
    """
    docxcompose ignora el sectPr final de los documentos añadidos.
    Lo copiamos al ultimo parrafo de los documentos intermedios para que
    sus margenes finales delimiten el documento antes del siguiente.
    """
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    body = doc._element.body
    sectpr = body.sectPr
    if sectpr is None:
        return

    parrafos = [elemento for elemento in body if elemento.tag == qn("w:p")]
    if parrafos:
        parrafo = parrafos[-1]
    else:
        parrafo = OxmlElement("w:p")
        body.insert(0, parrafo)

    ppr = _get_or_add_ppr(parrafo)
    for child in list(ppr):
        if _localname(child) == "sectPr":
            ppr.remove(child)

    sectpr_copiado = deepcopy(sectpr)
    _quitar_headers_y_footers(sectpr_copiado)
    ppr.append(sectpr_copiado)


def _reemplazar_sectpr_final(destino_doc, origen_doc) -> None:
    """
    Deja como sectPr final el del ultimo documento real, porque docxcompose
    conserva el del documento maestro.
    """
    body_destino = destino_doc._element.body
    sectpr_origen = origen_doc._element.body.sectPr
    if sectpr_origen is None:
        return

    sectpr_copiado = deepcopy(sectpr_origen)
    _quitar_headers_y_footers(sectpr_copiado)

    if body_destino.sectPr is not None:
        body_destino.remove(body_destino.sectPr)
    body_destino.append(sectpr_copiado)


# ---------------------------------------------------------------------------
# Unificacion
# ---------------------------------------------------------------------------

def unificar_docx(documentos: list[Path], destino: Path) -> Path:
    """
    Une documentos .docx en un unico archivo, respetando el orden recibido.
    Usa docxcompose para preservar imagenes, tablas y relaciones internas.
    """
    if not documentos:
        raise ValueError("No hay documentos para unificar.")

    try:
        from docx import Document
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message="pkg_resources is deprecated as an API.*",
                category=UserWarning,
            )
            from docxcompose.composer import Composer
    except ImportError as exc:
        raise RuntimeError(
            "Falta una dependencia para unificar .docx. Ejecuta: pip install -r requirements.txt"
        ) from exc

    destino.parent.mkdir(parents=True, exist_ok=True)

    docs = [Document(str(ruta)) for ruta in documentos]
    for doc in docs[:-1]:
        _copiar_sectpr_final_a_ultimo_parrafo(doc)

    master = docs[0]
    composer = Composer(master)

    for doc in docs[1:]:
        composer.append(doc)

    _reemplazar_sectpr_final(composer.doc, docs[-1])

    composer.save(str(destino))
    if COMPRIMIR_IMAGENES:
        estadisticas = comprimir_imagenes_docx(destino)
        ahorro_mb = estadisticas["bytes_ahorrados"] / (1024 * 1024)
        print(
            "  Imagenes comprimidas: "
            f"{estadisticas['comprimidas']}/{estadisticas['imagenes']} "
            f"(PNG a JPEG: {estadisticas['convertidas']}, "
            f"ahorro: {ahorro_mb:.2f} MB)"
        )
    return destino


def unificar_docx_de_raiz(ruta_base: Path, nombre_salida: str = NOMBRE_UNIFICADO) -> Path:
    """
    Une los .docx numerados ya existentes en la raiz de ruta_base.
    """
    destino = ruta_base / nombre_salida
    documentos = buscar_docx_numerados_en_raiz(ruta_base, destino)

    if not documentos:
        raise ValueError(f"No se encontraron .docx numerados en: {ruta_base}")

    ancho = len(str(len(documentos)))
    print(f"\nUniendo {len(documentos)} documento(s) numerado(s):\n")
    for idx, ruta in enumerate(documentos, start=1):
        print(f"  {str(idx).zfill(ancho)}. {ruta.name}")

    return unificar_docx(documentos, destino)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--unificar-raiz":
        ruta_base = Path(sys.argv[2].strip().strip('"').strip("'"))
        nombre_salida = sys.argv[3] if len(sys.argv) >= 4 else NOMBRE_UNIFICADO

        if not ruta_base.is_dir():
            print(f"\n  La ruta '{ruta_base}' no existe o no es una carpeta.")
            sys.exit(1)

        try:
            destino = unificar_docx_de_raiz(ruta_base, nombre_salida)
        except (RuntimeError, ValueError) as exc:
            print(f"\n  {exc}")
            sys.exit(1)

        print(f"\n  Documento unificado creado en: {destino}")
        return

    print("=" * 60)
    print("  Organizador de documentos .docx")
    print("=" * 60)

    # 1. Ruta a analizar
    while True:
        ruta_input = input("\nIntroduce la ruta completa a analizar: ").strip().strip('"').strip("'")
        ruta_base = Path(ruta_input)
        if ruta_base.is_dir():
            break
        print(f"  ⚠  '{ruta_input}' no existe o no es una carpeta. Inténtalo de nuevo.")

    # 2. Portada
    portada = None
    if es_afirmativo(input("\n¿Quieres añadir portada? (Sí/No): ")):
        portada = seleccionar_portada()

    # 3. Buscar .docx en subcarpetas
    print(f"\n🔍 Buscando .docx en subcarpetas de: {ruta_base}")
    archivos = buscar_docx(ruta_base)

    if not archivos:
        print("  ⚠  No se encontraron archivos .docx. Saliendo.")
        sys.exit(0)

    print(f"  → {len(archivos)} archivo(s) encontrado(s), ordenados por timestamp:\n")
    ancho = len(str(len(archivos)))
    for idx, (clave, ruta) in enumerate(archivos, start=1):
        try:
            rel = ruta.relative_to(ruta_base)
        except ValueError:
            rel = ruta
        print(f"     {str(idx).zfill(ancho)}. {rel}  [orden: {clave}]")

    # 4. Confirmación
    print()
    if not es_afirmativo(input("¿Copiar y renombrar en la raíz de la ruta? (Sí/No): ")):
        print("  Operación cancelada.")
        sys.exit(0)

    # 5. Copiar
    print("\n📋 Copiando archivos...\n")
    copiados = copiar_archivos(portada, archivos, ruta_base)

    # 6. Unificar los documentos copiados en la raiz
    print(f"\nUnificando en un unico .docx: {NOMBRE_UNIFICADO}")
    try:
        destino = unificar_docx(ordenar_docx_numerados(copiados), ruta_base / NOMBRE_UNIFICADO)
    except RuntimeError as exc:
        print(f"\n  {exc}")
        sys.exit(1)

    print(f"  Documento unificado creado en: {destino}")

    print(f"\n  ✅ {len(copiados)} archivo(s) copiado(s) en: {ruta_base}")


if __name__ == "__main__":
    main()
