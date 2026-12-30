"""Итоги года: сколько ушло и пришло, по месяцам и группам, крупные покупки, магазины, любимые товары, цены, календарь трат.

Расходы — как в «Обзоре»: позиции с категорией расхода или без неё, без «под вопросом», возвраты вычтены, блокады банка
учтены. Поступления — как в «Банке»: всё, что пришло на счёт, кроме переводов от людей и возвратов.
Текущий год сравнивается с прошлым до того же дня; если прошлый год есть в базе не с начала — не сравнивается совсем.
"""
import datetime as dt
import re
import statistics as st
from collections import Counter, defaultdict

from core import analytics, categories, prices
from core.db import connect, get_meta

STORE_SOURCES = ("lidl", "kaufland", "biedronka", "photo")  # чеки магазинов: есть товары и время покупки
FULL_FROM = "01-31"  # год есть в базе целиком, если первая запись — не позже этого дня
# на что можно тратить меньше без ущерба: не еда первой необходимости, не лекарства, не жильё и не учёба
OPTIONAL = ("vice.tobacco", "vice.alcohol", "food.sweets", "food.pastry", "food.snacks", "food.ready", "food.drinks",
            "comms.subscriptions", "leisure.cafe", "leisure.fun", "transport.taxi", "other.delivery")
MIN_MONTHS = 3       # самый дорогой и самый спокойный месяц — хотя бы из стольких полных


def _tree(con):
    rows = {r["id"]: r for r in con.execute("SELECT id, parent_id, name, kind, key FROM categories")}

    def top(cid):
        seen = set()
        while cid in rows and rows[cid]["parent_id"] is not None and cid not in seen:
            seen.add(cid)
            cid = rows[cid]["parent_id"]
        return cid if cid in rows else None
    return rows, top


def lines(con) -> list[dict]:
    """Все позиции расходов: дата, магазин, группа, сумма после скидки."""
    rows, top = _tree(con)
    out = []
    for r in con.execute("""SELECT p.id pid, p.date, p.merchant, p.source, p.refund_of, i.name, i.qty, i.category_id cat,
                                   coalesce(i.amount, 0) - coalesce(i.discount, 0) v, coalesce(i.discount, 0) discount
                            FROM purchases p JOIN items i ON i.purchase_id = p.id
                            WHERE p.date <> '' AND coalesce(p.status, '') != 'doubt' ORDER BY p.date, i.line"""):
        if r["cat"] in rows and rows[r["cat"]]["kind"] != "expense":
            continue
        g = top(r["cat"])
        out.append(dict(r) | {"day": r["date"][:10], "group": g, "gkey": rows[g]["key"] if g else None,
                              "ckey": (rows[r["cat"]]["key"] or "") if r["cat"] in rows else ""})
    if h := analytics.holds(con):
        g = categories.key_ids(con).get("hold")
        out.append({"pid": "hold", "date": h["date"], "day": h["date"][:10], "merchant": "Блокады в банке", "source": "hold",
                    "refund_of": None, "name": "Ещё не проведено банком", "qty": 1, "cat": g, "v": h["amount"],
                    "discount": 0, "group": g, "gkey": "hold" if g else None, "ckey": "hold"})
    return out


def _incomes(con) -> list[dict]:
    rows, _ = _tree(con)
    return [{"day": r["date"][:10], "amount": r["amount"], "name": rows[r["category_id"]]["name"] if r["category_id"] in rows else None}
            for r in con.execute("SELECT date, amount, category_id FROM bank_tx WHERE amount > 0 AND type NOT LIKE '%RETURN%'")
            if r["category_id"] not in rows or rows[r["category_id"]]["kind"] == "income"]


def _balance_before(con, day: str) -> float | None:
    """Остаток всех счетов перед этим днём; None — если выписки за то время нет."""
    last = {}
    for r in con.execute("SELECT id, balance FROM bank_tx WHERE balance IS NOT NULL AND date < ? "
                         "ORDER BY date, CAST(substr(id, instr(id, ';') + 1) AS INTEGER)", (day,)):
        last[r["id"].split(":")[0]] = r["balance"]
    return round(sum(last.values()), 2) if last else None


def months(ls: list[dict], incomes: list[dict], year: int, first: str, today: dt.date) -> list[dict]:
    """Месяцы года: расходы (жильё отдельно) и поступления. full — месяц прожит и есть в базе целиком."""
    out = []
    for n in range(1, 13):
        start = dt.date(year, n, 1)
        m, end = f"{year}-{n:02d}", analytics.month_end(start)
        if end.isoformat() < first or start > today:
            continue
        here = [x for x in ls if x["day"][:7] == m]
        housing = sum(x["v"] for x in here if x["gkey"] == "housing")
        out.append({"m": m, "spent": round(sum(x["v"] for x in here), 2), "housing": round(housing, 2),
                    "income": round(sum(x["amount"] for x in incomes if x["day"][:7] == m), 2),
                    "full": first <= f"{m}-03" and end < today})
    return out


def extremes(ms: list[dict], ls: list[dict], names: dict) -> dict:
    """Самый дорогой и самый спокойный месяц; у дорогого — группа, которая сильнее всего выше своего обычного месяца."""
    full = [m for m in ms if m["full"]]
    if len(full) < MIN_MONTHS:
        return {"high": None, "low": None}
    hi, lo = max(full, key=lambda m: m["spent"]), min(full, key=lambda m: m["spent"])
    by = defaultdict(Counter)
    for x in ls:
        by[x["group"]][x["day"][:7]] += x["v"]
    over = max(by, key=lambda g: by[g][hi["m"]] - st.median(by[g][m["m"]] for m in full))
    return {"high": {"m": hi["m"], "spent": hi["spent"], "why": names.get(over), "why_sum": round(by[over][hi["m"]], 2)},
            "low": {"m": lo["m"], "spent": lo["spent"]}}


def big_purchases(ls: list[dict], everything: list[dict], limit: int = 8) -> list[dict]:
    """Самые дорогие позиции года, кроме жилья. Возвращённое не показываем; одинаковые за день (три курса) — строкой.
    everything — за все годы: декабрьскую покупку могли вернуть в январе."""
    refunds = defaultdict(float)
    for x in everything:
        if x["refund_of"]:
            refunds[x["refund_of"]] -= x["v"]
    out = {}
    for x in sorted(ls, key=lambda x: -x["v"]):
        if x["v"] <= 0 or x["gkey"] in ("housing", "hold") or x["refund_of"]:
            continue
        back = refunds.get(x["pid"], 0)
        if back >= x["v"] - 1:  # вернули эту вещь (или всю покупку)
            refunds[x["pid"]] = back - x["v"]
            continue
        name = x["name"] or ""
        shop = x["merchant"] or ""
        name = name.removeprefix(shop).lstrip(": ") if name.startswith(shop + ":") else name
        name = "" if name in (shop, f"Оплата: {shop}") else name
        r = out.setdefault((x["day"], shop, name), {"day": x["day"], "shop": shop, "name": name, "cat": x["cat"], "sum": 0, "n": 0})
        r["sum"], r["n"] = round(r["sum"] + x["v"], 2), r["n"] + 1
    return sorted(out.values(), key=lambda r: -r["sum"])[:limit]


def shops(ls: list[dict], limit: int = 8) -> list[dict]:
    by = defaultdict(lambda: {"sum": 0.0, "ids": set()})
    for x in ls:
        if x["gkey"] in ("housing", "hold") or not x["merchant"] or x["merchant"] in categories.PLACEHOLDER_SHOPS:
            continue
        s = by[x["merchant"]]
        s["sum"] += x["v"]
        if not x["refund_of"] and x["v"] > 0:
            s["ids"].add(x["pid"])
    rows = [{"name": k, "sum": round(s["sum"], 2), "n": len(s["ids"])} for k, s in by.items() if s["ids"]]
    return sorted(rows, key=lambda r: -r["sum"])[:limit]


def _amount(name: str, qty: float, kg: bool) -> dict | None:
    """Сколько это всего: 10 × «Jogurt 150g» -> 1,5 кг. Фасовки в названии нет — None."""
    if kg:
        return {"n": round(qty, 1), "unit": "kg"}
    pu = prices.per_unit(name, 1000.0)
    return {"n": round(qty * 1000 / pu[0], 1), "unit": pu[1]} if pu and pu[0] else None


# Как нарисовать товар года: форма и цвет по категории и названию (название — после categories.normalize, без диакритики).
# Порядок важен: первое совпадение. Категория «» в правиле — любая.
SHAPES = [
    ("food.drinks", r"energy|monster|red ?bull|tiger|puszk|\bpusz|piw(o|a)\b", "can"), ("food.drinks", r"karton|\bkart\b", "carton"),
    ("food.drinks", r"", "bottle"),
    ("food.dairy", r"\bjaj", "egg"), ("food.dairy", r"mleko|\bmlek\b|kefir|maslank", "carton"), ("food.dairy", r"maslo|\bmargaryn", "box"),
    ("food.dairy", r"napoj|\bdrink|do picia|pitn|mullerm", "bottle"), ("food.dairy", r"", "cup"),
    ("food.cheese", r"serek|wiejsk|mascarp|ricott", "cup"),
    ("food.bread", r"chleb|\bchl\b|bagiet|tost|tortill", "loaf"), ("food.bread", r"", "bun"),
    ("food.pastry", r"strucla|babka|makowiec|brioche", "loaf"), ("food.pastry", r"", "bun"),
    ("food.produce", r"banan", "banana"), ("food.produce", r"ogork|cukini|marchew|baklaz|\bpor\b|pietruszk|szparag", "long"),
    ("food.produce", r"salat|rukol|szpinak|ziol|bazyli|koper|natka|kielk|\bmix\b", "box"), ("food.produce", r"", "round"),
    ("food.grocery", r"olej|oliw|ocet|\bsos|ketchup|syrop", "bottle"), ("food.grocery", r"fasol|kukur|groszek|pomidor|ciecierzyc|konserw|puszk|dzem|\bmiod\b|majonez|musztard", "can"),
    ("food.meat", r"tunczyk|sledz|sardyn|puszk", "can"),
    ("home.chem", r"plyn|\bzel\b|spray|domestos|\bcif\b", "bottle"), ("health", r"szampon|\bzel\b|plyn|balsam|syrop", "bottle"),
    ("vice.alcohol", r"piw|pusz", "can"), ("vice.alcohol", r"", "bottle"), ("", r"karma.*(puszk|mokra)", "can"),
]
TINTS = [  # цвет самого товара; «без цвета» — обычный для формы
    ("bottle", r"cola|pepsi|coke", "cola"), ("bottle can", r"pomarancz|fant|mirind|multiwit|marchw", "orange"),
    ("bottle can", r"cytryn|lemon|ananas|limonk", "lemon"), ("bottle can", r"jablk|jablecz|mie(t|c)|sprite|green", "green"),
    ("bottle can", r"pomidor|ketchup|wisn|truskaw|malin|porzecz|fasol|czerw", "red"), ("bottle", r"olej|oliw|\bpiw", "gold"),
    ("can", r"kukur|\bpiw|ananas", "gold"), ("can", r"groszek", "green"),
    ("cup carton", r"truskaw|\btrusk|malin|wisn|owoc", "red"), ("cup carton", r"czekol|kakao", "choco"), ("cup carton", r"banan|wanil", "lemon"),
    ("cup carton", r"brzoskw|morel|mango", "orange"), ("cup carton", r"borowk|jagod", "berry"), ("cup carton", r"pistacj", "green"),
    ("loaf bun", r"zytn|razow|ciemn|czekol|pelnoz", "dark"),
    ("round", r"pomidor|\bpomid|truskaw|malin|papryka czerw|rzodkiew|wisn|czeres|granat", "red"),
    ("round", r"pomarancz|mandaryn|klementyn|brzoskw|nektaryn|morel|\bkaki|dyni|papryka pomar", "orange"),
    ("round", r"cytryn|papryka zolt|melon|ananas", "lemon"), ("round", r"sliwk|borowk|jagod|winogr\w* (ciem|czar|czer|roz)|burak", "berry"),
    ("round", r"ziemn|\bcebul|kiwi|orzech", "potato"), ("round", r"pieczark|czosnek|kalafior", "white"), ("round", r"limonk|kapust|brokul|awokad|winogr|arbuz|grusz", "green"),
    ("round", r"jabl.* (ziel|granny)", "green"), ("long", r"marchew", "orange"), ("long", r"baklaz", "berry"), ("long", r"pietruszk|\bpor\b", "white"),
    ("box", r"czekol|\bczek|milka|kakao|\bkaw(a|y)\b|kawow|cappucc", "choco"), ("box", r"salat|rukol|szpinak|ziol|bazyli|koper|natka|\bherbat(a|k|y)", "green"),
    ("box", r"\bser\b|gouda|edam|cheddar|makar|maslo|chips|\blay|chrupk|spaghetti|penne", "lemon"), ("box", r"\bszynk|parow|kielbas|salami|boczek|kabanos|\bmies(?!z)|kurcz|wolow|wieprz|schab", "meat"),
]


def figure(name: str, ckey: str) -> dict:
    """Форма упаковки и цвет для карточки «Товар года»; незнакомое — коробочка."""
    s = categories.normalize(name)
    ckey = ckey or categories.keyword_category(name) or ""
    shape = next((f for c, rx, f in SHAPES if (not c or (ckey + ".").startswith(c + ".")) and re.search(rx, s)), "box")
    return {"shape": shape, "tint": next((t for f, rx, t in TINTS if shape in f.split() and re.search(rx, s)), None)}


def basket(ls: list[dict], limit: int = 10) -> list[dict]:
    """Чего куплено больше всего: штучное — по числу штук, весовое — по числу чеков (килограммы со штуками не сравнить).
    Без залога за тару. n — в скольких чеках, qty — сколько всего."""
    by = defaultdict(lambda: {"ids": set(), "qty": 0.0, "sum": 0.0, "names": Counter(), "kg": False, "ckey": ""})
    for x in ls:
        if x["source"] not in STORE_SOURCES or x["v"] <= 0 or x["ckey"] == "other.deposit" or not x["name"]:
            continue
        b = by[categories.normalize(x["name"])]
        q = x["qty"] or 1
        b["ids"].add(x["pid"])
        b["qty"] += q
        b["sum"] += x["v"]
        b["names"][x["name"]] += 1
        b["ckey"] = x["ckey"]
        b["kg"] |= abs(q - round(q)) > 1e-6
    rows = [{"name": b["names"].most_common(1)[0][0], "n": len(b["ids"]), "qty": round(b["qty"], 2), "kg": b["kg"], "ckey": b["ckey"],
             "sum": round(b["sum"], 2), "total": _amount(b["names"].most_common(1)[0][0], b["qty"], b["kg"])}
            for b in by.values() if len(b["ids"]) > 1]
    rows = sorted(rows, key=lambda r: (-(r["n"] if r["kg"] else r["qty"]), -r["sum"]))[:limit]
    return [r | figure(r["name"], r["ckey"]) for r in rows]


def savings(ls: list[dict], names: dict, limit: int = 3) -> dict:
    """Где можно сэкономить. cut — необязательные траты, самые крупные. promo — переплата против своей же хорошей цены:
    самой низкой, по которой товар куплен хотя бы в два разных дня (разовая уценка — не ориентир); usual — цена, по которой
    покупал чаще всего. Овощи и фрукты не в счёт: их цена меняется по сезону, а не по акциям."""
    cut = defaultdict(float)
    by = defaultdict(list)
    for x in ls:
        if x["ckey"] in OPTIONAL:
            cut[x["cat"]] += x["v"]
        if x["source"] in STORE_SOURCES and x["v"] > 0 and x["name"] and not x["ckey"].startswith(("food.produce", "other.deposit")):
            by[(x["merchant"], categories.normalize(x["name"]))].append(x)
    promo = []
    for (shop, _), xs in by.items():
        seen = defaultdict(set)
        for x in xs:
            seen[round(x["v"] / (x["qty"] or 1), 2)].add(x["day"])
        twice = [p for p, d in seen.items() if len(d) >= 2]
        if len({x["day"] for x in xs}) < 4 or not twice:
            continue
        best, usual = min(twice), max(seen, key=lambda p: (len(seen[p]), p))
        over = sum(max(0.0, x["v"] - best * (x["qty"] or 1)) for x in xs)
        if over >= 1:
            promo.append({"name": xs[-1]["name"], "shop": shop, "best": best, "usual": usual, "over": round(over, 2)})
    promo.sort(key=lambda r: -r["over"])
    cuts = [{"id": k, "name": names.get(k), "sum": round(v, 2)} for k, v in sorted(cut.items(), key=lambda kv: -kv[1]) if v >= 100]
    return {"cut": cuts[:limit], "promo": [p for p in promo if p["usual"] > p["best"] * 1.05][:limit],
            "promo_total": round(sum(p["over"] for p in promo), 2)}


def price_moves(con, year: int, limit: int = 5) -> dict:
    """Как за год изменились регулярные цены того, что покупал часто: первые покупки года против последних.
    Сомнительные изменения (похоже на акцию) не показываем; сезонные овощи и фрукты в среднее не идут."""
    items, w, acc = [], 0.0, 0.0
    for store in prices.STORES.values():
        for rs in prices.rows(con, store).values():
            rs = [r for r in rs if r["date"].startswith(str(year))]
            ch = prices.change(rs)
            if not ch or not ch["sure"]:
                continue
            season, weight = any(r["season"] for r in rs[-3:]), sum(r["paid"] for r in rs)
            items.append({"name": rs[-1]["name"], "store": store, "season": season,
                          **{k: ch[k] for k in ("p0", "p1", "pct", "unit", "from", "to")}})
            if not season:
                w += weight
                acc += weight * ch["pct"]
    items.sort(key=lambda x: -x["pct"])
    return {"avg": round(acc / w, 1) if w else None, "n": sum(not x["season"] for x in items),
            "up": [x for x in items if x["pct"] >= 1][:limit], "down": [x for x in reversed(items) if x["pct"] <= -1][:limit]}


def days(ls: list[dict], start: str, end: str) -> dict:
    """Траты по дням без жилья (аренда заслонила бы всё остальное), дни без трат и самая длинная их серия."""
    by, bought = defaultdict(float), set()
    for x in ls:
        if x["gkey"] in ("housing", "hold"):
            continue
        by[x["day"]] += x["v"]
        if x["v"] > 0 and not x["refund_of"]:
            bought.add(x["day"])
    run, best, free, d = [], [], 0, dt.date.fromisoformat(start)
    while d.isoformat() <= end:
        if d.isoformat() in bought:
            run = []
        else:
            free += 1
            run = run + [d.isoformat()]
            best = run if len(run) > len(best) else best
        d += dt.timedelta(days=1)
    top = max(by, key=by.get) if by else None
    return {"from": start, "to": end, "by": {k: round(v, 2) for k, v in sorted(by.items()) if abs(v) >= 0.005}, "free": free,
            "streak": {"n": len(best), "from": best[0], "to": best[-1]} if best else None,
            "top": {"day": top, "sum": round(by[top], 2)} if top and by[top] > 0 else None}


def habits(ls: list[dict]) -> dict | None:
    """Походы в магазин по чекам: сколько, любимый день недели (0 — понедельник) и час, самый большой чек."""
    checks = {}
    for x in ls:
        if x["source"] in STORE_SOURCES and not x["refund_of"]:
            c = checks.setdefault(x["pid"], {"date": x["date"], "shop": x["merchant"], "sum": 0.0})
            c["sum"] += x["v"]
    checks = [c for c in checks.values() if c["sum"] > 0]
    if len(checks) < 5:
        return None
    wd = Counter(dt.date.fromisoformat(c["date"][:10]).weekday() for c in checks)
    hours = Counter(int(c["date"][11:13]) for c in checks if len(c["date"]) >= 16)
    big = max(checks, key=lambda c: c["sum"])
    (w, wn), (h, hn) = wd.most_common(1)[0], (hours.most_common(1) or [(None, 0)])[0]
    return {"checks": len(checks), "weekday": w, "weekday_n": wn, "hour": h, "hour_n": hn,
            "hours": [hours.get(i, 0) for i in range(24)],
            "avg": round(sum(c["sum"] for c in checks) / len(checks), 2),
            "biggest": {"day": big["date"][:10], "shop": big["shop"], "sum": round(big["sum"], 2)}}


def report(year: int | None = None, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    con = connect()
    everything, incomes = lines(con), _incomes(con)
    everything = [x for x in everything if x["day"] <= today.isoformat()]
    years = sorted({int(x["day"][:4]) for x in everything})
    if not years:
        return {"years": [], "year": None}
    if year not in years:  # в январе итоги — ещё за прошлый год: в новом пока нечего подводить
        year = years[-1] if len(years) == 1 or years[-1] != today.year or today.month > 1 else years[-2]
    first = everything[0]["day"]
    ls = [x for x in everything if x["day"][:4] == str(year)]
    inc = [x for x in incomes if x["day"][:4] == str(year) and x["day"] <= today.isoformat()]
    current = year == today.year
    start = max(first, f"{year}-01-01")
    end = ls[-1]["day"] if current else f"{year}-12-31"

    names = {r["id"]: r["name"] for r in con.execute("SELECT id, name FROM categories")}
    ms = months(ls, inc, year, first, today)
    full = [m for m in ms if m["full"]]
    # прошлый год — до того же дня, что и этот (у закончившегося — целиком)
    prev = None
    if first <= f"{year - 1}-{FULL_FROM}":
        cut = f"{year - 1}{end[4:]}"
        prev = [x for x in everything if x["day"][:4] == str(year - 1) and x["day"] <= cut]
    group = lambda xs: {g: sum(x["v"] for x in xs if x["group"] == g) for g in {x["group"] for x in xs}}  # noqa: E731
    now, before = group(ls), group(prev or [])
    groups = [{"id": g, "name": names.get(g) or "без категории", "sum": round(now.get(g, 0), 2),
               "prev": round(before.get(g, 0), 2) if prev is not None else None} for g in set(now) | set(before)]
    groups = sorted((g for g in groups if abs(g["sum"]) >= 0.5 or abs(g["prev"] or 0) >= 0.5), key=lambda g: -g["sum"])

    by_income = Counter()
    for x in inc:
        by_income[x["name"] or "без категории"] += x["amount"]
    bank = analytics.bank_now(con) if current else None
    return {
        "years": years, "year": year, "current": current, "first": first, "from": start, "to": end, "partial": start > f"{year}-{FULL_FROM}",
        "bank_to": get_meta(con, "bank_last_date") if current else None,
        "spent": round(sum(x["v"] for x in ls), 2), "prev_spent": round(sum(x["v"] for x in prev), 2) if prev is not None else None,
        "month_avg": round(sum(m["spent"] for m in full) / len(full), 2) if full else None,
        "income": round(sum(x["amount"] for x in inc), 2),
        "incomes": [{"name": k, "sum": round(v, 2)} for k, v in by_income.most_common()],
        "discount": round(sum(x["discount"] for x in ls if x["discount"] > 0), 2),
        "balance": {"start": _balance_before(con, f"{year}-01-01"),
                    "end": bank["amount"] if bank else _balance_before(con, f"{year + 1}-01-01"),
                    "date": bank["date"] if bank else None},
        "months": ms, **extremes(ms, ls, names), "groups": groups, "big": big_purchases(ls, everything), "shops": shops(ls),
        "basket": basket(ls), "prices": price_moves(con, year), "days": days(ls, start, end), "habits": habits(ls),
        "savings": savings(ls, names), "count": len({x["pid"] for x in ls if x["v"] > 0 and not x["refund_of"] and x["pid"] != "hold"}),
    }
