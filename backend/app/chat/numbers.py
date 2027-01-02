"""Figures said in words: "twenty five", "ikkis sau", "sava do hazaar", "2 and a half", "aadha kilo", "half dozen".

Everything that is a number comes out as a figure, whole. A number read in part ("twenty five bags" as 5) is the most
dangerous mistake this app can make, because the slip looks right. So the longest number phrase is read at once, and two
numbers side by side ("do teen bori") stay two figures, which makes the app ask."""
from __future__ import annotations

import re
from decimal import Decimal as D

ENGLISH = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                                      "sixteen seventeen eighteen nineteen".split())}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
# 1 to 99 the way they are typed in Roman letters, several spellings each
_HINDI = """1 ek|2 do|3 teen tin3|4 char chaar|5 paanch panch paach|6 chhe chhah chah che chhai|7 saat sat|8 aath aat|9 nau|10 das dus
11 gyarah gyaarah gyara|12 barah baarah bara|13 terah tera13|14 chaudah choudah chauda|15 pandrah pandra|16 solah sola|17 satrah satra satara
18 atharah athara atthara attharah|19 unnis unnees|20 bees bis|21 ikkis ikkees ikis|22 bais baees baais|23 teis teees tais|24 chaubis chaubees chobis
25 pachees pachis pacchis pachchis|26 chhabbis chabbis chabbees|27 sattais satais|28 atthais athais atthaees|29 untis unnatis untees|30 tees tis
31 ikattis iktis ikatis|32 battis batis|33 taintis tetis tentis|34 chauntis chautis|35 paintis paitis|36 chhattis chattis|37 saintis saitis
38 adtis artis|39 untalis untaalis|40 chalis chaalis chalees|41 iktalis|42 bayalis byalis|43 taintalis tetalis|44 chavalis chauvalis
45 paintalis paitalis|46 chhiyalis chiyalis|47 saintalis saitalis|48 adtalis artalis|49 unchas|50 pachas pachaas|51 ikyavan ikyawan|52 bavan baavan bawan
53 tirpan|54 chauvan chauwan|55 pachpan|56 chhappan chappan|57 sattavan satavan|58 atthavan athavan|59 unsath|60 saath60 sath60|61 iksath|62 basath
63 tirsath|64 chaunsath|65 painsath|66 chhiyasath|67 sadsath sarsath|68 adsath arsath|69 unhattar|70 sattar|71 ikhattar|72 bahattar|73 tihattar
74 chauhattar|75 pachhattar pichhattar pachattar|76 chhihattar|77 satattar|78 athhattar|79 unasi|80 assi|81 ikyasi|82 bayasi|83 tirasi|84 chaurasi
85 pachasi|86 chhiyasi|87 sattasi|88 atthasi|89 navasi|90 nabbe navve|91 ikyanve|92 banve|93 tiranve|94 chauranve|95 pachanve panchanve
96 chhiyanve|97 sattanve|98 atthanve|99 ninyanve ninyaanve"""
HINDI: dict[str, int] = {}
for _chunk in re.split(r"[|\n]", _HINDI):
    _n, *_words = _chunk.split()
    HINDI.update({re.sub(r"\d+$", "", w): int(_n) for w in _words})
SIMPLE: dict[str, D] = {**{k: D(v) for k, v in {**ENGLISH, **TENS, **HINDI}.items()},
                        "dedh": D("1.5"), "derh": D("1.5"), "dhai": D("2.5"), "dhaai": D("2.5"), "adhai": D("2.5"), "adhaai": D("2.5"), "dhaee": D("2.5")}
MULT = {"k": 1000, "thousand": 1000, "thousands": 1000, "hazaar": 1000, "hazar": 1000, "hajaar": 1000, "hajar": 1000, "hundred": 100, "hundreds": 100, "sau": 100,
        "lakh": 100000, "lakhs": 100000, "lac": 100000, "lacs": 100000, "crore": 10000000, "crores": 10000000, "karod": 10000000, "karor": 10000000}
PLUS = {"saadhe": D("0.5"), "sadhe": D("0.5"), "saade": D("0.5"), "sade": D("0.5"), "sava": D("0.25"), "sawa": D("0.25"), "savaa": D("0.25"),
        "paune": D("-0.25"), "pone": D("-0.25"), "pauney": D("-0.25"), "paun": D("-0.25")}
HALF = {"half", "aadha", "aadhi", "aadhe", "adha", "adhi", "adhe"}
# also everyday words or surnames: a number only right before a unit, a multiplier or rupees
AMBIGUOUS = {"do", "ek", "one", "saath", "sath", "das", "dus", "sat", "saat", "che", "chhai", "tin", "tees", "tis", "bis", "sola", "bara", "nau", "aat", "char",
             "teen", "k", "tais", "paach", "zero", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "chah", "aath", "paanch", "panch", "bees", "sattar", "assi", "satara"}
_TOKEN = re.compile(r"(?<![\w.])\.\d+|\d[\d,]*(?:\.\d+)?|[A-Za-z]+")
_RUPEE = r"rs|rupees?|rupaye|rupaya|rupay|rupey|inr"


def plain(n: D) -> str:
    return str(int(n)) if n == n.to_integral() else format(n.normalize(), "f")


def _figure(w: str) -> D:
    return D(w.replace(",", "").rstrip(".") if not w.startswith(".") else "0" + w)


def expand(text: str, unit: str) -> str:
    """Every number in words as a figure. `unit` is the pattern for a shop's units, so "do bori" is 2 and "de do" isn't."""
    counted = re.compile(rf"[\s-]*(?:{unit}|bori\w*|katt[ae]|peti\w*|dabb[ae]|dibb[ae]|tin|{_RUPEE}|per\s?cent|%|din|dinon?|days?|weeks?|months?|hafte|mahine|dozen|darjan|quintals?|tons?)\b|\s*%", re.IGNORECASE)
    text = text.replace("½", " 1/2").replace("¼", " 1/4").replace("¾", " 3/4")
    u = rf"(?:{unit}|bori|kat{{2}}a|peti|dabba|dozen|darjan)"
    text = re.sub(rf"\b(\d+)\s+(1/2|1/4|3/4)(?![/\d-])", lambda m: plain(D(m[1]) + {"1/2": D("0.5"), "1/4": D("0.25"), "3/4": D("0.75")}[m[2]]), text)
    text = re.sub(rf"(?<![\d/.-])(1/2|1/4|3/4)(?=\s*(?:a\s+)?{u}\b)", lambda m: {"1/2": "0.5", "1/4": "0.25", "3/4": "0.75"}[m[1]], text, flags=re.IGNORECASE)
    text = re.sub(r"(?<=[a-z])-(?=[a-z])", lambda m: " " if _joins(text, m.start()) else "-", text, flags=re.IGNORECASE)
    out, pos, i = [], 0, 0
    toks = list(_TOKEN.finditer(text))
    while i < len(toks):
        got = _read(text, toks, i, counted)
        if got is None:
            i += 1
            continue
        value, j, sign = got
        if i and toks[i - 1][0].lower() in SIMPLE and toks[i - 1].start() >= pos and not text[toks[i - 1].end():toks[i].start()].strip():
            out.append(text[pos:toks[i - 1].start()] + plain(SIMPLE[toks[i - 1][0].lower()]))      # "do teen bori": two or three, so both stay
            pos = toks[i - 1].end()
        out.append(text[pos:toks[i].start()] + sign + value)
        pos, i = toks[j - 1].end(), j
    text = "".join(out) + text[pos:]
    text = re.sub(rf"(?<![\w.])(\d+(?:\.\d+)?)\s+(?:dozens?|darjan)\s+(?=(?!eggs?\b)(?:{unit})\b)", lambda m: plain(D(m[1]) * 12) + " ", text, flags=re.IGNORECASE)
    text = re.sub(rf"\b(?:a|one|ek)\s+(?:dozen|darjan)\s+(?=(?:{unit})\b)", "12 ", text, flags=re.IGNORECASE)
    text = re.sub(r"(?<![\w.])(\d+)\s*(?:kgs?|kilos?|kilo)\s+(?:and\s+|aur\s+)?(\d{1,3})\s*(?:g|gm|gms|grams?)\b",
                  lambda m: plain(D(m[1]) + D(m[2]) / 1000) + " kg", text, flags=re.IGNORECASE)
    # "ek bori aur aadhi bori": one and a half
    return re.sub(rf"(?<![\w.])(\d+)\s+({unit}|bori|katta|peti)\s+(?:aur|and)\s+0\.5\s+\2\b", lambda m: f"{plain(D(m[1]) + D('0.5'))} {m[2]}", text, flags=re.IGNORECASE)


def _joins(text: str, at: int) -> bool:
    a, b = re.search(r"([A-Za-z]+)$", text[:at]), re.match(r"([A-Za-z]+)", text[at + 1:])
    return bool(a and b and a[1].lower() in SIMPLE and (b[1].lower() in SIMPLE or b[1].lower() in MULT))


def _read(text, toks, i, counted) -> tuple[str, int, str] | None:
    """The whole number starting at token i: (figure, the token after it, "₹" when it can only be money)."""
    j, total, cur, last, in_words, plus = i, D(0), None, None, False, D(0)
    cur_word, parts = "", 0

    def near(k: int) -> bool:                              # only spaces between this token and the one before it
        return k == i or re.fullmatch(r"[\s-]*", text[toks[k - 1].end():toks[k].start()]) is not None
    while j < len(toks) and near(j):
        w = toks[j][0].lower()
        if w in ("and", "aur", "n") and j > i and j + 1 < len(toks) and near(j + 1):
            nxt = toks[j + 1][0].lower()
            k = j + 2 if nxt == "a" and j + 2 < len(toks) and toks[j + 2][0].lower() in HALF else j + 1
            if toks[k][0].lower() in HALF:
                cur = (cur or D(0)) + D("0.5")             # "2 and a half"
                in_words, j = True, k + 1
                continue
            if last and cur is None and nxt in SIMPLE and nxt not in ("ek", "do"):          # "one hundred and twenty"
                j += 1
                continue
            break
        if w in PLUS and cur is None and not plus and j + 1 < len(toks) and (toks[j + 1][0].lower() in SIMPLE or toks[j + 1][0][0].isdigit()
                                                                              or (toks[j + 1][0].lower() in MULT and PLUS[w] == D("0.25"))):
            plus, in_words = PLUS[w], True
            if toks[j + 1][0].lower() in MULT:             # "sava lakh", "sava sau"
                cur = D(1) + plus
                plus = D(0)
            j += 1
            continue
        if w in PLUS and abs(PLUS[w]) == D("0.25") and cur is None and last is None and not plus and re.match(r"\s*(?:kgs?|kilos?|lit(?:re|er)s?|met(?:re|er)s?|quintals?|dozen|darjan)\b", text[toks[j].end():], re.IGNORECASE):
            cur, in_words = D(1) + PLUS[w], True           # "sava kilo" is 1.25, "paun kilo" is 0.75
            j += 1
            break
        if w in HALF and cur is None and last is None:
            after = text[toks[j].end():]
            if counted.match(after) or re.match(r"\s+a\s+(?:dozen|kg|kilo|bag|packet)\b", after, re.IGNORECASE):
                cur, in_words = D("0.5"), True
                j += 1
                if j < len(toks) and toks[j][0].lower() == "a":
                    j += 1
            break
        if w[0].isdigit() or w[0] == "." or w in SIMPLE:
            word = not (w[0].isdigit() or w[0] == ".")
            v = SIMPLE[w] if word else _figure(w)
            if cur is not None:
                if word and w in ENGLISH and 0 < v < 10 and cur_word in TENS and cur == TENS[cur_word]:
                    cur += v                               # "twenty five"
                    cur_word = ""
                    j += 1
                    continue
                break
            if last is not None and (v >= last or (not word and last <= 100 and v >= 100)):
                break
            if last is not None and not word and not in_words:
                break                                      # "2 lakh 500": two figures, so the app asks
            cur, cur_word, plus = v + plus, w if word else "", D(0)
            in_words = in_words or word
            j += 1
            continue
        if w in MULT:
            if w == "k" and not (j > i and toks[j - 1][0][-1].isdigit()):
                break
            m = MULT[w]
            if cur is None:
                if last is not None or w == "k":
                    break
                if not counted.match(text[toks[j].end():]) and not re.match(r"\s+(?:mile|mila|diye|diya|liye|aaye|ki|ka|ke|me|mein)\b", text[toks[j].end():], re.IGNORECASE):
                    break
                cur = D(1)                                 # "sau rupaye", "hazaar rupaye"
            if last is not None and m >= last:
                if last == 100 and m >= 1000 and parts == 1:          # "two hundred fifty thousand"
                    total, cur, last = (total + cur) * m, None, m
                    j += 1
                    continue
                break
            total, cur, last, in_words, parts = total + cur * m, None, m, True, parts + 1
            j += 1
            continue
        break
    while j > i and toks[j - 1][0].lower() in ("and", "aur", "n"):
        j -= 1
    if j == i or not in_words or (cur is None and last is None):
        return (plain(_figure(toks[i][0])), i + 1, "") if toks[i][0].startswith(".") else None
    after = text[toks[j - 1].end():]
    if j == i + 1 and toks[i][0].lower() in AMBIGUOUS and not counted.match(after):
        return None
    if j == i + 1 and toks[i][0].lower() in ("do", "tin", "ek") and re.match(r"\s+tin\b", after, re.IGNORECASE) is None and not counted.match(after):
        return None
    value = total + (cur or D(0))
    end = toks[j - 1][0].lower()
    money = (end in MULT and MULT[end] >= 1000 and end not in ("thousand", "thousands") and not end.startswith("ha") and not end.startswith("kar")
             and not re.search(r"(?:₹|rs\.?|inr|@|\bat)\s*$", text[:toks[i].start()], re.IGNORECASE)
             and not re.match(r"\s*(?:rs\b|rupees|rupaye|bags?|tins?|cartons?|packets?|packs?|box|kgs?|litres?|pieces?|units?|bori|peti)", after, re.IGNORECASE))
    return plain(value), j, "₹" if money else ""


def words_left(text: str) -> list[str]:
    """Number words still in a message after expand(): something wasn't understood."""
    return [w for w in re.findall(r"[a-z]+", text.lower())
            if (w in SIMPLE and w not in AMBIGUOUS) or w in PLUS or w in HALF or w in ("hazaar", "hazar", "sau", "hundred", "thousand", "thousands", "lakh", "lakhs", "crore", "quarter")]


# the same words in Hindi letters, for voice typing
DEV = {k: v for k, v in zip(
    "एक दो तीन चार पांच पाँच छह छः सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह पन्द्रह सोलह सत्रह अठारह उन्नीस बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस "
    "इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ "
    "इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे "
    "इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे".split(),
    "1 2 3 4 5 5 6 6 7 8 9 10 11 12 13 14 15 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 40 41 42 43 44 45 46 47 48 49 50 51 52 53 54 55 56 57 58 59 60 "
    "61 62 63 64 65 66 67 68 69 70 71 72 73 74 75 76 77 78 79 80 81 82 83 84 85 86 87 88 89 90 91 92 93 94 95 96 97 98 99".split())}
_BY_VALUE: dict[int, str] = {}
for _w, _v in HINDI.items():
    _BY_VALUE.setdefault(_v, _w)
DEV = {k: _BY_VALUE[int(v)] for k, v in DEV.items()} | {
    "सौ": "sau", "हज़ार": "hazaar", "हजार": "hazaar", "लाख": "lakh", "करोड़": "karod", "डेढ़": "dedh", "ढाई": "dhai", "साढ़े": "saadhe", "साढे": "saadhe",
    "सवा": "sava", "पौने": "paune", "आधा": "aadha", "आधी": "aadhi", "दर्जन": "darjan"}
