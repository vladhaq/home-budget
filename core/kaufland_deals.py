"""Газетки Kaufland: те же источники и форма данных, что у газеток Lidl (lidl-deals/lidl.py), — для вкладки «Kaufland»
на странице «Скидки».

Список текущих газеток — со страницы sklep.kaufland.pl/gazeta-reklamowa.html (идентификаторы вида
PL_pl_KDZ_1060_PL40-LFT), сами газетки — через тот же сервис Schwarz, что у Lidl (endpoints.leaflets.schwarz),
текст — из PDF. Разметка у Kaufland другая: описание товара отдельным блоком («HERBAPOL / Syrop / 420 ml butelka /
(=1 l 11,88)»), цены — блоками рядом («4,99», «cena przed obniżką 5,99», «cena bez karty 13,29»). Цену ищем рядом
с описанием и сверяем с ценой за кг/л из описания: если не сходится — считаем по ней (≈).
"""
import datetime as dt
import re

import requests

from core.common import DATA
from core.deals import mod as lidl_mod

KDATA = DATA / "kaufland_deals"
INDEX = KDATA / "index.json"
HISTORY = KDATA / "price_history.json"
WATCH = KDATA / "постоянные_позиции.txt"  # свой список Kaufland (у Lidl — lidl-deals/постоянные_позиции.txt)
LIST_URL = "https://sklep.kaufland.pl/gazeta-reklamowa.html"
PAGE_URL = "https://leaflets.kaufland.com/pl-PL/{slug}/ar/{page}"
STORE = "Kaufland"
VER = 3  # формат индекса: 2 — блоки PDF разрезаны по колонкам, 3 — со шрифтами строк (старые газетки перечитываются)

PRICE_RE = re.compile(r"^\d{1,4},\d{2}\s?\*?$")  # «3,29*», «3,29 *»
SIZE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s?(?:[x×]\s?(\d+(?:[.,]\d+)?)\s?)?(kg|g|ml|l|szt|sztuk|opak)\b", re.I)
UNITP_RE = re.compile(r"\((?:z\s?kartą\s?|przy\s\d\s\w+\.?\s)?=\s?(\d+)\s?(g|kg|ml|l)\s+(\d+,\d{2})", re.I)  # «(=100 ml \n4,08–4,45)»
# фасовки «285/340 g», «300–75 ml/10 g», «2 x 185/2 x 20/20 ml», «20 x 2/1,8 g» и цены за кг/л к ним «2,94/3,78»
SIZE_NUM = r"(?:\d+\s?[x×]\s?)?\d+(?:,\d+)?"
SIZES_RE = re.compile(rf"({SIZE_NUM}(?:\s?[/–-]\s?{SIZE_NUM})*)\s?(kg|g|ml|l)\b", re.I)
UNITPS_RE = re.compile(r"(\d+)\s?(g|kg|ml|l)\s+(\d+,\d{2}(?:\s*[/–-]\s*\d+,\d{2})*)", re.I)
PACK_WORDS = r"(?:butelka|puszka|słoik|opakowanie|opak\.|torebka|kubek|karton|tacka|sztuka|szt\.|pęczek|luzem|paczka|wiadro|tuba)"
NOT_PRODUCT = ("uwaga!", "oferta ważna", "sprzedaż alkoholu", "zawiera", "zdjęcia poglądowe", "nie łączymy", "cena wyłącznie",
               "najniższa cena", "cena regularna", "cena przed", "cena bez karty", "przy zakupie", "limit", "teraz zapłacisz",
               "potwierdzone", "złotym laurem", "partner tygodnia", "aplikacj", "kaufland card", "regulamin", "cena do ")


def L():
    return lidl_mod()


def load_json(path, default):
    return L().load_json(path, default)


# ---------------------------------------------------------------- постоянные позиции Kaufland

def ensure_watch():
    """При первом запуске — копия списка Lidl, дальше списки живут отдельно."""
    if not WATCH.exists():
        KDATA.mkdir(parents=True, exist_ok=True)
        start = L().watchlist()
        WATCH.write_text("# Постоянные позиции Kaufland — по одной на строку (товар по-польски, диакритику можно не ставить)\n"
                         + "".join(q + "\n" for q in start), encoding="utf-8")


def watchlist() -> list[str]:
    ensure_watch()
    return [ln.strip() for ln in WATCH.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def add_position(q: str):
    fold = L().fold
    if q and fold(q) not in {fold(i) for i in watchlist()}:
        text = WATCH.read_text(encoding="utf-8")
        WATCH.write_text(text + ("" if text.endswith("\n") else "\n") + q + "\n", encoding="utf-8")


def remove_position(q: str):
    fold = L().fold
    ensure_watch()
    keep = [ln for ln in WATCH.read_text(encoding="utf-8").splitlines() if ln.lstrip().startswith("#") or fold(ln.strip()) != fold(q)]
    WATCH.write_text("\n".join(keep) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- загрузка

def flyer_ids() -> list[str]:
    html = requests.get(LIST_URL, headers=L().UA, timeout=30).text
    return sorted(set(re.findall(r"PL_pl_[A-Za-z0-9_\-]+", html)))


def update(verbose=True) -> dict:
    M = L()
    index = load_json(INDEX, {"flyers": {}})
    old, fresh = index["flyers"], {}
    for slug in flyer_ids():
        try:
            f = requests.get(M.FLYER_API, params={"flyer_identifier": slug, "region_id": 0, "region_code": 0},
                             headers=M.UA, timeout=30).json()["flyer"]
        except Exception as e:  # noqa: BLE001
            print(f"  ! {slug}: {e}")
            continue
        end = dt.date.fromisoformat(f.get("offerEndDate") or f["endDate"])
        if end < M.today():
            continue
        # тот же номер газетки, но PDF заменили (исправили цену) — другой размер файла: скачиваем заново;
        # индекс старого формата (VER) — тоже
        if slug in old and old[slug]["id"] == f["id"] and old[slug].get("size") == f.get("fileSize") \
                and old[slug].get("v") == VER:
            fresh[slug] = old[slug]
            continue
        if verbose:
            print(f"  скачиваю: {f['name']} ({slug})")
        try:
            pages = M.extract_pdf(f["pdfUrl"], split_columns=True)
        except Exception as e:  # noqa: BLE001
            print(f"  ! не удалось скачать PDF {slug}: {e}")
            continue
        fresh[slug] = {"id": f["id"], "size": f.get("fileSize"), "v": VER, "name": f["name"],
                       "start": f.get("offerStartDate") or f["startDate"],
                       "end": f.get("offerEndDate") or f["endDate"], "pages": pages, "products": []}
        record_history(slug, fresh[slug])
    for slug, f in fresh.items():  # и у прежних газеток: разбор мог поменяться вместе с кодом
        f["check"] = flyer_check(f, slug)
    index = {"updated": dt.datetime.now(M.TZ).isoformat(timespec="minutes"), "flyers": fresh}
    M.save_json(INDEX, index)
    if verbose:
        print(f"Газеток Kaufland в индексе: {len(fresh)}")
    return index


# ---------------------------------------------------------------- разбор карточки

def is_product_block(b) -> bool:
    """Описание товара: 2–9 строк, начинается с названия (марка ЗАГЛАВНЫМИ или «Polska marchew»),
    есть фасовка («420 ml butelka», «1 kg», «4 x 0,5 l») или цена за кг/л. Сноска «* cena przed obniżką» последней
    строкой описания (Truskawki, Philadelphia) — не повод считать его сноской."""
    text = re.sub(r"\n\s*\*+\s[^\n]*(?:cena|obniżką)[\s\S]*$", "", b[4])
    low = text.lower()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not 2 <= len(lines) <= 12 or len(text) > 300 or any(w in low for w in NOT_PRODUCT):  # GARAGE: 10 строк вкусов
        return False
    first = lines[0]
    if PRICE_RE.match(first) or re.match(r"^[-(\d]", first) or not first[0].isupper():
        return False
    has_size = SIZE_RE.search(low) or re.search(PACK_WORDS, low)
    # три буквы в названии, не подряд: «M&M’S»
    return bool(has_size and len(re.findall(r"[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż]", first)) >= 3)


def is_group(b) -> bool:
    """Групповая акция без фасовки и цены: «WSZYSTKIE PIERNIKI PAKOWANE», «WSZYSTKIE CZEKOLADY MARKI HEIDI».
    Своих плашек («KUP 2+1», «DRUGI TAŃSZY 60%») у неё нет — без неё они доставались соседнему товару."""
    return b[4].lstrip().lower().startswith("wszystkie") and len(b[4]) < 120


def group_title(text: str) -> str:
    t = " ".join(ln.strip() for ln in text.splitlines() if ln.strip()).lower()
    t = re.sub(r"(marki )(.+)$", lambda m: m.group(1) + m.group(2).title(), t)
    return t[:1].upper() + t[1:]


def title_of(text: str) -> str:
    out = []
    for ln in (x.strip() for x in text.splitlines() if x.strip()):
        low = ln.lower()
        if not out and low in ("tylko", "z kartą", "tylko z kartą", "hit"):  # плашка «TYLKO Z KARTĄ», «HIT» в блоке описания
            continue
        if out and (SIZE_RE.search(low) or low.startswith(("(", "różne", "rozne", "marki"))):
            break
        out.append(ln)
        if len(out) == 3:
            break
    return " ".join(out)


def size_amount(text: str):
    """«420 ml» -> (0.42, 'l'); «4 x 0,5 l» -> (2.0, 'l'); «500 g» -> (0.5, 'kg'); «10 szt» -> (10, 'szt')."""
    for m in SIZE_RE.finditer(text.lower()):
        a, b, u = m.group(1), m.group(2), m.group(3).lower()
        v = float(a.replace(",", ".")) * (float(b.replace(",", ".")) if b else 1)
        if u in ("g", "ml"):
            return v / 1000, "kg" if u == "g" else "l"
        if u in ("kg", "l"):
            return v, u
        return v, "szt"
    return None


def unit_price(text: str):
    """«(=1 l 11,88)», «(=100 g 0,76/0,81)», «(z kartą =1 l 5,58)» -> (цена за 1 кг/л, 'kg'|'l')."""
    m = UNITP_RE.search(text)
    if not m:
        return None
    base, u, p = float(m.group(1)), m.group(2).lower(), float(m.group(3).replace(",", "."))
    if u in ("g", "ml"):
        return round(p * 1000 / base, 2), "kg" if u == "g" else "l"
    return round(p / base, 2), u


def expected_prices(text: str) -> tuple[list[float], list[float]]:
    """Цены, которые сходятся с ценой за кг/л из описания. Фасовок бывает несколько: «300/245 g (=100 g 3,00/3,67)» —
    пары по порядку; «285/340 g (=100 g 1,40)» — масса без заливки и с ней; «150 g + 25 g (=1 kg 14,80)» — сумма;
    «4 x 0,5 l (=1 l 5,98)» — и вся упаковка, и одна банка. -> (за фасовку, за штуку из упаковки «N x»)."""
    m = re.search(r"\((?:z\s?kartą\s?|przy\s\d\s\w+\.?\s)?=", text, re.I)  # «(przy 2 opak. =1 kg 14,51)»
    if not m:
        return [], []
    end = text.find(")", m.end())
    per = {}  # 'kg' | 'l' -> цены за 1 кг/л по порядку
    for base, u, ps in UNITPS_RE.findall(text[m.end():end if end > 0 else None]):
        k = 1000 / float(base) if u.lower() in ("g", "ml") else 1 / float(base)
        per.setdefault("kg" if u.lower() in ("g", "kg") else "l", []).extend(
            float(p.replace(",", ".")) * k for p in re.split(r"\s*[/–-]\s*", ps))
    groups = {}  # 'kg' | 'l' -> фасовки по группам: [[(вся фасовка, одна штука или None), …], …]
    for nums, u in SIZES_RE.findall(text[:m.start()]):
        k = 0.001 if u.lower() in ("g", "ml") else 1
        group = []
        for s in re.split(r"\s?[/–-]\s?", nums):
            n, _, v = s.rpartition("x") if "x" in s else s.rpartition("×")
            one = float(v.strip().replace(",", ".")) * k
            group.append((one * float(n.strip()), one) if n.strip() else (one, None))
        groups.setdefault("kg" if u.lower() in ("g", "kg") else "l", []).append(group)
    # фасовка — первая группа; следующие — повтор («4 x 0,5 l / 2 l») или описание соседа, склеенное PDF-ом
    # («Ser Radamer 100 g / Chleb wiejski 500 g (=100 g 0,80)» — цена за кг хлеба); «150 g + 25 g» — сумма
    plus = re.search(r"\d\s?(?:g|ml)\s?\+\s?\d", text[:m.start()])
    sizes = {u: gs[0] + ([(sum(g[0][0] for g in gs), None)] if plus else []) for u, gs in groups.items()}
    exps, eachs = [], []
    for u, ps in per.items():
        ss = sizes.get(u, [])
        pairs = list(zip(ss, ps)) if len(ss) == len(ps) else [(s, p) for s in ss for p in ps]
        exps += [s * p for (s, _), p in pairs if s]
        eachs += [one * p for (_, one), p in pairs if one]
    return exps, eachs


BIG_SPACED = re.compile(r"^(\d{1,3}) (\d{2})$")
BIG_GLUED = re.compile(r"^(\d{1,3})(\d{2})$")
BIG_COMMA = re.compile(r"^(\d{1,3}),(\d{2})$")
UNIT_WORDS = {"g", "kg", "ml", "l", "szt", "szt."}
BUNDLE_RE = re.compile(r"gratis|drugi|tańsz|przy zakupie \d|\d\s*\+\s*\d")
CARD_LABEL = re.compile(r"tylko\s+z\s+kartą")
COUPON_RE = re.compile(r"^\d+ za \d{1,4},\d{2} zł$|^cena standardowa|^\d{1,2} gr$")
XTRA_RE = re.compile(r"(?:^|\n)\s*0,01\s*\n\s*-\s?(\d+)\s*$")  # купон Xtra: товар за 0,01 zł за 500 баллов


# Крупная цена акции набрана своим шрифтом: «59 / 5990 / 90» — целая часть, вся цена и копейки (мельче) — всё
# Kaufland-Heavy; «было», цены за кг, баллы купона — другими. Тем же шрифтом бывают «1 / litr», «720 / ml», «HIT»
PRICE_FONT = "Kaufland-Heavy"
_FONT = {}


def lines_of(b) -> tuple[list[str], list | None]:
    """Непустые строки блока (как b[4].splitlines()) и шрифт каждой; шрифтов нет (старый индекс, тесты) — None."""
    st = L().styles_of(b)
    if not st:
        return [ln.strip() for ln in b[4].splitlines() if ln.strip()], None
    rows = [(sub.strip(), s) for part, s in zip(b[4].split("\n"), st) for sub in part.splitlines() if sub.strip()]
    return [r[0] for r in rows], [r[1] for r in rows]


def by_font(page: dict) -> bool:
    """Крупные цены страницы набраны шрифтом цены — тогда крупная цена только этим шрифтом. Иначе (индекс старого
    формата, страница другого шаблона, магазин сменил шрифт) — по виду строк, как раньше."""
    hit = _FONT.get(id(page))
    if hit and hit[0] is page:
        return hit[1]
    flag = False
    for b in page["blocks"]:
        lines, st = lines_of(b)
        if st and any(s[0] == PRICE_FONT for s in st) and big_prices(lines, st)[0]:
            flag = True
            break
    if len(_FONT) > 400:
        _FONT.clear()
    _FONT[id(page)] = (page, flag)
    return flag


def big_of(b, strict: bool) -> list[float]:
    """Крупные цены блока; strict — только набранные шрифтом цены."""
    lines, st = lines_of(b)
    return big_prices(lines, st if strict else None)[0]


def big_prices(lines: list[str], styles: list | None = None) -> tuple[list[float], set[int]]:
    """Крупная цена акции. В PDF она без запятой: «599» (5,99), «29 99», «tylko / 349 / 49», «14 / 1499 / 99»
    (целая часть и копейки повторены отдельными строками), реже с запятой — «12 / 12,99 / 99».
    «825 / g» — вес на банке, не цена. styles — шрифты строк: тогда цена только из строк шрифтом цены.
    -> (цены, номера занятых ими строк)."""
    clean = [re.sub(r"[\s*]+$", "", ln) for ln in lines]
    out, used = [], set()
    for k, ln in enumerate(clean):
        prev = clean[k - 1] if k else ""
        nxt = clean[k + 1].lower() if k + 1 < len(clean) else ""
        if BIG_GLUED.match(nxt) and nxt.startswith(ln) and len(nxt) == len(ln) + 2:
            continue  # «129 / 12990 / 90» — целая часть строкой перед склеенной ценой, а не цена 1,29
        m = BIG_SPACED.match(ln) or (BIG_GLUED.match(ln) if nxt not in UNIT_WORDS else None)
        if not m and (m := BIG_COMMA.match(ln)) and not (prev == m.group(1) or nxt == m.group(2)):
            m = None
        if m and styles and styles[k][0] != PRICE_FONT:
            m = None
        if m:
            out.append(float(f"{m.group(1)}.{m.group(2)}"))
            used.add(k)
    return out, used


def price_info(b, strict: bool = False) -> dict:
    """Блок рядом с товаром: крупная цена акции, мелкие цены (старая, без карты, за кг), скидка.
    strict — на странице крупные цены набраны шрифтом цены (by_font): крупная — только им."""
    text, low = b[4], b[4].lower()
    lines, st = lines_of(b)
    big, used = big_prices(lines, st if strict else None)
    info = {"prices": [], "big": big, "text": low, "star": []}  # star — «3,29 *»: сноска «* cena przed obniżką / bez karty»
    for k, ln in enumerate(lines):
        if k in used:
            continue
        prev = lines[k - 1].lower() if k else ""
        if PRICE_RE.match(ln):
            v = float(ln.rstrip("* ").replace(",", "."))
            if ln.endswith("*"):
                info["star"].append(v)
            label = prev + " " + low[:0]
            if any(w in prev for w in ("przed", "obniżką", "regularna", "30 dni", "bez karty", "karty")):
                if "bez karty" in prev or "karty" in prev:
                    info["nocard"] = v
                else:
                    info["old"] = v
            else:
                info["prices"].append((v, (b[3] - b[1]) / len(lines)))
        elif m := re.fullmatch(r"\d+ za (\d{1,4},\d{2}) zł|(\d{1,2}) gr", ln.lower()):
            info["big"].append(float(m.group(1).replace(",", ".")) if m.group(1) else int(m.group(2)) / 100)
        elif m := re.search(r"(?:bez karty|przed obniżką|regularna|standardowa)\D{0,30}?(\d{1,4},\d{2})", ln.lower()):
            v = float(m.group(1).replace(",", "."))
            info["nocard" if "karty" in ln.lower() else "old"] = v
    if any(w in low for w in ("przed obniżką", "najniższa cena", "cena regularna")) and "old" not in info:
        # не цена за кг: «(=1 kg 12,45) / * cena przed obniżką» — сноска к «3,29 *» на ценнике, а не к ней
        rest = re.sub(r"\(\s?=[^)]*\)", " ", " ".join(ln for k, ln in enumerate(lines) if k not in used))
        nums = re.findall(r"(\d{1,4},\d{2})", rest)
        if nums:
            info["old"] = float(nums[-1].replace(",", "."))
    if m := re.search(r"-\s?(\d{1,2})\s?%|(\d{1,2})\s?%\s*\n?\s*taniej", low):
        info["discount"] = int(m.group(1) or m.group(2))
    return info


def near(a, b) -> float:
    return L().gap(a, b)


_OWN = {}


def cost(b, owner) -> float:
    """Насколько блок с ценой или плашкой похож на «свой» для описания товара (меньше — вероятнее). У Kaufland
    ценник стоит справа от описания или под ним: описание правее ценника — чужое («−21%» сухарей не у вафель справа).
    Плашка «KUP 2+1», «DRUGI TAŃSZY 60%» стоит над своей панелью: описание выше неё — чужое (Toffifee над «2+1»
    закусок Przysnacki)."""
    d = near(b, owner)
    low = b[4].lower()
    if BUNDLE_RE.search(low) or CARD_LABEL.fullmatch(low.strip()):  # «TYLKO Z KARTĄ» — над своей плашкой
        # или описание вплотную справа от плашки, на её высоте (Kiwi у «KUP 1+1», а не грибы под ними)
        beside = d < 25 and owner[0] >= b[2] - 5 and owner[1] >= b[1]
        return d if owner[1] >= b[3] - 8 or beside else d + 150
    # описание ниже ценника — обычно следующий товар в колонке (цена масла — не у Ben & Jerry’s под ним); ценник
    # соседа сверху бывает задевает его верх на пару точек («29 99» Mgiełka Yope над Mydło, «−36%» Pantene)
    return d + (150 if owner[0] > b[2] - 5 else 0) + (60 if owner[1] > b[3] - 5 else 0)


def owners(page: dict) -> dict:
    """Каждый блок с ценой — одному описанию товара или групповой акции (иначе одна цена достаётся двум соседям).
    Кэш — по самой странице (тот же объект), а не по номеру: газетку перечитали из файла — считаем заново."""
    hit = _OWN.get(id(page))
    if hit and hit[0] is page:
        return hit[1]
    prods = [b for b in page["blocks"] if is_product_block(b) or is_group(b)]
    out = {id(p): [] for p in prods}
    strict = by_font(page)
    for b in page["blocks"]:
        if b in prods or not prods or len(b[4]) > 200:
            continue
        low = b[4].lower()
        if not (re.search(r"\d,\d{2}|%|z kartą|gratis|taniej|tańszy|limit|drugi|supercena|kupon|przed\s+obniżką", low)
                or re.fullmatch(r"\d{1,2} gr", low.strip())  # «50 gr» — цена купона
                or big_of(b, strict)):
            continue
        # у групповой акции с «−30%» в самой плашке («WSZYSTKIE ŚLEDZIE -30%») общей цены нет: ценник над ней — соседа
        close = [(cost(b, p), p) for p in prods if near(b, p) < 140
                 and not (is_group(p) and "%" in p[4] and big_of(b, strict))]
        if close:
            owner = min(close, key=lambda x: x[0])[1]
            out[id(owner)].append((near(b, owner), b))
            # блок шире двух колонок склеен PDF-ом из ценников соседей («1 puszka w 4-paku tylko / 379» трёх сортов
            # пива): его крупная цена — кандидат и для соседей рядом, каждый возьмёт сходящуюся со своей ценой за литр
            if b[2] - b[0] > 150 and big_of(b, strict):
                for p in prods:
                    if p is not owner and near(b, p) < 60:
                        out[id(p)].append((near(b, p), b, "shared"))
    def owner_of(b):
        return next((p for p in prods if any(x[1] is b for x in out[id(p)] if len(x) == 2)), None)

    def move(b, new):
        for p in prods:
            out[id(p)] = [x for x in out[id(p)] if x[1] is not b]
        out[id(new)].append((near(b, new), b))
    # купон Xtra «0,01 / −500» — в одной стопке с крупной ценой своего товара, над ней или под ней (а не у описания
    # соседа слева: Fortuna, а не Jurajska); бывает склеен PDF-ом с «было» соседа справа («2,99 / 0,01 / −350»)
    for c in page["blocks"]:
        if not XTRA_RE.search(c[4]):
            continue
        stack = [(min(abs(b[1] - c[3]), abs(c[1] - b[3])), b) for b in page["blocks"]
                 if b is not c and min(b[2], c[2]) - max(b[0], c[0]) > 0.6 * (b[2] - b[0])
                 and (b[3] <= c[1] + 5 or b[1] >= c[3] - 5)
                 and big_of(b, strict)]
        stack = [(g, b) for g, b in stack if g < 70 and owner_of(b)]
        if stack:
            move(c, owner_of(min(stack, key=lambda x: x[0])[1]))
            continue
        # ценника в стопке нет — купон прямо под описанием своего товара (E. Wedel, а не Lisner слева)
        tops = [(c[1] - p[3], p) for p in prods if p[3] <= c[1] + 5 and c[1] - p[3] < 40
                and min(p[2], c[2]) - max(p[0], c[0]) > 0.6 * (c[2] - c[0])]
        if tops:
            move(c, min(tops, key=lambda x: x[0])[1])
    # купон в приложении: цена «1 za 16,99 zł» («50 gr») и «Cena standardowa art. 19,99 zł» — над описанием своего
    # товара (Nektarynki), а не под описанием соседа сверху (Jeżyny)
    for c in page["blocks"]:
        if owner_of(c) is None or not COUPON_RE.search(c[4].strip().lower()):
            continue
        tops = [(p[1] - c[3], p) for p in prods if -5 <= p[1] - c[3] < 60
                and min(p[2], c[2]) - max(p[0], c[0]) > 0.5 * min(p[2] - p[0], c[2] - c[0])]
        if tops:
            move(c, min(tops, key=lambda x: x[0])[1])
    # «TYLKO Z KARTĄ» — шапка того, что прямо под ней: ценника «−39%», купона Xtra «0,01 / −500», групповой акции
    for lab in page["blocks"]:
        if not CARD_LABEL.fullmatch(lab[4].strip().lower()):
            continue
        below = [o for o in page["blocks"] if o is not lab and -3 <= o[1] - lab[3] <= 25
                 and min(o[2], lab[2]) - max(o[0], lab[0]) > 5]
        box = min(below, key=lambda o: o[1] - lab[3]) if below else None
        new = box if box is not None and id(box) in out else owner_of(box) if box is not None else None
        if new is not None:
            move(lab, new)
    if len(_OWN) > 400:
        _OWN.clear()
    _OWN[id(page)] = (page, out)
    return out


def build_deal(flyer: dict, slug: str, pno: int, page: dict, hit: list) -> dict:
    M = L()
    group = is_group(hit)
    own = owners(page).get(id(hit), [])
    strict = by_font(page)
    infos = [(x[0], x[1], price_info(x[1], strict)) for x in sorted(own, key=lambda x: x[0]) if len(x) == 2]
    shared = [(x[0], x[1], price_info(x[1], strict)) for x in own if len(x) == 3]  # только ради цены, без условий
    low_all = " ".join(i["text"] for _, _, i in infos)
    flat = re.sub(r"\s+", " ", low_all)
    up, size = (None, None) if group else (unit_price(hit[4]), size_amount(hit[4]))
    # крупная цена акции — своя (бывает в одном блоке с описанием: «…(=100 g 3,40) / 16 99») или ближайшая из своих
    # блоков; при нескольких — та, что сходится с ценой за кг/л из описания
    # блок шире двух колонок — склеенный PDF-ом из плашек соседей («tylko SUPERCENA» масла + «2 49» макарон справа):
    # его цена — запасная
    bigs = [(v, 0) for v in price_info(hit, strict)["big"]] + [(v, d + (60 if b[2] - b[0] > 150 else 0))
                                                       for d, b, i in infos + shared for v in i["big"]]
    # 0,01 — купон Xtra; со звёздочкой («15,99 *») — «было», а не цена акции
    cands = [(v, h, d) for d, _, i in infos for v, h in i["prices"] if v > 0.01 and v not in i["star"]]
    old = next((i["old"] for _, _, i in infos if i.get("old")), None)
    nocard = next((i["nocard"] for _, _, i in infos if i.get("nocard")), None)
    pct = next((i["discount"] for _, _, i in infos if i.get("discount")), None)
    # «4 x 0,5 l» и «1 puszka w 4-paku tylko 3,79» — цена бывает за одну штуку из упаковки
    exps, eachs = ([], []) if group else expected_prices(hit[4])

    def gap(v, es):  # насколько цена расходится с ближайшей ожидаемой (доля)
        return min((abs(v - e) / e for e in es if e), default=1)
    price, approx = None, False
    if bigs:
        ok = [c for c in bigs if gap(c[0], exps + eachs) <= 0.12]
        price = min(ok or bigs, key=lambda c: c[1])[0]
    elif exps:  # своей крупной цены нет: мелкие цены рядом, сверка с ценой за кг/л
        cands = [c for c in cands if c[0] not in (old, nocard)] or cands
        ok = sorted((c for c in cands if gap(c[0], exps) <= 0.12), key=lambda c: gap(c[0], exps))
        if not ok:  # ценник ближе к описанию соседа или склеен с его текстом — ищем рядом цену, которая сходится
            ok = sorted(((v, h, near(b, hit)) for b in page["blocks"] if near(b, hit) < 170 and b is not hit
                         for v, h in price_info(b, strict)["prices"] + [(v, 99) for v in price_info(b, strict)["big"]]
                         if gap(v, exps) <= 0.12),
                        key=lambda c: (gap(c[0], exps), c[2]))
        price, approx = (ok[0][0], False) if ok else (round(exps[0], 2), True)
    elif cands:
        cands = [c for c in cands if c[0] not in (old, nocard)] or cands
        price = max(cands, key=lambda c: (c[1], -c[2]))[0]  # самый крупный шрифт, при равенстве — ближе
    if price:  # «799 / 13,49*» одним блоком — «было» этой же цены, надёжнее цен вокруг
        same = [v for _, _, i in infos if price in i["big"] for v in i["star"] if v > price]
        old = same[0] if same else old
    if old is None and nocard and price and nocard > price:
        old = nocard
    if old and price and old <= price:
        old = None
    second = "drugi produkt" in flat or "drugi tańszy" in flat or "przy zakupie 2" in flat or "trzeci" in flat
    if old is None and price and pct and not second:
        # старая цена — мелкая рядом, та, что сходится с «−40%»; бывает в склеенном блоке соседа — ищем и рядом
        def fits(v):
            return v > price and abs((1 - price / v) * 100 - pct) <= 2
        # скидок рядом бывает две, своя и соседа («−31%» Philadelphia слева от сыра с «−18%»): берём ту, что сходится
        first, olds = pct, []
        for pct in dict.fromkeys(i["discount"] for _, _, i in infos if i.get("discount")):
            olds = [(v, d) for d, _, i in infos for v, _ in i["prices"] if fits(v)]
            if olds:
                break
        else:
            pct = first
        if not olds:
            for b in page["blocks"]:
                if b is not hit and near(b, hit) < 120:
                    pi = price_info(b, strict)
                    olds += [(v, near(b, hit)) for v in [v for v, _ in pi["prices"]] + [pi.get("old")] if v and fits(v)]
        if olds:
            old = min(olds, key=lambda c: c[1])[0]
    discount = round((1 - price / old) * 100) if old and price else None
    if pct and discount and abs(pct - discount) <= 1:  # Kaufland округляет вниз: 12,99 при 16,99 — «−23%», не 24
        discount = pct
    if discount is None and not second:
        discount = pct
    conditions = []
    # «TYLKO Z KARTĄ» над купоном Xtra «0,01 / −500» — про купон, а сама цена (Kupiec 2,39 «SUPERCENA») — без карты
    xtra = next((m.group(1) for _, b, _ in infos if (m := XTRA_RE.search(b[4]))), None)
    plain = [b[4].lower() for _, b, _ in infos if not CARD_LABEL.fullmatch(b[4].strip().lower())]
    head = re.sub(r"^\s*tylko\s+z\s+kartą", "", hit[4].lower())  # плашка купона, склеенная PDF-ом с описанием
    if any(re.search(r"z kart[aą]", t) for t in plain + [head]) or (len(plain) < len(infos) and not xtra):
        conditions.append(f"цена с картой Kaufland Card{f' (без карты {M.money(nocard)})' if nocard else ''}")
    if xtra:
        conditions.append(f"за 0,01 zł по купону Xtra в приложении Kaufland ({xtra} баллов)")
    if "aktywuj kupon" in flat:
        conditions.append("нужен купон в приложении Kaufland")
    bundle = False
    if m := re.search(r"(\d)\s*\+\s*(\d)", flat) if ("gratis" in flat or "tańszy" in flat) else None:
        free, bundle = "gratis" in flat, True
        conditions.append(f"купи {m.group(1)} + {m.group(2)} {'бесплатно' if free else 'со скидкой'}")
        if discount is None and free:  # «1+1 gratis» — каждая штука за полцены
            discount = round(int(m.group(2)) / (int(m.group(1)) + int(m.group(2))) * 100)
    if second:
        bundle = True
        if m := re.search(r"(\d{1,3})\s?%", flat):
            conditions.append(f"на второй (третий) товар −{m.group(1)}%, цена — средняя за штуку")
        else:
            conditions.append("скидка на второй товар")
    pack = re.search(r"(\d+)\s?[x×]\s?\d", hit[4])
    if bigs and pack and price and gap(price, eachs) <= 0.12 and gap(price, exps) > 0.12:
        conditions.append(f"цена за 1 шт. при покупке упаковки ({pack.group(1)} шт.)")
    # «LIMIT maks. 1 opak. gratis» — строкой целиком (точки внутри)
    lim = next((ln.strip() for t in [hit[4]] + [b[4] for _, b, _ in infos] for ln in t.splitlines()
                if re.match(r"\s*limit\b", ln, re.I)), None)
    if lim:
        conditions.append(re.sub(r"\s+", " ", lim))
    dates = None
    date_blocks = [b for b in page["blocks"] if M.is_date_block(b[4])]
    if date_blocks:
        above = [b for b in date_blocks if b[1] <= hit[1]] or date_blocks
        dates = M.parse_dates(min(above, key=lambda b: near(b, hit))[4], flyer)
    if not dates:
        dates = dt.date.fromisoformat(flyer["start"]), dt.date.fromisoformat(flyer["end"])
    size_line = None if group else next((ln.strip() for ln in hit[4].splitlines()
                                         if SIZE_RE.search(ln.lower()) and not ln.strip().startswith("(")), None)
    unit = up[1] if up else (size[1] if size and size[1] != "szt" else None)
    # цена за кг/л — из газетки, если сходится с ценой; иначе (опечатка в газетке, описание склеено с соседним
    # товаром: «Ser Radamer 100 g / Chleb wiejski 500 g (=100 g 0,80)») — считаем сами
    own_up = up and not approx and (price is None or gap(price, exps + eachs) <= 0.12)
    uprice = up[0] if own_up else (round(price / size[0], 2) if price and size and size[1] != "szt" and size[0] else None)
    uregular = round(uprice * old / price, 2) if uprice and old and price else (uprice if not discount else None)
    return {"title": group_title(hit[4]) if group else title_of(hit[4]), "price": price, "approx": approx,
            "old_price": old, "size": size_line, "unit": unit, "unit_price": uprice, "unit_regular": uregular,
            "discount": discount, "printed": bool(pct) and discount == pct, "supercena": "supercena" in flat, "conditions": list(dict.fromkeys(conditions))[:4],
            "bundle": bundle, "start": dates[0].isoformat(), "end": dates[1].isoformat(), "flyer": flyer["name"],
            "slug": slug, "page": pno + 1, "url": PAGE_URL.format(slug=slug, page=pno + 1), "snippet": hit[4],
            "store": STORE}


def flyer_check(flyer: dict, slug: str) -> dict:
    """Самопроверка разбора, как у Lidl (что считать поломкой — L().check_problems): цена сверяется со всеми
    фасовками описания. Групповые акции «WSZYSTKIE …» — без цены, это не поломка, их не считаем."""
    M = L()
    c = M.new_check()
    for pno, page in enumerate(flyer["pages"]):
        c["blocks"] += len(page["blocks"])
        # цены страницы, набранные шрифтом цены (у страницы без шрифтов — не проверяем)
        fonts = [v for b in page["blocks"] for v in big_of(b, True)] \
            if any(M.styles_of(b) for b in page["blocks"]) else None
        for b in page["blocks"]:
            if is_product_block(b):
                exps, eachs = expected_prices(b[4])
                M.count_deal(c, build_deal(flyer, slug, pno, page, b), exps + eachs if exps else [], fonts)
    return c


def deals_of(flyer: dict, slug: str):
    for pno, page in enumerate(flyer["pages"]):
        for b in page["blocks"]:
            if is_product_block(b) or is_group(b):
                yield build_deal(flyer, slug, pno, page, b)


# ---------------------------------------------------------------- поиск и история (как у Lidl)

def search(index: dict, query: str, include_past=False) -> list[dict]:
    M = L()
    tokens = M.search_tokens(query)
    if not tokens or not index:
        return []
    seen = {}
    for slug, flyer in index["flyers"].items():
        for pno, page in enumerate(flyer["pages"]):
            for b in page["blocks"]:
                if not (is_product_block(b) or is_group(b)):
                    continue
                words = M.search_words(b[4])
                if not all(any(M.word_matches(w, t) for w in words) for t in tokens):
                    continue
                d = build_deal(flyer, slug, pno, page, b)
                if not include_past and d["end"] < M.today().isoformat():
                    continue
                if d["price"] is None and not d["discount"] and not d["bundle"]:  # «второй −60%» без цены — тоже акция
                    continue
                key = (M.fold(d["title"]), d["start"], d["end"])
                if key not in seen or M.richness(d) > M.richness(seen[key]):
                    seen[key] = d
    return sorted(seen.values(), key=lambda d: (d["start"], d["title"]))


def record_history(slug: str, flyer: dict):
    M = L()
    hist = M.forget_flyer(load_json(HISTORY, {}), slug)
    for d in deals_of(flyer, slug):
        if d["price"] is None and not d["discount"]:
            continue
        rows = hist.setdefault(M.fold(d["title"]), [])
        rows[:] = [r for r in rows if r["slug"] != slug] + [M.history_row(d)]
    M.save_json(HISTORY, hist)


def previous_price(d: dict):
    rows = [r for r in load_json(HISTORY, {}).get(L().fold(d["title"]), [])
            if r["start"] < d["start"] and r["slug"] != d["slug"] and r.get("price") is not None]
    return max(rows, key=lambda r: r["start"]) if rows else None


def find_history(query: str) -> dict:
    M = L()
    tokens = M.search_tokens(query)
    out = {}
    for key, rows in load_json(HISTORY, {}).items():
        words = M.search_words(key)
        if tokens and all(any(M.word_matches(w, t) for w in words) for t in tokens):
            out[key] = sorted(rows, key=lambda r: r["start"])
    return out
