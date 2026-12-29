// Все шейдеры вьювера. Мир в метрах, z вверх; свет линейный, экспозиция применяется в материале.

export const COMMON = /* glsl */`
#define PI 3.14159265359
float lum(vec3 c){ return dot(c, vec3(.2126, .7152, .0722)); }
float ign(vec2 p){ return fract(52.9829189 * fract(dot(p, vec2(.06711056, .00583715)))); }
// щель между поверхностями тоньше пикселя: купол помечает её альфой −8 (см. DOME_FRAG), здесь цвет берётся только с тех проб пикселя, которые попали в комнату
float whole(float a){ return clamp((a + 8.) / 9., 0., 1.); }
vec3 heal(vec4 c){ return c.a < 1. ? c.rgb / max(whole(c.a), .1) : c.rgb; }
`;

// Небо и город за окном: одна функция на всех (купол, отражения)
export const SKY = /* glsl */`
uniform vec3 uZen, uHor, uGlow, uSkySun; uniform vec3 uCityTint, uCityNight; uniform sampler2D tCityD, tCityN; uniform vec3 uHaze;
vec3 skyColor(vec3 d){
  float e = max(d.z, 0.); vec3 c = mix(uHor, uZen, 1. - exp(-e * 3.4));
  float g = max(dot(d, uSkySun), 0.); c += uGlow * (pow(g, 6.) * .35 + pow(g, 48.) * .9) * exp(-e * 2.2);
  return c;
}
vec3 outside(vec3 d){
  vec3 sky = skyColor(d);
  float az = atan(d.y, abs(d.x)), el = asin(clamp(d.z, -1., 1.)) * 57.29578;      // панорама 180° стоит перед домом и зеркально за ним
  vec2 q = vec2(.5 - az / PI, clamp((el + 50.) / 75., .002, .998));
  vec4 c = textureLod(tCityD, q, 0.); vec3 n = textureLod(tCityN, q, 0.).rgb; n = n * n; n = n / max(1. - n, vec3(.004));
  return mix(sky, c.rgb * uCityTint + n * uCityNight, c.a);
}
`;

export const MAT_VERT = /* glsl */`
attribute vec2 aLm; varying vec3 vW, vN; varying vec2 vU, vL; centroid varying float vZ; uniform float uTile;
void main(){ vec4 w = modelMatrix * vec4(position, 1.); vW = w.xyz; vZ = w.z; vN = mat3(modelMatrix) * normal; vU = uv * uTile; vL = aLm; gl_Position = projectionMatrix * viewMatrix * w; }
`;

export const MAT_FRAG = /* glsl */`
${COMMON}
varying vec3 vW, vN; varying vec2 vU, vL; centroid varying float vZ;      // высота для среза: обычная на ребре треугольника уезжает за его край, и над срезом горят точки
uniform sampler2D tC, tN, tM, tLM; uniform samplerCube tEnv; uniform sampler2DShadow tSh; uniform sampler2D tTr;
uniform vec3 uTint, uTint2, uB0, uB1, uProbe, uSunDir, uSunCol, uGain, uShell; uniform mat4 uShM; uniform float uShellA, uDay;
uniform float uFlat, uRough, uMetal, uExp, uRaw, uCut, uShR, uFrame, uLmSize, uBump, uSplitX, uSide, uFade, uOcc, uThru;
#define MAXLOD 5.
#ifdef PLANE
uniform sampler2D tPlane; uniform mat4 uPlaneM; uniform float uPlaneOn; vec3 gloss = vec3(0.);
#endif
#ifdef SHEER
${SKY}
uniform float uOut, uSee, uSheer; uniform vec3 uShift;
#ifdef NPANE
uniform vec3 uPane[NPANE * 3]; uniform vec4 uGate[NPANE * 2];
#endif
// что видно сквозь ткань: если луч проходит в стекло окна, фон известен точно. Стекло утоплено, поэтому луч должен пройти ещё сквозь створку и весь проём
vec4 behind(vec3 q){
  float see = 0.;
  #ifdef NPANE
    for (int i = 0; i < NPANE; i++){
      vec3 a = uPane[i * 3 + 1], b = uPane[i * 3 + 2], n = normalize(cross(a, b)), r = vW - uPane[i * 3]; float qn = dot(q, n), h = dot(r, n), e; qn = abs(qn) < 1e-4 ? 1e-4 : qn; e = step(h / qn, 0.);
      vec2 m = 1. / vec2(dot(a, a), dot(b, b)), g0 = vec2(dot(r, a), dot(r, b)) * m, gq = vec2(dot(q, a), dot(q, b)) * m / qn; vec4 o = uGate[i * 2], s = uGate[i * 2 + 1];
      for (int k = 0; k < 4; k++){ vec2 g = g0 + (s[k] - h) * gq, w = fwidth(g) + 1e-6, c = clamp((g - (k < 2 ? vec2(0.) : o.xy)) / w - .5, 0., 1.) * clamp(((k < 2 ? vec2(1.) : o.zw) - g) / w - .5, 0., 1.); e *= c.x * c.y; }
      see = max(see, e);
    }
  #endif
  return vec4(outside(normalize(q + uShift)) * uOut, see * uSee);
}
#endif
// макет снаружи освещают сумерки, а баланс белого взят из комнаты с лампами: рамы и ткань выходят ядовито-синими. Лишний синий гасим, яркость прежняя
vec3 dusk(vec3 l){ vec3 k = .62 / uShell, c = l * k; float s = smoothstep(.15, .7, (c.b - c.r) / (max(c.b, c.r) + 1e-5)); return mix(c, lum(c) * vec3(.88, .98, 1.2), .8 * s * min(uShellA * 1.3, 1.)) / k; }
vec3 env(vec3 d, float r){ return textureLod(tEnv, d, MAXLOD * r * (2. - r)).rgb; }

float sunVis(vec3 P, vec3 N){
  vec3 q = (uShM * vec4(P + N * .008, 1.)).xyz;
  if (any(lessThan(q, vec3(0.))) || any(greaterThan(q, vec3(1.)))) return 0.;
  float a = (ign(gl_FragCoord.xy + 5.588238 * uFrame)) * 6.28318, s = 0., t = 0.;
  for (int i = 0; i < N_SH; i++){ float r = sqrt((float(i) + .5) / float(N_SH)) * uShR, b = a + float(i) * 2.399963; vec2 o = q.xy + vec2(cos(b), sin(b)) * r; s += texture(tSh, vec3(o, q.z - .0009));
  #ifndef SHEER
    t += textureLod(tTr, o, 0.).r;
  #endif
  }
  s /= float(N_SH);
  #ifndef SHEER
    s *= t / float(N_SH);
  #endif
  return s;
}

vec3 lightmap(vec2 uv){
  #ifdef BICUBIC
    vec2 p = uv * uLmSize - .5, f = fract(p); p -= f;
    vec2 w0 = (1. - f) * (1. - f) * (1. - f) / 6., w1 = (4. - 6. * f * f + 3. * f * f * f) / 6., w3 = f * f * f / 6., w2 = 1. - w0 - w1 - w3;
    vec2 g0 = w0 + w1, g1 = w2 + w3, h0 = (p + w1 / g0 - .5) / uLmSize, h1 = (p + w3 / g1 + 1.5) / uLmSize;
    return g0.y * (g0.x * textureLod(tLM, h0, 0.).rgb + g1.x * textureLod(tLM, vec2(h1.x, h0.y), 0.).rgb) + g1.y * (g0.x * textureLod(tLM, vec2(h0.x, h1.y), 0.).rgb + g1.x * textureLod(tLM, h1, 0.).rgb);
  #else
    return textureLod(tLM, uv, 0.).rgb;
  #endif
}

vec3 boxed(vec3 R, vec3 P){                       // отражение с поправкой на стены комнаты
  vec3 p = clamp(P, uB0 + .02, uB1 - .02), t = (mix(uB0, uB1, step(0., R)) - p) / (R + step(abs(R), vec3(1e-5)) * 1e-5);
  float k = min(min(t.x, t.y), t.z); return p + R * k - uProbe;
}
vec2 dfg(float r, float nv){ vec4 q = r * vec4(-1., -.0275, -.572, .022) + vec4(1., .0425, 1.04, -.04); float a = min(q.x * q.x, exp2(-9.28 * nv)) * q.x + q.y; return vec2(-1.04, 1.04) * a + q.zw; }

void main(){
  if (vZ > uCut || (gl_FragCoord.x - uSplitX) * uSide < 0.) discard;
  #ifdef TEX
    vec4 tx = texture2D(tC, vU);
    #ifdef ALPHA
      float al = clamp((tx.a - .5) / max(fwidth(tx.a), 1e-3) + .5, 0., 1.); if (al < .02) discard;
    #endif
    vec3 base = mix(tx.rgb, vec3(1.), uFlat);
  #else
    vec3 base = vec3(1.);
  #endif
  base *= gl_FragCoord.x < uSplitX ? uTint : uTint2;
  vec3 V = normalize(cameraPosition - vW), G = normalize(vN);
  #ifdef TWOSIDE
    if (dot(G, V) < 0.) G = -G;
  #endif
  vec3 N = G; float rough = uRough, metal = uMetal;
  #ifdef NRM
    vec3 nr = texture2D(tN, vU).rgb; vec2 nx = (nr.xy * 2. - 1.) * uBump; if (uRough < 0.) rough = nr.z;
    vec3 dx = dFdx(vW), dy = dFdy(vW), px = cross(dy, G), py = cross(G, dx); vec2 ux = dFdx(vU), uy = dFdy(vU);
    vec3 T = px * ux.x + py * uy.x, B = px * ux.y + py * uy.y; float iv = inversesqrt(max(max(dot(T, T), dot(B, B)), 1e-20));
    N = normalize(T * iv * nx.x + B * iv * nx.y + G * sqrt(max(1. - dot(nx, nx), .05)));
  #endif
  #ifdef METALTEX
    metal = texture2D(tM, vU).r;
  #endif
  rough = clamp(rough, .04, 1.);
  float nv = clamp(dot(N, V), .02, 1.);
  vec3 L = dusk(lightmap(vL)), iG = env(G, 1.); L = mix(L, iG, uThru); float lG = lum(iG) + 1e-5, lL = lum(L);      // лист просвечивает: с изнанки он не чернее комнаты
  #ifdef NRM
    if (uRaw < .5) L *= clamp(lum(env(N, 1.)) / lG, .45, 1.7);
  #endif
  #ifdef SLAT      // ламель жалюзи: к окну светлее, к комнате темнее. Карта света грубее ламели и этого не держит
    L *= mix(vec3(1.), mix(vec3(1.3), vec3(.62, .56, .48), clamp(vU.y / SLAT * .5 + .5, 0., 1.)) * (G.z < 0. ? .82 : 1.), uDay);
  #endif
  float ndl = dot(N, uSunDir), gdl = dot(G, uSunDir), vis = 0.;
  #ifdef SHEER
    vis = uSunCol.x > 0. ? sunVis(vW, vec3(0.)) : 0.; L = mix(L, lL * vec3(1.03, 1., .95), .85 * smoothstep(.02, .3, (L.b - L.r) / (max(L.b, L.r) + 1e-5)));      // синеву неба ткань рассеивает: белый тюль остаётся белым
    vec3 c = base * (L + uSunCol * vis * (.35 + .45 * abs(gdl)) * (gdl < 0. ? .55 : .45) / PI);
    float a = 1. - pow(1. - uSheer, 1. / max(dot(G, V), .12)); gl_FragColor = vec4(c, a);      // на рёбрах складок взгляд проходит сквозь ткань наискось, и она плотнее
  #else
    if (uSunCol.x > 0. && ndl > 0. && gdl > -.05) vis = sunVis(vW, G) * smoothstep(-.05, .1, gdl);
    vec3 sun = uSunCol * max(ndl, 0.) * vis;
    vec3 diff = base * (1. - metal), F0 = mix(vec3(.04), base, metal);
    vec3 c = diff * (L + sun / PI);
    if (uRaw > .5) c += base * metal * L * .8;
    else {
      float sm = smoothstep(.25, .5, rough) * (1. - metal); vec3 R = reflect(-V, normalize(mix(N, G, .6 * sm))); R = normalize(mix(R, N, rough * rough * rough * rough));          // на полуматовом рельеф отражение размывает, а не дробит
      float rr = mix(rough, 1., .22 * sm); if (dot(R, G) < 0.) R = normalize(R - 1.02 * dot(R, G) * G);
      vec2 ab = dfg(rough, nv); float so = mix(1., clamp(lL / (lG * .85), 0., 1.), mix(.5, .94, smoothstep(.05, .3, rough)) * uOcc);      // чем глаже поверхность, тем важнее дальняя комната, а не свет рядом
      vec3 sp = F0 * ab.x + ab.y;
      #ifdef PLANE   // экран телевизора: у выбранной плоскости отражение точное, его прибавляем уже проявленным
        gloss = sp * uPlaneOn; sp *= 1. - uPlaneOn;
      #endif
      c += mix(env(boxed(R, vW), rr) * so, L, .7 * metal * smoothstep(.08, .28, rough)) * sp;      // шлифованный металл отражает то, что рядом: его яркость даёт карта света
      if (vis > 0.){ vec3 H = normalize(V + uSunDir); float r = max(rough, .12), a2 = r * r * r * r, nh = max(dot(N, H), 0.), d = nh * nh * (a2 - 1.) + 1.; float D = a2 / (PI * d * d), k = r * r * .5, G1 = .25 / ((nv * (1. - k) + k) * (max(ndl, .02) * (1. - k) + k)); c += min(D * G1, 40.) * (F0 + (1. - F0) * pow(1. - max(dot(V, H), 0.), 5.)) * sun; }
    }
    gl_FragColor = vec4(c, 1.);
    #ifdef ALPHA
      gl_FragColor.a = al;
    #endif
  #endif
  #ifdef SHEER
    // смешивать надо яркости, а в буфере лежат сжатые значения. Кривую сжатия заменяем хордой: она точна на чёрном фоне и на том, что ожидается за тканью (за стеклом это улица, иначе стена). Касательная на ламелях жалюзи и тёмной стене уходила в минус, и тюль краснел
    if (uRaw < .5){ vec4 w = behind(-V); vec3 p = c * a * uExp * uGain, d = mix(L * .4 * uGain, w.rgb, w.a) * uExp, x = p + d * (1. - a); float P = 1. + max(p.r, max(p.g, p.b)), X = 1. + max(x.r, max(x.g, x.b)), D = 1. + max(d.r, max(d.g, d.b)), k = (1. - a) * D / (X * P); gl_FragColor = vec4(x / X - d / D * k, 1. - k); }
    else gl_FragColor.rgb *= a;
  #else
    if (uRaw < .5){
      gl_FragColor.rgb *= uExp * uGain;
      #ifdef PLANE
        vec3 z = heal(texture2DProj(tPlane, uPlaneM * vec4(vW, 1.))); gl_FragColor.rgb += z / max(1. - max(z.r, max(z.g, z.b)), .02) * gloss;
      #endif
      gl_FragColor.rgb /= 1. + max(gl_FragColor.r, max(gl_FragColor.g, gl_FragColor.b));
    }
  #endif
  gl_FragColor *= uFade;
}
`;

const PACK = /* glsl */`vec3 pack(vec3 c){ c *= uExp; return c / (1. + max(c.r, max(c.g, c.b))); }`;

// Стекло: окно и душевая. Отражение — по кубу комнаты, у выбранной плоскости точное.
export const GLASS_FRAG = /* glsl */`
${COMMON}
varying vec3 vW, vN; centroid varying float vZ; uniform samplerCube tEnv; uniform sampler2D tPlane; uniform mat4 uPlaneM; uniform float uPlaneOn, uExp, uRaw, uCut, uTintA; uniform vec3 uB0, uB1, uProbe, uTint;
${PACK}
vec3 boxed(vec3 R, vec3 P){ vec3 p = clamp(P, uB0 + .02, uB1 - .02), t = (mix(uB0, uB1, step(0., R)) - p) / (R + step(abs(R), vec3(1e-5)) * 1e-5); return p + R * min(min(t.x, t.y), t.z) - uProbe; }
void main(){
  if (vZ > uCut) discard;
  vec3 V = normalize(cameraPosition - vW), N = normalize(vN); if (dot(N, V) < 0.) N = -N; float nv = max(dot(N, V), 0.), F = .04 + .96 * pow(1. - nv, 5.); F = 2. * F / (1. + F);
  if (uRaw > .5){ gl_FragColor = vec4(0.); return; }
  vec3 R = reflect(-V, N), c = textureLod(tEnv, boxed(R, vW), 0.).rgb;
  vec3 k = pack(c);
  if (uPlaneOn > .5){ vec4 q = uPlaneM * vec4(vW, 1.); k = heal(texture2DProj(tPlane, q)); }
  gl_FragColor = vec4(k * F + uTint * uTintA * .02, F + uTintA);
}`;

export const MIRROR_FRAG = /* glsl */`
${COMMON}
varying vec3 vW, vN; centroid varying float vZ; uniform samplerCube tEnv; uniform sampler2D tPlane; uniform mat4 uPlaneM; uniform float uPlaneOn, uExp, uRaw, uCut; uniform vec3 uB0, uB1, uProbe, uTint;
${PACK}
vec3 boxed(vec3 R, vec3 P){ vec3 p = clamp(P, uB0 + .02, uB1 - .02), t = (mix(uB0, uB1, step(0., R)) - p) / (R + step(abs(R), vec3(1e-5)) * 1e-5); return p + R * min(min(t.x, t.y), t.z) - uProbe; }
void main(){
  if (vZ > uCut) discard;
  vec3 V = normalize(cameraPosition - vW), N = normalize(vN); vec3 c = textureLod(tEnv, boxed(reflect(-V, N), vW), 0.).rgb * uTint * .9;
  if (uRaw > .5){ gl_FragColor = vec4(c, 1.); return; }
  c = pack(c); if (uPlaneOn > .5){ vec4 q = uPlaneM * vec4(vW, 1.); c = heal(texture2DProj(tPlane, q)) * uTint * .94; }
  gl_FragColor = vec4(c, 1.);
}`;

export const EMIT_FRAG = /* glsl */`
${COMMON}
varying vec3 vW, vN; varying vec2 vU; centroid varying float vZ; uniform vec3 uEmit, uTint, uLampWB, uGain; uniform float uOn, uExp, uRaw, uCut, uLimb; uniform samplerCube tEnv;
${PACK}
#ifdef GLOW
float grain(float x){ float i = floor(x), f = fract(x); f = f * f * (3. - 2. * f); return mix(fract(sin(i * 12.9898) * 43758.5453), fract(sin((i + 1.) * 12.9898) * 43758.5453), f); }
#endif
void main(){ if (vZ > uCut) discard;
#ifdef GLOW   // ореол у ленты: полоса EVEN светит ровно, дальше растворяется в свете, который на стене уже есть
  if (uRaw > .5) discard; float y = max(vU.y - EVEN, 0.), k = exp(-y / GLOW) * (1. - smoothstep(2.2 * GLOW, 4.2 * GLOW, y)) * clamp(uOn * 3., 0., 1.);
  #ifdef GRAIN   // на дереве свет проявляет вертикальный рисунок шпона
    float h = vW.x + vW.y; k *= 1. - GRAIN * (.55 * grain(h * 140.) + .45 * grain(h * 460.));
  #endif
  gl_FragColor = vec4(pack(uEmit * uLampWB * uOn) * k, k); return;
#endif
  vec3 n = normalize(vN), l = mix(vec3(1.), mix(vec3(.42, .27, .19), vec3(1.), sqrt(abs(dot(n, normalize(cameraPosition - vW))))), uLimb), c = uTint * (textureLod(tEnv, n, 5.).rgb + textureLod(tEnv, -n, 5.).rgb) * .55;
#ifdef RECESS   // встроенный спот: стекло стоит в глубине колодца, сбоку его закрывает край
  vec3 v = normalize(vW - cameraPosition); float a = length(vU + v.xy / max(abs(v.z), .1) * RECESS), w = max(fwidth(a), .0005), s = 1. - smoothstep(.0305 - w, .0305 + w, a); l *= mix(.010 * exp(-max(a - .0305, 0.) * 60.), 1., s); c *= mix(.92, 1., s);
#endif
  if (uRaw > .5) c += uEmit * l * uOn; else c = c * uGain + uEmit * l * uLampWB * uOn; gl_FragColor = vec4(uRaw > .5 ? c : pack(c), 1.); }`;

export const DOME_VERT = /* glsl */`varying vec3 vD; uniform vec4 uPj; uniform mat3 uRot; void main(){ vD = uRot * vec3((position.x + uPj.z) * uPj.x, (position.y + uPj.w) * uPj.y, -1.); gl_Position = vec4(position.xy, 1., 1.); }`;
export const DOME_FRAG = /* glsl */`${COMMON}${SKY} varying vec3 vD; uniform float uExp, uRaw, uOut, uA; uniform vec3 uShift; ${PACK} uniform float uGate; uniform vec4 uWinR[NWIN]; uniform vec2 uWinZ[NWIN];
bool through(vec3 d){          // луч идёт в окно? Стены стоят по осям, проём — прямоугольник в середине стены
  for (int i = 0; i < NWIN; i++){ vec4 r = uWinR[i]; bool x = r.z - r.x > r.w - r.y; float t = x ? (r.y + r.w - 2. * cameraPosition.y) * .5 / d.y : (r.x + r.z - 2. * cameraPosition.x) * .5 / d.x; vec3 p = cameraPosition + d * t; if (t > 0. && (x ? p.x > r.x && p.x < r.z : p.y > r.y && p.y < r.w) && p.z > uWinZ[i].x && p.z < uWinZ[i].y) return true; }
  return false;
}
void main(){ if (uGate > .5 && !through(normalize(vD))){ gl_FragColor = vec4(0., 0., 0., -8.); return; } vec3 c = outside(normalize(normalize(vD) + uShift)) * uOut; gl_FragColor = vec4(uRaw > .5 ? c : pack(c), 1.) * (uRaw > .5 ? 1. : uA); }`;

// Оболочка макета: наружные стены как лист оргстекла, рёбра тушью
export const SHELL_VERT = /* glsl */`varying vec3 vW, vN; void main(){ vW = position; vN = normal; gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.); }`;
export const SHELL_FRAG = /* glsl */`varying vec3 vW, vN; uniform float uCut, uShellA; uniform vec3 uShell; void main(){ if (vW.z > uCut) discard; float k = 1. - abs(dot(normalize(cameraPosition - vW), normalize(vN))), a = uShellA * (.20 + .34 * k * k); gl_FragColor = vec4(uShell * a, a); }`;
export const SHELL_LINE = /* glsl */`varying vec3 vW; uniform float uCut, uShellA; uniform vec3 uInk; void main(){ if (vW.z > uCut) discard; float a = uShellA * .5; gl_FragColor = vec4(uInk * a, a); }`;

// Крышка разреза стен в макете
// Крышка разрезанной мебели: светлая, с редкой штриховкой в другую сторону, чем у стен. И её контур
export const LID_VERT = /* glsl */`varying vec3 vW; void main(){ vec4 w = modelMatrix * vec4(position, 1.); vW = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`;
export const LID_FRAG = /* glsl */`
varying vec3 vW; uniform vec3 uLid, uLid2; uniform float uFade;
void main(){ float t = (vW.x - vW.y) * 8., w = max(fwidth(t), 1e-4), q = .5 - abs(fract(t) - .5), k = 1. - smoothstep(.05 - .5 * w, .05 + .5 * w, q); gl_FragColor = vec4(mix(uLid, uLid2, mix(k, .1, smoothstep(.3, .7, w))), 1.) * uFade; }`;
export const RIM_FRAG = /* glsl */`uniform vec3 uInk2; uniform float uFade; void main(){ gl_FragColor = vec4(uInk2, 1.) * uFade; }`;
export const CAP_FRAG = /* glsl */`
varying vec3 vW; uniform vec3 uInk, uInk2; uniform float uFade;
void main(){ float h = fract((vW.x + vW.y) * 14.), w = fwidth((vW.x + vW.y) * 14.); float k = smoothstep(.5 - w, .5 + w, abs(h * 2. - 1.) + .12); vec3 c = mix(uInk2, uInk, k); gl_FragColor = vec4(c, 1.) * uFade; }`;

export const SHADOW_VERT = /* glsl */`varying vec2 vU; void main(){ vU = uv; gl_Position = projectionMatrix * viewMatrix * modelMatrix * vec4(position, 1.); }`;
export const SHADOW_FRAG = /* glsl */`varying vec2 vU; uniform sampler2D tC; uniform float uA, uT; void main(){ if (uA > .5 && texture2D(tC, vU).a < .5) discard; gl_FragColor = vec4(uT); }`;

export const FULL_VERT = /* glsl */`varying vec2 q; void main(){ q = position.xy * .5 + .5; gl_Position = vec4(position.xy, 0., 1.); }`;

// Сведение групп света в одну карту: у каждого объекта свой прямоугольник и комната
export const COMP_VERT = /* glsl */`
attribute vec4 aRect; attribute float aRoom; varying vec2 q; flat varying int vR;
void main(){ vec2 p = aRect.xy + aRect.zw * (position.xy * .5 + .5); q = p; vR = int(aRoom + .5); gl_Position = vec4(p * 2. - 1., 0., 1.); }`;
export const COMP_FRAG = /* glsl */`
${COMMON}
varying vec2 q; flat varying int vR;
uniform sampler2D tSky, tGen, tHall, tLed, tDec, tSunA, tSunB; uniform vec3 sSky, sGen, sHall, sLed, sDec, sSunA, sSunB, uSky; uniform vec3 uW[NR]; uniform float uHall;
// лист карты света серый: верхние две трети — яркость, нижняя треть — оттенок (log2 R/G и B/G). Пишет его leaf() в export.py
vec3 dec(sampler2D t, vec3 s){
  float h = 1. / float(textureSize(t, 0).x), l = pow(min(texture2D(t, vec2(q.x, (clamp(q.y, h * .5, 1.) + .5) / 1.5)).r, .995), 2.5);
  vec2 p = vec2(clamp(q.x, h, 1. - h) * .5, clamp(q.y, h, 1. - h) / 3.), k = vec2(texture2D(t, p).r, texture2D(t, p + vec2(.5, 0.)).r) * 6. - 3.;
  vec3 c = vec3(exp2(k.x), 1., exp2(k.y)) * s; return c * l / (1. - l) * lum(s) / max(lum(c), 1e-9);
}
void main(){ vec3 w = uW[vR], c = vec3(0.);
  if (uSky.g > 0.) c += dec(tSky, sSky) * uSky;
  if (sSunA.g > 0.) c += dec(tSunA, sSunA); if (sSunB.g > 0.) c += dec(tSunB, sSunB);
  if (w.x > 0.) c += dec(tGen, sGen) * w.x; if (w.y > 0.) c += dec(tLed, sLed) * w.y; if (w.z > 0.) c += dec(tDec, sDec) * w.z; if (uHall > 0.) c += dec(tHall, sHall) * uHall;
  gl_FragColor = vec4(c, 1.); }`;

// ---- проявка
export const ACC_FRAG = /* glsl */`${COMMON} varying vec2 q; uniform sampler2D tA, tB; uniform float uK;
void main(){
  vec4 c = texture2D(tA, q);
  if (c.a < 0.){          // щель: чинится по своим же пробам, а сплошь пустой пиксель — по соседям
    if (whole(c.a) > .1) c = vec4(heal(c), 1.);
    else { vec2 px = 1. / vec2(textureSize(tA, 0)); vec4 s = vec4(0.); for (int y = -2; y < 3; y++) for (int x = -2; x < 3; x++){ vec4 t = texture2D(tA, q + vec2(x, y) * px); float k = t.a < 0. ? whole(t.a) : 1.; s += vec4(t.rgb, k); } c = vec4(s.a > 2. ? s.rgb / s.a : vec3(.012, .010, .008), 1.); }
  }
  gl_FragColor = mix(texture2D(tB, q), c, uK);
}`;
export const DOWN_FRAG = /* glsl */`varying vec2 q; uniform sampler2D tA; uniform vec2 uPx; uniform float uFirst;
vec3 s(vec2 o){ vec3 c = texture2D(tA, q + o * uPx).rgb; if (uFirst > .5){ float m = max(c.r, max(c.g, c.b)); c = c / max(1. - m, .02); } return c; }
void main(){ vec3 c = s(vec2(0.)) * .125; c += (s(vec2(-1., -1.)) + s(vec2(1., -1.)) + s(vec2(-1., 1.)) + s(vec2(1., 1.))) * .125; c += (s(vec2(-2., 0.)) + s(vec2(2., 0.)) + s(vec2(0., -2.)) + s(vec2(0., 2.))) * .0625; c += (s(vec2(-2., -2.)) + s(vec2(2., -2.)) + s(vec2(-2., 2.)) + s(vec2(2., 2.))) * .03125; gl_FragColor = vec4(c, 1.); }`;
export const UP_FRAG = /* glsl */`varying vec2 q; uniform sampler2D tA, tB; uniform vec2 uPx; uniform float uK;
void main(){ vec3 c = vec3(0.); for (int y = -1; y < 2; y++) for (int x = -1; x < 2; x++) c += texture2D(tA, q + vec2(x, y) * uPx).rgb * (x == 0 ? 2. : 1.) * (y == 0 ? 2. : 1.); gl_FragColor = vec4(mix(texture2D(tB, q).rgb, c / 16., uK), 1.); }`;

export const GRADE_FRAG = /* glsl */`
#define HL_A .8
#define HUE .7        // сколько золотого в свете лент
#define SH_A .35
#define SH_B .36     // тени почти без цвета: иначе тёмное дерево и чёрный лак уходят в рыжий
#define HL_B .75      // сжатие светов, как highlight compression в рендерах: солнце на ковре не выбивается в белое
${COMMON}
varying vec2 q; uniform sampler2D tA, tBloom, tMask; uniform vec3 uWB, uMark, uLine; uniform vec2 uPx; uniform float uBloom, uSat, uCon, uFrame, uSplit, uMaskOn, uAlphaOn, uEv;
const mat3 IN = mat3(.856627153315983, .0951212405381588, .0482516061458583, .137318972929847, .761241990602591, .101439036467562, .11189821299995, .0767994186031903, .811302368396859);
const mat3 OU = mat3(1.1271005818144368, -.11060664309660323, -.016493938717834573, -.1413297634984383, 1.157823702216272, -.016493938717834257, -.14132976349843826, -.11060664309660294, 1.2519364065950405);
const mat3 TO = mat3(.6274, .3293, .0433, .0691, .9195, .0113, .0164, .0880, .8956), FR = mat3(1.6605, -.5876, -.0728, -.1246, 1.1329, -.0083, -.0182, -.1006, 1.1187);
vec3 curve(vec3 c){ vec3 x = clamp((log2(max(c, 1e-10)) + 12.47393) / 16.5, 0., 1.), x2 = x * x, x4 = x2 * x2; return 15.5 * x4 * x2 - 40.14 * x4 * x + 31.96 * x4 - 6.868 * x2 * x + .4298 * x2 + .1191 * x - .00232; }
// насыщенный свет лент: AgX ведёт его в персиковый, а в рендерах дизайнера он к яркому месту желтеет. Оттенок берём из поканальной кривой, яркость оставляем. Та же функция в grade.py
vec3 gold(vec3 c, vec3 a){ vec3 b = min(pow(max(curve(c), 0.), vec3(2.2 * uCon)) * 1.02, 1.); float l = lum(a), s = 1. - min(c.r, min(c.g, c.b)) / max(max(c.r, max(c.g, c.b)), 1e-6); return clamp(mix(a, b * l / max(lum(b), 1e-6), HUE * smoothstep(.5, .8, s) * smoothstep(.05, .2, l)), 0., 1.); }
vec3 agx(vec3 c){
  vec3 y = curve(max(c, 0.) * TO * IN);
  float l = lum(y); y = pow(max(l + (y - l) * uSat, 0.), vec3(uCon)) * 1.02; l = lum(y); y = l + (y - l) * mix(SH_A, 1., smoothstep(0., SH_B, l));
  return clamp(pow(max(y * OU, 0.), vec3(2.2)) * FR, 0., 1.);
}
void main(){
  vec4 t = texture2D(tA, q); vec3 c = t.rgb; float a = uAlphaOn > .5 ? clamp(t.a, 0., 1.) : 1.;
  if (a > 0. && uAlphaOn > .5) c /= max(a, 1e-3);
  c = clamp(c, 0., .9985); c = c / (1. - max(c.r, max(c.g, c.b))); c = mix(c, texture2D(tBloom, q).rgb, uBloom); c = max(c * uWB * uEv, 0.); vec3 c0 = c; { float m = max(c.r, max(c.g, c.b)); if (m > HL_A) c *= (HL_A + HL_B * log(1. + (m - HL_A) / HL_B)) / m; }
  c = gold(c0, agx(c)); c = mix(c * 12.92, 1.055 * pow(max(c, 1e-6), vec3(1. / 2.4)) - .055, step(.0031308, c));
  c += (ign(gl_FragCoord.xy + 3.7 * uFrame) - .5) / 255.;
  if (uMaskOn > .5){ float m = texture2D(tMask, q).r, s = 0.; for (int i = 0; i < 8; i++){ float b = float(i) * .7853982; s += texture2D(tMask, q + vec2(cos(b), sin(b)) * uPx * 1.6).r; } float e = clamp(abs(s / 8. - m) * 2.6, 0., 1.); c = mix(c, uMark, e); a = max(a, e); }
  if (uSplit > 0.){ float d = abs(gl_FragCoord.x - uSplit); c = mix(uLine, c, step(1., d)); a = max(a, 1. - step(1., d)); }
  gl_FragColor = vec4(c * a, a);
}`;
export const MASK_FRAG = /* glsl */`varying vec3 vW; uniform float uCut; void main(){ if (vW.z > uCut) discard; gl_FragColor = vec4(1.); }`;
