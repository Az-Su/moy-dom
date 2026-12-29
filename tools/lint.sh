#!/bin/bash
# lint.sh — синтаксис модулей страницы (node --check для .js не замечает ошибок в ES-модулях) и имена three.js: в vendor/three.js только то, что понадобилось странице
D=$(cd "$(dirname "$0")/.." && pwd); T=$(mktemp -d); r=0; for f in "$D"/viewer/js/*.js; do b=$(basename "$f" .js); cp "$f" "$T/$b.mjs"; node --check "$T/$b.mjs" 2> "$T/e" || { echo "$b.js"; head -4 "$T/e" | cut -c1-200; r=1; }; done; rm -r "$T"
have=$(tail -c 6000 "$D/viewer/vendor/three.js" | grep -o 'as [A-Za-z0-9]*' | cut -c4- | sort -u); for n in $(grep -oh '\bT\.[A-Z][A-Za-z0-9]*' "$D"/viewer/js/*.js | cut -c3- | sort -u); do grep -qx "$n" <<< "$have" || { echo "нет в vendor/three.js: $n"; r=1; }; done; exit $r
