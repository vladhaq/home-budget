// «Итоги года» карточками: полоса обложек вверху страницы и показ на весь экран — по карточке на факт, листаются сами.
// Числа — из того же отчёта (YEAR, core/year.py), что и страница под ними; карточка без данных не показывается.
// Суммы набраны как на ценнике в магазине: крупные злотые, маленькие поднятые гроши. 3D-предметы — stories3d.js.
const ST = {cards: [], i: 0, hold: 0};
// палитра карточки: тень, основной, свет, предмет, деталь; type — цвет надписей
const ST_PAL = {
  cover: ["#24040c", "#c4102f", "#ff8a5c", "#ffcf3a", "#ffffff", "#ffe08a"], total: ["#011b22", "#00707e", "#7ff0df", "#aeb9c4", "#ffbe2e", "#d8fff6"],
  product: ["#331000", "#e06a00", "#ffcf8a", "#fdfbf6", "#1b46ff", "#fff0d6"], basket: ["#02180d", "#0b8048", "#b4f5a0", "#ffd84a", "#ffffff", "#ecffd9"],
  big: ["#07062b", "#2a2fd4", "#9aa8ff", "#15151c", "#ff5ad0", "#ffffff"], shop: ["#33041f", "#cc2a80", "#ffc0e0", "#ffffff", "#ffffff", "#ffe6f3"],
  month: ["#02192f", "#0c74c6", "#b5e6ff", "#eef6ff", "#ff5226", "#e4f5ff"], time: ["#03041a", "#232c9c", "#8d9bff", "#a9b4ff", "#ffd02e", "#ffe58f"],
  free: ["#02120f", "#0c6a57", "#93ffe0", "#1d8a72", "#ffe04a", "#ffef9c"], prices: ["#2c0a02", "#cf4a1a", "#ffc58a", "#ffffff", "#ffffff", "#ffeedd"],
  save: ["#1d0220", "#8a1ea0", "#ff9ae8", "#ffd23f", "#ffffff", "#ffe48a"], promo: ["#0b1c02", "#4f9400", "#e6ff9a", "#e8142c", "#ffffff", "#f4ffd8"],
  receipt: ["#0a0f24", "#3a4a8c", "#cfd9ff", "#ffcf3a", "#ffffff", "#eef2ff"]};

// товар года: форма (номер PACK в stories3d.js) и её цвета — предмет, деталь; форму и tint выбирает core/year.py, figure()
const ST_PACK = {box: [0, "#fdfbf6", "#1b46ff"], cup: [1, "#fdfbf6", "#1b46ff"], bottle: [2, "#8fd0f5", "#1b6bff"], carton: [3, "#fdfbf6", "#1b6bff"], can: [4, "#c9d2dc", "#e01f3c"],
  loaf: [5, "#d58a3c", "#ffe2ae"], bun: [8, "#e39a45", "#ffe2ae"], round: [6, "#e3222e", "#3f9a2f", [.24, 0, 1]], long: [6, "#3f9a3a", "#a8d468", [.15, .24, 1]],
  egg: [6, "#f0c9a0", "#f0c9a0", [.2, .06, 0]], banana: [7, "#ffe02e", "#7a5a16"]};
const ST_TINT = {cola: "#3a1408", orange: "#ff8a14", lemon: "#ffe03a", green: "#4fb32e", red: "#e3222e", gold: "#f2b51d", choco: "#5a2c14", berry: "#5b2a86", dark: "#7a4420",
  potato: "#c99a5a", white: "#f6f1e4", meat: "#e8788a"};
const ST_VIOLET = ["#12082e", "#5636c4", "#cdb9ff", "", "", "#ece4ff"];  // под жёлтое, оранжевое и коричневое: на оранжевом фоне они теряются
function stPack(b) {
  const [pack, a, z, fruit] = ST_PACK[b.shape] || ST_PACK.box, tint = ST_TINT[b.tint];
  // у стаканчика, пакета, банки и коробки цветом вкуса красится деталь, у остального — сам товар
  const lid = ["box", "cup", "carton", "can"].includes(b.shape), obj = tint && !lid ? tint : a, part = tint && lid ? tint : b.tint === "cola" ? "#e01f2e" : z;
  const warm = ["loaf", "bun", "banana", "egg"].includes(b.shape) || !lid && ["orange", "lemon", "gold", "potato", "cola", "red"].includes(b.tint) || b.shape === "round" && !b.tint;
  return {pack, fruit, pal: [...(warm ? ST_VIOLET : ST_PAL.product).slice(0, 3), obj, part, (warm ? ST_VIOLET : ST_PAL.product)[5]]};
}
// «SerekWiejskiLekki200g» -> «Serek Wiejski Lekki 200g»: в чеках слова слеплены
const stName = s => String(s).replace(/([a-ząćęłńóśźż])([A-ZĄĆĘŁŃÓŚŹŻ])/g, "$1 $2").replace(/([A-ZĄĆĘŁŃÓŚŹŻ]{2,})([A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż])/g, "$1 $2")
  .replace(/([a-ząćęłńóśźż])(\d)/g, "$1 $2").replace(/\.(?=[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż])/g, ". ").replace(/\s+/g, " ").trim();
const stForms = (n, one, few, many) => n % 10 === 1 && n % 100 !== 11 ? one : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? few : many;
const stInt = v => Math.trunc(v).toLocaleString(LOC);
function stPrice(v, cls = "") {
  const [a, b] = Math.abs(v).toFixed(2).split("."), big = cls.includes("big");
  return `<span class="stprice ${cls}" style="--len:${stInt(+a).length}" role="text" aria-label="${zl(v)}"><b${big ? ` data-count="${a}"` : ""}>${stInt(+a)}</b><span><sup>${b}</sup><i>zł</i></span></span>`;
}
const stBig = (text, len = String(text).length, count = null) =>
  `<div class="stbig" style="--len:${Math.max(3, len)}"${count == null ? "" : ` data-count="${count}"`}>${text}</div>`;

function storyCards(Y) {
  const out = [], add = (id, title, fig, body, gl, secs = 7) => out.push({id, title, fig, body, secs, gl: {pal: ST_PAL[id], ...gl}});
  const H = Y.habits, D_ = Y.days, sv = Y.savings, mName = m => MONTHS[+m.slice(5) - 1], num = (v, n = 1) => v.toLocaleString(LOC, {maximumFractionDigits: n});
  const late = "stlate", yr = String(Y.year);

  add("cover", "Итоги года", yr, `<div class="stfoot"><p class="sthuge">${Y.count} ${stForms(Y.count, "покупка", "покупки", "покупок")}</p><p>с ${ddmm(Y.from)} по ${ddmm(Y.to)}</p></div>`,
    {scene: "text", text: [yr.slice(0, 2), yr.slice(2)], textw: 2.5, texth: 3.3, scale: 1.12, pos: [0, .45], rot: [-.28, .1, -.04], spin: 5, thumb: {pos: [0, .2], scale: 1}}, 6);

  const top = Math.max(Y.spent, Y.prev_spent || 0, 1), d = Y.prev_spent == null ? null : Y.spent - Y.prev_spent;
  add("total", Y.partial ? `Потрачено с ${ddmm(Y.from)}` : "За год потрачено", `${stInt(Y.spent)} zł`, `${stPrice(Y.spent, "big")}<div class="stfoot">${d == null
    ? Y.month_avg == null ? "" : `<p class="stlead">в среднем ${zl(Y.month_avg)} в месяц</p>`
    : `<div class="stpair"><div><b>${Y.year - 1}</b><span>${stInt(Y.prev_spent)} zł</span></div><div><b>${yr}</b><span>${stInt(Y.spent)} zł</span></div></div>
      <p class="${late}">${Y.current ? `К этому дню в ${Y.year - 1} году было на ${zl(Math.abs(d))} ${d >= 0 ? "меньше" : "больше"}.`
        : `В ${Y.year - 1} году было на ${zl(Math.abs(d))} ${d >= 0 ? "меньше" : "больше"}.`}</p>`}</div>`,
    d == null ? {scene: "text", text: ["zł"], textw: 2.7, scale: 1, pos: [0, -.4], rot: [-.35, .15, .05], thumb: {pos: [0, 0]}}
      : {scene: "coins", data: [Y.prev_spent / top, Y.spent / top], scale: 1.1, pos: [0, -.15], rot: [.28, .34, 0], sway: .7, spin: 0, grow: true, secs: 2.4, thumb: {pos: [0, -.7], scale: 1}});

  const b0 = Y.basket[0];
  if (b0) {
    const n = b0.kg ? b0.n : Math.round(b0.qty), shown = Math.min(n, 400), cols = Math.max(3, Math.ceil(Math.sqrt(shown * .8))), size = Math.min(1.6, 6.1 / ((cols + Math.ceil(shown / cols)) * .396));
    // каждая упаковка в кадре — одна купленная штука (или один чек, если товар весовой)
    add("product", "Товар года", stName(b0.name), `<h3 class="stname">${esc(stName(b0.name))}</h3>
      <div class="stfoot"><div class="strow2">${stBig(stInt(n), stInt(n).length, n)}<p>${b0.kg ? stForms(n, "чек", "чека", "чеков") : "шт."}${
        b0.total ? `<br><span>${num(b0.total.n)} ${b0.total.unit === "kg" ? "кг" : "л"} всего</span>` : ""}</p></div>
      <p>Чеков с ним: ${b0.n}. Потрачено ${zl(b0.sum)}.</p></div>`,
      {scene: "packs", ...stPack(b0), n: shown, cols, scale: size, pos: [0, .35], rot: [.52, .7, 0], sway: .8, spin: 1.2, grow: true, secs: 3.4,
        thumb: {scale: size * 1.5, pos: [0, -.4]}}, 8);
  }
  if (Y.basket.length > 2) {
    const xs = Y.basket.slice(0, 5);
    add("basket", "Покупали чаще всего", b0.kg ? `${num(b0.qty)} кг` : `${Math.round(b0.qty)} шт.`, `<ol class="stglass">${xs.map((b, i) => `<li style="--i:${i}">
      <b>${esc(stName(b.name))}</b><span class="stn">${b.kg ? num(b.qty) : Math.round(b.qty)}<small>${b.kg ? "кг" : "шт."}</small></span></li>`).join("")}</ol>`,
      {scene: "bag", scale: 1.02, pos: [0, 1.6], rot: [-.5, .2, .06], spin: 4, thumb: {pos: [0, -.7], scale: 1.25}});
  }
  if (Y.big.length > 1) {
    const xs = Y.big.slice(0, 5);
    // открываются снизу вверх: самая большая — последней
    add("big", "Самые большие траты", `${stInt(xs[0].sum)} zł`, `<ol class="stglass">${xs.map((b, i) => `<li style="--i:${(xs.length - 1 - i) * 1.8}">
      <div><b>${esc(stName(b.name || b.shop))}</b><small>${b.name ? esc(b.shop) + ", " : ""}${ddmm(b.day)}</small></div>${stPrice(b.sum)}</li>`).join("")}</ol>`,
      {scene: "card", scale: 1.2, pos: [.1, 2.75], rot: [-.4, .3, .14], spin: 6, thumb: {pos: [0, -.6], scale: 1.3}}, 8);
  }
  const s0 = Y.shops[0];
  if (s0) {
    const ws = s0.name.split(/\s+/), ln = ws.length > 1 && s0.name.length > 9 ? [ws.slice(0, Math.ceil(ws.length / 2)).join(" "), ws.slice(Math.ceil(ws.length / 2)).join(" ")] : [s0.name];
    add("shop", "Магазин года", s0.name, `<h3 class="stsr">${esc(s0.name)}</h3><div class="stfoot">${stPrice(s0.sum, "big")}<p class="stlead">Покупок: ${s0.n}, в среднем ${zl(s0.sum / s0.n)}</p>${
      Y.shops.length > 1 ? `<div class="strest ${late}">${Y.shops.slice(1, 5).map(s => `<div><span>${esc(s.name)}</span><span>${stInt(s.sum)} zł</span></div>`).join("")}</div>` : ""}</div>`,
      {scene: "text", text: ln, textw: 2.75, scale: 1.08, pos: [0, 2.1], rot: [-.32, .22, .06], spin: 5, thumb: {pos: [0, -.2], scale: 1.05}});
  }
  if (Y.high) {
    const m = Math.max(...Y.months.map(x => x.spent), 1), nm = mName(Y.high.m);
    add("month", "Самый дорогой месяц", nm, `${stBig(nm)}<div class="stfoot">${stPrice(Y.high.spent, "mid")}${
      Y.high.why ? `<p><span>Больше обычного ушло на группу</span> «<span>${esc(Y.high.why)}</span>».</p>` : ""}</div>`,
      {scene: "bars", data: Y.months.map(x => Math.max(0, x.spent) / m), hi: +Y.high.m.slice(5) - 1, scale: .92, pos: [0, -.35], rot: [-.42, .26, 0], sway: .8, spin: 0, grow: true, secs: 2.6, thumb: {pos: [0, -.5]}});
  }
  if (H && H.hour != null) {
    const mx = Math.max(...H.hours, 1);
    add("time", "Время для магазина", `${H.hour}:00`, `<div class="stfoot">${stBig(`${H.hour}:00–${H.hour + 1}:00`)}<p class="stlead"><span>Чаще всего</span> <span>${YDOW[H.weekday]}</span></p>
      <p>Походов в магазин: ${H.checks}, средний чек ${zl(H.avg)}</p></div>`,
      {scene: "clock", data: H.hours.map(v => v / mx), hi: H.hour, scale: 1.12, pos: [0, .75], rot: [.3, -.42, 0], spin: 1.5, grow: true, secs: 2.6, thumb: {pos: [0, -.5], scale: .9}});
  }
  if (D_.free) {
    const on = [];
    for (let x = D_.from; x <= D_.to; x = addDays(x, 1)) on.push((D_.by[x] || 0) > 0 ? 0 : 1);
    add("free", "Дни без трат", String(D_.free), `${stBig(D_.free, 3, D_.free)}<div class="stfoot">${D_.streak && D_.streak.n > 1
      ? `<p class="stlead">Дольше всего — ${D_.streak.n} ${stForms(D_.streak.n, "день", "дня", "дней")} подряд</p><p>с ${ddmm(D_.streak.from)} по ${ddmm(D_.streak.to)}</p>` : ""}</div>`,
      {scene: "tiles", data: on, n: on.length, scale: .92, pos: [0, -.75], rot: [.3, -.5, .1], spin: 0, grow: true, secs: 3.4, thumb: {pos: [0, -.8], scale: 1.15}});
  }
  const P = Y.prices;
  if (P.avg != null && (P.up.length || P.down.length)) {
    const one = (x, i, cap) => `<li style="--i:${i * 2 + 4}"><div><small>${cap}</small><b>${esc(stName(x.name))}</b><small>${zl(x.p0).replace(" zł", "")} → ${zl(x.p1).replace(" zł", "")} ${x.unit.replace("шт", "шт.")}</small></div>
      <span class="stn">${yearPct(x.pct)}</span></li>`;
    add("prices", "Цены на привычное", yearPct(P.avg), `<h3 class="stsr">${yearPct(P.avg)}</h3><div class="stfoot"><p class="stlead">Средняя цена того, что в корзине регулярно (товаров: ${P.n})</p>
      <ul class="stglass">${P.up[0] ? one(P.up[0], 0, "Сильнее всего подорожало") : ""}${P.down[0] ? one(P.down[0], 1, "Сильнее всего подешевело") : ""}</ul></div>`,
      {scene: "text", text: [yearPct(P.avg)], textw: 2.75, scale: 1.05, pos: [0, 1.7], rot: [.34, .2, .08], spin: -5, thumb: {pos: [0, -.3]}});
  }
  if (sv.cut.length) {
    const sum = sv.cut.reduce((a, c) => a + c.sum, 0), m = sv.cut[0].sum;
    // от каждой полосы отрезается и отъезжает ровно четверть
    add("save", "Стоит сэкономить", `${stInt(sum / 4)} zł`, `<div class="stfoot"><p class="stlead">Если тратить на это на четверть меньше, за год останется</p>${stPrice(sum / 4, "big")}
      <ul class="stglass">${sv.cut.map((c, i) => `<li class="stcut" style="--i:${i}"><div><b>${esc(c.name)}</b><span>${zl(c.sum)}</span></div>
        <div class="stcutbar" style="width:${(c.sum / m * 90).toFixed(1)}%"><i></i><u></u></div></li>`).join("")}</ul></div>`,
      {scene: "text", text: ["−25%"], textw: 2.8, scale: 1.05, pos: [0, 2.5], rot: [-.32, .22, -.07], spin: 5, thumb: {pos: [0, -.3]}}, 9);
  }
  const p0 = sv.promo[0];
  if (p0) add("promo", "Дождаться низкой цены", stName(p0.name), `<h3 class="stname">${esc(stName(p0.name))}</h3>
    <div class="stfoot"><div class="stwas ${late}"><span>обычно</span>${stPrice(p0.usual)}</div><p class="stlead">Переплата за год: ${zl(p0.over)}</p>${sv.promo.length > 1 ? `<div class="strest ${late}">${
      sv.promo.slice(1).map(p => `<div><span>${esc(stName(p.name))}</span><span>${zl(p.over)}</span></div>`).join("")}</div>` : ""}</div>`,
    {scene: "tag", text: [p0.best.toLocaleString(LOC, {minimumFractionDigits: 2})], textw: 1.75, scale: 1.12, pos: [.05, .5], rot: [-.35, .2, .2], spin: 6, thumb: {pos: [0, -.5], scale: 1.1}}, 9);

  const row = (k, v) => `<div><span>${k}</span><span>${v}</span></div>`;
  add("receipt", "Чек за год", `${stInt(Y.spent)} zł`, `<div class="stslot"><div class="stpaper"><h3>${yr}</h3>
      ${row("Покупок", stInt(Y.count))}${s0 ? row("Магазин года", esc(s0.name)) : ""}${Y.high ? row("Самый дорогой месяц", mName(Y.high.m)) : ""}${row("Дней без трат", D_.free)}${
      Y.discount ? row("Скидки в чеках", zl(Y.discount)) : ""}<hr>${Y.groups.filter(g => g.sum > 0).slice(0, 4).map(g => row(esc(g.name), zl(g.sum))).join("")}<hr>
      <div class="stsum"><span>Итого</span>${stPrice(Y.spent, "mid")}</div></div></div>
    <div class="stbtns"><button type="button" data-story="0">Посмотреть ещё раз</button><button type="button" data-stclose>К подробностям</button></div>`,
    {scene: "bag", scale: 1.5, pos: [0, .2], rot: [.4, .1, 0], spin: 2, thumb: {pos: [0, -.7], scale: 1.25}});
  return out;
}

const stColors = c => { const p = c.gl.pal; return `--deep:${p[0]};--mid:${p[1]};--glow:${p[2]};--obj:${p[3]};--stink:${p[5]}`; };
function storyStrip(Y) {  // обложки карточек вверху страницы
  ST.cards = storyCards(Y);
  return `<div class="ststrip">${ST.cards.map((c, i) => `<button type="button" class="stcov" data-story="${i}" style="${stColors(c)}"><canvas aria-hidden="true"></canvas><span>${c.title}</span><b>${esc(c.fig)}</b></button>`).join("")}</div>`;
}
const storyThumbs = () => g3Thumbs([...document.querySelectorAll(".stcov canvas")].map((c, i) => [c, ST.cards[i].gl]));

function storyDialog() {
  let d = document.getElementById("story");
  if (d) return d;
  document.body.insertAdjacentHTML("beforeend", `<dialog id="story" aria-label="Итоги года"><button type="button" class="stnav prev" data-stgo="-1" aria-label="назад">${SVG('<path d="M15 5l-7 7 7 7"/>')}</button>
    <div class="stcard"><div class="stprog"></div><button type="button" class="stx" data-stclose aria-label="закрыть">${SVG('<path d="M6 6l12 12M18 6L6 18"/>')}</button><div class="stbody" tabindex="-1"></div></div>
    <button type="button" class="stnav next" data-stgo="1" aria-label="дальше">${SVG('<path d="M9 5l7 7-7 7"/>')}</button></dialog>`);
  d = document.getElementById("story");
  const card = d.querySelector(".stcard"), body = d.querySelector(".stbody");
  // касание: слева — назад, справа — дальше; удержание — пауза
  card.addEventListener("pointerdown", e => { if (e.target.closest("button")) return; ST.hold = performance.now(); d.classList.add("paused"); });
  const up = e => {
    if (!ST.hold) return;
    const quick = performance.now() - ST.hold < 260; ST.hold = 0; d.classList.remove("paused");
    if (quick && e.type === "pointerup") { const r = card.getBoundingClientRect(); storyGo(ST.i + (e.clientX < r.left + r.width * .3 ? -1 : 1)); }
  };
  addEventListener("pointerup", up); addEventListener("pointercancel", up);
  card.addEventListener("contextmenu", e => e.preventDefault());
  d.addEventListener("animationend", e => { if (e.target.matches(".stprog .on i") && ST.i < ST.cards.length - 1) storyGo(ST.i + 1); });
  d.addEventListener("click", e => { if (e.target === d) d.close(); });
  d.addEventListener("keydown", e => {
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") { e.preventDefault(); storyGo(ST.i + (e.key === "ArrowRight" ? 1 : -1)); }
    if (e.key === " " && !e.target.closest("button")) { e.preventDefault(); d.classList.toggle("paused"); }
  });
  card.addEventListener("pointermove", e => { const q = card.getBoundingClientRect(); G3.px = (e.clientX - q.left) / q.width * 2 - 1; G3.py = (e.clientY - q.top) / q.height * 2 - 1; });
  d.addEventListener("close", () => {
    if (d.open) return;  // событие приходит с задержкой: карточки уже могли открыть снова
    g3Stop(); body.innerHTML = ""; document.querySelector(`.stcov[data-story="${ST.i}"]`)?.focus({preventScroll: true});
  });
  return d;
}

function storyGo(i) {
  const d = storyDialog();
  if (i >= ST.cards.length) { d.close(); return; }
  ST.i = Math.max(0, i);
  const c = ST.cards[ST.i], body = d.querySelector(".stbody");
  d.style.cssText = `${stColors(c)};--secs:${c.secs}s`;
  d.classList.remove("paused"); d.classList.toggle("still", REDUCED.matches);
  d.querySelector(".stprog").innerHTML = ST.cards.map((_, k) => `<span class="${k < ST.i ? "done" : k === ST.i ? "on" : ""}"><i></i></span>`).join("");
  body.dataset.card = c.id;
  body.innerHTML = `<h2>${c.title}</h2>${c.body}`;
  if (!d.open) d.showModal();
  body.focus({preventScroll: true});
  g3Show(d.querySelector(".stcard"), c.gl, () => d.classList.contains("paused"), REDUCED.matches);
  for (const el of body.querySelectorAll(".stbig, .stprice.big")) {  // длинное слово или сумма — уменьшаем, чтобы влезло в ширину
    const cs = getComputedStyle(body), room = body.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    const w = el.scrollWidth, max = el.closest(".strow2") ? room * .62 : room;
    if (w > max) el.style.fontSize = `${parseFloat(getComputedStyle(el).fontSize) * max / w * .99}px`;
  }
  if (!REDUCED.matches) body.querySelectorAll("[data-count]").forEach(el => storyCount(d, el, +el.dataset.count));
}

function storyCount(d, el, to) {  // число набегает; на паузе стоит
  let t0 = null, done = 0;
  const step = now => {
    if (!el.isConnected) return;
    if (t0 != null && !d.classList.contains("paused")) done += now - t0;
    t0 = now;
    const k = Math.min(1, done / 1500);
    el.textContent = stInt(to * (1 - (1 - k) ** 4) + (k === 1 ? 1e-6 : 0));
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

document.addEventListener("click", e => {
  const b = e.target.closest("[data-story], [data-stgo], [data-stclose]");
  if (!b) return;
  if (b.dataset.story) storyGo(+b.dataset.story);
  else if (b.dataset.stgo) storyGo(ST.i + +b.dataset.stgo);
  else document.getElementById("story").close();
});
