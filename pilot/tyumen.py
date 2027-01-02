"""Private, dated Tyumen snapshots. Never return source text to CI."""

import contextlib, datetime as dt, hashlib, io, json, os, re, tempfile, zipfile
from pathlib import Path
from html.parser import HTMLParser
from urllib.request import urlopen
import openpyxl
import sync

CAMPUS = ["Энергетиков", "Игримская"]
GROUPS = [
    "6a7d1316c160fed37c27488524eb42286c93cbc00b3e60db2f3636ad47aeb502",
    "ffcb1a6a9baca4117d08d2040301a6f73f9aa8924376ed447881edad9b24b83b",
]


def require(cond, why):
    if not cond:
        raise ValueError(why)


class Cards(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cards = {}
        self.url = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and "scheduleDownloads__card" in a.get("class", "").split():
            self.url = a.get("href")

    def handle_endtag(self, tag):
        if tag == "a":
            self.url = None

    def handle_data(self, t):
        if not self.url:
            return
        for i, name in enumerate(["Энергетиков", "Игримская"]):
            if name not in t:
                continue
            require(
                re.fullmatch("/upload/iblock/[a-zA-Z0-9/_-]+[.](pdf|xlsx)", self.url),
                "link",
            )
            n = i * 2 + (2 if self.url.endswith(".pdf") else 1)
            require(n not in self.cards, "duplicate campus")
            self.cards[n] = "https://tci72.ru" + self.url


def parse(raw):
    f = io.BytesIO(raw)
    with zipfile.ZipFile(f) as z:
        require(sum(x.file_size for x in z.infolist()) < 16000000, "large workbook")
    book = openpyxl.load_workbook(f, data_only=False, keep_links=False)
    require(
        all(
            t == book.active or (t.max_row == t.max_column == 1 and not t["A1"].value)
            for t in book.worksheets
        ),
        "sheets",
    )
    s = book.active
    require(5 <= s.max_row <= 2000 and 4 <= s.max_column <= 13, "layout")
    require(
        not any(c.data_type in ("f", "e") for row in s for c in row), "formula/error"
    )
    header = " ".join(str(c.value or "") for c in s[2]).lower()
    m = re.search(
        r"на\s+(\d{1,2})\s+([а-яё]+)\s+(\d{4}).*?(понедельник|вторник|среда|четверг|пятница|суббота)\s*\((над|под) чертой\)",
        header,
    )
    require(m, "date header")
    day, month, year, weekday, side = m.groups()
    date = dt.date(
        int(year),
        "янв фев мар апр май июн июл авг сен окт ноя дек".split().index(
            "май" if month == "мая" else month[:3]
        )
        + 1,
        int(day),
    )
    require(
        "понедельник вторник среда четверг пятница суббота".split().index(weekday)
        == date.weekday(),
        "weekday",
    )
    require(s["B4"].value == "Группа", "heading")
    numbers = [
        int(re.fullmatch(r"(\d+) пара", str(c.value).strip()).group(1))
        for c in s[4][2:]
    ]
    require(
        numbers == list(range(numbers[0], numbers[-1] + 1))
        and numbers[0] in (0, 1)
        and numbers[-1] <= 7,
        "lesson numbers",
    )
    groups = {}
    for r in range(5, s.max_row + 1, 3):
        name = str(s.cell(r, 2).value or "").strip().upper()
        require(
            not any(str(s.cell(r + j, 2).value or "").strip() for j in [1, 2]),
            "shifted group",
        )
        items = []
        for c, n in enumerate(numbers, 3):
            vals = [
                str(s.cell(r, c).value or "").strip(),
                "",
                str(s.cell(r + 2, c).value or "").strip(),
            ]
            if any(vals):
                items.append([n, *vals, ""])
        require(name or not items, "missing group")
        if name:
            require(name not in groups, "duplicate group")
            groups[name] = items
    require(sum(map(len, groups.values())) > 0, "empty workbook")
    return date.isoformat(), side.capitalize() + " чертой", groups


# Reviewed course vocabulary. Quarantine unknown free text instead of retaining names.
SUBJECTS = set(
    """Русский язык|История|Литература|Обществознание|География|Математика|Информатика|Основы безопасности и защиты Родины|Основы безопасности жизнедеятельности|Биология|Классный час "Разговоры о важном"|Иностранный язык в профессиональной деятельности|Иностранный язык|Химия|Производственная практика|Безопасность жизнедеятельности|Физическая культура|СЕССИЯ|Учебная практика|УЧЕБНАЯ ПРАКТИКА|БЖД|Землеустройств|ЗиС|ИТ|ИТвПД|Ин язык|Ин язык в ПД|Инж графика|Ист дизайна|История России|МатМРППЗ|МиИ|ОБ,КиФГ|ОБЖиЗР|ОБП|ОБиЗР|ОГ,Г,П|ОПД|ОСПвГХ|ОСоИСТиЗ|Осн геодезии|Осн гидравлики|Осн философии|ПОПД|Рисунок с ОП|Физ культура|Физика|Химия и МБВ|ЦК|ЭИ|Экономика орг|Экономика отр|Допуски, посад|Ин.яз в ПД|МДК.01.01 МСР|Материаловеден|Н/Б|ОБЗР|Основы метроло|Основы электро|Соц-быт адапта|Спец.технологи|Тех. графика|Учебная практи""".split(
        "|"
    )
)


def lesson(number, subject, room, time=None):
    require(number is None or type(number) is int and 0 <= number <= 15, "number")
    require(
        re.sub(r"^(?:БД|ОГСЭ|ОДБ|ОДП|ПД|ПП|СГ|УП)\.\d\d ", "", subject) in SUBJECTS
        or re.fullmatch(r"МДК\.\d\d\.\d\d", subject),
        "subject",
    )
    require(
        room in ("", "БКИ", "ДО", "АЗ/1", "СЗ/1", "Школа хлебоп.", "с/з", "сз")
        or re.fullmatch(r"\d{1,4}[а-яА-Я]?(?:\(\d\))?(?:/\d)?", room),
        "room",
    )
    require(time is None or re.fullmatch(r"\d\d:\d\d–\d\d:\d\d", time), "time")
    return dict(number=number, subject=subject, room=room, time=time)


def get(url):
    with urlopen(url, timeout=12) as res:
        require(res.url.startswith("https://tci72.ru/"), "domain")
        raw = res.read(10000001)
        require(0 < len(raw) <= 10000000, "size")
        return raw


def tci():
    p = Cards()
    p.feed(get("https://tci72.ru/students/schedule/").decode())
    result = {}
    for i, campus in enumerate(CAMPUS):
        date, side, groups = parse(get(p.cards[2 * i + 1]))
        require(
            hashlib.sha256("|".join(sorted(groups)).encode()).hexdigest() == GROUPS[i],
            "roster",
        )
        require(sum(map(len, groups.values())) >= [95, 65][i], "loss")
        require(not result or date in result, "different dates")
        result.setdefault(date, {})[campus] = {
            name: [lesson(n, s, r) for n, s, _, r, _ in rows]
            for name, rows in groups.items()
        }
    return result


def first():
    with tempfile.TemporaryDirectory() as tmp:
        old = sync.OUT, sync.STATUS
        try:
            sync.OUT, sync.STATUS = Path(tmp) / "schedules.json", Path(tmp) / "sync-status.json"
            with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
                require(sync.sync() == 0, "xls")
            table = json.loads(sync.OUT.read_bytes())
            status = json.loads(sync.STATUS.read_bytes())
        finally:
            sync.OUT, sync.STATUS = old
    result = {}
    for week, deps in table["weeks"].items():
        require(set(deps) == set(sync.DEPTS), "missing department")
        for dep, data in deps.items():
            require(status["checks"][week][dep]["ok"], "unverified")
            sync.validate_schedule(data, dt.date.fromisoformat(week))
            for name, g in data["groups"].items():
                require(re.fullmatch(r"[А-ЯЁ()в]+-\d\d-[\d-]+\*{0,2}", name), "group")
                for day, stamp in zip(sync.DAYS, data["dates"]):
                    date = dt.datetime.strptime(stamp, "%d.%m.%y").date().isoformat()
                    result.setdefault(date, {}).setdefault(dep, {})[name] = [
                        lesson(l["number"], l["subject"], l["room"], l["time"])
                        for l in g["days"][day]
                    ]
    require(result, "no dates")
    return result


def snapshot(store, source, fetch):
    days = fetch()
    key = "tyumen/" + source + ".json"
    prior = store(key)
    if prior:
        previous = json.loads(prior)["days"]
        require(max(days) >= max(previous), "stale")
        for date in days.keys() & previous.keys():
            for dept, groups in previous[date].items():
                require(groups.keys() <= days[date][dept].keys(), "lost groups")
                require(
                    sum(map(len, days[date][dept].values()))
                    >= sum(map(len, groups.values())) * 0.6,
                    "lost lessons",
                )
    body = json.dumps(
        dict(days=days, checked=sync.iso_now()),
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()
    store(key, body)
    require(store(key) == body, "readback")
    return [
        dict(
            date=date,
            groups=[len(g) for g in deps.values()],
            lessons=[sum(map(len, g.values())) for g in deps.values()],
        )
        for date, deps in sorted(days.items())
    ]


def refresh(store):
    report = {}
    for source, fetch in [("tci", tci), ("ttipks", first)]:
        try:
            report[source] = snapshot(store, source, fetch)
        except Exception as exc:
            code = str(exc)
            report[source] = (
                code
                if code
                in (
                    "roster",
                    "loss",
                    "different dates",
                    "xls",
                    "subject",
                    "room",
                    "group",
                    "readback",
                    "stale",
                    "date header",
                    "no dates",
                    "lost groups",
                    "lost lessons",
                    "layout",
                )
                else "failed"
            )
    return report
