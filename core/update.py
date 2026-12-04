"""Обновить всё: чеки Lidl, Kaufland и Biedronka, почта, фото чеков (Telegram и папка), выписка PKO, сверка, резервная копия.

  python budget.py update                      все шаги по очереди; ошибка одного шага не останавливает остальные
  python budget.py update lidl biedronka bank  только выбранные шаги (сверка добавляется сама)
  python budget.py update status               последние запуски и что в них сломалось
  python budget.py schedule on [ЧЧ:ММ]         автозапуск каждый день (Планировщик Windows), по умолчанию 07:30
  python budget.py schedule off | status

Журнал запусков хранится в базе (update_runs, update_steps) и виден в интерфейсе на странице «Настройки».
Входы (lidl/kaufland/bank login, подключение Biedronka в настройках, первый вход в Telegram, пароль почты) здесь не запрашиваются: если вход
устарел, шаг завершается ошибкой с подсказкой, какую команду запустить. Вход в Lidl, Kaufland и банк есть и в
интерфейсе — кнопка «обновить токен» на странице «Настройки» (дата входа и средний срок жизни).

config.ini (необязательно):
  [update]
  backup_every_days = 1      как часто делать резервную копию при обновлении (0 — не делать)
"""
import base64
import configparser
import contextlib
import datetime as dt
import gc
import io
import json
import msvcrt
import re
import socket
import subprocess
import sys
import time
import traceback
from pathlib import Path

from core.common import BUDGET, DATA
from core.db import connect, set_meta

CONFIG = BUDGET / "config.ini"
LOCK = DATA / "update.lock"
TASK = "BudgetUpdate"
KEEP_RUNS = 60

TRIGGERS = {"manual": "вручную", "schedule": "автозапуск", "ui": "из интерфейса"}
STATUS_MARK = {"ok": "✓", "warn": "!", "off": "!", "skip": "–", "error": "✗", "running": "…"}  # off — не настроено, а надо


class Skip(Exception):
    """Шаг не выполнялся (источник не подключён и т. п.). warn=True — это стоит исправить."""

    def __init__(self, msg, hint=None, warn=False):
        super().__init__(msg)
        self.hint, self.warn = hint, warn


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def db():
    return connect()  # таблицы журнала — в core/db.py


def settings() -> dict:
    cfg = configparser.ConfigParser()
    cfg.read(CONFIG, encoding="utf-8")
    u = cfg["update"] if cfg.has_section("update") else {}
    return {"backup_every_days": float(u.get("backup_every_days") or 1)}


def plural(n: int, one: str, few: str, many: str) -> str:
    n10, n100 = abs(n) % 10, abs(n) % 100
    word = one if n10 == 1 and n100 != 11 else few if 2 <= n10 <= 4 and not 12 <= n100 <= 14 else many
    return f"{n} {word}"


def count(con, sql: str, *args) -> int:
    return con.execute(sql, args).fetchone()[0] or 0


def n_purchases(con, source: str) -> int:
    return count(con, "SELECT count(*) FROM purchases WHERE source = ?", source)


def hint_from(msg: str) -> str | None:
    m = re.search(r"python budget\.py [\w -]+?(?=$|[.,;:)\n—]| —| -)", msg or "")
    return m.group(0).strip() if m else None


# ---------------------------------------------------------------- шаги

def step_lidl(con):
    from receipts import lidl
    if not lidl.TOKEN.exists():
        raise Skip("не подключено", "python budget.py lidl login")
    before = n_purchases(con, "lidl")
    lidl.sync()
    new = n_purchases(con, "lidl") - before
    return "ok", f"новых чеков: {new}" if new else "новых чеков нет"


def step_kaufland(con):
    from receipts import kaufland
    if not kaufland.TOKEN.exists():
        raise Skip("не подключено", "python budget.py kaufland login")
    before = n_purchases(con, "kaufland")
    kaufland.sync()
    new = n_purchases(con, "kaufland") - before
    return "ok", f"новых чеков: {new}" if new else "новых чеков нет"


def step_biedronka(con):
    from receipts import biedronka
    if not biedronka.SESSION.exists():
        raise Skip("не подключено", "подключение — в «Настройках» → «Магазины» → Biedronka")
    r = biedronka.sync()
    new = r["imported"] + r["attached"]
    return "ok", (f"новых чеков: {new}" + (f" (прикреплено к известным: {r['attached']})" if r["attached"] else "")
                  if new else "новых чеков нет")


def mail_ready() -> bool:
    import keyring
    from receipts import mail
    cfg = configparser.ConfigParser()
    cfg.read(CONFIG, encoding="utf-8")
    user = cfg.get("mail", "user", fallback="").strip()
    return bool(user and keyring.get_password(mail.KEYRING_SERVICE, user))


def step_mail(con):
    from receipts import mail
    if not mail_ready():
        raise Skip("не подключено", "python budget.py mail login")
    store = mail.db()
    domains = {r[0] for r in store.execute("SELECT DISTINCT domain FROM emails")}
    emails = count(store, "SELECT count(*) FROM emails")
    shop = count(store, "SELECT count(*) FROM emails WHERE path IS NOT NULL")
    mail.headers()
    mail.bodies()  # разбор писем в покупки — в шаге «Сверка» (она всё равно пересобирает их из архива)
    new_mail = count(store, "SELECT count(*) FROM emails") - emails
    new_shop = count(store, "SELECT count(*) FROM emails WHERE path IS NOT NULL") - shop
    # новые отправители с письмами о покупках: их надо отметить, иначе их заказы не попадут в бюджет
    marked = {r[0] for r in store.execute("SELECT domain FROM mail_senders")}
    fresh = sorted({r["domain"] for r in store.execute("SELECT domain, subject FROM emails")
                    if r["domain"] not in domains and r["domain"] not in marked and mail.SHOP_WORDS.search(r["subject"] or "")})
    store.close()
    summary = f"новых писем: {new_mail}, из них от магазинов и сервисов: {new_shop}"
    if fresh:
        return "warn", summary + f". Новые отправители с покупками: {', '.join(fresh[:8])} — отметь их " \
                                 f"(python budget.py mail senders, затем mail mark shop <домен>)"
    return "ok", summary


def step_telegram(con):
    from receipts import telegram_inbox
    cfg = configparser.ConfigParser()
    cfg.read(CONFIG, encoding="utf-8")
    if not cfg.get("telegram", "api_id", fallback="").strip() or not cfg.get("telegram", "receipts_chat", fallback=""):
        raise Skip("не настроено", "config.ini [telegram]")
    if not (DATA / "telegram.session").exists():
        raise Skip("нужен первый вход в Telegram", "python budget.py telegram", warn=True)
    before, att = n_purchases(con, "photo"), count(con, "SELECT count(*) FROM attachments")
    telegram_inbox.fetch(interactive=False)
    return photo_result(con, before, att)


def photo_result(con, before: int, att: int = 0):
    attached = count(con, "SELECT count(*) FROM attachments") - att
    status, summary = photo_new(con, before)
    if attached:
        summary += f"; фото совпало с уже известным чеком и прикреплено к нему: {attached}"
    return status, summary


def photo_new(con, before: int):
    new = n_purchases(con, "photo") - before
    check = count(con, """SELECT count(*) FROM (SELECT note FROM purchases WHERE source = 'photo'
                          ORDER BY rowid DESC LIMIT ?) WHERE note LIKE '%проверить%'""", new) if new else 0
    if check:
        return "warn", f"новых чеков: {new}, из них проверить вручную: {check} (Обзор → источник «фото чека»)"
    return "ok", f"новых чеков: {new}" if new else "новых чеков нет"


def step_photos(con):
    from receipts import photos
    files = sorted(p for p in photos.INBOX.iterdir() if p.suffix.lower() in photos.IMAGE_EXT | {".pdf"}) \
        if photos.INBOX.exists() else []
    if not files:
        return "ok", "папка пуста"
    before, att, failed = n_purchases(con, "photo"), count(con, "SELECT count(*) FROM attachments"), []
    done = photos.INBOX / "обработано"
    done.mkdir(exist_ok=True)
    for p in files:
        try:
            photos.import_file(con, p)
        except Exception as e:  # noqa: BLE001 — один плохой файл не должен останавливать остальные
            print(f"  ! {p.name}: {e}")
            failed.append(p.name)
            continue
        p.replace(done / p.name)  # копия уже лежит в data/photos; из папки убираем, чтобы не распознавать снова
    status, summary = photo_result(con, before, att)
    if failed:
        return "warn", summary + f"; не распознаны: {', '.join(failed)}"
    return status, summary


def step_bank(con):
    from bank import enablebanking, statement
    files = statement.import_inbox()  # выписки, положенные в bank/inbox/
    bad = [f for f in files if "error" in f]
    from_files = sum(f.get("new", 0) for f in files)
    if not enablebanking.SESSION.exists():
        if not files:
            raise Skip("не подключено", "python budget.py bank login — или положи выписку (CSV, MT940, camt.053) в bank/inbox/")
        last = con.execute("SELECT max(date) FROM bank_tx").fetchone()[0]
        return ("warn" if bad else "ok"), f"из файлов: новых операций {from_files}, выписка по {last}" + \
            (f"; не разобраны: {', '.join(f['file'] for f in bad)}" if bad else "")
    before = count(con, "SELECT count(*) FROM bank_tx")
    enablebanking.sync()
    new = count(con, "SELECT count(*) FROM bank_tx") - before
    last = con.execute("SELECT max(date) FROM bank_tx").fetchone()[0]
    summary = f"новых операций: {new}, выписка по {last}" + (f" (из файлов: {from_files})" if files else "") + \
        (f"; не разобраны: {', '.join(f['file'] for f in bad)}" if bad else "")
    if bad:
        return "warn", summary
    days = consent_days_left()
    if days is not None and days <= 21:
        return "warn", summary + f". Доступ к банку закончится через {plural(days, 'день', 'дня', 'дней')} — " \
                                 f"продли: python budget.py bank login"
    return "ok", summary


def consent_days_left() -> int | None:
    from bank import enablebanking
    try:
        until = json.loads(enablebanking.SESSION.read_text(encoding="utf-8"))["valid_until"]
    except (FileNotFoundError, KeyError, json.JSONDecodeError):
        return None
    return (dt.date.fromisoformat(until[:10]) - dt.date.today()).days


def step_reconcile(con):
    from core import categories, reconcile
    if count(con, "SELECT count(*) FROM bank_tx"):
        reconcile.reconcile(verbose=False)
    else:
        categories.categorize(con)
        con.commit()
    unknown = count(con, "SELECT count(DISTINCT lower(name)) FROM items WHERE category_id IS NULL")
    check = count(con, "SELECT count(*) FROM purchases WHERE note LIKE '%проверить: в банке%'")
    parts = [f"неопознанных позиций: {unknown}" if unknown else "все позиции с категориями"]
    if check:
        parts.append(f"чеков без пары в банке: {check}")
    return "ok", ", ".join(parts)


def step_biedronka_flyers(con):
    """Газетки Biedronka: новые — скачать и распознать (каждая страница один раз, ~2–4 с), закончившиеся — убрать."""
    from core import biedronka_deals as B
    done = {p.name for p in B.OCR_DIR.glob("*.json")}
    idx = B.update(verbose=True)
    new = len({p.name for p in B.OCR_DIR.glob("*.json")} - done)
    return "ok", f"газеток: {len(idx['flyers'])}" + (f", распознано новых страниц: {new}" if new else ", новых нет")


def step_deals(con):
    from core import deals, stores
    if not stores.deal_stores():
        raise Skip("магазины с газетками выключены в «Настройках» → «Магазины»")
    on = [stores.STORES[k][0] for k in stores.deal_stores()]
    names = ", ".join(on[:-1]) + " и " + on[-1] if len(on) > 1 else on[0]
    r = deals.auto()
    summary = f"газеток {names}: {r['flyers']}, акций на постоянные позиции: {r['deals']}"
    if r.get("errors"):
        summary += f"; не скачалось: {'; '.join(r['errors'])}"
    if r["reminded"]:
        summary += f", напоминаний поставлено: {r['reminded']}"
    if r.get("parse"):  # самопроверка: цены разошлись с ценой за кг, нет цен — формат газетки мог поменяться
        summary += f"; разбор газеток, похоже, сломался — нужна доработка: {', '.join(r['parse'])}"
    if r.get("alert_error"):
        summary += f"; уведомление в Telegram не отправилось: {r['alert_error']}"
    if r["upcoming"] and not r["telegram"]["ready"]:
        raise Skip(summary + f" — напомнить можно о {r['upcoming']}, но нужен вход в Telegram",
                   "python budget.py telegram", warn=True)
    return ("warn" if r.get("parse") else "ok"), summary


def last_backup():
    from core import backup
    s = backup.settings()
    files = sorted(s["dir"].glob("budget_*.zip")) if s["dir"].exists() else []
    return files[-1] if files else None


def step_backup(con):
    import keyring
    from core import backup
    every = settings()["backup_every_days"]
    if every <= 0:
        raise Skip("выключено в config.ini [update] backup_every_days")
    if not keyring.get_password(backup.KEYRING_SERVICE, backup.KEYRING_USER):
        raise Skip("пароль копий не задан — копии не делаются", "python budget.py backup password", warn=True)
    last = last_backup()
    if last and time.time() - last.stat().st_mtime < every * 86400 - 3600:
        return "ok", f"свежая копия уже есть: {last.name}"
    path = backup.create(verbose=False)
    return "ok", f"{path.name}, {path.stat().st_size / 1e6:.0f} МБ"


STEPS = [
    ("lidl", "Чеки Lidl Plus", step_lidl),
    ("kaufland", "Чеки Kaufland", step_kaufland),
    ("biedronka", "Чеки Biedronka", step_biedronka),
    ("mail", "Почта Gmail", step_mail),
    ("telegram", "Фото чеков из Telegram", step_telegram),
    ("photos", "Папка receipts/inbox", step_photos),
    ("bank", "Выписка PKO", step_bank),
    ("reconcile", "Сверка и категории", step_reconcile),
    ("biedronka_flyers", "Газетки Biedronka (распознавание)", step_biedronka_flyers),
    ("deals", "Газетки Lidl и Kaufland, напоминания", step_deals),
    ("backup", "Резервная копия", step_backup),
]
TITLES = {k: t for k, t, _ in STEPS}
NETWORK = {"lidl", "kaufland", "biedronka", "biedronka_flyers", "mail", "telegram", "bank", "deals"}
STEP_STORE = {"lidl": "lidl", "kaufland": "kaufland", "biedronka": "biedronka", "biedronka_flyers": "biedronka"}
ALWAYS = {"reconcile"}  # без сверки новые покупки не видны — из «Обновить всё» не выключается


def skipped(con) -> set[str]:
    """Шаги, выключенные в «Настройках» → «Источники» из «Обновить всё» и автозапуска (вручную «обновить» — работает)."""
    from core.db import get_meta
    return set(json.loads(get_meta(con, "update_skip") or "[]")) - ALWAYS


def set_skipped(key: str, skip: bool):
    from core.db import get_meta
    if key not in TITLES or key in ALWAYS:
        raise ValueError(f"этот шаг не выключается: {key}")
    con = db()
    cur = set(json.loads(get_meta(con, "update_skip") or "[]"))
    cur = cur | {key} if skip else cur - {key}
    set_meta(con, "update_skip", json.dumps(sorted(cur)))
    con.commit()


# ---------------------------------------------------------------- запуск

class Tee(io.TextIOBase):
    """Вывод шага: в журнал и (если есть консоль) на экран."""

    def __init__(self, echo):
        self.buf, self.echo = io.StringIO(), echo

    def write(self, s):
        self.buf.write(s)
        if self.echo:
            try:
                self.echo.write(s)
            except (OSError, ValueError, UnicodeError):
                pass
        return len(s)

    def flush(self):
        if self.echo:
            with contextlib.suppress(OSError, ValueError):
                self.echo.flush()


def acquire_lock(wait: float = 0):
    """Не даёт запустить два обновления сразу. Блокировка снимается сама, если процесс упал.
    wait — сколько секунд подождать: интерфейс на миг берёт блокировку, когда проверяет, идёт ли обновление."""
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + wait
    f = open(LOCK, "a+")
    while True:
        try:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            return f
        except OSError:
            if time.time() >= deadline:
                f.close()
                return None
            time.sleep(0.2)


def is_running() -> bool:
    f = acquire_lock()
    if f is None:
        return True
    f.seek(0)
    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    f.close()
    return False


def online(wait: int = 0) -> bool:
    deadline = time.time() + wait
    while True:
        try:
            socket.create_connection(("api.enablebanking.com", 443), timeout=5).close()
            return True
        except OSError:
            if time.time() >= deadline:
                return False
            time.sleep(15)


def describe_error(e: BaseException) -> tuple[str, str | None]:
    import requests
    if isinstance(e, SystemExit):
        msg = str(e.code)
        return msg, hint_from(msg)
    if isinstance(e, (requests.ConnectionError, requests.Timeout, socket.gaierror, TimeoutError, ConnectionError)):
        return f"нет связи с сервисом ({e.__class__.__name__})", "повторится при следующем обновлении"
    if isinstance(e, requests.HTTPError) and e.response is not None and e.response.status_code in (401, 403):
        return f"сервис отклонил вход ({e.response.status_code})", None
    return f"{e.__class__.__name__}: {e}", "ошибка в программе — подробности в журнале ниже"


SETTLE = 180  # плановый запуск ждёт 3 мин: ноутбук только проснулся или включился — Windows и так занята


def background():
    """Фоновый режим Windows для этого процесса: низкий приоритет процессора, диска и памяти — курсор и окна
    не тормозят, пока идёт плановое обновление (15.10 оно стартовало через 33 с после пробуждения). Не Windows — ничего."""
    try:
        import ctypes
        k = ctypes.WinDLL("kernel32")
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x00100000)  # PROCESS_MODE_BACKGROUND_BEGIN
    except (AttributeError, OSError):
        pass


def stay_awake(on: bool, _h: list = []):  # noqa: B006 — описатель запроса живёт между вызовами
    """Попросить Windows не усыплять компьютер и не замораживать процесс, пока идёт обновление (как плеер или загрузка):
    SetThreadExecutionState — не засыпать по бездействию; запрос питания PowerRequestExecutionRequired — не
    приостанавливать процесс в Modern Standby (ноутбук просыпался ради автозапуска и сразу засыпал — обновление
    замирало до утра). Закрытую крышку или кнопку питания Windows не отменяет — на этот случай у задачи лимит 12 ч.
    Снимается и сам при завершении процесса. Не Windows или запрос не принят — обновление идёт как обычно."""
    import ctypes
    from ctypes import wintypes
    try:
        k = ctypes.WinDLL("kernel32")
        k.PowerCreateRequest.restype = wintypes.HANDLE
        k.SetThreadExecutionState.argtypes = [wintypes.DWORD]
        if on:
            class Reason(ctypes.Structure):
                _fields_ = [("Version", wintypes.ULONG), ("Flags", wintypes.DWORD), ("Text", wintypes.LPWSTR)]
            reason = Reason(0, 1, "Домашний бюджет: обновление данных")  # версия 0, простая строка
            h = k.PowerCreateRequest(ctypes.byref(reason))
            if h and h != wintypes.HANDLE(-1).value:
                for kind in (1, 3):  # PowerRequestSystemRequired, PowerRequestExecutionRequired
                    k.PowerSetRequest(wintypes.HANDLE(h), kind)
                _h.append(h)
            k.SetThreadExecutionState(0x80000000 | 0x1)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
        else:
            while _h:
                h = wintypes.HANDLE(_h.pop())
                for kind in (3, 1):
                    k.PowerClearRequest(h, kind)
                k.CloseHandle(h)
            k.SetThreadExecutionState(0x80000000)
    except (AttributeError, OSError):
        pass


def run(trigger: str = "manual", only: list[str] | None = None) -> int | None:
    # первым делом, даже до блокировки: Windows, проснувшаяся ради автозапуска, засыпает снова через полминуты
    # (13.10 — через 28 с), и запрос, поданный позже, уже не спасает — процесс замирает до пробуждения
    stay_awake(True)
    lock = acquire_lock(wait=3)
    if lock is None:
        stay_awake(False)
        print("Обновление уже идёт (другой запуск). Подожди, пока закончится.")
        return None
    con = db()
    mark_dead(con)
    if trigger == "schedule" and (done := caught_up(con)):
        print(f"Плановое обновление уже прошло ({done}) — повторять не нужно.")
        lock.close()
        stay_awake(False)
        return None
    if trigger == "schedule":  # пропущенный запуск стартует сразу после пробуждения или входа — дать Windows прийти в себя
        background()
        time.sleep(SETTLE)
    from core import stores
    on = stores.enabled(con)  # выключенный в «Настройках» магазин не обновляется
    skip = skipped(con) if not only else set()  # выключенный из «Обновить всё» шаг — только вручную
    steps = [s for s in STEPS if (not only or s[0] in only) and on.get(STEP_STORE.get(s[0], ""), True) and s[0] not in skip]
    if only and set(only) & {"lidl", "kaufland", "biedronka", "mail", "telegram", "photos", "bank"} and "reconcile" not in only:
        steps.append(next(s for s in STEPS if s[0] == "reconcile"))  # новые покупки без сверки и категорий не видны
    cur = con.execute("INSERT INTO update_runs (started, trigger, steps) VALUES (?, ?, ?)",
                      (now(), trigger, ",".join(k for k, _, _ in steps)))
    run_id = cur.lastrowid
    con.commit()
    echo = sys.__stdout__ if trigger == "manual" else None
    say = (lambda s: print(s, flush=True)) if echo else (lambda s: None)
    say(f"Обновление №{run_id}: {', '.join(TITLES[k] for k, _, _ in steps)}")
    net_ok = online(wait=180 if trigger == "schedule" else 10)  # после выхода из сна сеть появляется не сразу
    results = []
    try:
        for key, title, fn in steps:
            con.execute("INSERT INTO update_steps (run_id, step, started, status) VALUES (?, ?, ?, 'running')",
                        (run_id, key, now()))
            con.commit()
            say(f"\n— {title}")
            out, hint = Tee(echo), None
            if key in NETWORK and not net_ok:
                status, summary, hint = "error", "нет интернета", "повторится при следующем обновлении"
            else:
                try:
                    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                        status, summary = fn(con)
                except Skip as s:
                    status, summary, hint = ("off" if s.warn else "skip"), str(s), s.hint
                except (Exception, SystemExit) as e:  # noqa: BLE001 — сбой шага записываем и идём дальше
                    status = "error"
                    summary, hint = describe_error(e)
                    if not isinstance(e, SystemExit):
                        out.write("\n" + traceback.format_exc())
                hint = hint or (hint_from(summary) if status in ("warn", "off", "error") else None)
            gc.collect()  # соединения с базой, забытые внутри шага, закрываются сразу и не держат блокировку
            text = out.buf.getvalue()
            con.execute("UPDATE update_steps SET finished = ?, status = ?, summary = ?, hint = ?, output = ? "
                        "WHERE run_id = ? AND step = ?",
                        (now(), status, summary, hint, text[-20000:], run_id, key))
            con.commit()
            results.append((key, status, summary))
            say(f"{STATUS_MARK[status]} {title}: {summary}" + (f"  → {hint}" if hint and hint not in summary else ""))
    finally:
        errors = [TITLES[k] for k, st, _ in results if st == "error"]
        warns = [TITLES[k] for k, st, _ in results if st in ("warn", "off")]
        status = "error" if errors or len(results) < len(steps) else "warn" if warns else "ok"
        summary = ("ошибки: " + ", ".join(errors) if errors else "прервано" if len(results) < len(steps)
                   else "обратить внимание: " + ", ".join(warns) if warns else "без ошибок")
        con.execute("UPDATE update_runs SET finished = ?, status = ?, summary = ? WHERE id = ?",
                    (now(), status, summary, run_id))
        set_meta(con, "update_last", json.dumps({"id": run_id, "finished": now(), "status": status, "summary": summary},
                                                ensure_ascii=False))
        old = [r[0] for r in con.execute("SELECT id FROM update_runs ORDER BY id DESC LIMIT -1 OFFSET ?", (KEEP_RUNS,))]
        for rid in old:
            con.execute("DELETE FROM update_steps WHERE run_id = ?", (rid,))
            con.execute("DELETE FROM update_runs WHERE id = ?", (rid,))
        con.commit()
        lock.close()
        stay_awake(False)
    say(f"\nГотово: {summary}. Подробности — в интерфейсе, страница «Настройки».")
    return run_id


# ---------------------------------------------------------------- состояние (для интерфейса и `update status`)

def boot_time() -> dt.datetime | None:
    """Когда Windows загрузилась (включение или перезагрузка, не выход из сна): сейчас минус время работы системы —
    GetTickCount64 идёт и во сне. Не Windows — None."""
    try:
        import ctypes
        k = ctypes.WinDLL("kernel32")
        k.GetTickCount64.restype = ctypes.c_ulonglong
        return dt.datetime.now() - dt.timedelta(milliseconds=k.GetTickCount64())
    except (AttributeError, OSError):
        return None


def mark_dead(con, booted: dt.datetime | None = None):
    """Запуск без отметки об окончании, когда обновление не идёт, — процесс завершился аварийно. Причина — по времени
    загрузки Windows: загрузилась позже начала — компьютер выключился или перезагрузился (13.10 Windows упала во сне,
    ноутбук включили только днём); ни одного шага — процесс замер во сне сразу после автозапуска.
    Вызывать, только убедившись, что is_running() == False."""
    dead = con.execute("SELECT r.id, r.started, (SELECT COUNT(*) FROM update_steps s WHERE s.run_id = r.id) "
                       "FROM update_runs r WHERE r.finished IS NULL").fetchall()
    if not dead:
        return
    booted = booted or boot_time()
    for rid, started, steps in dead:
        if booted and started < booted.isoformat(timespec="seconds"):
            msg = f"прервано: Windows выключилась или перезагрузилась во время обновления (снова включена {booted:%d.%m %H:%M})"
        elif not steps:
            msg = "прервано до первого шага: компьютер уснул сразу после автозапуска, и обновление замерло"
        else:
            msg = "прервано: процесс обновления завершился, не дойдя до конца"
        con.execute("UPDATE update_runs SET finished = ?, status = 'error', summary = ? WHERE id = ?", (now(), msg, rid))
        con.execute("UPDATE update_steps SET finished = ?, status = 'error', summary = ? WHERE run_id = ? AND status = 'running'",
                    (now(), msg, rid))
    con.commit()


def caught_up(con, at: dt.datetime | None = None) -> str | None:
    """Плановый запуск после последнего времени автозапуска уже дошёл до конца? Тогда второй триггер задачи —
    вход в Windows — ничего не делает; а если тот запуск прервался (сбой, выключение) или его не было — обновление
    повторится. Время автозапуска — из «schedule_at» (пишет schedule_on); нет его — проверки нет."""
    row = con.execute("SELECT value FROM meta WHERE key = 'schedule_at'").fetchone()
    if not row:
        return None
    at = at or dt.datetime.now()
    h, m = map(int, row[0].split(":"))
    slot = at.replace(hour=h, minute=m, second=0, microsecond=0)
    if slot > at + dt.timedelta(minutes=2):  # до времени автозапуска сегодня — считается вчерашний
        slot -= dt.timedelta(days=1)
    done = con.execute("SELECT started FROM update_runs WHERE trigger = 'schedule' AND started >= ? AND finished IS NOT NULL "
                       "AND summary NOT LIKE 'прервано%' ORDER BY id DESC LIMIT 1",
                       (slot.isoformat(timespec="seconds"),)).fetchone()
    return done[0].replace("T", " ")[:16] if done else None


def runs(con, limit: int = 30) -> list[dict]:
    out = []
    for r in con.execute("SELECT * FROM update_runs ORDER BY id DESC LIMIT ?", (limit,)):
        steps = [dict(s) for s in con.execute("SELECT * FROM update_steps WHERE run_id = ? ORDER BY rowid", (r["id"],))]
        for s in steps:
            s["title"] = TITLES.get(s["step"], s["step"])
        out.append(dict(r) | {"steps": steps})
    return out


def sources(con) -> list[dict]:
    """Каждый источник: подключён ли, когда последний раз обновлялся успешно, по какую дату данные, что сломалось."""
    import keyring
    from bank import enablebanking
    from core import backup, logins
    from receipts import biedronka, kaufland, lidl, photos

    def last(step, ok_only=False):
        q = "SELECT * FROM update_steps WHERE step = ? AND status != 'running'" + \
            (" AND status IN ('ok', 'warn')" if ok_only else "") + " ORDER BY run_id DESC LIMIT 1"
        r = con.execute(q, (step,)).fetchone()
        return dict(r) if r else None

    def max_date(source):
        return con.execute("SELECT max(date) FROM purchases WHERE source = ?", (source,)).fetchone()[0]

    have_emails = con.execute("SELECT 1 FROM sqlite_master WHERE name = 'emails'").fetchone()
    days = consent_days_left()
    bk = last_backup()
    inbox = [p for p in photos.INBOX.iterdir() if p.suffix.lower() in photos.IMAGE_EXT | {".pdf"}] \
        if photos.INBOX.exists() else []
    info = {
        "lidl": (lidl.TOKEN.exists(), "python budget.py lidl login", max_date("lidl"),
                 f"чеков: {n_purchases(con, 'lidl')}"),
        "kaufland": (kaufland.TOKEN.exists(), "python budget.py kaufland login", max_date("kaufland"),
                     f"чеков: {n_purchases(con, 'kaufland')}"),
        "biedronka": (biedronka.SESSION.exists(), "подключение — в «Настройках» → «Магазины» → Biedronka",
                      biedronka.downloaded()["last"], f"чеков: {biedronka.downloaded()['n']}"),
        "mail": (mail_ready(), "python budget.py mail login",
                 con.execute("SELECT max(date) FROM emails").fetchone()[0] if have_emails else None,
                 f"покупок из писем: {n_purchases(con, 'email')}"),
        "telegram": ((DATA / "telegram.session").exists(), "python budget.py telegram", max_date("photo"),
                     f"чеков с фото: {n_purchases(con, 'photo')}"),
        "photos": (True, None, None, f"файлов ждут распознавания: {len(inbox)}" if inbox else "папка пуста"),
        "bank": (enablebanking.SESSION.exists() and (days is None or days >= 0), "python budget.py bank login",
                 con.execute("SELECT max(date) FROM bank_tx").fetchone()[0],  # срок доступа — в строке токена
                 f"операций: {count(con, 'SELECT count(*) FROM bank_tx')}" + ("; доступ истёк" if days is not None and days < 0 else "")),
        "reconcile": (True, None, None,
                      f"неопознанных позиций: {count(con, 'SELECT count(DISTINCT lower(name)) FROM items WHERE category_id IS NULL')}"),
        "deals": deals_source(),
        "biedronka_flyers": biedronka_flyers_source(),
        "backup": (bool(keyring.get_password(backup.KEYRING_SERVICE, backup.KEYRING_USER)),
                   "python budget.py backup password",
                   dt.datetime.fromtimestamp(bk.stat().st_mtime).isoformat(timespec="minutes") if bk else None,
                   f"папка: {backup.settings()['dir']}"),
    }
    out = []
    from core import stores
    on = stores.enabled(con)
    skip = skipped(con)
    for key, title, _ in STEPS:
        if not on.get(STEP_STORE.get(key, ""), True):  # выключенный магазин — не в списке источников
            continue
        ready, setup, data_date, note = info[key]
        warn = None
        if key == "bank" and days is not None and 0 <= days <= 21:
            warn = f"доступ к банку закончится через {plural(days, 'день', 'дня', 'дней')}"
        missing = {"telegram": "нет первого входа", "backup": "пароль не задан",
                   "bank": "доступ истёк" if enablebanking.SESSION.exists() else "не подключено"}.get(key, "не подключено")
        out.append({"key": key, "title": title, "ready": ready, "setup": setup, "data": data_date, "note": note,
                    "warn": warn, "missing": missing, "always": key in ("photos", "reconcile", "biedronka_flyers"),
                    "auto": key not in skip, "fixed": key in ALWAYS,
                    "token": logins.state(con, key) if key in logins.SOURCES else None,
                    "last": last(key), "last_ok": last(key, ok_only=True)})
    return out


def biedronka_flyers_source():
    """Строка «Газетки Biedronka»: (готово, команда настройки, данные по, пояснение)."""
    from core import biedronka_deals as B
    idx = B.load_json(B.INDEX, None) if B.INDEX.exists() else None
    n = len(idx["flyers"]) if idx else 0
    return True, None, (idx or {}).get("updated"), \
        (f"газеток: {n}" if idx else "ещё не распознавались") + " · с картинок — цены могут быть неточными"


def deals_source():
    """Строка «Газетки» на странице «Настройки»: (готово, команда настройки, данные по, пояснение)."""
    try:
        from core import deals
        s, tg = deals.summary(), deals.telegram_state()
    except Exception as e:  # noqa: BLE001
        return False, None, None, f"модуль скидок не загрузился: {e}"
    from core import stores
    note = ("газеток " + ", ".join(f"{stores.STORES[k][0]}: {v['flyers']}" for k, v in s.get("stores", {}).items())
            + ("" if tg["ready"] else "; напоминания — после входа в Telegram"))
    return True, None if tg["ready"] else "python budget.py telegram", (s["updated"] or "")[:16] or None, note


def show_status():
    con = db()
    rs = runs(con, 5)
    if not rs:
        print("Обновлений ещё не было: python budget.py update")
    for r in rs:
        print(f"\n№{r['id']} {r['started'].replace('T', ' ')} ({TRIGGERS.get(r['trigger'], r['trigger'])}): "
              f"{STATUS_MARK.get(r['status'], '…')} {r['summary'] or 'идёт'}")
        for s in r["steps"]:
            print(f"   {STATUS_MARK.get(s['status'], '?')} {s['title']:<26} {s['summary'] or ''}"
                  + (f"  → {s['hint']}" if s["hint"] and s["hint"] not in (s["summary"] or "") else ""))
    sch = schedule_status()
    print("\nАвтозапуск: " + (f"каждый день в {sch['time']}, следующий {sch.get('next_run') or '—'}"
                              if sch.get("installed") else "выключен (python budget.py schedule on)"))


# ---------------------------------------------------------------- автозапуск (Планировщик заданий Windows)

def _ps(script: str) -> str:
    full = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8\n$ErrorActionPreference = 'Stop'\n"
            "$ProgressPreference = 'SilentlyContinue'\ntry {\n" + script +
            "\n} catch { Write-Output ('ERROR: ' + $_.Exception.Message); exit 1 }")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                        base64.b64encode(full.encode("utf-16-le")).decode()],
                       capture_output=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out, err = r.stdout.decode("utf-8", "replace").strip(), r.stderr.decode("utf-8", "replace").strip()
    if r.returncode != 0:
        msg = next((s[7:] for s in out.splitlines() if s.startswith("ERROR: ")), None)
        raise RuntimeError(msg or err[-500:] or out or f"PowerShell: код {r.returncode}")
    return out


def pythonw() -> str:
    """Тот же Python, что и сейчас, но без окна консоли."""
    w = Path(sys.executable).with_name("pythonw.exe")
    return str(w if w.exists() else sys.executable)


def schedule_on(at: str = "07:30"):
    if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", at):
        raise SystemExit("Время в формате ЧЧ:ММ, например 07:30")
    q = lambda s: str(s).replace("'", "''")  # noqa: E731
    # не уснуть посреди обновления просит само обновление (stay_awake); лимит 12 ч — запасной: если ноутбук всё же
    # «заморозил» запуск (закрыли крышку), тот продолжится после пробуждения, а не будет снят Windows (с 2 ч снимала).
    # Второй триггер — вход в Windows: если плановое обновление прервалось (Windows упала во сне, выключили) —
    # повторится; если прошло — запуск сразу выходит (caught_up). Не дали права на триггер входа — только ежедневный.
    _ps(f"""
$a = New-ScheduledTaskAction -Execute '{q(pythonw())}' -Argument '"{q(BUDGET / "budget.py")}" update --trigger schedule' -WorkingDirectory '{q(BUDGET)}'
$t = New-ScheduledTaskTrigger -Daily -At ([datetime]::Today.AddHours({int(at.split(":")[0])}).AddMinutes({int(at.split(":")[1])}))
$l = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\\$env:USERNAME"
$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 12)
$d = 'Домашний бюджет: обновить всё (budget.py update). Компьютер был выключен — запустится при включении; обновление прервалось — повторится при входе в Windows.'
try {{ Register-ScheduledTask -TaskName '{TASK}' -Action $a -Trigger @($t, $l) -Settings $s -Description $d -Force -ErrorAction Stop | Out-Null }}
catch {{ Register-ScheduledTask -TaskName '{TASK}' -Action $a -Trigger $t -Settings $s -Description $d -Force | Out-Null }}
""")
    con = db()
    set_meta(con, "schedule_at", f"{int(at.split(':')[0]):02d}:{at.split(':')[1]}")
    con.commit()
    return schedule_status()


def schedule_off():
    _ps(f"Unregister-ScheduledTask -TaskName '{TASK}' -Confirm:$false -ErrorAction SilentlyContinue")
    return schedule_status()


def schedule_status() -> dict:
    try:
        out = _ps(f"""
$t = Get-ScheduledTask -TaskName '{TASK}' -ErrorAction SilentlyContinue
if (-not $t) {{ '{{"installed": false}}'; exit }}
$i = $t | Get-ScheduledTaskInfo
$f = {{ param($d) if ($d -and $d.Year -gt 2000) {{ $d.ToString('s') }} else {{ $null }} }}
[pscustomobject]@{{ installed = $true; state = "$($t.State)"; start = "$($t.Triggers[0].StartBoundary)";
  logon = [bool]($t.Triggers | Where-Object {{ $_.CimClass.CimClassName -eq 'MSFT_TaskLogonTrigger' }});
  limit = "$($t.Settings.ExecutionTimeLimit)";
  last_run = (& $f $i.LastRunTime); last_result = $i.LastTaskResult; next_run = (& $f $i.NextRunTime) }} | ConvertTo-Json -Compress
""")
        s = json.loads(out.splitlines()[-1])
    except (RuntimeError, ValueError, IndexError, subprocess.TimeoutExpired) as e:
        return {"installed": False, "error": str(e)[:300]}
    if s.get("installed"):
        m = re.search(r"T(\d\d:\d\d)", s.get("start") or "")
        s["time"] = m.group(1) if m else None
        # 0 — успешно, 267011 — ещё не запускалось, 267009 — выполняется сейчас
        s["last_ok"] = s.get("last_result") in (0, 267011, 267009)
        # задача от старой версии: без повтора при входе и с лимитом 2 ч — пересохранить
        s["stale"] = not s.get("logon") or s.get("limit") != "PT12H"
    return s


def main(argv: list[str]):
    args, trigger = list(argv), "manual"
    if "--trigger" in args:
        i = args.index("--trigger")
        trigger = args[i + 1] if i + 1 < len(args) else trigger
        del args[i:i + 2]
    if args[:1] == ["status"]:
        show_status()
        return
    unknown = [a for a in args if a not in TITLES]
    if unknown:
        raise SystemExit(f"Нет такого шага: {', '.join(unknown)}. Шаги: {', '.join(TITLES)}")
    run(trigger, args or None)


def schedule_main(argv: list[str]):
    cmd = argv[0] if argv else "status"
    if cmd == "on":
        s = schedule_on(argv[1] if len(argv) > 1 else "07:30")
        print(f"Автозапуск включён: каждый день в {s.get('time')}, следующий запуск {s.get('next_run')}. "
              "Если компьютер в это время выключен — обновление запустится при включении.")
    elif cmd == "off":
        schedule_off()
        print("Автозапуск выключен.")
    else:
        s = schedule_status()
        if s.get("installed"):
            print(f"Автозапуск: каждый день в {s['time']} ({s['state']}), последний запуск {s.get('last_run') or '—'}, "
                  f"следующий {s.get('next_run') or '—'}")
        else:
            print("Автозапуск выключен. Включить: python budget.py schedule on 07:30" +
                  (f"\n({s['error']})" if s.get("error") else ""))
