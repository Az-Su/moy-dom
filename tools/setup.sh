#!/bin/bash
# Готовит чистую машину: Blender как модуль Python, шумодав, постель, вид за окном, материалы. Повторный запуск докачивает недостающее.
# Нужны Python 3.13, около 3 ГБ на диске и интернет. Linux x86-64 или Mac на Apple Silicon (на Mac ни разу не запускали).
set -e; . "$(dirname "$0")/env.sh"; cd "$KV"
case $(uname -s)-$(uname -m) in
  Linux-x86_64) O=oidn-2.3.3.x86_64.linux ;;
  Darwin-arm64) O=oidn-2.3.3.arm64.macos ;;
  *) echo "Нет готовой сборки Blender для $(uname -s) $(uname -m)"; exit 1 ;;
esac
P=$(command -v python3.13) || { echo "Нужен Python 3.13: под другие версии Blender не собран"; exit 1; }
[ -x .venv/bin/python ] || "$P" -m venv .venv
.venv/bin/pip install -q bpy==5.2.6 numpy==2.5.5 scipy==1.18.1 pillow==13.0.0 OpenEXR==3.5.5 shapely==2.2.0
mkdir -p build/oidn
[ -d build/oidn/$O ] || curl -fsSL https://github.com/RenderKit/oidn/releases/download/v2.3.3/$O.tar.gz | tar xz -C build/oidn
.venv/bin/python tools/kit.py unpack
[ -f build/tex/oak_plank.color.png ] || .venv/bin/python pipeline/textures.py build/tex
echo "Готово. Дальше: bash tools/make.sh geo"
