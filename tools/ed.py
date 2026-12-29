"""Правка data/apartment.json кодом, вид файла «предмет на строку» сохраняется.
    python3 tools/ed.py <<< "O['pouf-mama']['at'][0] += 100"
D — весь файл, O — предметы, комнаты, проёмы и ракурсы по id. Для одной-двух цифр проще поправить строку в самом файле."""
import json, os, sys
P = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/data/apartment.json'


def one(v): return json.dumps(v, ensure_ascii=False)


def dump(D):
    o = ['{']; n = len(D)
    for i, (k, v) in enumerate(D.items()):
        e = ',' if i < n - 1 else ''
        if isinstance(v, list) and v and isinstance(v[0], dict): o.append(f' "{k}": [\n' + ',\n'.join('  ' + one(q) for q in v) + f'\n ]{e}')
        elif k in ('lights', 'electrics'): o.append(f' "{k}": {{\n' + ',\n'.join(f'  "{a}": ' + ('[\n' + ',\n'.join('   ' + one(q) for q in b) + '\n  ]' if isinstance(b, list) and b else one(b)) for a, b in v.items()) + f'\n }}{e}')
        else: o.append(f' "{k}": {one(v)}{e}')
    return '\n'.join(o) + '\n}\n'


if __name__ == '__main__':
    raw = open(P).read(); D = json.loads(raw); O = {o['id']: o for k in ('views', 'openings', 'decor', 'objects', 'rooms') for o in D[k] if 'id' in o}
    if dump(D) != raw: print('файл был набран иначе, формат поправлен')
    exec(sys.stdin.read()); s = dump(D); json.loads(s); open(P, 'w').write(s); a, b = raw.split('\n'), s.split('\n'); print(f'изменено строк: {sum(x != y for x, y in zip(a, b)) + abs(len(a) - len(b))}')
