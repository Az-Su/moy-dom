#!/bin/bash
# ui.sh OUT "js" [ms] — выполнить в открытой странице и снять экран
D=$(cd "$(dirname "$0")" && pwd); mkdir -p "$D/../build/shots"; J=$(python3 -c 'import json,sys; print(json.dumps({"run":sys.argv[2]+";await new Promise(r=>setTimeout(r,"+(sys.argv[3] if len(sys.argv)>3 else "1500")+"));return window.__r","shot":sys.argv[1]}))' "$D/../build/shots/$1.png" "$2" $3); $D/kv "$J" | cut -c1-900
