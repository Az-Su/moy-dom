"""Список файлов страницы для publish_files: [{"as": путь на странице, "path": путь на диске}].
    python3 tools/files.py [--kit DIR]
С --kit добавляет исходники (src/), модели и текстуры из DIR (src/kit/) и опись src/files.json: по ней restore.py собирает проект обратно."""
import os, sys, json, glob, hashlib
KV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); L = []          # (на странице, в проекте, на диске)
TXT = ('.mjs', '.sh', '.md')                                                       # такие расширения страница не принимает
for d, _, fs in os.walk(KV + '/viewer'):
    for f in sorted(fs):
        r = os.path.relpath(os.path.join(d, f), KV + '/viewer')
        if r != 'dev.html' and not f.startswith(('.', 'cam')): L.append((r, 'viewer/' + r, os.path.join(d, f)))
if '--kit' in sys.argv:
    K = os.path.abspath(sys.argv[sys.argv.index('--kit') + 1])
    for p in sorted(glob.glob(KV + '/pipeline/*.py') + glob.glob(KV + '/pipeline/*.mjs') + glob.glob(KV + '/data/*.json') + glob.glob(KV + '/data/home/*.json') + glob.glob(KV + '/data/home/*.md') + [q for q in glob.glob(KV + '/tools/*') if os.path.isfile(q)] + [KV + '/CLAUDE.md']):
        r = os.path.relpath(p, KV); L.append(('src/' + r + ('.txt' if r.endswith(TXT) or '.' not in os.path.basename(r) else ''), r, p))
    for d, _, fs in os.walk(K):
        for f in sorted(fs): r = 'kit/' + os.path.relpath(os.path.join(d, f), K); L.append(('src/' + r, r, os.path.join(d, f)))
    idx = KV + '/build/files.json'; os.makedirs(KV + '/build', exist_ok=True)
    json.dump({'kvartira': {r: hashlib.sha256(open(p, 'rb').read()).hexdigest() for _, r, p in L}}, open(idx, 'w'), indent=0, ensure_ascii=False); L.append(('src/files.json', '', idx))
print(json.dumps([{'as': a, 'path': p} for a, _, p in L], ensure_ascii=False)); print(len(L), 'файлов,', round(sum(os.path.getsize(p) for *_, p in L) / 1e6, 1), 'МБ', file=sys.stderr)
