// Общий рендер, уведомления, сохранение, обработчики событий, запуск.
// ---------- общий рендер
const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const when = d => !d ? "" : d.slice(0, 10) === today() ? (d.slice(11, 16) || "сегодня") : `${d.slice(8, 10)}.${d.slice(5, 7)}`;
function renderNav(unknownCount, setWarn) {
  const nDoubt = D.purchases.filter(p => p.status === "doubt").length;
  const nav = document.getElementById("nav"), ul = D.meta.update_last, lp = D.meta.last_purchase, lm = lp ? lp.slice(0, 7) : null;
  let monthSpent = 0, yearSpent = 0;
  if (lm) for (const p of D.purchases) if (p.status !== "doubt" && p.date.startsWith(lm.slice(0, 4))) for (const it of p.items) if (isExp(it)) {
    yearSpent += net(it); if (p.date.startsWith(lm)) monthSpent += net(it);
  }
  const info = {
    overview: {s: lm ? `${MONTHS[+lm.slice(5) - 1]}: ${zl(monthSpent)}` : "покупок пока нет", tm: when(lp)},
    bank: {s: !D.meta.bank_last_date ? "не подключён" : D.meta.bank_last_date === today() ? "выписка за сегодня"
           : `выписка по ${when(D.meta.bank_last_date)}`,
           bd: D.meta.bank_days_left != null && D.meta.bank_days_left <= 21 ? `<span class="badge red">!</span>` : ""},
    cash: {s: WALLET && WALLET.start ? `на руках ${zl(WALLET.balance)}` : "наличные на руках"},
    analytics: {s: ANALYTICS ? `прогноз месяца: ${zl(ANALYTICS.month.forecast)}` : "прогноз, календарь, регулярное"},
    year: {s: lm ? `${lm.slice(0, 4)}: ${zl(yearSpent)}` : "покупок пока нет"},
    deals: {s: !(D.meta.deal_stores || []).length ? "магазины выключены" : !D.meta.deals ? `газетки ${D.meta.deal_stores.map(k => STORE_NAME[k]).join(" и ")}`
              : D.meta.deals.deals ? `${D.meta.deals.deals} акций на твои позиции`
              : `газеток: ${D.meta.deals.flyers}, на позиции акций нет`, tm: D.meta.deals ? when(D.meta.deals.updated || "") : "",
            bd: D.meta.deals && D.meta.deals.deals ? `<span class="badge">${D.meta.deals.deals}</span>` : ""},
    unknown: {s: [unknownCount ? `${unknownCount} без категории` : "", nDoubt ? `${nDoubt} под вопросом` : ""].filter(Boolean).join(" · ")
                 || "всё разложено ✓",
              bd: unknownCount + nDoubt ? `<span class="badge">${unknownCount + nDoubt}</span>` : ""},
    categories: {s: `${D.categories.length} категорий · ${D.rules.length} правил`},
    settings: {s: updRunning() ? `<span class="spin"></span>идёт обновление` : ul ? (ul.status === "error" ? "обновление с ошибкой"
               : ul.status === "warn" ? "обновлено, есть замечания" : "обновлено без ошибок") : "ещё не обновлялось",
               tm: ul ? when(ul.finished) : "", bd: setWarn ? `<span class="badge red">!</span>` : ""}};
  for (const P of PAGES) {
    let b = nav.querySelector(`.chat[data-page="${P.k}"]`);
    if (!b) {
      b = document.createElement("button");
      b.className = "chat"; b.dataset.page = P.k; b.title = P.t;
      b.innerHTML = `<span class="ico" style="--a:${P.c[0]};--b:${P.c[1]}">${ICON[P.k]}</span><span class="t" data-short="${P.short || P.t}">${P.t}</span>
        <span class="s"></span><span class="tm"></span><span class="bd"></span>`;
      nav.appendChild(b);
    }
    if (P.k === "year") b.hidden = !yearSeason() && S.page !== "year";  // до прокрутки: у скрытой нет места
    if (S.page === P.k && !b.classList.contains("on"))  // на телефоне панель прокручивается: выбранный раздел — на виду
      nav.scrollTo({left: b.offsetLeft - (nav.clientWidth - b.offsetWidth) / 2, behavior: REDUCED.matches ? "auto" : "smooth"});
    b.classList.toggle("on", S.page === P.k);
    for (const [cls, html] of [["s", info[P.k].s], ["tm", info[P.k].tm], ["bd", info[P.k].bd]]) {
      const el = b.querySelector("." + cls);
      if (el.dataset.v !== (html || "")) { el.dataset.v = html || ""; el.innerHTML = html || ""; }  // без лишней перерисовки
    }
  }
}
function render() {
  chartTheme();
  const unknownCount = aggregate(D.purchases.filter(p => p.status !== "doubt")).filter(a => a.cat == null || a.cats[""]).length;
  const ul = D.meta.update_last, bdays = D.meta.bank_days_left;
  const setWarn = !ul || ul.status === "error" || (bdays != null && bdays <= 21);
  renderNav(unknownCount, setWarn);
  document.body.dataset.page = S.page;
  document.getElementById("ptitle").textContent = PAGES.find(x => x.k === S.page).t;
  const lp = D.meta.last_purchase;
  document.getElementById("banner").innerHTML = `последняя покупка: ${lp ? lp.slice(0, 10) : "—"} ·
    ${D.meta.bank_last_date ? `выписка по ${D.meta.bank_last_date}` : `<span class="warn">выписка не подключена</span>`} ·
    <button class="linkbtn" data-page="settings">${updRunning() ? `<span class="spin"></span>идёт обновление`
      : ul ? `обновлено ${dtf(ul.finished)} ${ul.status === "error" ? `<span class="up">✗ ошибка</span>` : ul.status === "warn" ? `<span class="warn">!</span>` : "✓"}`
      : `<span class="warn">ещё не обновлялось</span>`}</button>`;
  if (["settings", "deals", "analytics", "year"].includes(S.page)) document.getElementById("filters").innerHTML = "";  // фильтры там ни к чему
  else renderFilters();
  CHART_ANIM = S.anim;
  const done = ({overview: renderOverview, bank: renderBank, cash: renderCash, unknown: renderUnknown, categories: renderCategories,
    settings: renderSettings, deals: renderDeals, analytics: renderAnalytics, year: renderYear})[S.page]();
  if (S.anim) { S.anim = false; Promise.resolve(done).then(() => animateEnter(document.getElementById("main"))); }
  updateSavebar();
}

function toast(msg, o = {}) {  // o.action + o.onAction — кнопка «Вернуть» с обратным отсчётом, как в Telegram; o.spin — идёт работа
  const t = document.getElementById("toast"), ms = o.ms || (o.action ? 7000 : 2600);
  clearInterval(t._cd);
  t.innerHTML = (o.spin ? `<span class="spin"></span>` : "") +
    (o.action ? `<span class="cd"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" style="animation-duration:${ms}ms"/></svg><b>${Math.round(ms / 1000)}</b></span>` : "") +
    `<span>${esc(msg)}</span>` + (o.action ? `<button class="tact" type="button">${esc(o.action)}</button>` : "");
  t.classList.toggle("act", !!o.action);
  if (o.action) {
    const end = Date.now() + ms;
    t._cd = setInterval(() => { const b = t.querySelector(".cd b"); if (b) b.textContent = Math.max(0, Math.ceil((end - Date.now()) / 1000)); }, 250);
    t.querySelector(".tact").onclick = () => { t.classList.remove("show"); clearInterval(t._cd); o.onAction(); };
  }
  t.classList.add("show");
  clearTimeout(t._h); t._h = setTimeout(() => { t.classList.remove("show"); clearInterval(t._cd); }, ms);
}

async function post(url, body) {
  const r = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  const j = await r.json().catch(() => null);
  if (!j) throw new Error(r.status === 404 ? "сервер работает на старой версии — перезапусти: python budget.py serve"
                                           : `сервер ответил ${r.status} ${r.statusText}`);
  if (!r.ok || !j.ok) throw new Error(j.error || r.statusText);
  return j;
}

async function setCategory(body) {
  await post("/api/set-category", body);
  toast(body.mode === "item" ? "Категория позиции изменена" : `«${body.name}»: категория изменена для всех таких и запомнена`);
  BANK = null;
  const y = scrollY; await load(); scrollTo(0, y);
}

// ---------- события
document.addEventListener("change", e => {  // выписка из файла на странице «Банк»
  if (e.target.id === "stmtfile" && e.target.files.length) importStatements(e.target.files);
});
document.addEventListener("click", e => {  // раскрытие блока кликом — с анимацией; перерисовка страницы — без неё
  const s = e.target.closest("summary");
  if (!s || !s.parentElement || s.parentElement.tagName !== "DETAILS") return;
  const d = s.parentElement;
  d.classList.add("opening");
  setTimeout(() => d.classList.remove("opening"), 400);
}, true);
document.addEventListener("click", async e => {
  if (e.target.closest("#picker, #modal, #toast")) return;
  const cp = e.target.closest("code[data-copy]");
  if (cp) { navigator.clipboard.writeText(cp.dataset.copy).then(() => toast("Скопировано: " + cp.dataset.copy)); return; }
  const pick = e.target.closest(".catpick");
  if (pick) { e.preventDefault(); openPicker(pick); return; }
  if (PICK) closePicker();
  const hr = e.target.closest("tr[data-hq]");  // строка инфляции — история цены этого товара
  if (hr) {
    const inp = document.getElementById("hq");
    if (inp) { inp.value = hr.dataset.hq; await dealHistory(); inp.scrollIntoView({behavior: "smooth", block: "start"}); }
    return;
  }
  const t = e.target.closest("button, th");
  if (!t) { hidePopup(e); return; }
  if (t.id === "savebtn") { await saveAll(); return; }
  if (t.id === "themebtn") { toggleTheme(e); return; }
  if (t.dataset.hide) { e.preventDefault(); await hidePurchase(t.dataset.hide); return; }
  if (t.dataset.confirm) { e.preventDefault(); await confirmPurchase(t.dataset.confirm); return; }
  if (t.dataset.cpt) {
    const id = +t.dataset.cpt; S.openCatPage.has(id) ? S.openCatPage.delete(id) : S.openCatPage.add(id);
    S.justOpenedCatPage = S.openCatPage.has(id) ? id : null; renderCategories(); S.justOpenedCatPage = null; return;
  }
  if (t.dataset.cptall) {
    S.openCatPage = t.dataset.cptall === "1" ? new Set(Object.values(CAT).filter(c => (KIDS[c.id] || []).length).map(c => c.id)) : new Set();
    renderCategories(); return;
  }
  if (t.dataset.dstore) { switchStore(t.dataset.dstore); return; }
  if (t.dataset.dupdate && S.dealStore === "biedronka") {  // распознавание — минуты: шагом обновления, ход виден в «Настройках»
    await startUpdate(["biedronka_flyers"]);
    toast("Распознаю газетки Biedronka — несколько минут, ход виден в «Настройках»");
    return;
  }
  if (t.dataset.dupdate) {
    const j = await dealsAction(() => post("/api/deals/update", {store: S.dealStore}), `Скачиваю свежие газетки ${STORE_NAME[S.dealStore]}…`);
    if (j) { await refreshDeals(); toast(`Газетки обновлены: ${j.flyers}`); }
    return;
  }
  if (t.dataset.wadd || t.dataset.waddQ) {
    const inp = document.getElementById("wq"), q = (t.dataset.waddQ || (inp && inp.value) || "").trim();
    if (!q) { inp && inp.focus(); return; }
    if (await dealsAction(() => post("/api/deals/watch", {action: "add", q, store: S.dealStore}))) { await refreshDeals(); drawDealSearch(); toast(`«${q}» — в постоянных позициях ${STORE_NAME[S.dealStore]}`); }
    return;
  }
  if (t.dataset.wrm) {
    const q = t.dataset.wrm;
    if (await dealsAction(() => post("/api/deals/watch", {action: "remove", q, store: S.dealStore}))) {
      await refreshDeals();
      toast(`«${q}» убран из постоянных`, {action: "Вернуть", onAction: async () => { await post("/api/deals/watch", {action: "add", q, store: S.dealStore}); await refreshDeals(); }});
    }
    return;
  }
  if (t.dataset.dsearch) { await dealSearch(); return; }
  if (t.dataset.rat) {
    const v = document.getElementById("rat").value;
    const j = await dealsAction(() => post("/api/deals/settings", {remind_at: v}));
    if (j) { DEALS.telegram = j.telegram;
             toast(`Новые напоминания — накануне в ${j.telegram.remind_at}. Уже поставленные остаются на прежнее время`, {ms: 5000}); }
    return;
  }
  if (t.dataset.wtime) {
    const v = await promptBox({title: "Во сколько это было?", value: t.dataset.wcur || "", placeholder: "ЧЧ:ММ, например 20:15",
      text: `${t.dataset.wday}: банк сообщает только дату. Укажи время, чтобы операция встала до или после твоего пересчёта. Пусто — снова по выписке.`,
      ok: "Сохранить"});
    if (v === null) return;
    const hm = v.trim().replace(".", ":");
    if (hm && !/^([01]?\d|2[0-3]):[0-5]\d$/.test(hm)) { toast("Время в формате ЧЧ:ММ"); return; }
    await post("/api/wallet/time", {tx: t.dataset.wtime, at: hm ? `${t.dataset.wday}T${hm.padStart(5, "0")}` : null});
    WALLET = null; BANK = null; const y = scrollY; await load(); scrollTo(0, y);
    toast(hm ? `Время операции: ${hm}` : "Время — снова по выписке"); return;
  }
  if (t.dataset.dhist) { await dealHistory(); return; }
  if (t.dataset.imode) { setInflMode(t.dataset.imode); return; }
  if (t.dataset.remind) {
    const j = await dealsAction(() => post("/api/deals/remind", {q: t.dataset.q, keys: [t.dataset.remind], store: S.dealStore}), "Ставлю напоминание в Telegram…");
    if (j) {
      const r = j.made[0];
      toast(!r ? "Акция не найдена — обнови газетки" : r.skipped ? "Напоминание уже стояло" : `Напоминание в Telegram (${r.chat}): ${r.when}`);
      DEALS = null; DSEARCH = DSEARCH && {...DSEARCH, deals: (await (await fetch(`/api/deals/search?${sq()}&q=` + encodeURIComponent(DSEARCH.q))).json()).deals};
      const y = scrollY; await renderDeals(); scrollTo(0, y);
    }
    return;
  }  // preventDefault: не сворачивать чек
  if (t.dataset.restore) { await restorePurchase(t.dataset.restore); return; }
  if (t.dataset.notePid) { await editNote(t.dataset); return; }
  if (t.dataset.cattog) {
    const k = t.dataset.cattog;
    S.openCats.has(k) ? S.openCats.delete(k) : S.openCats.add(k);
    S.justOpenedCat = S.openCats.has(k) ? k : null;
    document.getElementById("body").innerHTML = catsTable(...CATS_RS); S.justOpenedCat = null; return;
  }
  if (t.dataset.catall) {
    S.openCats = t.dataset.catall === "1" ? new Set(CATS_BRANCHES) : new Set();
    document.getElementById("body").innerHTML = catsTable(...CATS_RS); return;
  }
  if (t.dataset.bankall) { S.bankMonth = null; S.bankCell = null; drawBankList(); return; }
  if (t.dataset.bcell) {
    const cell = t.dataset.bcell === "all" ? null : t.dataset.bcell;
    if (S.bankMonth === t.dataset.bm && S.bankCell === cell) { S.bankMonth = null; S.bankCell = null; drawBankList(); return; }
    S.bankMonth = t.dataset.bm; S.bankCell = cell; drawBankList(); openSect("bank.ops");
    document.getElementById("banklist").scrollIntoView({behavior: "smooth"}); return;
  }
  if (t.dataset.bankcellReset) { S.bankCell = null; drawBankList(); return; }
  if (t.dataset.occ !== undefined) {
    const k = t.dataset.occ; S.openOcc.has(k) ? S.openOcc.delete(k) : S.openOcc.add(k);
    S.justOpened = S.openOcc.has(k) ? k : null;
    const y = scrollY; render(); scrollTo(0, y); S.justOpened = null; return;
  }
  if (t.dataset.updrun !== undefined) { await startUpdate(t.dataset.updrun ? [t.dataset.updrun] : []); return; }
  if (t.dataset.sched) { await setSchedule(t.dataset.sched === "on"); return; }
  if (t.dataset.setlang) {  // язык — для всей страницы сразу: перезагрузка с ним
    if (t.dataset.setlang !== LANG) { await post("/api/lang", {lang: t.dataset.setlang}); location.reload(); }
    return;
  }
  if (t.dataset.login) { await startLogin(t.dataset.login); return; }
  if (t.dataset.bcheck) { await checkBiedronkaSession(true); return; }
  if (t.dataset.upcheck !== undefined) { await checkUpgrade(); return; }
  if (t.dataset.upinstall !== undefined) { await installUpgrade(); return; }
  if (t.dataset.monthOpen) {
    S.page = "overview"; S.gran = "month"; S.range = null; S.crumbs = []; S.period = t.dataset.monthOpen; render(); scrollTo(0, 0); return;
  }
  if (t.dataset.eye || t.dataset.eyeall) {  // глаз у категории: убрать из графика и сводки / вернуть
    if (t.dataset.eyeall) { S.hidden.clear(); try { localStorage.removeItem(HIDDEN_KEY); } catch (e) { /* нет хранилища */ } }
    else toggleHidden(t.dataset.eye);
    const y = scrollY; CHART_ANIM = true; renderOverview(); scrollTo(0, y); return;
  }
  if ("rmark" in t.dataset) { await markRecurring(t.dataset.rkey, t.dataset.rmark); return; }
  if (t.dataset.year) { S.year = +t.dataset.year; S.anim = true; render(); return; }
  if (t.dataset.ygo) { yearGo(t.dataset.ygo); return; }
  if (t.dataset.yday) { yearGo(t.dataset.yday); return; }
  if (t.dataset.ycat) { yearGo(null, t.dataset.ycat); return; }
  if (t.dataset.flow) { S.flow = t.dataset.flow; S.period = "all"; CHART_ANIM = true; renderOverview(); return; }
  if (t.dataset.ctype) {  // вид графика: столбцы / линия / кольцо
    S.ctype = t.dataset.ctype;
    try { localStorage.setItem(CTYPE_KEY, S.ctype); } catch (err) { /* только до перезагрузки */ }
    CHART_ANIM = true; renderOverview(); return;
  }
  if (t.dataset.dcat) { pickSlice(t.dataset.dcat); return; }  // строка легенды кольца
  if (t.dataset.bopen) {
    const k = t.dataset.bopen; S.bankOpen.has(k) ? S.bankOpen.delete(k) : S.bankOpen.add(k);
    S.bankJust = S.bankOpen.has(k) ? k : null; drawBankList(); S.bankJust = null; return;
  }
  if (t.dataset.dspan) {  // «по дням»: длина окна
    S.daySpan = +t.dataset.dspan; S.dayShift = 0; S.period = "all";
    try { localStorage.setItem(DSPAN_KEY, S.daySpan); } catch (err) { /* только до перезагрузки */ }
    CHART_ANIM = true; renderOverview(); return;
  }
  if (t.dataset.dshift) { S.dayShift = Math.max(0, S.dayShift + +t.dataset.dshift); S.period = "all"; CHART_ANIM = true; renderOverview(); return; }
  if (t.dataset.gran) { S.gran = t.dataset.gran; S.range = null; S.crumbs = []; S.period = null; S.dayShift = 0; CHART_ANIM = true; renderOverview();
                        animateEnter(document.getElementById("main")); return; }
  if (t.dataset.back) { backTo(S.crumbs.length - 1); return; }
  if (t.dataset.crumb !== undefined) { backTo(+t.dataset.crumb); return; }
  if (t.id === "cancelbtn") { PENDING.clear(); updateSavebar(); render(); return; }
  if (t.dataset.page) {
    S.page = t.dataset.page; S.anim = true;
    if (S.page === "settings" && !UPD_WAIT) { UPD = null; SCHED = null; }
    render(); scrollTo(0, 0);
  }
  else if (t.dataset.period) { S.period = t.dataset.period; CHART_ANIM = false; renderOverview(); animateEnter(document.getElementById("panel")); }
  else if (t.dataset.view) { S.view = t.dataset.view; CHART_ANIM = false; renderOverview(); animateEnter(document.getElementById("body")); }
  else if (t.dataset.sort) {
    const k = t.dataset.sort;
    S.sort = {key: k, dir: S.sort.key === k ? -S.sort.dir : (k === "name" || k === "catName" ? 1 : -1)};
    render();
  }
  else if (t.dataset.pay) { S.F.pay.has(t.dataset.pay) ? S.F.pay.delete(t.dataset.pay) : S.F.pay.add(t.dataset.pay); render(); }
  else if (t.id === "reset") {
    S.F = {from: "", to: "", pay: new Set(), merchant: "", cats: new Set(), source: "", q: ""};
    document.getElementById("q").value = ""; render();
  }
  else if ("addcat" in t.dataset) {
    const parent = t.dataset.addcat ? +t.dataset.addcat : null;
    const name = await promptBox({title: parent ? "Новая подкатегория" : "Новая категория",
                                  text: parent ? `Внутри «${CAT[parent].path.replaceAll("/", " › ")}»` : "", ok: "Добавить"});
    if (name) { await post("/api/add-category", {name, parent_id: parent}); if (parent) S.openCatPage.add(parent);
                toast("Категория добавлена"); await load(); }
  }
  else if (t.dataset.rencat) {
    const c = CAT[t.dataset.rencat];
    const name = await promptBox({title: "Переименовать категорию", text: c.path.replaceAll("/", " › "), value: c.name, ok: "Сохранить"});
    if (name && name !== c.name) { await post("/api/category/rename", {id: c.id, name}); toast("Переименовано"); await load(); }
  }
  else if (t.dataset.delcat) {
    const c = CAT[t.dataset.delcat];
    if (await confirmBox({title: "Удалить категорию?", ok: "Удалить", danger: true,
        text: `«${c.path}». Позиции и подкатегории перейдут в «${c.parent_id ? CAT[c.parent_id].path : "неопознанные / верхний уровень"}».`})) {
      await post("/api/category/delete", {id: c.id}); toast("Категория удалена"); await load();
    }
  }
  else if (t.dataset.wdel) {
    if (await confirmBox({title: "Удалить запись о наличных?", text: "Остаток пересчитается.", ok: "Удалить", danger: true})) { await post("/api/wallet/delete", {id: +t.dataset.wdel}); WALLET = null; BANK = null; await load(); }
  }
  else if (t.id === "wsave") { await walletSave(); }
  else if (t.dataset.delrule) { await post("/api/delete-rule", {id: +t.dataset.delrule}); toast("Правило удалено"); await load(); }
  else if (t.dataset.choice) { await applyChoice(t.dataset.choice); }
  else hidePopup(e);
});

document.addEventListener("change", async e => {
  const t = e.target;
  if (t.dataset.store) { await setStore(t.dataset.store, t.checked); return; }  // «Настройки» → «Магазины»
  if (t.dataset.autostep) { await setAutoStep(t.dataset.autostep, t.checked); return; }  // шаг в «Обновить всё»
  if (t.dataset.f) { S.F[t.dataset.f] = t.value; render(); return; }
  if (t.dataset.only) { const p = PENDING.get(t.dataset.only); if (p) p.mode = t.checked ? "item" : "same"; }
});

let pending = null;
function showPopup(sel, cat) {
  pending = {sel, cat};
  const p = document.getElementById("popup"), r = sel.getBoundingClientRect();
  p.innerHTML = `<div class="muted">«${esc(sel.dataset.name)}» → ${cat == null ? "неопознанные" : esc(CAT[cat].path)}</div>
    <button data-choice="same">для всех таких позиций (и запомнить)</button>
    <button data-choice="item">только для этой позиции</button>
    <button data-choice="cancel">отмена</button>`;
  p.style.left = (r.left + scrollX) + "px"; p.style.top = (r.bottom + scrollY + 4) + "px"; p.style.display = "block";
}
function hidePopup(e) {
  const p = document.getElementById("popup");
  if (p.style.display === "block" && !(e && p.contains(e.target))) { p.style.display = "none"; if (pending) { pending = null; render(); } }
}
async function applyChoice(choice) {
  const {sel, cat} = pending; pending = null;
  document.getElementById("popup").style.display = "none";
  if (choice === "cancel") { render(); return; }
  if (choice === "same") await setCategory({mode: "same", name: sel.dataset.name, category_id: cat});
  else await setCategory({mode: "item", purchase_id: sel.dataset.pid, line: +sel.dataset.line, category_id: cat});
}

async function dealSearch() {
  const q = (document.getElementById("dq") || {}).value?.trim();
  if (!q) return;
  DSEARCH = {...await (await fetch(`/api/deals/search?${sq()}&q=` + encodeURIComponent(q))).json(), store: S.dealStore};
  drawDealSearch(); animateEnter(document.getElementById("dres"));
}
async function dealHistory() {
  const q = (document.getElementById("hq") || {}).value?.trim();
  if (!q) return;
  DHIST = {...await (await fetch(`/api/deals/history?${sq()}&q=` + encodeURIComponent(q))).json(), store: S.dealStore};
  CHART_ANIM = true; drawHistory(); CHART_ANIM = false; animateEnter(document.getElementById("dhist"));
}
document.addEventListener("keydown", e => {  // Enter в полях страницы «Скидки»
  if (e.key !== "Enter" || !e.target.id) return;
  if (e.target.id === "dq") dealSearch();
  else if (e.target.id === "hq") dealHistory();
  else if (e.target.id === "wq") document.querySelector('[data-wadd="1"]').click();
});
// панель разделов: нажатие на «Бюджет» сворачивает до иконок, повторное — разворачивает (запоминается)
const SIDE_KEY = "budget-side";
function setSide(collapsed) {
  document.querySelector(".app").classList.toggle("collapsed", collapsed);
  try { localStorage.setItem(SIDE_KEY, collapsed ? "collapsed" : "open"); } catch (e) { /* только до перезагрузки */ }
}
document.querySelector(".side-head").title = "свернуть / развернуть список разделов";
document.querySelector(".side-head").addEventListener("click", () => setSide(!document.querySelector(".app").classList.contains("collapsed")));
try { if (localStorage.getItem(SIDE_KEY) === "collapsed") document.querySelector(".app").classList.add("collapsed"); } catch (e) { /* нет хранилища */ }

// широкие таблицы прокручиваются внутри своей карточки, а не сдвигают всю страницу
new MutationObserver(() => {
  for (const tb of document.querySelectorAll("#main table")) {
    if (tb.parentElement.classList.contains("tscroll") || tb.parentElement.closest("table")) continue;
    const w = document.createElement("div");
    w.className = "tscroll"; tb.before(w); w.appendChild(tb);
  }
}).observe(document.getElementById("main"), {childList: true, subtree: true});

// поиск в шапке: по названию товара или магазину (с задержкой, чтобы не перерисовывать на каждую букву)
let qTimer = null;
const qInput = document.getElementById("q");
qInput.addEventListener("input", () => { clearTimeout(qTimer); qTimer = setTimeout(() => { S.F.q = qInput.value.trim(); render(); }, 200); });
qInput.addEventListener("keydown", e => { if (e.key === "Escape") { qInput.value = ""; S.F.q = ""; render(); } });

document.querySelector(".logo").innerHTML = ICON.logo;
document.getElementById("qicon").innerHTML = ICON.search;
applyTheme(document.documentElement.dataset.theme);
if (!document.documentElement.dataset.lang)  // язык ещё не выбран — запоминаем браузерный (для напоминаний в Telegram)
  post("/api/lang", {lang: LANG, auto: true}).catch(() => {});
load();
