#!/bin/bash
# Пересборка модели. Карты света запекаются для конкретной сборки geo: сначала geo, потом light.
#   make.sh geo                     сцена, геометрия, материалы, план           ~1 мин
#   make.sh light draft|medium|final  карты света целиком                       final 2–3 ч на 4 ядрах, черновик — минуты
#   make.sh quick [--plan] [--near м]  после geo: свет только там, где изменилось  минуты
#   make.sh stills [day,evening] [ракурсы|all]  рендеры ракурсов                ~3 мин на кадр
#   make.sh check                   грани, которые видны с изнанки              ~10 с
#   make.sh city                    панорама за окном: двор, с PANO=city — город с 12-го этажа (нужна, только если меняется вид)
set -e; . "$(dirname "$0")/env.sh"; cd "$KV"; mkdir -p build/log
case $1 in
  geo) $PY pipeline/build.py; $PY pipeline/export.py geo tex manifest ;;
  light) Q=${2:-draft}; export LM=lm_$Q; SUN=$($PY -c 'import json;print(",".join("sun-%g"%h for h in json.load(open("data/apartment.json"))["site"]["sunHours"]))')
    DARK=$($PY -c 'import json;D=json.load(open("data/apartment.json"));w={o["room"] for o in D["openings"] if o["kind"]=="window"};print(",".join(r["id"] for r in D["rooms"] if r["id"] not in w))')
    case $Q in draft) A="1024 16"; B="512 12"; C="1024 16" ;; medium) A="1024 64"; B="1024 32"; C="1024 32" ;; final) A="2048 160"; B="1024 80"; C="2048 48" ;; *) echo "draft, medium или final"; exit 1 ;; esac
    $PY pipeline/bake.py SF $A sky; $PY pipeline/bake.py SF $B hall,$SUN; $PY pipeline/bake.py SF $C led,general,decor
    # в комнаты без окон солнце приходит после многих отражений: им вчетверо больше лучей
    # карты в половину размера растягиваются по островам: иначе свет соседней грани затекает на шов
    if [ $Q = final ]; then ROOM=$DARK $PY pipeline/bake.py SF 1024 320 $SUN; PASS=mend $PY pipeline/bake.py SF 2048 1 hall,$SUN; fi
    # от карт света зависит экспозиция: готовые рендеры проявляем заново
    $PY pipeline/export.py light; $PY pipeline/stills.py 1440 900 64 day,evening all --grade; $PY pipeline/export.py manifest ;;
  quick) shift; $PY pipeline/relight.py "$@" ;;
  stills) $PY pipeline/stills.py 1440 900 64 "${2:-day}" "${3:-all}" --thr .014; $PY pipeline/export.py manifest ;;
  check) $PY pipeline/check.py ;;
  city) for m in day night; do $PY pipeline/${PANO:-yard}.py 4096 48 $m; done; $PY pipeline/city_post.py; $PY pipeline/export.py city manifest ;;
  *) sed -n '2,9p' "$0" ;;
esac
