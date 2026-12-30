"""Газетка Kaufland: крупная цена акции в PDF без запятой, ценник справа от описания или под ним, плашка «KUP 2+1»
над своей панелью, групповые акции «WSZYSTKIE …», цена за штуку из упаковки. Блоки — как их отдаёт PDF:
[x0, y0, x1, y1, текст]."""
from core import kaufland_deals as K

FLYER = {"name": "Gazetka", "start": "2030-10-10", "end": "2030-10-16", "products": []}


def deal(blocks, name):
    page = {"w": 553, "h": 780, "blocks": blocks}
    hit = next(b for b in blocks if name in b[4])
    return K.build_deal(FLYER, "test", 0, page, hit)


def test_big_price_formats():
    assert K.big_prices(["tylko", "349", "49"])[0] == [3.49]
    assert K.big_prices(["14", "1499", "99"])[0] == [14.99]
    assert K.big_prices(["12", "12,99", "99"])[0] == [12.99]  # крупная, хоть и с запятой
    assert K.big_prices(["29 99"])[0] == [29.99] and K.big_prices(["169"])[0] == [1.69]
    assert K.big_prices(["825", "g"])[0] == [] and K.big_prices(["8,99*"])[0] == []  # вес на банке; мелкая цена
    # целая часть отдельной строкой перед склеенной ценой — не цена «1,29»
    assert K.big_prices(["tylko", "129", "12990", "90"])[0] == [129.9]
    assert K.big_prices(["tylko", "104", "10490", "90"])[0] == [104.9]


def test_starred_old_price():
    """«3,29 *» (с пробелом) — «было»; «* cena przed obniżką» под «(=1 kg 12,45)» — сноска к нему, а не к цене за кг.
    Из двух скидок рядом — та, что сходится с ценами (слева — соседа)."""
    blocks = [[28, 416, 101, 474, "INNY\nSerek\n200 g opakowanie\n(=1 kg 24,95)\n* cena przed obniżką"],
              [110, 423, 158, 446, "-31%"], [113, 457, 155, 488, "499\n99"], [137, 446, 160, 456, "7,29 *"],
              [104, 417, 162, 447, "-31%"],
              [194, 416, 258, 474, "TESTOWY\nSer topiony\n130 g opakowanie\n(=1 kg 23,00)"],
              [290, 423, 338, 446, "-18%"], [294, 457, 335, 488, "299\n99"], [317, 446, 340, 456, "3,65 *"],
              [194, 476, 257, 483, "* cena przed obniżką"]]
    for name, want in (("INNY", (4.99, 7.29, 31)), ("TESTOWY", (2.99, 3.65, 18))):
        d = deal(blocks, name)
        assert (d["price"], d["old_price"], d["discount"], d["printed"]) == (*want, True)
    # «799 / 13,49*» одним блоком — «было» этой цены; цена за кг — не «было»
    d = deal([[366, 654, 434, 724, "TESTOWA\nKarma\n4 x 85 g\nopakowanie\n(z kartą =100 g 2,35)"],
              [459, 661, 520, 695, "799\n13,49*"]], "TESTOWA")
    assert (d["price"], d["old_price"], d["discount"]) == (7.99, 13.49, 41)
    # цены со звёздочкой без крупной цены — не цена акции
    assert deal([[20, 400, 90, 470, "TESTOWE\nCiastka\nróżne rodzaje\n200 g opakowanie"],
                 [100, 440, 130, 450, "15,99 *"]], "TESTOWE")["price"] is None


def test_second_product_unit_price_and_group_percent():
    """«(przy 2 opak. =1 kg 14,51)» — цена при покупке двух: 3,99. Ценник 9,99 над «WSZYSTKIE ŚLEDZIE −30%» — шинки
    слева, а не групповой акции."""
    assert abs(K.expected_prices("Ciasto\n275 g opakowanie\n(przy 2 opak. =1 kg 14,51)\n(cena reg. =1 kg 23,60)")[0][0]
               - 3.99) < 0.01
    blocks = [[298, 412, 347, 517, "TESTOWA\nSzynka\nopakowanie\nvacuum\n1 kg"],
              [477, 495, 534, 537, "do 3 kg\n999\n15,95*"],
              [319, 575, 535, 633, "WSZYSTKIE\nŚLEDZIE\nZ NASZEJ LADY\n-30%"]]
    d = deal(blocks, "TESTOWA")
    assert (d["price"], d["old_price"]) == (9.99, 15.95) and deal(blocks, "ŚLEDZIE")["price"] is None


def test_bundle_beside_its_product():
    """«KUP 1+1 GRATIS» слева от описания, на его высоте, — его плашка, а не товара ниже."""
    blocks = [[40, 298, 104, 349, "GRATIS\n1+1"], [124, 324, 150, 342, "Testowe kiwi\nsztuka"],
              [150, 407, 230, 461, "Testowe\ngrzyby\nluzem\n1 kg\n* cena przed \nobniżką"],
              [209, 519, 250, 551, "999\n99"], [228, 508, 255, 518, "15,99 *"], [197, 479, 259, 510, "-37%"]]
    assert deal(blocks, "kiwi")["bundle"] and not deal(blocks, "grzyby")["bundle"]
    assert deal(blocks, "grzyby")["old_price"] == 15.99


def test_app_coupon_price_above_its_description():
    """Купон в приложении: «1 za 16,99 zł» и «Cena standardowa art. 19,99 zł» — над описанием своего товара, «Kuponu
    można użyć…» и «AKTYWUJ KUPON» — под ним, ниже — купон следующего. «50 gr» — цена 0,50."""
    blocks = [[397, 180, 511, 205, "1 za 11,99 zł"], [397, 214, 511, 222, "Cena standardowa art. 13,99 zł"],
              [401, 243, 465, 261, "Jeżyny\n125 g opakowanie"],
              [400, 270, 506, 285, "Kuponu można użyć wielokrotnie\nWażny od 10.10.2030 do 16.10.2030"],
              [407, 291, 491, 301, "AKTYWUJ KUPON"],
              [399, 344, 509, 369, "1 za 16,99 zł"], [397, 378, 512, 386, "Cena standardowa art. 19,99 zł"],
              [401, 396, 457, 423, "Nektarynki\nluzem\n1 kg"],
              [400, 434, 506, 449, "Kuponu można użyć wielokrotnie\nWażny od 10.10.2030 do 16.10.2030"],
              [407, 455, 491, 465, "AKTYWUJ KUPON"],
              [404, 508, 504, 533, "1 za 3,99 zł"], [397, 542, 512, 550, "Cena standardowa art. 5,99 zł"],
              [401, 570, 480, 587, "Daktyle\n200 g opakowanie"],
              [400, 598, 506, 613, "Kuponu można użyć wielokrotnie\nWażny od 10.10.2030 do 16.10.2030"],
              [407, 619, 491, 629, "AKTYWUJ KUPON"]]
    for name, want in (("Jeżyny", (11.99, 13.99, 14)), ("Nektarynki", (16.99, 19.99, 15)), ("Daktyle", (3.99, 5.99, 33))):
        d = deal(blocks, name)
        assert (d["price"], d["old_price"], d["discount"]) == want, name
        assert d["conditions"] == ["нужен купон в приложении Kaufland"], name
    blocks = [[422, 561, 509, 597, "50 gr"], [406, 604, 494, 622, "Cena na spróbowanie\nnaszych świeżych ofert"],
              [406, 626, 502, 643, "Brioszka\n60 g sztuka"], [406, 648, 502, 661, "Cena z Kaufland Card XTRA.\nLimit 1 szt."],
              [412, 685, 500, 696, "AKTYWUJ KUPON"], [415, 722, 525, 730, "Cena standardowa art. 2,49 zł"]]
    d = deal(blocks, "Brioszka")
    assert (d["price"], d["old_price"]) == (0.5, 2.49)


def test_price_badge_right_and_below_and_old_by_discount():
    """Ценник справа от описания — его, даже если слева ближе другое описание; «было» — та мелкая цена, что
    сходится с «−21%»; ценник между двумя описаниями в колонке — того, что над ним."""
    blocks = [[14, 442, 79, 489, "TESTOWA\nBułka tarta\n250 g opakowanie\n(=1 kg 11,96)"],
              [119, 420, 167, 443, "-21%"], [122, 462, 163, 494, "299\n99"], [150, 444, 169, 454, "3,79"],
              [187, 433, 268, 489, "TESTOWE\nWafle ryżowe\n90 g opakowanie\n(=100 g 2,66)"],
              [286, 361, 346, 377, "SUPERCENA"], [297, 379, 340, 422, "tylko\n239\n39"],
              [474, 245, 520, 302, "TESTOWE\nMasło klarowane\n500 g opakowanie\n(=100 g 2,80)"],
              [467, 331, 523, 373, "tylko\n13\n1399\n99"],
              [473, 388, 520, 464, "TESTOWE\nLody\n465 ml opakowanie\n(=100 ml \n4,08)"],
              [459, 477, 536, 514, "-40%"], [470, 531, 526, 563, "18\n1899\n99"], [501, 512, 525, 523, "31,99"]]
    d = deal(blocks, "Bułka")
    assert (d["price"], d["old_price"], d["discount"]) == (2.99, 3.79, 21)
    d = deal(blocks, "Wafle")
    assert (d["price"], d["discount"]) == (2.39, None)
    assert deal(blocks, "Masło")["price"] == 13.99
    d = deal(blocks, "Lody")
    assert (d["price"], d["old_price"], d["discount"]) == (18.99, 31.99, 40)  # 40,6% — у Kaufland «−40%»


def test_bundle_banner_goes_to_panel_below():
    """«KUP 2+1» между товаром сверху и групповой акцией снизу — групповой; товар сверху без «2+1»."""
    blocks = [[194, 451, 258, 488, "TESTOWE\nBomboniera\n250 g opakowanie\n(=100 g 5,60)"],
              [278, 455, 343, 491, "13 99"], [273, 387, 348, 457, "19,79\nnajniższa cena \nz 30 dni przed \nobniżką\n29%\nTANIEJ!"],
              [199, 509, 216, 542, "KUP"], [215, 509, 338, 544, "GRATIS\n2+1\nNAJTAŃSZA"],
              [187, 576, 280, 635, "WSZYSTKIE \nPRZEKĄSKI \nMARKI \nTESTOWE"]]
    d = deal(blocks, "Bomboniera")
    assert (d["price"], d["old_price"], d["discount"], d["conditions"]) == (13.99, 19.79, 29, [])
    g = deal(blocks, "WSZYSTKIE")
    assert g["title"] == "Wszystkie przekąski marki Testowe" and g["conditions"] == ["купи 2 + 1 бесплатно"]
    assert g["discount"] == 33 and g["bundle"]


def test_multipack_price_per_can_from_merged_block():
    """Склеенный блок ценников трёх колонок: «1 puszka w 4-paku tylko / 379» — цена банки того пива, у которого
    сходится с ценой за литр; у соседа — своя «SUPERCENA 7,99»."""
    blocks = [[115, 420, 175, 477, "TESTOWE\nPiwo 6% alk.\n4 x 0,5 l puszka\n2 l opakowanie\n(=1 l 7,58)"],
              [294, 422, 362, 478, "INNE\nPiwo ciemne\n0,5 l puszka\n(=1 l 15,98)"],
              [124, 507, 526, 554, "1 puszka\nw 4-paku tylko\n379\n79"], [303, 509, 346, 553, "tylko\n799\n99"]]
    d = deal(blocks, "TESTOWE")
    assert d["price"] == 3.79 and d["conditions"] == ["цена за 1 шт. при покупке упаковки (4 шт.)"]
    assert deal(blocks, "INNE")["price"] == 7.99


def test_expected_prices_for_several_sizes():
    """Цена сверяется со всеми фасовками описания: пары «300/245 g (=100 g 3,00/3,67)», масса без заливки «285/340 g»,
    «150 g + 25 g», «20 x 2/1,8 g», банка из «4 x 0,5 l»; размер соседа, склеенный с описанием, не берётся."""
    def near(text, price):
        exps, eachs = K.expected_prices(text)
        return any(abs(price - e) / e <= 0.12 for e in exps + eachs)
    assert near("TESTOWE\nCukierki\n300/245 g opakowanie\n(=100 g 3,00/3,67)", 8.99)
    assert near("TESTOWA\nKukurydza\n285/340 g puszka\n(=100 g 1,40)", 3.99)
    assert near("TESTOWY\nTwaróg\n150 g + 25 g opakowanie\n(=1 kg 14,80)", 2.59)
    assert near("TESTOWA\nHerbata\n20 x 2/1,8 g opakowanie\n(=100 g 13,73/15,25)", 5.49)
    assert near("TESTOWY\nŻel\n300–75 ml/10 g opakowanie\n(=100 ml 6,66–26,65 / /100 g 199,90)", 19.99)
    assert near("TESTOWE\nPiwo\n4 x 0,5 l puszka\n2 l opakowanie\n(=1 l 5,98)", 2.99)
    assert near("TESTOWE\nPiwo\n4 x 0,5 l puszka\n2 l opakowanie\n(=1 l 5,98)", 11.96)
    assert not near("TESTOWY\nSer\n100 g\nChleb\n500 g sztuka\n(=100 g 0,80)", 3.99)  # цена хлеба соседа


def test_price_of_upper_neighbour_touching_description_top():
    """Ценник товара сверху задевает верх описания под ним на пару точек — он всё равно верхнего; у нижнего свой."""
    blocks = [[207, 464, 277, 513, "TESTOWA\nMgiełka\n100 ml opakowanie"],
              [210, 540, 271, 583, "tylko\n29\n29 99\n99"],
              [151, 581, 220, 649, "TESTOWE\nMydło do rąk\n300/200 ml\nopakowanie\n(=100 ml 6,66/10,00)"],
              [151, 676, 207, 718, "tylko\n19\n19 99\n99"]]
    assert deal(blocks, "Mgiełka")["price"] == 29.99
    assert deal(blocks, "Mydło")["price"] == 19.99


def test_xtra_coupon_and_card_label():
    """Купон Xtra «0,01 / −500» с плашкой «TYLKO Z KARTĄ» над ним — в стопке с ценником своего товара; сама цена
    без карты. Плашка над групповой акцией — карта для всей акции."""
    blocks = [[187, 433, 268, 489, "TESTOWE\nWafle\n90 g opakowanie\n(=100 g 2,66)"],
              [297, 379, 340, 422, "tylko\n239\n39"], [285, 429, 311, 442, "TYLKO \nZ KARTĄ"],
              [294, 448, 343, 485, "0,01\n-500"],
              [370, 451, 434, 489, "INNA\nPizza\n130 g opakowanie\n(=100 g 6,15)"], [450, 500, 500, 540, "tylko\n799\n99"],
              [280, 580, 303, 591, "TYLKO \nZ KARTĄ"], [279, 603, 413, 644, "WSZYSTKIE ARTYKUŁY \nMARKI TESTOWE"],
              [300, 650, 420, 690, "GRATIS\n1+1"]]
    d = deal(blocks, "Wafle")
    assert d["price"] == 2.39 and d["conditions"] == ["за 0,01 zł по купону Xtra в приложении Kaufland (500 баллов)"]
    assert deal(blocks, "Pizza")["conditions"] == []
    assert deal(blocks, "WSZYSTKIE")["conditions"][0] == "цена с картой Kaufland Card"


def test_search_brand_with_ampersand():
    """«m&m», «m&m's» и «ben jerry» находят «M&M’S» и «BEN & JERRY’S» (раньше «&» делил название на буквы)."""
    page = {"w": 553, "h": 780, "blocks": [[100, 100, 180, 150, "M&M’S\nDraże\n250 g opakowanie\n(=1 kg 51,96)"],
                                           [190, 120, 240, 160, "12 99"],
                                           [300, 100, 380, 150, "BEN & JERRY’S\nLody\n465 ml opakowanie\n(=1 l 40,84)"],
                                           [390, 120, 440, 160, "18 99"]]}
    index = {"flyers": {"test": dict(FLYER, start="2099-01-01", end="2099-01-07", pages=[page])}}
    for q in ("m&m", "M&M's"):
        assert [d["price"] for d in K.search(index, q)] == [12.99], q
    assert [d["price"] for d in K.search(index, "ben jerry")] == [18.99]


def test_replaced_pdf_downloaded_again(monkeypatch, tmp_path):
    """Тот же номер газетки, но PDF заменили (другой размер файла) — скачиваем заново; тот же размер — нет."""
    M = K.L()
    monkeypatch.setattr(K, "INDEX", tmp_path / "index.json")
    monkeypatch.setattr(K, "HISTORY", tmp_path / "history.json")
    monkeypatch.setattr(K, "flyer_ids", lambda: ["test"])
    size = {"v": 100}

    class Resp:
        def json(self):
            return {"flyer": {"id": "x1", "name": "Gazetka", "startDate": "2099-01-01", "endDate": "2099-01-07",
                              "pdfUrl": "pdf", "fileSize": size["v"]}}
    monkeypatch.setattr(K.requests, "get", lambda *a, **k: Resp())
    got = []
    monkeypatch.setattr(M, "extract_pdf", lambda url, **kw: got.append(url) or [])
    K.update(verbose=False)
    K.update(verbose=False)
    assert len(got) == 1
    size["v"] = 200
    K.update(verbose=False)
    assert len(got) == 2


def test_pdf_block_cut_into_columns():
    """PyMuPDF склеивает в один блок строки соседних колонок в одну высоту («29 99» одного товара и «Ananas / sztuka»
    правее) — режем по колонкам; строки одного ценника («39,99» над «25%») остаются вместе."""
    L = K.L()

    def line(x0, y0, x1, y1, text):
        return {"bbox": (x0, y0, x1, y1), "spans": [{"text": text}]}
    merged = {"bbox": (271, 699, 424, 735), "lines": [line(393, 715, 424, 724, "Ananas"), line(393, 725, 416, 733, "sztuka"),
                                                       line(271, 699, 341, 735, "29 99")]}
    assert [b[:5] for b in L.column_blocks(merged)] == [[271, 699, 341, 735, "29 99"],
                                                       [393, 715, 424, 733, "Ananas\nsztuka"]]
    badge = {"bbox": (268, 630, 344, 694), "lines": [line(319, 683, 344, 693, "39,99"), line(269, 682, 299, 688, "cena przed"),
                                                      line(268, 630, 343, 669, "25%")]}
    assert [b[:5] for b in L.column_blocks(badge)] == [[268, 630, 344, 694, "39,99\ncena przed\n25%"]]


def test_big_price_only_in_price_font():
    """Крупная цена Kaufland набрана Kaufland-Heavy («tylko / 399 / 99», копейки мельче). Число другим шрифтом рядом
    с описанием («1400 / pkt» — баллы) — не цена 14,00. Без шрифтов (индекс старого формата) — по виду строк, как раньше."""
    desc = [40, 100, 120, 140, "TESTOWY\nNapój\n0,5 l butelka", [["Kaufland-Bold+", 9]] * 3]
    points = [40, 142, 80, 160, "1400\npkt", [["Kaufland-Medium", 12], ["Kaufland-Medium", 8]]]
    tag = [128, 110, 180, 140, "tylko\n399\n99", [["Kaufland-Bold", 10], ["Kaufland-Heavy", 32], ["Kaufland-Heavy", 16]]]
    assert deal([desc, points, tag], "Napój")["price"] == 3.99
    assert deal([b[:5] for b in (desc, points, tag)], "Napój")["price"] == 14.0
