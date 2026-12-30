"""Итоги года (core/year.py) — на вымышленных данных: что входит в расходы, сравнение с прошлым годом до того же дня,
возвраты, самый дорогой месяц, корзина, дни без трат."""
import datetime as dt
import re
from pathlib import Path

import pytest

from core import categories, year
from core.db import connect

TODAY = dt.date(2041, 12, 20)


@pytest.fixture
def db():
    con = connect()
    categories.seed(con)
    K = categories.key_ids(con)
    n = iter(range(1, 10000))

    def buy(date, v, cat, shop="Sklep", name="Towar", source="email", qty=1, discount=0, status=None, refund_of=None, pid=None):
        pid = pid or f"{source}:{next(n)}"
        con.execute("INSERT INTO purchases (id, source, date, merchant, total, status, refund_of) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (pid, source, date if "T" in date else date + "T12:00:00", shop, v, status, refund_of))
        con.execute("INSERT INTO items (purchase_id, line, name, qty, amount, discount, category_id) VALUES (?, 1, ?, ?, ?, ?, ?)",
                    (pid, name, qty, v + discount, discount, K[cat] if cat else None))
        con.commit()
        return pid

    def got(date, v, cat="income"):
        con.execute("INSERT INTO bank_tx (id, date, amount, balance, type, category_id) VALUES (?, ?, ?, ?, 'TRANSFER-IN', ?)",
                    (f"acc:O;{next(n)}", date, v, v, K[cat]))
        con.commit()
    buy.got = got
    return buy


def test_total_is_expenses_only(db):
    db("2041-02-01", 100, "food")
    db("2041-02-02", 50, None)                    # без категории — тоже трата
    db("2041-02-03", 70, "transfer")              # перевод — не расход
    db("2041-02-04", 30, "food", status="doubt")  # оплата не подтверждена
    db.got("2041-02-05", 500)
    db.got("2041-02-06", 40, "transfer")
    r = year.report(2041, TODAY)
    assert r["spent"] == 150 and r["income"] == 500
    assert {g["name"]: g["sum"] for g in r["groups"]} == {"Еда": 100, "без категории": 50}


def test_previous_year_up_to_same_day(db):
    db("2040-01-05", 100, "food")
    db("2040-12-19", 20, "food")
    db("2040-12-28", 900, "goods")  # позже последней покупки этого года — в сравнение не идёт
    db("2041-12-19", 200, "food")
    r = year.report(2041, TODAY)
    assert (r["spent"], r["prev_spent"]) == (200, 120)
    assert year.report(2041, dt.date(2042, 3, 1))["prev_spent"] == 1020  # год закончился — сравниваем целиком


def test_no_comparison_with_partial_year(db):
    db("2040-06-10", 100, "food")
    db("2041-03-01", 200, "food")
    r = year.report(2041, TODAY)
    assert r["prev_spent"] is None and all(g["prev"] is None for g in r["groups"])
    assert year.report(2040, TODAY)["partial"] and not r["partial"]


def test_january_shows_last_year(db):
    db("2041-05-01", 100, "food")
    db("2042-01-03", 10, "food")
    assert year.report(None, dt.date(2042, 1, 4))["year"] == 2041
    assert year.report(2042, dt.date(2042, 1, 4))["year"] == 2042
    assert year.report(None, dt.date(2042, 2, 1))["year"] == 2042


def test_big_purchases(db):
    db("2041-01-02", 2000, "housing", "Wynajem")
    kept = db("2041-03-01", 700, "goods", "Elektro", "Lampa")
    back = db("2041-04-01", 900, "goods", "Elektro", "Monitor")
    db("2041-04-10", -900, "goods", "Elektro", "Monitor", refund_of=back)
    for _ in range(3):
        db("2041-05-05", 300, "education", "Szkoła", "Оплата: Szkoła")
    r = year.report(2041, TODAY)
    assert [(b["shop"], b["name"], b["sum"], b["n"]) for b in r["big"]] == [("Szkoła", "", 900, 3), ("Elektro", "Lampa", 700, 1)]
    assert kept and [s["name"] for s in r["shops"]] == ["Szkoła", "Elektro"]


def test_extreme_months(db):
    for m, v in ((1, 100), (2, 90), (3, 110), (4, 100)):
        db(f"2041-{m:02d}-02", v, "food")
    db("2041-03-10", 400, "goods")
    db("2041-12-02", 5000, "goods")  # месяц ещё не закончился — не в счёт
    for m in range(5, 12):
        db(f"2041-{m:02d}-02", 95, "food")
    r = year.report(2041, TODAY)
    assert (r["high"]["m"], r["high"]["why"], r["high"]["why_sum"]) == ("2041-03", "Вещи и техника", 400)
    assert r["low"]["m"] == "2041-02"


def test_basket_and_habits(db):
    for i in range(3):
        db(f"2041-06-{2 + i * 7:02d}T18:20:00", 20, "food", "Lidl", "Jogurt 150g", "lidl", qty=5, discount=1)
    for i in range(4):
        db(f"2041-07-{3 + i:02d}T09:05:00", 6, "food", "Lidl", "Jabłka", "lidl", qty=1.35)
    db("2041-08-01T10:00:00", 1, "other.deposit", "Lidl", "butelka", "lidl", qty=9)
    r = year.report(2041, TODAY)
    assert [(b["name"], b["n"], b["qty"], b["kg"]) for b in r["basket"]] == [("Jogurt 150g", 3, 15, False), ("Jabłka", 4, 5.4, True)]
    assert r["discount"] == 3
    assert (r["habits"]["checks"], r["habits"]["hour"], r["habits"]["biggest"]["sum"]) == (8, 9, 20)


def test_days_without_spending(db):
    db("2041-01-01", 10, "food")
    db("2041-01-03", 2000, "housing")  # аренда — не «трата дня»
    db("2041-01-06", 30, "food")
    r = year.report(2041, dt.date(2041, 1, 6))["days"]
    assert (r["free"], r["streak"]) == (4, {"n": 4, "from": "2041-01-02", "to": "2041-01-05"})
    assert r["top"] == {"day": "2041-01-06", "sum": 30} and "2041-01-03" not in r["by"]


def test_savings(db):
    for d, price in (("02", 15), ("09", 15), ("16", 15), ("20", 10), ("23", 10), ("27", 4)):  # 4 — разовая уценка, не ориентир
        db(f"2041-05-{d}T18:00:00", price * 2, "food.cheese", "Lidl", "Ser 500g", "lidl", qty=2)
    for d, price in (("02", 9), ("09", 9), ("16", 3), ("20", 3)):  # фрукты — сезон, а не акции
        db(f"2041-05-{d}T18:01:00", price, "food.produce", "Lidl", "Banany", "lidl")
    db("2041-05-03", 400, "food.sweets")
    db("2041-05-03", 900, "health")  # на здоровье экономить не предлагаем
    r = year.report(2041, TODAY)["savings"]
    assert r["promo"] == [{"name": "Ser 500g", "shop": "Lidl", "best": 10, "usual": 15, "over": 30}] and r["promo_total"] == 30
    assert [(c["name"], c["sum"]) for c in r["cut"]] == [("Сладкое", 400)]


def test_basket_total_weight(db):
    for d in ("02", "09"):
        db(f"2041-05-{d}T18:00:00", 12, "food", "Lidl", "Jogurt 150g", "lidl", qty=4)
    assert year.report(2041, TODAY)["basket"][0]["total"] == {"n": 1.2, "unit": "kg"}


def test_empty_database(db):
    assert year.report(None, TODAY) == {"years": [], "year": None}


@pytest.mark.parametrize("name, ckey, shape, tint", [
    ("Jogurt Naturalny 150g", "food.dairy", "cup", None), ("Jogurt Truskawka", "food.dairy", "cup", "red"),
    ("Mleko UHT 1l", "food.dairy", "carton", None), ("Jaja L 10szt", "food.dairy", "egg", None),
    ("Banany", "food.produce", "banana", None), ("Ziemniaki", "food.produce", "round", "potato"),
    ("Ogórki zielone", "food.produce", "long", None), ("Winogrona czerwone", "food.produce", "round", "berry"),
    ("Coca-Cola 0,5l", "food.drinks", "bottle", "cola"), ("Energy Drink", "food.drinks", "can", None),
    ("Kajzerka", "food.bread", "bun", None), ("Chleb Żytni", "food.bread", "loaf", "dark"),
    ("Czekolada Mleczna", "food.sweets", "box", "choco"), ("Herbatniki", "food.sweets", "box", None),
    ("Mleko UHT 1l", "", "carton", None),        # категории нет — угадываем по названию
    ("Cokolwiek", "", "box", None), ("Cokolwiek", "goods", "box", None)])
def test_figure(name, ckey, shape, tint):
    assert year.figure(name, ckey) == {"shape": shape, "tint": tint}


def test_every_shape_and_tint_is_drawn():
    """Каждую форму и цвет из отчёта карточка умеет нарисовать."""
    js = (Path(__file__).parent.parent / "app/static/js/stories.js").read_text(encoding="utf-8")
    known = {n: set(re.findall(r"(\w+): [\[\"]", js.split(f"const {n} = {{")[1].split("};")[0])) for n in ("ST_PACK", "ST_TINT")}
    assert {f for *_, f in year.SHAPES} | {"box"} == known["ST_PACK"]
    assert {t for *_, t in year.TINTS} == known["ST_TINT"]
    assert {f for fs, *_ in year.TINTS for f in fs.split()} <= known["ST_PACK"]
