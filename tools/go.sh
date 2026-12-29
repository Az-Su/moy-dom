#!/bin/bash
# go.sh W H [extra init js] — открыть страницу сразу в прогулке
D=$(cd "$(dirname "$0")" && pwd); Q=${Q:-"msaa:1,shadowTaps:8,shadow:2048,lm:1024,planes:0,maxPx:520000,bicubic:false"}
J=$(python3 -c 'import json,sys; print(json.dumps({"open":"/index.html?fast"+sys.argv[5],"w":int(sys.argv[1]),"h":int(sys.argv[2]),"dpr":1,"init":"window.__KV_Q={"+sys.argv[4]+"};"+sys.argv[3],"wait":"window.KV&&KV.started&&KV.app!==0&&document.body.dataset.mode===\"walk\"","ctx":json.loads(sys.argv[6])}))' "$1" "$2" "$3" "$Q" "$HASH" "${CTX:-{\}}"); $D/kv "$J" | cut -c1-700
