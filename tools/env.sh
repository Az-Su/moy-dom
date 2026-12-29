# Общие пути: Python с Blender и шумодав. Подключается остальными скриптами.
KV=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd); PY=${PY:-$KV/.venv/bin/python}
export OIDN_LIB=${OIDN_LIB:-$(ls -d "$KV"/build/oidn/oidn-*/lib 2>/dev/null | head -1)}
