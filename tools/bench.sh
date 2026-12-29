#!/bin/bash
# bench.sh start | view ИМЯ РАКУРС ЧАС ЛАМПЫ(0/1)   — стенд для проверки картинки и интерфейса
D=$(cd "$(dirname "$0")" && pwd)
case $1 in
  start) exec node "$D/bench.js" ${2:-8090} ;;
  view) bash "$D/go.sh" 1280 800 > /dev/null; bash "$D/ui.sh" "$2" "const v=KV.D.views.find(v=>v.id==='$3');KV.view=v;KV.rig.view(v,false);KV.light.setHour($4);for(const r in KV.light.on)for(const g in KV.light.on[r])KV.light.cur[r][g]=KV.light.on[r][g]=$5;KV.room=KV.world.rooms[v.room];KV.dirty()" 1500 ;;
  *) sed -n 2p "$0" ;;
esac
