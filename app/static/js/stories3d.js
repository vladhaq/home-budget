// 3D-сцены карточек «Итоги года»: один фрагментный шейдер (raymarching), без библиотек. Предмет строится по данным карточки
// (стопки монет, столбики месяцев, плитки дней), вокруг него расходятся светящиеся контуры. Нет WebGL2 — остаётся градиент из CSS.
const G3 = {gl: null, canvas: null, prog: {}, dead: false, raf: 0, scale: 0, px: 0, py: 0};
const G3_SCENES = {text: 0, coins: 1, packs: 2, bag: 3, card: 4, bars: 5, clock: 6, tiles: 7, tag: 8};

const G3_FRAG = `precision highp float;
uniform vec2 uRes; uniform float uT, uIn, uScale, uN, uCols, uHi, uEm; uniform vec2 uPos, uBox; uniform mat3 uRot;
uniform vec3 uDeep, uMid, uGlow, uA, uB; uniform sampler2D uText, uData, uFar; uniform vec2 uFarBox; uniform vec3 uFruit;
out vec4 o;
float dat(float i) { return texelFetch(uData, ivec2(int(i), 0), 0).r; }
float rbox(vec3 p, vec3 b, float r) { vec3 q = abs(p) - b + r; return length(max(q, 0.)) + min(max(q.x, max(q.y, q.z)), 0.) - r; }
float ext(float d, float z, float h, float r) { vec2 w = vec2(d + r, abs(z) - h + r); return min(max(w.x, w.y), 0.) + length(max(w, 0.)) - r; }
float cyl(vec3 p, float R, float h, float r) { return ext(length(p.xz) - R, p.y, h, r); }
float far(vec2 p) { vec2 c = clamp(p, -uFarBox, uFarBox); return textureLod(uFar, vec2(c.x / uFarBox.x * .5 + .5, .5 - c.y / uFarBox.y * .5), 0.).r + length(p - c); }
float txt(vec2 p) { vec2 q = abs(p) - uBox; if (max(q.x, q.y) > 0.) return max(far(p) - .06, .02);  // вблизи — подробная карта надписи, дальше — грубая на всю карточку
  return textureLod(uText, vec2(p.x / uBox.x * .5 + .5, .5 - p.y / uBox.y * .5), 0.).r; }
#define TC .27
float rect(vec2 p, vec2 b) { vec2 q = abs(p) - b; return length(max(q, 0.)) + min(max(q.x, q.y), 0.); }
float plate(vec2 q) {  // подложка под плитками дней: полные ряды и хвост последнего, без пустого места
  float full = floor(uN / 20.), rest = uN - full * 20., top = -ceil(uN / 20.) * TC * .5;
  float d = rect(q - vec2(0., top + full * TC * .5), vec2(10., full * .5) * TC);
  return (rest < .5 ? d : min(d, rect(q - vec2((rest * .5 - 10.) * TC, top + full * TC), vec2(rest * .5, 1.) * TC))) - .03; }
float sil(vec2 g) {  // силуэт плоского предмета в его плоскости — от него идут контуры
#if SCENE == 0
  float a = far(g); return a > .3 ? a : mix(txt(g), a, smoothstep(.1, .3, a));
#elif SCENE == 4
  return rect(g, vec2(1.75, 1.)) - .2;
#elif SCENE == 6
  return length(g) - 1.95;
#elif SCENE == 7
  return plate(vec2(g.x, -g.y));
#else
  return max(rect(g, vec2(2.05, 1.05)) - .15, (-g.x + abs(g.y) * .9) * .743 - 2.1);
#endif
}
// x — расстояние, y — материал: 0 — основной цвет, 1 — второй, 2 — светится, 3 — тёмный
vec2 u2(vec2 a, vec2 b) { return a.x < b.x ? a : b; }
float lim;  // предел шага луча: это не расстояние до предмета, по нему нельзя судить о крае
vec2 map1(vec3 p) {
#if SCENE == 0
  return vec2(ext(txt(p.xy), p.z, .07 + .085 * uEm, .032 * uEm) * .9, 0.);
#elif SCENE == 1
  vec2 r = vec2(1e3, 0.);
  for (int j = 0; j < 2; j++) { float s = float(j), n = max(1., floor(dat(s) * 15. * uIn + .5)), y = p.y + 2.1, i = clamp(floor(y / .28 + .5), 0., n - 1.);
  vec3 q = vec3(p.x - (s * 2. - 1.) * 1.12, y - i * .28, p.z);
  q.xz += vec2(sin(i * 7.3 + s), cos(i * 4.1 + s * 3.)) * .05;
  float d = cyl(q, .93, .125, .045); d = max(d, -(cyl(q - vec3(0., .14, 0.), .72, .04, .01)));
  r = u2(r, vec2(d * .85, s)); } return r;
#elif SCENE == 2
  float c = .56; vec2 g = vec2(uCols, ceil(uN / uCols)), id = clamp(floor(p.xz / c + g * .5), vec2(0.), g - 1.), q2 = p.xz - (id - g * .5 + .5) * c;
  float tray = rbox(p + vec3(0., .5, 0.), vec3(g.x * .28 + .14, .09, g.y * .28 + .14), .06), side = rect(p.xz, g * .28 + .14);
  if (p.y > 1.8) return vec2(p.y - 1.65, 3.); if (side > .3) return vec2(side - .05, 3.); if (p.y < -.6) return vec2(tray, 3.);  // вдали от упаковок — крупным шагом
  float k = id.x + id.y * uCols; if (k >= uN) return vec2(min(tray, .14), 3.);
  float drop = 1. - smoothstep(0., .22, uIn * 1.22 - k / uN); if (drop > .995) return vec2(min(tray, .14), 3.);
  vec3 q = vec3(q2.x, p.y - drop * 1.2, q2.y);
#if PACK == 1
  float t = clamp(q.y / .5 + .5, 0., 1.); float b = ext(length(q.xz) - mix(.17, .235, t), q.y, .38, .03);
  return u2(u2(vec2(b * .72, 0.), vec2(cyl(q - vec3(0., .39, 0.), .255, .025, .015) * .72, 1.)), vec2(tray, 3.));
#elif PACK == 2
  float r = q.y < .3 ? mix(.2, .075, smoothstep(.04, .26, q.y)) : .095, b = ext(length(q.xz) - r, q.y, .4, .025) * .6;  // бутылка: этикетка и крышка — вторым цветом
  return u2(vec2(b, q.y > .3 || abs(q.y + .14) < .1 ? 1. : 0.), vec2(tray, 3.));
#elif PACK == 3
  float b = ext(rect(q.xz, vec2(.205, mix(.205, .02, clamp((q.y - .1) / .2, 0., 1.)))), q.y, .4, .015) * .65;  // пакет с «крышей»
  return u2(vec2(b, q.y > .1 || abs(q.y + .2) < .07 ? 1. : 0.), vec2(tray, 3.));
#elif PACK == 4
  float b = ext(length(q.xz) - .22 + .045 * smoothstep(.28, .38, abs(q.y)), q.y, .4, .02) * .72;
  return u2(vec2(b, abs(q.y) > .335 ? 4. : abs(q.y - q.x * .5) < .1 ? 1. : 0.), vec2(tray, 3.));
#elif PACK == 5
  vec3 z = q + vec3(0., .2, 0.); float b = rbox(z, vec3(.25, .21, .18), .15) + .012 * smoothstep(.03, .0, abs(mod(q.x + q.z * .5 + .08, .16) - .08)) * step(.0, z.y);  // буханка с надрезами
  return u2(vec2(b * .7, z.y > .06 && abs(mod(q.x + q.z * .5 + .08, .16) - .08) < .022 ? 1. : 0.), vec2(tray, 3.));
#elif PACK == 6
  vec3 z = q; z.y += .41 - uFruit.x - uFruit.y; float b = length(vec3(z.x, max(abs(z.y) - uFruit.y, 0.), z.z)) - uFruit.x;  // плод: шар или вытянутый, с хвостиком
  b += .03 * uFruit.z * exp(-dot(z.xz, z.xz) * 90.) * step(0., z.y);
  vec2 r = vec2(b * .75, 0.); if (uFruit.z > 0.) r = u2(r, vec2(cyl(z - vec3(0., uFruit.x + uFruit.y + .02, 0.), .022, .06, .01) * .75, 1.)); return u2(r, vec2(tray, 3.));
#elif PACK == 7
  vec2 z = vec2(q.x + .33, q.y); float a = clamp(atan(z.y, z.x), -1., 1.), s = abs(a);  // банан: дуга, к концам тоньше
  float b = length(vec3(z - .42 * vec2(cos(a), sin(a)), q.z)) - mix(.115, .035, s * s * s);
  return u2(vec2(b * .7, s > .9 ? 1. : 0.), vec2(tray, 3.));
#elif PACK == 8
  vec3 z = q + vec3(0., .26, 0.); float b = (length(z * vec3(1., 1.6, 1.)) - .25) / 1.6, cr = min(abs(z.x), abs(z.z));  // булочка с крестом сверху
  b += .014 * smoothstep(.035, 0., cr) * step(.03, z.y); return u2(vec2(b * .85, cr < .022 && z.y > .05 ? 1. : 0.), vec2(tray, 3.));
#else
  float b = rbox(q + vec3(0., .02, 0.), vec3(.22, .38, .19), .04); return u2(vec2(b * .75, abs(q.x) < .055 ? 1. : 0.), vec2(tray, 3.));
#endif
#elif SCENE == 3
  vec3 q = p; q.y += .35; float w = 1. + q.y * .06; q.xz /= w;
  float b = rbox(q, vec3(1.35, 1.5, .62), .07); b = max(b, -rbox(q - vec3(0., .5, 0.), vec3(1.27, 1.4, .54), .04));
  vec3 h = vec3(q.x, max(q.y - 2., 0.), abs(q.z) - .5); float a = length(vec2(length(h.xy) - .55, h.z)) - .075; a = max(a, 1.2 - q.y);
  vec3 r = q - vec3(.25, 1.35, .05); r.z += sin(r.y * 2.2) * .1; float paper = rbox(r, vec3(.62, 1.15, .02), .015);
  return u2(u2(vec2(b * .85, 0.), vec2(a * .85, 1.)), vec2(paper * .7, 4.));
#elif SCENE == 4
  float b = ext(length(max(abs(p.xy) - vec2(1.75, 1.0), 0.)) + min(max(abs(p.x) - 1.75, abs(p.y) - 1.0), 0.) - .2, p.z, .06, .03);
  float chip = rbox(p - vec3(-1.15, .25, .07), vec3(.3, .23, .025), .02);
  return u2(vec2(b, 5.), vec2(chip, 1.));
#elif SCENE == 5
  float c = .46; vec2 r = vec2(1e3, 0.);
  for (int j = 0; j < 12; j++) { float n = float(j);
    float g = clamp(uIn * 1.9 - n * .075, 0., 1.), h = max(.05, dat(n) * 1.9 * g);
    r = u2(r, vec2(rbox(p - vec3((n - 5.5) * c, h - 1.9, 0.), vec3(.175, h, .175), .05), n == uHi ? 1. : 0.)); }
  return u2(r, vec2(rbox(p - vec3(0., -2.02, 0.), vec3(2.85, .07, .5), .05), 3.));
#elif SCENE == 6
  float st = 6.2831853 / 24., a = atan(p.x, p.y), i = floor(a / st); vec2 r = vec2(1e3, 0.);
  for (int j = -2; j <= 2; j++) { float n = i + float(j), an = (n + .5) * st, m = mod(n, 24.), L = .06 + dat(m) * .88 * clamp(uIn * 1.8 - m * .033, 0., 1.);
    float cs = cos(an), sn = sin(an); vec3 q = vec3(p.x * cs - p.y * sn, p.x * sn + p.y * cs, p.z);
    r = u2(r, vec2(rbox(q - vec3(0., 1.02 + L, 0.), vec3(.1, L, .16), .05), m == uHi ? 1. : 0.)); }
  return u2(r, vec2(length(vec2(length(p.xy) - .86, p.z)) - .1, 3.));
#elif SCENE == 7
  float c = TC, pl = plate(vec2(p.x, -p.y)); if (p.z > .7) return vec2(p.z - .45, 3.); if (pl > .3) return vec2(pl - .05, 3.);
  float base = ext(pl, p.z + .1, .05, .03); vec2 g = vec2(20., ceil(uN / 20.)), id = clamp(floor(vec2(p.x, -p.y) / c + g * .5), vec2(0.), g - 1.);
  float k = id.x + id.y * 20.; if (k >= uN) return vec2(min(base, max(.07, abs(p.z) - .3)), 3.);
  vec2 q = vec2(p.x, -p.y) - (id - g * .5 + .5) * c; float on = dat(k) * smoothstep(0., .12, uIn * 1.12 - k / uN), h = .045 + on * .1;
  float b = rbox(vec3(q, p.z - h + .05), vec3(.112, .112, h), .035) * .8, m = max(abs(q.x), abs(q.y));
  if (m < .136 && p.z > -.06) lim = max(.155 - m, p.z - .24);  // не проскочить соседнюю плитку
  return u2(vec2(b, on > .5 ? 1. : 0.), vec2(base, 3.));
#else
  vec2 q = p.xy; float d = length(max(abs(q) - vec2(2.05, 1.05), 0.)) + min(max(abs(q.x) - 2.05, abs(q.y) - 1.05), 0.) - .15;
  d = max(d, (-q.x + abs(q.y) * .9) * .743 - 2.1); d = max(d, .17 - length(q - vec2(-1.75, 0.)));
  vec2 r = vec2(ext(d, p.z, .13, .06) * .9, 0.); r = u2(r, vec2(ext(txt(q - vec2(.28, 0.)), p.z - .15, .1, .04) * .85, 1.));
  vec3 s = p - vec3(-1.95, .45, 0.); return u2(r, vec2(length(vec2(length(s.yz) - .48, s.x + s.y * .25)) - .035, 4.));
#endif
}
vec2 map(vec3 p) { lim = 1e3; vec2 r = map1(uRot * (p - vec3(uPos, 0.)) / uScale); return vec2(r.x * uScale, r.y); }
#if SCENE == 2
float hull(vec3 p, int j) { vec3 q = uRot * (p - vec3(uPos, 0.)) / uScale; vec2 g = vec2(uCols, ceil(uN / uCols)) * .28 + .14;
  float top = PACK == 5 ? .02 : PACK == 8 ? -.08 : PACK == 6 ? 2. * (uFruit.x + uFruit.y) - .34 : .42; top = mix(-.41, top, smoothstep(0., .7, uIn));  // высота растёт вместе с товаром
  return rbox(q - vec3(0., top * .5 - .275, 0.), vec3(g.x, top * .5 + .275, g.y), .02) * uScale; }
#else
float hull(vec3 p, int j) { vec3 q = uRot * (p - vec3(uPos, 0.)) / uScale; q.y += .35; q.xz /= 1. + clamp(q.y, -1.5, 2.6) * .06;
  return (j == 0 ? rbox(q, vec3(1.35, 1.5, .62), .07) : rbox(q - vec3(.12, 2., 0.), vec3(.75, .62, .56), .3)) * uScale; }
#endif
vec3 env(vec3 d) {  // студия: верхний софтбокс, две боковые полосы, цветной отсвет снизу
  vec3 c = mix(uMid * .55, uDeep, smoothstep(-.9, .7, d.y)); c += uGlow * .55 * smoothstep(.1, -.95, d.y);
  c += vec3(1.7) * smoothstep(.5, .62, d.y) * smoothstep(.95, .8, abs(d.x)) * smoothstep(1.02, .9, d.y);
  c += vec3(1.25) * smoothstep(.07, .02, abs(d.x - .72)) * smoothstep(.75, .4, abs(d.y)); c += uGlow * 1.5 * smoothstep(.12, .03, abs(d.x + .8)) * smoothstep(.9, .5, abs(d.y));
  return c; }
void main() {
  vec2 p = (gl_FragCoord.xy * 2. - uRes) / uRes.x; vec3 ro = vec3(0., 0., 12.), rd = normalize(vec3(p, -4.));
  float t = 7., near = 1e3, tn = 7., px = 6. / uRes.x, nm = 0., cov = 1.; vec2 h = vec2(0.); bool hit = false;
  for (int i = min(0, int(uT)); i < 120; i++) {
    h = map(ro + rd * t); if (h.x < .0018) { hit = true; break; }
    if (h.x < near) { near = h.x; tn = t; nm = h.y; } t += min(h.x, lim * uScale); if (t > 19.) break; }
  if (!hit) for (float s = near * .7, i = 0.; i < 7.; i++, s *= .55) {  // уточняем, как близко луч прошёл от предмета: по этому расстоянию идут контуры
    float a = map(ro + rd * (tn - s)).x, b = map(ro + rd * (tn + s)).x; if (a < near) { near = a; tn -= s; } else if (b < near) { near = b; tn += s; } }
  float edge0 = near, te = tn;
#if SCENE != 1 && SCENE != 2 && SCENE != 3 && SCENE != 5
  { vec3 z = uRot * (ro - vec3(uPos, 0.)) / uScale, y = uRot * rd; near = 1e3;  // контуры — по силуэту в нескольких сечениях: линия ровная, без зазубрин
#if SCENE == 0
    float z0 = -.07 - .085 * uEm, z1 = -z0;
#elif SCENE == 7
    float z0 = -.15, z1 = -.05;
#elif SCENE == 6
    float z0 = 0., z1 = 0.;
#else
    float z0 = -.1, z1 = .1;
#endif
    for (int i = 0; i < 5; i++) near = min(near, sil((z + y * ((mix(z0, z1, float(i) * .25) - z.z) / y.z)).xy)); near = max(near, 0.) * uScale; }
#endif
#if SCENE == 2 || SCENE == 3
  { float far3 = 1e3;  // лоток с товаром, сумка и её ручки — выпуклые коробки: расстояние вдоль луча имеет один минимум, находим его точно
    for (int j = 0; j < SCENE - 1; j++) { float a = 7., b = 17., da = 0., db = 0.;
      for (int i = 0; i < 18; i++) { float x = mix(a, b, .333), y = mix(a, b, .667); da = hull(ro + rd * x, j); db = hull(ro + rd * y, j); if (da < db) b = y; else a = x; }
      far3 = min(far3, min(da, db)); }
    far3 = max(far3, 0.); near = SCENE == 2 ? far3 : mix(near, far3, smoothstep(.12, .4, far3)); }
#endif
  // фон: свет из угла и расходящиеся контуры силуэта с яркой кромкой
  float v = smoothstep(-1.9, 1.7, -p.y + p.x * .35 + sin(uT * .25) * .15); vec3 bg = mix(uDeep, uMid, v * .95);
  bg += uGlow * .55 * exp(-dot(p - vec2(.75, -1.7), p - vec2(.75, -1.7)) * .75); bg = mix(bg, uDeep * .8, smoothstep(.7, 1.9, p.y) * .5);
  float e = max(near, 0.) / .62 - uT * .06, f = fract(e); f = mix(1., f, smoothstep(0., max(px * 5., .05), f)); float w = clamp(1.35 - near * .26, 0., 1.);
  float lit = .35 + .65 * smoothstep(-1.2, 1.2, p.x * .8 - p.y * .5 + sin(e - f) * .4);
  bg += (uGlow * .30 * pow(f, 3.) + uGlow * .75 * smoothstep(px * 3. + .02, 0., 1. - f)) * w * lit; bg *= 1. - .22 * (1. - f) * w;
  bg += uGlow * .4 * exp(-near * 3.2);
  if (!hit && edge0 < px) { hit = true; t = te; h.y = nm; cov = 1. - max(edge0, 0.) / px; }  // луч прошёл вплотную: край полупрозрачный, без зубцов
  vec3 col = bg;
  if (hit) {
    vec3 q = ro + rd * t, n = vec3(0.);
    for (int i = min(0, int(uT)); i < 4; i++) { vec3 k = .5773 * (2. * vec3((((i + 3) >> 1) & 1), ((i >> 1) & 1), (i & 1)) - 1.); n += k * map(q + k * NE).x; }
    n = normalize(n); vec3 r = reflect(rd, n); float m = h.y, fr = pow(1. - max(dot(n, -rd), 0.), 4.);
    float ao = clamp(.45 + map(q + n * .16).x * 2.2, 0., 1.) * clamp(.6 + map(q + n * .5).x * .6, 0., 1.);
    vec3 base = m < .5 ? uA : m < 1.5 ? uB : m < 3.5 ? mix(uDeep, uMid, .5) : m < 4.5 ? vec3(.96, .95, .92) : vec3(.03, .03, .05);
    vec3 L = normalize(vec3(-.45, .85, .75)); float df = max(dot(n, L), 0.), wrap = .5 + .5 * dot(n, L);
    col = base * (df * 1.25 + wrap * .55) + base * uGlow * .30 * max(-n.y, 0.);
    col += base * base * .18; float gl = m > 3.5 && m < 4.5 ? .08 : m > 4.5 ? .6 : .26;
    col = col * ao + env(normalize(r + (q - vec3(uPos, 0.)) * vec3(.16, .2, .1))) * (gl + .78 * fr) * mix(vec3(1.), base, .35) * mix(.5, 1., ao);
    col += vec3(1.) * pow(max(dot(r, L), 0.), 90.) * .8; col += uGlow * fr * .5;
#if SCENE == 4
    vec3 z = uRot * (q - vec3(uPos, 0.)) / uScale; float edge = 1. - smoothstep(.0, .11, -(length(max(abs(z.xy) - vec2(1.75, 1.0), 0.)) + min(max(abs(z.x) - 1.75, abs(z.y) - 1.0), 0.) - .2));
    col += uB * edge * 1.6; if (m > 4.5 && z.z > 0.) { float ln = step(abs(z.y + .32), .07) * step(fract((z.x + 1.5) * 1.35), .8) * step(abs(z.x), 1.48); col += vec3(.75) * ln * .6; }
#endif
#if SCENE == 2 && PACK == 7
    if (m < .5) col += uA * .22;
#endif
#if SCENE == 7
    if (m > .5 && m < 1.5) col += uB * .28;
#endif
  }
  col = mix(bg, col, cov); col = mix(vec3(dot(col, vec3(.3, .59, .11))), col, 1.14); col = col / (1. + max(col - .85, 0.) * .5); col = pow(max(col, 0.), vec3(.64));
  o = vec4(col + (fract(sin(dot(gl_FragCoord.xy, vec2(12.99, 78.23))) * 43758.5) - .5) / 200., 1.);
}`;

function g3Init() {
  if (G3.gl || G3.dead) return G3.gl;
  const c = document.createElement("canvas"), gl = c.getContext("webgl2", {antialias: false, alpha: false, preserveDrawingBuffer: true, powerPreference: "high-performance"});
  if (!gl) { G3.dead = true; return null; }
  c.className = "stgl"; c.setAttribute("aria-hidden", "true");
  c.addEventListener("webglcontextlost", () => { G3.gl = null; G3.prog = {}; c.remove(); });
  G3.canvas = c; G3.gl = gl; G3.par = gl.getExtension("KHR_parallel_shader_compile"); gl.getExtension("OES_texture_float_linear");
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  G3.tex = [0, 1, 2].map(i => { const x = gl.createTexture(); gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, x);
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, i === 1 ? gl.NEAREST : gl.LINEAR], [gl.TEXTURE_MAG_FILTER, i === 1 ? gl.NEAREST : gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]])
      gl.texParameteri(gl.TEXTURE_2D, k, v);
    return x; });
  return gl;
}

function g3Program(d) {  // сборка шейдера сцены; ждём, не подвешивая страницу
  const gl = G3.gl, key = `${d.scene}${d.pack || 0}`;
  return G3.prog[key] ??= (async () => {
    const p = gl.createProgram(), sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, "#version 300 es\n" + src); gl.compileShader(s); gl.attachShader(p, s); return s; };
    sh(gl.VERTEX_SHADER, "layout(location=0) in vec2 a; void main() { gl_Position = vec4(a, 0., 1.); }");
    const fs = sh(gl.FRAGMENT_SHADER, `#define SCENE ${G3_SCENES[d.scene]}\n#define PACK ${d.pack || 0}\n` + `#define NE ${d.text ? "(.004 + .005 * uEm)" : ".006"}\n` + G3_FRAG);
    gl.linkProgram(p);
    if (G3.par) while (!gl.isContextLost() && !gl.getProgramParameter(p, G3.par.COMPLETION_STATUS_KHR)) await new Promise(r => setTimeout(r, 30));
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) { console.error("stories3d", d.scene, gl.getShaderInfoLog(fs), gl.getProgramInfoLog(p)); return null; }
    const u = {}; for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) { const n = gl.getActiveUniform(p, i).name; u[n] = gl.getUniformLocation(p, n); }
    return {p, u};
  })();
}

function g3Text(lines, size, pad = 64) {  // надпись -> карта расстояний до контура (метод Фельценшвальба, как в tiny-sdf); размер холста — по надписи
  const c = document.createElement("canvas"), x = c.getContext("2d", {willReadFrequently: true}), fam = 'Bahnschrift, "Roboto Condensed", "Arial Narrow", sans-serif';
  const set = s => { x.font = `700 ${s}px ${fam}`; if ("fontStretch" in x) x.fontStretch = "condensed"; };
  set(100); const tw = Math.max(...lines.map(l => x.measureText(l).width)) / 100, th = lines.length * .8 + .12, s = size || Math.min(560 / tw, 400 / th);
  const W = c.width = Math.ceil(tw * s + pad * 2), H = c.height = Math.ceil(th * s + pad * 2);
  set(s); x.textAlign = "center"; x.textBaseline = "alphabetic"; lines.forEach((l, i) => x.fillText(l, W / 2, pad + s * (.77 + i * .8)));
  const a = x.getImageData(0, 0, W, H).data, N = W * H, INF = 1e20, out = new Float64Array(N), inn = new Float64Array(N);
  for (let i = 0; i < N; i++) { const v = a[i * 4 + 3] / 255; out[i] = v === 1 ? 0 : v === 0 ? INF : Math.max(0, .5 - v) ** 2; inn[i] = v === 1 ? INF : v === 0 ? 0 : Math.max(0, v - .5) ** 2; }
  const m = Math.max(W, H), f = new Float64Array(m), z = new Float64Array(m + 1), v = new Uint16Array(m);
  const line = (g, o, st, n) => { v[0] = 0; z[0] = -INF; z[1] = INF; f[0] = g[o];
    for (let q = 1, k = 0, t = 0; q < n; q++) { f[q] = g[o + q * st]; do { const r = v[k]; t = (f[q] - f[r] + q * q - r * r) / (q - r) / 2; } while (t <= z[k] && --k > -1); k++; v[k] = q; z[k] = t; z[k + 1] = INF; }
    for (let q = 0, k = 0; q < n; q++) { while (z[k + 1] < q) k++; const r = v[k]; g[o + q * st] = f[r] + (q - r) ** 2; } };
  for (const g of [out, inn]) { for (let i = 0; i < W; i++) line(g, i, W, H); for (let j = 0; j < H; j++) line(g, j * W, 1, W); }
  let d = Float32Array.from(out, (o, i) => Math.sqrt(o) - Math.sqrt(inn[i]));
  for (const st of [1, W, 1, W]) { const e = d.slice(); for (let i = 2 * st; i < N - 2 * st; i++) e[i] = (d[i - 2 * st] + 2 * d[i - st] + 2 * d[i] + 2 * d[i + st] + d[i + 2 * st]) / 8; d = e; }  // без лесенки на боках букв
  return {d, W, H, s};
}

const g3Rgb = h => [1, 3, 5].map(i => (parseInt(h.slice(i, i + 2), 16) / 255) ** 1.6);
function g3Load(d) {  // данные и надпись карточки — в текстуры
  const gl = G3.gl, dat = new Float32Array(512); (d.data || []).slice(0, 512).forEach((v, i) => dat[i] = v);
  gl.pixelStorei(gl.UNPACK_ALIGNMENT, 4); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, G3.tex[1]); gl.texImage2D(gl.TEXTURE_2D, 0, gl.R32F, 512, 1, 0, gl.RED, gl.FLOAT, dat);
  if (!d.text) return;
  if (!d.sdf) { const q = d.sdf = g3Text(d.text), k = Math.min((d.textw || 2.6) * 2 / (q.W - 76), (d.texth || 2.4) * 2 / (q.H - 76)); q.d = q.d.map(v => v * k); q.box = [q.W * k / 2, q.H * k / 2]; q.em = q.s * k;
    const F = d.far = g3Text(d.text, q.s / 6, Math.ceil(7 / (k * 6))); F.d = F.d.map(v => v * k * 6); F.box = [F.W * k * 3, F.H * k * 3]; }  // запас в 7 единиц — за край карточки
  gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, G3.tex[2]); gl.texImage2D(gl.TEXTURE_2D, 0, gl.R16F, d.far.W, d.far.H, 0, gl.RED, gl.FLOAT, d.far.d);
  gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, G3.tex[0]); gl.texImage2D(gl.TEXTURE_2D, 0, gl.R16F, d.sdf.W, d.sdf.H, 0, gl.RED, gl.FLOAT, d.sdf.d);
}

function g3Draw(pr, d, t, k, W, H) {
  const gl = G3.gl, u = pr.u, ease = 1 - (1 - k) ** 3, B = d.rot || [0, 0, 0], w = d.sway ?? 1;
  const yaw = B[0] + Math.sin(t * .55) * .28 * w + G3.px * .35 - (d.spin ?? 3) * (1 - ease) ** 2, pit = B[1] + Math.sin(t * .43 + 1) * .09 * w + G3.py * .22, rol = B[2] + Math.sin(t * .37) * .03 * w;
  const [cy, sy, cx, sx, cz, sz] = [Math.cos(yaw), Math.sin(yaw), Math.cos(pit), Math.sin(pit), Math.cos(rol), Math.sin(rol)];
  // R = Rx·Ry·Rz (предмет в мир); в шейдер — обратная, то есть транспонированная
  const R = [cy * cz, -cy * sz, sy, sx * sy * cz + cx * sz, -sx * sy * sz + cx * cz, -sx * cy, -cx * sy * cz + sx * sz, cx * sy * sz + sx * cz, cx * cy];
  gl.viewport(0, 0, W, H); gl.useProgram(pr.p);
  const f = (n, ...v) => { if (u[n]) gl[`uniform${v.length}f`](u[n], ...v); };
  f("uRes", W, H); f("uT", t); f("uIn", d.grow ? ease : 1); f("uScale", d.scale * (.35 + .65 * Math.min(1, ease * 1.0))); f("uN", d.n || 0); f("uCols", d.cols || 1); f("uHi", d.hi ?? -1);
  f("uPos", d.pos?.[0] || 0, (d.pos?.[1] || 0) + Math.sin(t * .8) * .07 * w); f("uBox", ...(d.sdf?.box || [1, 1])); f("uFarBox", ...(d.far?.box || [1, 1])); f("uEm", d.sdf?.em || 1); f("uFruit", ...(d.fruit || [.24, 0, 1]));
  ["uDeep", "uMid", "uGlow", "uA", "uB"].forEach((n, i) => f(n, ...g3Rgb(d.pal[i])));
  if (u.uRot) gl.uniformMatrix3fv(u.uRot, false, R);  // строки R как столбцы = транспонированная
  if (u.uText) gl.uniform1i(u.uText, 0); if (u.uFar) gl.uniform1i(u.uFar, 2); if (u.uData) gl.uniform1i(u.uData, 1);
  gl.drawArrays(gl.TRIANGLES, 0, 3);
}

async function g3Show(host, d, paused, still) {  // живая сцена во всю карточку
  cancelAnimationFrame(G3.raf); const run = G3.run = {};
  if (!g3Init()) return;
  G3.canvas.style.opacity = 0; if (G3.canvas.parentNode !== host) host.prepend(G3.canvas);
  const pr = await g3Program(d); if (!pr || G3.run !== run) return;
  g3Load(d); G3.scale ||= Math.min((devicePixelRatio || 1) * 1.4, matchMedia("(pointer: coarse)").matches ? 1.7 : 2.2);  // кадр крупнее экрана: при уменьшении сглаживается
  let last = null, t = 0, slow = 0, n = 0; const c = G3.canvas;
  const frame = now => {
    if (G3.run !== run || !c.isConnected || !G3.gl) return;
    const dt = last == null ? 16 : now - last; last = now;
    if (!paused()) t += Math.min(dt, 100) / 1000;
    if (dt < 250 && ++n > 8) { slow = slow * .9 + dt * .1; if (slow > 30 && n > 30 && G3.scale > .5) { G3.scale *= .8; n = 0; slow = 0; } }  // не успевает — мельче кадр
    const W = Math.round(host.clientWidth * G3.scale), H = Math.round(host.clientHeight * G3.scale);
    if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
    g3Draw(pr, d, still ? 2 : t, still ? 1 : Math.min(1, t / (d.secs || 1.8)), W, H);
    c.style.opacity = 1;
    if (!still) G3.raf = requestAnimationFrame(frame);
  };
  G3.raf = requestAnimationFrame(frame);
}
function g3Stop() { cancelAnimationFrame(G3.raf); G3.run = null; }

async function g3Thumbs(items) {  // обложки: по одному готовому кадру каждой сцены (заодно шейдеры собираются заранее)
  if (!g3Init()) return;
  items.forEach(([, d]) => g3Program(d));
  for (const [cv, d] of items) {
    const pr = await g3Program(d);
    while (G3.run) await new Promise(r => setTimeout(r, 400));  // идёт показ — не мешаем
    if (!pr || !cv.isConnected || !G3.gl) continue;
    const c = G3.canvas; c.width = 426; c.height = 600; g3Load(d); g3Draw(pr, {...d, ...(d.thumb || {})}, 2, 1, c.width, c.height);
    cv.width = c.width; cv.height = c.height; cv.getContext("2d").drawImage(c, 0, 0); cv.classList.add("on");
    await new Promise(r => setTimeout(r));
  }
}
