// Страница «Итоги года»: сколько ушло и пришло, месяцы, группы, крупные покупки, магазины, корзина, цены, календарь трат.
// Считает сервер (core/year.py). Месяц, группа и день кликаются — открывается «Обзор» с этим периодом или категорией.
let YEAR = null, yearChart = null;
S.year = null;  // выбранный год; null — решает сервер (в январе — прошлый)
// вкладка в меню — с 16 декабря по 15 января; в остальное время итоги открываются из «Настроек» и видны, пока открыты
const yearSeason = (md = today().slice(5)) => md >= "12-16" || md <= "01-15";
const YDOW = LANG === "en" ? ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"]
  : ["по понедельникам", "по вторникам", "по средам", "по четвергам", "по пятницам", "по субботам", "по воскресеньям"];
const yearPct = v => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toLocaleString(LOC, {maximumFractionDigits: 1})}%`;

async function renderYear() {
  const want = S.year, main = document.getElementById("main");
  if (!YEAR || (want && YEAR.year !== want)) {
    const got = await (await fetch("/api/year" + (want ? `?y=${want}` : ""))).json();
    if (S.page !== "year" || S.year !== want) return;  // пока считалось, открыли другую страницу или год
    YEAR = got;
  }
  yearChart?.destroy(); yearChart = null;
  const Y = YEAR;
  if (!Y.year) { main.innerHTML = `<div class="empty">Подводить пока нечего: покупок ещё нет.</div>`; return; }
  const twoCol = (a, b) => a || b ? `<div class="ytwo">${a}${b}</div>` : "";
  main.innerHTML = `
    <div class="nav">${Y.years.length > 1 ? `<div class="tabs" data-key="year">${Y.years.map(y =>
        `<button class="${y === Y.year ? "on" : ""}" data-year="${y}">${y}</button>`).join("")}</div>` : `<h2>${Y.year}</h2>`}
      <span class="muted">${Y.partial ? `данные только с ${ddmmyy(Y.from)}` : Y.current ? `год ещё идёт: покупки по ${ddmmyy(Y.to)}${
        Y.bank_to ? `, выписка по ${ddmmyy(Y.bank_to)}` : ""}` : ""}</span></div>
    ${storyStrip(Y)}
    ${yearHero(Y)}
    <h2>По месяцам</h2>
    <div class="chartbox"><div class="ychart"><canvas id="yearc"></canvas></div></div>
    ${yearMonthsNote(Y)}
    <h2>На что ушло</h2>
    ${yearGroups(Y)}
    ${twoCol(yearBig(Y), yearShops(Y))}
    ${twoCol(yearBasket(Y), yearPrices(Y))}
    ${yearDays(Y)}`;
  placeIndicators();
  drawYearChart(Y);
  storyThumbs();
}

function yearHero(Y) {
  const B = Y.balance, diff = Y.prev_spent == null ? null : Y.spent - Y.prev_spent;
  // откуда разница с прошлым годом: группы, изменившиеся сильнее всего в ту же сторону
  const why = diff == null ? [] : Y.groups.map(g => ({name: g.name, d: g.sum - g.prev})).filter(g => g.d * diff > 0)
    .sort((a, b) => Math.abs(b.d) - Math.abs(a.d)).slice(0, 3);
  return `<div class="chartbox yhero"><div class="ytotal"><span>потрачено</span><b>${zl(Y.spent)}</b>
      ${diff == null ? Y.first < `${Y.year}-01-01` ? `<p class="muted">С ${Y.year - 1} годом не сравнить: данные за него — только с ${ddmmyy(Y.first)}.</p>` : "" : `<p>${Y.current ? `В ${Y.year - 1} году к этому дню` : `В ${Y.year - 1} году`} — ${zl(Y.prev_spent)}, ${
        `в ${Y.year} — на ${zl(Math.abs(diff))} ${diff >= 0 ? "больше" : "меньше"}`}.</p>
      ${why.length ? `<p class="muted ywhys"><span>${diff >= 0 ? "Сильнее всего выросло:" : "Сильнее всего снизилось:"}</span> ${why.map(g =>
        `<span class="ywhy"><span>${esc(g.name)}</span> <span>${signed(g.d)}</span></span>`).join("")}</p>` : ""}`}</div>
    <dl class="yfacts">
      ${Y.month_avg == null ? "" : `<div><dt>в среднем за месяц</dt><dd>${zl(Y.month_avg)}</dd></div>`}
      ${Y.income ? `<div><dt>пришло на счёт</dt><dd class="save">${zl(Y.income)}</dd><span>${Y.incomes.slice(0, 3).map(x =>
        `<span class="ywhy"><span>${esc(x.name)}</span> <span>${zl(x.sum)}</span></span>`).join("<br>")}</span></div>` : ""}
      ${B.start == null || B.end == null ? "" : `<div><dt>на счёте 1 января → ${B.date ? "сейчас" : "31 декабря"}</dt>
        <dd>${zl(B.start)} → ${zl(B.end)}</dd></div>`}
      ${Y.discount ? `<div><dt>скидки в чеках</dt><dd>${zl(Y.discount)}</dd></div>` : ""}
    </dl></div>`;
}

function yearMonthsNote(Y) {
  if (!Y.high) return "";
  const m = x => `<button class="linkbtn" data-ygo="${x.m}">${MONTHS[+x.m.slice(5) - 1]}</button>`;
  return `<p><span>Самый дорогой месяц:</span> ${m(Y.high)}, <span>${zl(Y.high.spent)}</span>${Y.high.why
      ? ` <span class="muted"><span>— больше обычного ушло на группу</span> «<span>${esc(Y.high.why)}</span>»: <span>${zl(Y.high.why_sum)}</span></span>` : ""}<br>
    <span>Самый спокойный:</span> ${m(Y.low)}, <span>${zl(Y.low.spent)}</span></p>`;
}

function drawYearChart(Y) {
  const ms = Y.months, seg = (v, r) => { const c = css(v); return {type: "bar", stack: "out", solid: c, borderRadius: r, borderSkipped: false,
    backgroundColor: x => fade(x.chart, c, .95, .55), hoverBackgroundColor: x => fade(x.chart, c, 1, .65)}; };
  const g = css("--c-green"), housing = ms.some(m => m.housing);
  yearChart = new Chart(document.getElementById("yearc"), {
    data: {labels: ms.map(m => MONTHS[+m.m.slice(5) - 1].slice(0, 3)), datasets: [
      ...(ms.some(m => m.income) ? [{type: "line", label: t("пришло на счёт"), data: ms.map(m => m.income), solid: g, borderColor: g, borderWidth: 2.4,
        cubicInterpolationMode: "monotone", pointRadius: 3, pointHoverRadius: 6, pointBackgroundColor: g, pointBorderColor: css("--panel"),
        pointBorderWidth: 2, glow: alpha(g, .4), glowBlur: 10}] : []),
      ...(housing ? [{label: t("жильё"), data: ms.map(m => m.housing), ...seg("--c-violet", 4)}] : []),
      {label: t(housing ? "всё остальное" : "потрачено"), data: ms.map(m => +(m.spent - m.housing).toFixed(2)), ...seg("--c-blue", 6)}]},
    plugins: [GLOW],
    options: {maintainAspectRatio: false, animation: chartAnim(), interaction: {mode: "index", intersect: false},
      plugins: {legend: {position: "bottom", labels: solidLegend}, tooltip: {callbacks: {
        title: i => monthName(ms[i[0].dataIndex].m), label: x => ` ${x.dataset.label}: ${zl(x.parsed.y)}`,
        footer: i => `${t("потрачено")}: ${zl(ms[i[0].dataIndex].spent)}`}, footerColor: css("--text")}},
      scales: {x: softX({stacked: true, ticks: {maxRotation: 0, autoSkipPadding: 6}}), y: softY({stacked: true, beginAtZero: true})},
      onClick: (e, els) => { if (els.length) yearGo(ms[els[0].index].m); },
      onHover: (e, els) => { e.native.target.style.cursor = els.length ? "pointer" : "default"; }}});
}

function yearGroups(Y) {
  const gs = Y.groups, top = Math.max(...gs.map(g => g.sum), 1), cmp = Y.prev_spent != null;
  return `<table class="ygroups"><tr><th>группа</th><th class="n">потрачено</th><th class="n">доля</th><th class="ybarcol"></th>${cmp
      ? `<th class="n">${Y.current ? `${Y.year - 1}, к этому дню` : Y.year - 1}</th><th class="n">разница</th>` : ""}</tr>
    ${gs.map(g => `<tr><td><button class="cellbtn" data-ycat="${g.id ?? "none"}"><b>${esc(g.name)}</b></button></td>
      <td class="n"><b>${zl(g.sum)}</b></td><td class="n">${g.sum > 0 ? Math.round(g.sum / Y.spent * 100) + "%" : "—"}</td>
      <td class="ybarcol"><div class="bar" style="width:${(Math.max(0, g.sum) / top * 100).toFixed(1)}%"></div></td>${cmp
        ? `<td class="n muted">${zl(g.prev)}</td><td class="n">${signed(g.sum - g.prev)}</td>` : ""}</tr>`).join("")}</table>`;
}

const yearBlock = (title, note, body) => `<section class="hcard"><h3>${title}</h3>${note ? `<p class="muted">${note}</p>` : ""}${body}</section>`;
const yearRow = (left, name, sub, right, rsub = "") => `<li>${left}<div class="ymain"><div class="yname" title="${esc(name)}">${esc(name)}</div>
  <div class="muted">${sub}</div></div><div class="ysum"><b>${right}</b>${rsub ? `<div class="muted">${rsub}</div>` : ""}</div></li>`;

function yearBig(Y) {
  if (!Y.big.length) return "";
  return yearBlock("Крупные покупки", "без жилья и того, что вернулось", `<ol class="ylist">${Y.big.map(b =>
    yearRow(ava(b.shop), b.name || b.shop, `<span>${ddmmyy(b.day)}</span> · <span>${esc(b.name ? b.shop : b.cat != null && CAT[b.cat] ? CAT[b.cat].name : "")}</span>`,
            zl(b.sum), b.n > 1 ? `платежей: ${b.n}` : "")).join("")}</ol>`);
}
function yearShops(Y) {
  if (!Y.shops.length) return "";
  return yearBlock("Где тратил больше всего", "магазины и сервисы, кроме жилья", `<ol class="ylist">${Y.shops.map(s =>
    yearRow(ava(s.name), s.name, `<span>покупок: ${s.n}</span>`, zl(s.sum), s.n > 1 ? `в среднем ${zl(s.sum / s.n)}` : "")).join("")}</ol>`);
}
function yearBasket(Y) {
  if (!Y.basket.length) return "";
  const q = b => b.kg ? `${b.qty.toLocaleString(LOC, {maximumFractionDigits: 1})} кг` : `${Math.round(b.qty)} шт.`;
  return yearBlock("Чаще всего в корзине", "по чекам магазинов", `<ol class="ylist num">${Y.basket.map((b, i) =>
    yearRow(`<span class="yplace">${i + 1}</span>`, b.name, `<span>чеков: ${b.n}</span> · <span>${zl(b.sum)}</span>`, q(b))).join("")}</ol>`);
}
function yearPrices(Y) {
  const P = Y.prices;
  if (P.avg == null) return "";
  const list = (xs, cls) => `<ol class="ylist">${xs.map(x => yearRow("", x.name,
    `<span>${esc(x.store)}</span>${x.season ? ` · <span>сезонное</span>` : ""}`, `<span class="${cls}">${yearPct(x.pct)}</span>`,
    `${zl(x.p0).replace(" zł", "")} → ${zl(x.p1).replace(" zł", "")} ${x.unit.replace("шт", "шт.")}`)).join("")}</ol>`;
  return yearBlock("Как менялись цены", `в среднем ${yearPct(P.avg)} за год: обычные цены товаров, которые покупал регулярно (${P.n})`,
    `${P.up.length ? `<h4>подорожало</h4>${list(P.up, "up")}` : ""}${P.down.length ? `<h4>подешевело</h4>${list(P.down, "save")}` : ""}`);
}

function yearDays(Y) {
  const D_ = Y.days, H = Y.habits, vals = Object.values(D_.by).filter(v => v > 0).sort((a, b) => a - b);
  if (!vals.length) return "";
  const at = k => vals[Math.min(vals.length - 1, Math.floor(vals.length * k))], cuts = [.35, .65, .9].map(k => Math.max(10, Math.round(at(k) / 10) * 10));
  const level = v => v <= 0 ? 0 : 1 + cuts.filter(c => v > c).length;
  const cells = [], heads = [], start = `${Y.year}-01-01`, shift = (new Date(start + "T12:00:00").getDay() + 6) % 7;
  for (let d = start, i = shift; d.startsWith(String(Y.year)); d = addDays(d, 1), i++) {
    if (d.endsWith("-01")) heads.push(`<span style="grid-column:${Math.floor(i / 7) + 1}">${MONTHS[+d.slice(5, 7) - 1].slice(0, 3)}</span>`);
    const v = D_.by[d] || 0, known = d >= D_.from && d <= D_.to, tip = `${pname(d, "day")}: ${v ? zl(v) : t("без трат")}`;
    cells.push(known ? `<button type="button" tabindex="-1" class="yc l${level(v)}" data-yday="${d}" title="${esc(tip)}"${
      d === start ? ` style="grid-row:${shift + 1}"` : ""}></button>` : `<i class="yc no"${d === start ? ` style="grid-row:${shift + 1}"` : ""}></i>`);
  }
  const f = (dt_, dd, sub) => `<div><dt>${dt_}</dt><dd>${dd}</dd>${sub ? `<span>${sub}</span>` : ""}</div>`;
  return `<h2>Год по дням</h2><div class="chartbox"><div class="yscroll"><div class="yhead">${heads.join("")}</div><div class="ycal">${cells.join("")}</div></div>
      <div class="yleg muted"><span>траты за день, без жилья:</span> <i class="yc l0"></i> <span>нет</span> <i class="yc l1"></i> <span>до ${cuts[0]} zł</span>
        <i class="yc l2"></i> <span>до ${cuts[1]} zł</span> <i class="yc l3"></i> <span>до ${cuts[2]} zł</span> <i class="yc l4"></i> <span>больше</span></div>
    <dl class="yfacts">
      ${f("дней без трат", D_.free, D_.streak && D_.streak.n > 1 ? `подряд — ${D_.streak.n}, с ${ddmm(D_.streak.from)} по ${ddmm(D_.streak.to)}` : "")}
      ${D_.top ? f("самый дорогой день", ddmm(D_.top.day), zl(D_.top.sum)) : ""}
      ${H ? f("походов в магазин", H.checks, `в среднем ${zl(H.avg)}`) + f("чаще всего", YDOW[H.weekday],
          H.hour == null ? "" : `и с ${H.hour}:00 до ${H.hour + 1}:00`)
        + f("самый большой чек", zl(H.biggest.sum), `<span>${esc(H.biggest.shop)}</span>, <span>${ddmm(H.biggest.day)}</span>`) : ""}
    </dl></div>`;
}

function yearGo(key, cat = null) {  // открыть «Обзор»: месяц, день или группу за год
  const y = String(YEAR.year), day = key && key.length === 10;
  const [from, to] = day ? [key.slice(0, 7), key.slice(0, 7)] : [`${y}-01`, `${y}-12`];
  // остальные фильтры снимаем: сумма в «Обзоре» должна совпасть с той, по которой нажали
  S.F = {from, to, pay: new Set(), merchant: "", cats: new Set(cat == null ? [] : [cat === "none" ? "none" : +cat]), source: "", q: ""};
  document.getElementById("q").value = "";
  Object.assign(S, {page: "overview", gran: day ? "day" : "month", period: key || "all", range: null, crumbs: [], flow: "out", anim: true});
  render(); scrollTo(0, 0);
}
