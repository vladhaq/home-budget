"""Самопроверка разбора газеток: при обновлении считается, у скольких товаров цена сходится с ценой за кг/л, у скольких
её нет или она приблизительная. Доли просели — формат газетки, похоже, поменялся: шаг «Акции» в «Обновить всё» —
с предупреждением, и одно сообщение в Telegram на версию газетки. Данные вымышленные, Telegram подменён."""
from core import deals, i18n, stores, update

L = deals.mod()
HEALTHY = {"blocks": 900, "deals": 300, "no_price": 12, "approx": 6, "unit": 200, "unit_ok": 199}


def test_problems_only_when_shares_drop():
    assert L.check_problems(HEALTHY) == [] and L.check_problems(None) == []
    broken = dict(HEALTHY, unit_ok=50, no_price=90, approx=80)
    assert L.check_problems(broken) == ["цена сходится с ценой за кг/л только у 50 из 200", "без цены 90 из 300",
                                        "цена приблизительная у 80 из 300"]
    empty = dict(HEALTHY, deals=0, no_price=0, approx=0, unit=0, unit_ok=0)
    assert L.check_problems(empty) == ["текст есть, а товаров не найдено ни одного"]
    assert L.check_problems(dict(empty, blocks=0)) == []  # одни картинки (бывает у Kaufland) — не поломка разбора
    assert L.check_problems(dict(HEALTHY, deals=5, no_price=4, unit=3, unit_ok=0)) == []  # маленькая — по долям не судим
    # запись цены за кг поменялась — сверка с ней «ослепла», а не сошлась: это тоже поломка
    assert L.check_problems(dict(HEALTHY, unit=40, unit_ok=40)) == [
        "цена за кг/л найдена только у 40 из 300 товаров — её запись могла поменяться"]
    assert L.check_problems(dict(HEALTHY, with_old=150, odd=4)) == []
    assert L.check_problems(dict(HEALTHY, with_old=150, odd=13)) == [
        "цена, «было» и скидка не сходятся между собой у 13 из 150"]


def test_price_old_and_discount_disagree():
    """Цена не ниже «было», скидка расходится с ценами больше чем на 3 п. п., скидка от 70% — взяты у разных товаров."""
    c = L.new_check()
    for price, old, disc in ((2.99, 4.99, 40), (28.99, 32.99, 17), (11.34, 1.99, None), (1.99, 6.99, 72), (3.99, 4.99, 20)):
        L.count_deal(c, {"price": price, "old_price": old, "discount": disc, "approx": False}, [])
    assert (c["deals"], c["with_old"], c["odd"]) == (5, 5, 3)
    # «−72%» напечатана в карточке и сходится с ценами (праздничные купоны) — не ошибка; напечатана, но не сходится — ошибка
    c = L.new_check()
    for price, disc in ((1.99, 72), (1.99, 60)):
        L.count_deal(c, {"price": price, "old_price": 6.99, "discount": disc, "approx": False, "printed": True}, [])
    assert (c["with_old"], c["odd"]) == (2, 1)


def test_printed_discount_without_old_price():
    """Скидка напечатана, а «было» не нашлось у многих — поменялась его запись. «1 + 1» — без «было», это не ошибка."""
    c = L.new_check()
    for old, bundle in ((4.99, False), (None, False), (None, True)):
        L.count_deal(c, {"price": 2.99, "old_price": old, "discount": 40, "approx": False, "printed": True,
                         "bundle": bundle}, [])
    assert (c["printed"], c["no_old"]) == (2, 1)
    assert L.check_problems(dict(HEALTHY, printed=120, no_old=10)) == []
    assert L.check_problems(dict(HEALTHY, printed=120, no_old=80)) == [
        "скидка напечатана, а «было» не нашлось у 80 из 120"]


def test_flyer_check_counts_unit_price_agreement():
    page = {"w": 468, "h": 791, "blocks": [
        [20, 300, 120, 350, "TESTOWA\nMargaryna\n400 g\n1 kg = 21,23"], [20, 360, 100, 410, "8,49"],
        [250, 300, 350, 350, "INNY\nSer\n150 g\n100 g = 3,33"], [250, 360, 330, 410, "2,00"]]}
    flyer = {"name": "Gazetka", "start": "2030-10-12", "end": "2030-10-14", "products": [], "pages": [page]}
    assert L.flyer_check(flyer, "test") == {"blocks": 4, "deals": 2, "no_price": 0, "approx": 0, "unit": 2, "unit_ok": 1,
                                            "with_old": 0, "odd": 0, "font": 0, "font_ok": 0, "printed": 0, "no_old": 0}


def test_broken_flyer_warns_in_update_and_telegram_once(monkeypatch, tmp_path):
    idx = {"updated": "2030-10-12T08:00", "flyers": {"gazetka-test": {
        "id": "x1", "size": 100, "name": "Gazetka", "start": "2030-10-12", "end": "2030-10-14", "pages": [],
        "check": dict(HEALTHY, unit_ok=50)}}}
    monkeypatch.setattr(stores, "deal_stores", lambda con=None: ["lidl"])
    monkeypatch.setattr(L, "update", lambda verbose=True: idx)
    monkeypatch.setattr(L, "watchlist", lambda: [])
    monkeypatch.setattr(L, "ALERTS", tmp_path / "alerts.json")
    monkeypatch.setattr(deals, "telegram_state", lambda: {"ready": True})
    monkeypatch.setattr(deals, "_receipt_rows", lambda store: {})
    monkeypatch.setattr(i18n, "lang", lambda con=None: "ru")
    sent = []
    monkeypatch.setattr(L, "telegram_send", sent.append)
    status, summary = update.step_deals(None)
    assert status == "warn" and summary.endswith("; разбор газеток, похоже, сломался — нужна доработка: "
                                                 "Lidl «Gazetka» (12.10–14.10)")
    assert len(sent) == 1 and "Lidl «Gazetka» (12.10–14.10):\n– цена сходится с ценой за кг/л только у 50 из 200" in sent[0]
    update.step_deals(None)
    assert len(sent) == 1  # та же газетка — второй раз не пишем
    idx["flyers"]["gazetka-test"]["size"] = 200  # PDF заменили, а разбор всё так же сломан — пишем снова
    update.step_deals(None)
    assert len(sent) == 2
    idx["flyers"]["gazetka-test"]["check"] = HEALTHY
    assert update.step_deals(None)[0] == "ok"


def test_price_font_share():
    """Цена акции набрана шрифтом цены почти всегда; доля упала — сменился шаблон газетки, разбор перешёл на запасной
    способ (по виду строк) — повод проверить."""
    page = {"w": 468, "h": 791, "blocks": [
        [20, 300, 120, 350, "TESTOWA\nMargaryna\n400 g\n1 kg = 21,23", [["LidlFontCondPro-Bold", 8]] * 4],
        [20, 360, 100, 410, "8,49", [["LidlFontPrice-Pt", 40]]]]}
    flyer = {"name": "Gazetka", "start": "2030-10-12", "end": "2030-10-14", "products": [], "pages": [page]}
    c = L.flyer_check(flyer, "test")
    assert (c["font"], c["font_ok"]) == (1, 1)
    page["blocks"][1][5] = [["InnyFont-Bold", 40]]
    c = L.flyer_check(flyer, "test")
    assert (c["deals"], c["font"], c["font_ok"]) == (1, 1, 0)
    assert L.check_problems({"deals": 30, "no_price": 0, "approx": 0, "unit": 20, "unit_ok": 20, "font": 30, "font_ok": 3}) \
        == ["цена набрана шрифтом цены только у 3 из 30 — мог поменяться шаблон газетки"]
    assert L.check_problems({"deals": 30, "no_price": 0, "approx": 0, "unit": 20, "unit_ok": 20, "font": 30, "font_ok": 29}) == []
