"""Собрать проект из файлов, скачанных со страницы.
    python3 restore.py СКАЧАННОЕ ПРОЕКТ
Имена скачанных файлов не важны: каждый узнаётся по содержимому, по описи src/files.json. Чего не хватает, скрипт назовёт."""
import sys, os, json, hashlib, shutil
src, dst = sys.argv[1:3]; H, idx = {}, None
for d, _, fs in os.walk(src):
    for f in fs:
        p = os.path.join(d, f); b = open(p, 'rb').read(); H[hashlib.sha256(b).hexdigest()] = p
        if b[:14] == b'{\n"kvartira": ': idx = json.loads(b)['kvartira']
if not idx: sys.exit('Нет описи: скачать src/files.json')
miss = []
for r, h in idx.items():
    p = os.path.normpath(r)
    if p.startswith(('..', '/')): continue
    if h not in H: miss.append(r); continue
    q = os.path.join(dst, p); os.makedirs(os.path.dirname(q), exist_ok=True); shutil.copyfile(H[h], q)
print(f'{len(idx) - len(miss)} из {len(idx)} файлов на месте'); print(*(['Не хватает:'] + miss if miss else []), sep='\n  ')
