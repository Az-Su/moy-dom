// Небо, экспозиция и баланс белого для рендеров считает тот же код, что и живая модель.
// node pipeline/state.mjs '{"sets":{"day":{"hour":13.4,"lamps":{…}}}}'  ->  состояние на каждую комнату
import { readFileSync } from 'node:fs';
import { skyState, meanE, adapt, OUT } from '../viewer/js/sky.js';
const R = new URL('../', import.meta.url), J = f => JSON.parse(readFileSync(new URL(f, R))), D = J('data/apartment.json'), Li = J('viewer/data/light.json'), q = JSON.parse(process.argv[2]), H = Object.keys(Li.mean).filter(k => k.startsWith('sun-')).map(k => +k.slice(4)).sort((a, b) => a - b), out = {};
for (const [k, s] of Object.entries(q.sets)) { const st = skyState(s.hour, H, D.site); out[k] = { st, out: OUT, rooms: Object.fromEntries(Object.keys(s.lamps).map(r => [r, adapt(meanE(Li.mean, st, s.lamps, r), D.rooms.find(q => q.id === r).look)])) }; }
console.log(JSON.stringify(out));
