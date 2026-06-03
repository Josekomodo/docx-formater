#!/usr/bin/env bash
# Crea el entorno virtual e instala dependencias

set -e

VENV_DIR=".venv"

echo "Creando entorno virtual en '$VENV_DIR'..."
python -m venv "$VENV_DIR"

echo "Activando entorno e instalando dependencias..."
source "$VENV_DIR/bin/activate"
pip install --upgrade pip
pip install -r requirements.txt

echo ""
echo "✅ Listo. Para ejecutar el programa:"
echo "   source .venv/bin/activate"
echo "   python organizar_docx.py"
