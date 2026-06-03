# Organizador de documentos .docx

Recorre una ruta del sistema buscando archivos `.docx` en subcarpetas, los ordena
por el timestamp del nombre de carpeta (más antiguo primero) y los copia en la raíz
de esa ruta renombrados por número de orden: `01.docx`, `02.docx`, `03.docx`...

Si se añade portada, se copia como `00_portada.docx`.

## Estructura del proyecto

```
.
├── portadas/          ← Coloca aquí tus portadas (.docx)
├── organizar_docx.py  ← Script principal
├── requirements.txt
├── setup_venv.bat     ← Setup en Windows
└── setup_venv.sh      ← Setup en Linux/macOS
```

## Instalación

### Windows
```bat
setup_venv.bat
```

### Linux / macOS
```bash
chmod +x setup_venv.sh
./setup_venv.sh
```

## Uso

1. Activa el entorno virtual:
   - Windows: `.venv\Scripts\activate`
   - Linux/macOS: `source .venv/bin/activate`

2. Ejecuta el script:
   ```bash
   python organizar_docx.py
   ```

3. Introduce la ruta completa cuando se te pida.

4. Responde si quieres añadir portada. Si dices que sí, se listarán los `.docx`
   disponibles en `portadas/` para que elijas.

5. Confirma la operación. Los archivos se copian en la raíz de la ruta analizada:

```
ruta_analizada/
├── 00_portada.docx   ← portada (si se eligió)
├── 01.docx           ← documento más antiguo
├── 02.docx
├── ...
└── 10.docx           ← documento más reciente
```

Los archivos originales en sus subcarpetas no se modifican ni eliminan.

## Convención de nombres de carpeta

Las subcarpetas deben incluir un timestamp para que el ordenamiento funcione:

| Ejemplo de carpeta                 | Timestamp detectado  |
|------------------------------------|----------------------|
| `20240315_informe`                 | 20240315             |
| `2024-03-15_reunion`               | 20240315             |
| `aptis_General_20260413_210155`    | 20260413210155       |

Si una carpeta no tiene timestamp reconocible, sus documentos van al final.

## Unificacion final

Despues de copiar y renombrar, el script une automaticamente los documentos
numerados en `documento_unificado.docx`, respetando sus secciones y este orden:

```text
00_portada.docx, 01.docx, 02.docx, 03.docx...
```

Si los documentos ya estan numerados en la raiz de una carpeta, puedes ejecutar
solo la unificacion:

```bash
python organizar_docx.py --unificar-raiz "C:\ruta\a\la\carpeta"
```

Durante la unificacion tambien comprime las imagenes JPEG/PNG internas:
aplica calidad JPEG 85, convierte PNG opacos a JPEG actualizando las relaciones
internas del `.docx`, y reduce imagenes que superen 2200 px en su lado mayor.

## Notas

- Se ignoran archivos comprimidos (`.zip`, `.rar`, `.7z`, `.tar`, `.gz`, `.bz2`, `.xz`).
- Los archivos originales no se tocan.
- Si ya existe un archivo con el mismo nombre en la raíz, se sobreescribe avisando.
