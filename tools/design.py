"""design.py — рендеры дизайнера для сравнения: viewer/data/stills/<ракурс>.webp, общий лист миниатюр и index.json.
Какой рендер какому ракурсу соответствует, сказано в поле design ракурса. Картинки лежат в design/renders"""
import json, os, sys
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); OUT = ROOT + '/viewer/data/stills'; SRC = ROOT + '/design/renders'; os.makedirs(OUT, exist_ok=True)
D = json.load(open(ROOT + '/data/apartment.json')); V = [v for v in D['views'] if v.get('design')]; COL = 4; W, H = 320, 200; idx = {}; tot = 0
sheet = Image.new('RGB', (W * COL, H * -(-len(V) // COL)), (233, 236, 234)); have = {os.path.splitext(f)[0]: f for f in os.listdir(SRC)}
for i, v in enumerate(V):
    im = Image.open(f"{SRC}/{have[v['design']]}").convert('RGB'); a = im.width / im.height; k = (1800 if a > 1 else 1500) / max(im.size); big = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS); f = f"{v['id']}.webp"; big.save(f'{OUT}/{f}', quality=82, method=6); tot += os.path.getsize(f'{OUT}/{f}')
    w = min(im.width, im.height * W / H); h = w * H / W; x, y = (im.width - w) / 2, (im.height - h) * .55; sheet.paste(im.crop((round(x), round(y), round(x + w), round(y + h))).resize((W, H), Image.LANCZOS), (i % COL * W, i // COL * H))
    idx[v['id']] = {'design': {'file': f, 'thumb': 'thumbs.webp', 'cell': [i % COL, i // COL, COL, -(-len(V) // COL)], 'hour': D['site'].get('day', 10.5), 'lamps': 'all', 'name': 'Рендер дизайнера', 'aspect': round(a, 4)}}
sheet.save(OUT + '/thumbs.webp', quality=80, method=6); json.dump(idx, open(OUT + '/index.json', 'w'), ensure_ascii=False, separators=(',', ':')); print(f'  рендеры дизайнера: {len(V)}, {tot / 1e6:.1f} МБ')
