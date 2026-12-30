"""Газетка Lidl: цена нарисована картинкой, в ячейке — «−50%» и цены соседнего товара. Обычная цена берётся из блока
самого товара, цена по акции — из его цены за кг, скидка пересчитывается."""
from core import deals

L = deals.mod()
FLYER = {"name": "Gazetka", "start": "2030-10-12", "end": "2030-10-14", "products": []}


def block(x0, y0, x1, y1, text):
    return [x0, y0, x1, y1, text]


def test_neighbour_discount_does_not_leak():
    neighbour = block(100, 900, 400, 1000, "PILOS\nSer gouda w kawałku\n1 kg\n* cena przed obniżką/\ncena poza promocją:\n29,99/opak.")
    hit = block(450, 900, 750, 1000, "PILOS\nSer gouda tarty, XXL\n500 g\n1 kg = 27,98\n* cena przed obniżką/\n"
                                     "cena poza promocją:\n15,99/opak., 1 kg = 31,98")
    badges = [block(100, 1010, 250, 1040, "-50%"), block(260, 1010, 380, 1040, "29,99*"),
              block(450, 1010, 600, 1040, "-12%"), block(610, 1010, 700, 1040, "15,99*")]
    page = {"h": 1400, "blocks": [neighbour, hit] + badges}
    d = L.build_deal(FLYER, "gazetka-test", 0, page, hit)
    assert (d["price"], d["old_price"], d["discount"]) == (13.99, 15.99, 12)


def test_pack_qty():
    assert L.pack_qty("500 g", "kg") == 0.5 and L.pack_qty("4 x 150 g", "kg") == 0.6
    assert L.pack_qty("165 g, 175 g", "kg") == 0.165  # варианты веса — цена за кг в газетке по первому
    assert L.pack_qty("33-45 g", "kg") is None and L.pack_qty("100 g = 4,61-4,47", "kg") is None
    assert L.pack_qty("500 ml", "kg") is None  # другая единица


def test_dates_from_badge_under_title_and_visible_header():
    """Даты акции: у товара на странице-сетке своя плашка — сразу под названием (над ним — плашка соседа);
    «шапка» страницы, лежащая на тексте шаблона, — та, что нарисована позже (видимая); широкая «шапка» следующего
    раздела под товаром — не его."""
    upper = block(325, 208, 416, 275, "Mandarynki, luzem\n1 kg\n* cena przed obniżką/\ncena poza promocją: 1 kg = 9,99")
    fillet = block(325, 394, 452, 471, "RZEŹNIK\nPolski kurczak – filety z piersi, XXL\n1 kg\n* cena przed obniżką/\n"
                                       "cena poza promocją: 1 kg = 24,80")
    grid = {"w": 468, "h": 791, "blocks": [
        upper, block(328, 283, 391, 306, "Od czw., 12.10 \ndo sob., 14.10"),
        fillet, block(328, 479, 386, 501, "Od pt., 13.10\ndo sob., 14.10"),
        block(327, 506, 387, 545, "Aktywuj kupon  \ni zeskanuj aplikację\n-39%"), block(325, 541, 392, 584, "14,99")]}
    assert (L.build_deal(FLYER, "gazetka-test", 0, grid, fillet)["start"], L.build_deal(FLYER, "gazetka-test", 0, grid, upper)["start"]) \
        == ("2030-10-13", "2030-10-12")
    butter = block(14, 118, 168, 211, "PILOS\nMasło 82% Mleczna Krowa\n200 g\nCena przed obniżką/cena poza promocją: 4,99/opak.")
    header = {"w": 468, "h": 791, "blocks": [
        butter, block(14, 307, 127, 393, "2,49*"),
        block(123, 10, 345, 33, "Od czwartku, 12.10 do 14.10"),  # шаблон под плашкой
        block(134, 10, 334, 33, "Od piątku, 13.10 do 14.10")]}    # видимая плашка — нарисована позже
    assert L.build_deal(FLYER, "gazetka-test", 0, header, butter)["start"] == "2030-10-13"
    beer = block(14, 416, 143, 468, "Harnaś Jasne Pełne\n500 ml\nCena poza promocją: 3,49/szt.")
    sections = {"w": 468, "h": 791, "blocks": [
        block(109, 165, 359, 188, "Od poniedziałku, 9.10 do 14.10"), beer,
        block(109, 485, 359, 508, "Od poniedziałku, 9.10 do 21.10")]}  # раздел ниже
    assert L.build_deal(FLYER, "gazetka-test", 0, sections, beer)["end"] == "2030-10-14"
    # шаблон и видимая плашка в одном блоке — видна последняя фраза
    assert L.parse_dates("Od poniedziałku, 2.03 do 14.10\nOd poniedziałku, 9.10 do 14.10", FLYER)[0].isoformat() == "2030-10-09"
    assert L.parse_dates("Od pon., 9.10 \ndo śr., 11.10", FLYER)[1].isoformat() == "2030-10-11"


def page_of(*blocks):
    return {"w": 468, "h": 791, "blocks": list(blocks)}


def test_own_price_beats_lower_neighbour_price():
    """В карточку попадают ценники соседа, и самая низкая цена — его. Своя — строкой в самом блоке товара или та, что
    сходится с ценой за кг × фасовка; «было», скидка и условия соседа («przy zakupie 2») не берутся."""
    neighbour = block(130, 470, 240, 540, "TESTOWE\nBatoniki, 5-pak\n91 g\n100 g = 8,67\nNajniższa cena z 30 dni\n"
                                          "przed obniżką/cena poza promocją:\n9,29/opak.\n* cena za 1 opak. przy zakupie 2 opak.")
    hit = block(260, 560, 360, 600, "TESTOWE\nWafelki, 5-pak\n170 g\n100 g = 9,41")
    page = page_of(neighbour, block(200, 560, 250, 600, "7,89*"), block(260, 520, 340, 555, "15,99"), hit)
    d = L.build_deal(FLYER, "gazetka-test", 0, page, hit)
    assert (d["price"], d["old_price"], d["discount"], d["approx"], d["conditions"]) == (15.99, None, None, False, [])
    bagel = block(260, 560, 360, 610, "TESTOWY\nBublik\n80 g\n100 g = 2,49\n1,99")
    d = L.build_deal(FLYER, "gazetka-test", 0, page_of(block(200, 570, 250, 600, "1,19*"), bagel), bagel)
    assert (d["price"], d["old_price"]) == (1.99, None)


def test_price_under_own_date_badge():
    """Цена — под своей плашкой дат, а над описанием — цена товара сверху (28,99 при «было» 14,99): берётся своя."""
    hit = block(14, 540, 83, 625, "TESTOWY\nUdziec\n1 kg\n* cena przed obniżką/\ncena poza promocją:\n1 kg = 14,99\n"
                                  "Limit: 3 kg na paragon.")
    page = page_of(block(14, 450, 101, 504, "28,99"), block(107, 456, 136, 468, "32,99*"), block(31, 524, 53, 534, "Testowy"),
                   hit, block(17, 632, 99, 660, "Od pon., 8.10 \ndo ndz., 14.10"), block(17, 661, 125, 703, "14,99*\n-20%"),
                   block(14, 685, 91, 739, "11,99"))
    d = L.build_deal(FLYER, "gazetka-test", 0, page, hit)
    assert (d["price"], d["old_price"], d["discount"], d["approx"]) == (11.99, 14.99, 20, False)


def test_footer_is_not_a_bridge_to_neighbour_discount():
    """«1 + 1 gratis», «To wychodzi za sztukę 3,49»; сноска внизу страницы — не мост к «−32%» соседа справа."""
    hit = block(14, 668, 168, 730, "Testowe owoce\n1 szt.\nCena poza promocją: 6,99/szt. \n"
                                   "Cena za 1 szt. przy zakupie 2 szt.: 3,49/szt. \nLimit: 3 szt. gratis na kupon.")
    page = page_of(block(23, 521, 184, 584, "Aktywuj kupon i zeskanuj aplikację\n1 + 1 gratis"),
                   block(126, 585, 196, 612, "To wychodzi \nza sztukę"), block(18, 597, 93, 606, "Cena poza promocją"),
                   block(14, 604, 81, 658, "6,99"), block(126, 604, 185, 657, "3,49"), hit,
                   block(238, 662, 325, 703, "2,49*\n-32%"), block(235, 685, 295, 739, "1,69"),
                   block(158, 765, 453, 772, "Produkty prezentowane w materiale reklamowym znajdują się w sprzedaży"))
    d = L.build_deal(FLYER, "gazetka-test", 0, page, hit)
    assert (d["price"], d["old_price"], d["discount"], d["approx"]) == (3.49, 6.99, 50, False)


def test_regular_prices_side_by_side_are_not_old_and_new():
    """Страница обычных цен: у соседних товаров по своей цене, скидок нет — меньшая цена соседа не «стало», а своя
    не «было»."""
    a = block(20, 300, 120, 350, "TESTOWA\nMargaryna\n400 g\n1 kg = 21,23")
    b = block(130, 300, 230, 350, "INNA\nMargaryna\n250 g\n1 kg = 21,96")
    page = page_of(a, b, block(20, 360, 100, 410, "8,49"), block(130, 360, 210, 410, "5,49"),
                   block(20, 412, 70, 430, "Cena\nregularna"), block(130, 412, 180, 430, "Cena\nregularna"))
    for hit, price in ((a, 8.49), (b, 5.49)):
        d = L.build_deal(FLYER, "gazetka-test", 0, page, hit)
        assert (d["price"], d["old_price"], d["discount"], d["approx"]) == (price, None, None, False)


def test_card_above_description_belongs_to_upper_item():
    """Описание наверху своей карточки (своя плашка дат прямо под ним, ценник ниже): «−17%» и цена над описанием — низ
    карточки товара сверху. Скидка — та, что сходится со своими ценами; «1,99» пудинга сверху — не цена пишущих
    карандашей, их — «6,99»."""
    upper = block(14, 110, 129, 174, "TESTOWA\nKaczka – filet\n1 kg\n* cena przed obniżką/\ncena poza promocją: 1 kg = 34,99")
    hit = block(14, 316, 83, 390, "TESTOWA\nKaczka – nogi\n1 kg\n* cena przed obniżką/\ncena poza promocją: 1 kg = 32,99")
    page = page_of(upper, block(17, 181, 99, 209, "Od pon., 8.10 \ndo ndz., 14.10"), block(17, 210, 64, 241, "-17%"),
                   block(14, 235, 101, 288, "28,99"), block(107, 241, 136, 252, "34,99*"), hit,
                   block(17, 397, 99, 425, "Od pon., 8.10 \ndo ndz., 14.10"), block(17, 426, 65, 456, "-12%"),
                   block(14, 450, 101, 504, "28,99"), block(107, 456, 136, 468, "32,99*"))
    d = L.build_deal(FLYER, "gazetka-test", 0, page, hit)
    assert (d["price"], d["old_price"], d["discount"]) == (28.99, 32.99, 12)
    pudding = block(247, 350, 309, 435, "TESTOWY\nBudyń\n35 g\nróżne rodzaje\n100 g = 5,69")
    pens = block(253, 554, 310, 642, "TESTOWE\nPisaki cukrowe\nróżne rodzaje\n68-76 g\n100 g = 10,28-9,20")
    page = page_of(pudding, block(250, 442, 322, 457, "Od czw., 12.10"), block(250, 462, 327, 481, "Supercena"),
                   block(247, 478, 307, 532, "1,99"), block(271, 535, 309, 549, "Szukaj \nna standzie"), pens,
                   block(256, 650, 328, 664, "Od czw., 12.10"), block(256, 670, 334, 688, "Supercena"),
                   block(253, 686, 319, 739, "6,99"))
    d = L.build_deal(FLYER, "gazetka-test", 0, page, pens)
    assert (d["price"], d["old_price"], d["discount"], d["size"]) == (6.99, None, None, "68-76 g")


def test_description_at_bottom_of_its_card():
    """Бывает наоборот: описание внизу своей карточки («5 + 3 gratis» над ним, в нём — «Cena poza promocją: 4,79»), а под
    ним — плашка дат и «4 + 2 gratis» следующего товара. Описание подтверждает «было» 4,79 — карточка верхняя."""
    hit = block(246, 270, 377, 369, "TESTOWE\nPiwo jasne\n500 ml\nCena poza promocją: 4,79/pusz., 1 L = 9,58\n"
                                    "+ kaucja 0,50 zł")
    page = page_of(block(249, 198, 426, 268, "Cena poza promocją\n4,79\n5 + 3 gratis"), hit,
                   block(249, 380, 321, 408, "Od czw., 12.10\ndo sob., 14.10"),
                   block(249, 410, 430, 480, "Cena poza promocją\n3,99\n4 + 2 gratis"),
                   block(246, 482, 376, 581, "INNE\nPiwo ciemne\n500 ml\nCena poza promocją: 3,99/pusz., 1 L = 7,98"))
    d = L.build_deal(FLYER, "gazetka-test", 0, page, hit)
    assert (d["price"], d["old_price"]) == (2.99, 4.79) and d["conditions"][0].startswith("купи 5 — ещё 3")


def test_price_agreeing_with_old_and_discount_beats_neighbour_bundle():
    """«1 + 1 gratis» помидоров над маслом — не его: цена 2,99, «было» 4,99 и «−40%» карточки масла сходятся между собой.
    Групповая акция ниже («Wszystkie słodycze … Szczegóły promocji») — не мост к «Taniej drugi, tańszy −60%» под ней."""
    hit = block(317, 399, 429, 469, "TESTOWE\nMasło 82%\n200 g\nCena przed obniżką/\ncena poza promocją: 4,99/opak.")
    page = page_of(block(325, 302, 388, 385, "Aktywuj kupon\ni zeskanuj aplikację\n1 + 1\ngratis"),
                   block(395, 330, 463, 380, "Pomidory\ntruskawkowe\n500 g\nSzczegóły promocji dostępne na str. 20"),
                   hit, block(320, 472, 380, 484, "Aktywuj kupon\ni zeskanuj aplikację"),
                   block(320, 485, 388, 530, "4,99\n-40%"), block(320, 532, 372, 542, "przy zakupie 3"),
                   block(317, 547, 369, 590, "2,99"),
                   block(244, 600, 309, 640, "Wszystkie\nsłodycze Testowe\nSzczegóły promocji dostępne na str. 8."),
                   block(244, 645, 309, 700, "Taniej\ndrugi, tańszy\nprodukt\n-60%"))
    d = L.build_deal(FLYER, "gazetka-test", 0, page, hit)
    assert (d["price"], d["old_price"], d["discount"], d["approx"]) == (2.99, 4.99, 40, False)
    assert d["conditions"] == ["нужен купон Lidl Plus (активировать в приложении)", "przy zakupie 3"]


def test_price_agreeing_with_old_and_discount_beats_cheaper_neighbour_below():
    """Под сыром (8,99, «было» 14,99, «−40%») — плашка «1 + 1 gratis» и ценник 3,49 другого товара: самая низкая цена
    карточки и чужая «1 + 1» не берутся."""
    hit = block(241, 283, 320, 380, "TESTOWY\nSer w plastrach\n1 kg\n* cena przed obniżką/\ncena poza promocją:\n"
                                    "14,99/opak.")
    page = page_of(hit, block(244, 382, 356, 428, "14,99*\n-40%"), block(241, 411, 321, 465, "8,99"),
                   block(250, 467, 433, 555, "Aktywuj kupon\nTo wychodzi\nza opakowanie\n1 + 1 gratis"),
                   block(350, 556, 420, 590, "3,49"))
    d = L.build_deal(FLYER, "gazetka-test", 0, page, hit)
    assert (d["price"], d["old_price"], d["discount"], d["approx"]) == (8.99, 14.99, 40, False)
    assert d["printed"] and d["conditions"] == []


def test_pack_size_inside_line_and_old_price_not_from_neighbour_description():
    """«Sześciosztuk, 6 x 1,5 L» — фасовка (11,34 сходится с «1 L = 1,26» × 9 л), «1 L = 1,26» — не фасовка; «было 1,99»
    из описания сока рядом — не у воды; «6 x 1,89 zł za butelkę» — условие."""
    hit = block(150, 122, 223, 187, "TESTOWA\nWoda mineralna\nSześciosztuk, 6 x 1,5 L\n1 L = 1,26\n+ kaucja 3,00 zł")
    page = page_of(block(17, 96, 89, 111, "Od czw., 12.10"),
                   block(17, 115, 138, 144, "Sześciosztuk\n6 x 1,89 zł za butelkę"), hit, block(14, 142, 91, 196, "11,34"),
                   block(221, 190, 346, 260, "INNY\nSok\n300 ml\n1 L = 5,63\nCena przed obniżką: 1,99/but."))
    d = L.build_deal(FLYER, "gazetka-test", 0, page, hit)
    assert (d["price"], d["old_price"], d["approx"], d["size"]) == (11.34, None, False, "6 x 1,5 L")
    assert d["conditions"] == ["6 x 1,89 zł za butelkę"]
    assert L.pack_qty("6 x 1,5 l", "l") == 9.0
    # «8 x 2,99 zł za puszkę» в плашке упаковки пива — цена, а не описание товара с фасовкой
    assert not L.is_product_block(block(17, 314, 137, 361, "Ośmiosztuk\n8 x 2,99 zł za puszkę\n-33%"))
    assert L.is_product_block(block(14, 209, 138, 272, "TESTOWE\nPiwo\nOśmiosztuk, 8 x 500 ml\n1 L = 5,98"))


def test_badge_hanging_under_other_description_is_its():
    """«Taniej drugi, tańszy» висит под описанием пасты справа и выровнен по нему — не у прокладок слева, хоть и близко."""
    hit = block(163, 500, 302, 606, "TESTOWE\nPodpaski\n20 szt.\n1 szt. = 0,15\nCena poza promocją: 3,99/opak.")
    page = page_of(hit, block(321, 547, 413, 591, "Wszystkie pasty\ndo zębów Testowe\nSzczegóły promocji dostępne na str. 9."),
                   block(325, 600, 393, 685, "Zeskanuj aplikację\nTaniej\ndrugi, tańszy\nprodukt\n-50%"),
                   block(165, 614, 248, 641, "Od pon., 8.10 \ndo ndz., 14.10"),
                   block(168, 646, 260, 683, "3,99\nTaniej\nprzy zakupie 2"), block(163, 685, 235, 739, "2,99*"))
    d = L.build_deal(FLYER, "gazetka-test", 0, page, hit)
    assert (d["price"], d["old_price"], d["discount"]) == (2.99, 3.99, 25)
    assert d["conditions"] == ["przy zakupie 2"]


def test_old_format_index_read_again_and_history_rebuilt(monkeypatch, tmp_path):
    """Газетка из индекса старого формата (без «v») читается заново, с разрезанием блоков по колонкам; её прежние строки
    истории заменяются все (название могло распознаться иначе), строки других газеток остаются."""
    monkeypatch.setattr(L, "INDEX", tmp_path / "index.json")
    monkeypatch.setattr(L, "HISTORY", tmp_path / "history.json")
    monkeypatch.setattr(L, "flyer_slugs", lambda: ["gazetka-test"])
    meta = {"id": "x1", "size": 100, "name": "Gazetka", "start": "2099-01-01", "end": "2099-01-07", "products": []}
    L.save_json(L.INDEX, {"flyers": {"gazetka-test": dict(meta, pages=[])}})
    L.save_json(L.HISTORY, {"stara nazwa": [{"slug": "gazetka-test", "price": 1.0}], "inny": [{"slug": "inna", "price": 2.0}]})

    class Resp:
        def json(self):
            return {"flyer": {"id": "x1", "name": "Gazetka", "startDate": "2099-01-01", "endDate": "2099-01-07",
                              "pdfUrl": "pdf", "fileSize": 100}}
    monkeypatch.setattr(L.requests, "get", lambda *a, **k: Resp())
    page = page_of(block(20, 300, 120, 350, "TESTOWA\nMargaryna\n400 g\n1 kg = 21,23"), block(20, 360, 100, 410, "8,49"))
    got = []
    monkeypatch.setattr(L, "extract_pdf", lambda url, **kw: got.append(kw) or [page])
    L.update(verbose=False)
    L.update(verbose=False)  # тот же формат и размер файла — не качаем
    assert got == [{"split_columns": True}]
    hist = L.load_json(L.HISTORY, {})
    assert "stara nazwa" not in hist and hist["inny"] == [{"slug": "inna", "price": 2.0}]
    assert [r["price"] for r in hist["testowa margaryna"]] == [8.49]


def test_old_price_by_font_not_neighbours_big_price():
    """Цена акции Lidl набрана своим шрифтом (LidlFontPrice), «было» («5,99*») — другим (LidlFontPro-Book): крупная
    цена соседа в карточке — не «было». Без шрифтов (индекс старого формата) — по виду строк, как раньше."""
    small, price, old = ["LidlFontCondPro-Book", 7], ["LidlFontPrice-Pt", 40], ["LidlFontPro-Book", 15]
    desc = [20, 300, 120, 350, "TESTOWE\nCiastka owsiane\n200 g\nróżne rodzaje", [["LidlFontCondPro-Bold", 8]] * 2 + [small] * 2]
    blocks = [desc, [20, 360, 70, 400, "4,99", [price]], [75, 360, 110, 375, "5,99*", [old]],
              [125, 360, 175, 400, "6,99", [price]]]
    page = {"w": 468, "h": 791, "blocks": blocks}
    d = L.build_deal(FLYER, "gazetka-test", 0, page, desc)
    assert (d["price"], d["old_price"], d["discount"]) == (4.99, 5.99, 17)
    plain = {"w": 468, "h": 791, "blocks": [b[:5] for b in blocks]}
    d = L.build_deal(FLYER, "gazetka-test", 0, plain, plain["blocks"][0])
    assert (d["price"], d["old_price"]) == (4.99, 6.99)
