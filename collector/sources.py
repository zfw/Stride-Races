"""The inputs are public data. Parse literals only and discard unrelated fields."""
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
import re
from time import sleep
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from render import check, encode

FEEDS = {
    "trail": ("Nikiwang92/Trail-Running-calendar", "_race_data.js"),
    "road": ("Eris819/marathon-calendar", "data.json"),
}
ROAD = {"全程": ("全程马拉松", 42.195), "半程": ("半程马拉松", 21.0975), "10公里": ("10公里", 10)}
SKIP = re.compile(r"急救培训|培训班|训练课程|酒店套餐|酒店套票|住宿套餐|酒店预订|旅行套餐|旅游套餐|名额转让|赛事摄影|装备预售")
UNSAFE = re.compile(r"[\x00-\x1f<>@\\]|://|(?<!\d)1[3-9]\d{9}(?!\d)|iCloud|dotRunID|cookie|token|password|密钥|身份证|/Users/", re.I)


def digest(obj):
    return sha256(encode(obj)).hexdigest()[:24]


def read_bytes(url):
    with urlopen(Request(url, headers={"User-Agent": "Stride-Races calendar"}), timeout=35) as response:
        data = response.read(16_000_001)
        check(0 < len(data) <= 16_000_000, "input size")
        return data


def fetch(kind):
    repo, filename = FEEDS[kind]
    for attempt in range(3):
        try:
            return read_bytes(f"https://raw.githubusercontent.com/{repo}/main/{filename}")
        except OSError:
            if attempt == 2:
                raise
            sleep(2 ** (attempt + 1))


def rows(kind, data):
    if kind == "road":
        result = json.loads(data)
        check(isinstance(result, list), "road format")
        return result
    lines = [s.strip() for s in data.decode("utf-8-sig").splitlines() if s.strip() and not s.lstrip().startswith("//")]
    check(len(lines) >= 3 and lines[0] == "module.exports = [" and lines[-1] == "];", "trail format")
    # Quote unquoted keys outside string literals. Other JS syntax is rejected.
    tokens = re.compile(r'"(?:\\.|[^"\\])*"|([{,]\s*)([a-zA-Z_]\w*):')
    def quote(m):
        return m[0] if not m[1] else m[1] + '"' + m[2] + '":'
    return [json.loads(tokens.sub(quote, line.rstrip(","))) for line in lines[1:-1]]


def text(value):
    check(isinstance(value, str) and len(value) <= 240 and not UNSAFE.search(value), "text")
    return " ".join(value.split())


def source_url(value):
    u = urlsplit(value)
    check(u.scheme == "https" and u.netloc == u.hostname and not u.fragment and len(value) < 400,
          "source URL")
    if u.hostname in ("zuicool.com", "www.zuicool.com"):
        check(not u.query and re.fullmatch(r"/event/\d+/?", u.path), "event link")
        return "https://zuicool.com" + u.path.rstrip("/"), "最酷"
    if re.fullmatch(r"[a-z0-9-]+\.utmb\.world", u.hostname):
        check(not u.query or re.fullmatch(r"year=\d{4}", u.query), "edition")
        source = "UTMB World Series"
    elif u.hostname in ("www.skyrunning.com", "torxtrail.com"):
        check(not u.query, "source query")
        source = "国际天空跑联合会" if "skyrunning" in u.hostname else "TORX"
    else:
        raise ValueError("unknown source")
    check(re.fullmatch(r"[/a-zA-Z0-9_.-]*", u.path) and ".." not in u.path, "source path")
    return value.split("?")[0], source


def divisions(kind, row):
    result = []
    for group in row.get("distances", []):
        if kind == "road":
            if group in ROAD:
                label, km = ROAD[group]
                result.append(dict(name=label, km=km))
            continue
        name = text(group["d"])
        check(name, "group name")
        part = {"name": name}
        if re.fullmatch(r"\d{1,5}m", group.get("climb", "")):
            part["gain"] = int(group["climb"][:-1])
        if re.fullmatch(r"\d{1,3}(?:\.\d+)?h", group.get("time", "")):
            part["course"] = "限时 " + group["time"][:-1] + " 小时。"
        result.append(part)
    check(len(result) <= 100, "division count")
    return result


def facts(kind, row, today):
    if row.get("demo"):
        return None
    start = date.fromisoformat(row["date" if kind == "trail" else "race_date"])
    end = date.fromisoformat(row.get("endDate") or str(start))
    check(start <= end <= start + timedelta(days=90), "race range")
    if end < today or start > today + timedelta(days=1095):
        return None
    name = text(row["name"])
    if SKIP.search(name):
        return None
    check(name, "missing name")
    link, source = source_url(row.get("link") or row.get("official_url"))
    location = []
    for field in ("venue", "city", "province"):
        part = text(row.get(field) or "")
        if part and part not in ("海外", "国内", "中国") and part not in "".join(location):
            location.insert(0, part)
    place = " · ".join(location)
    detail = (place + "。" if place else "") + ("组别名称为距离级别，以当届规程为准。" if kind == "trail"
                                                  else "路跑活动，组别和发枪时间以当届规程为准。")
    result = dict(race=name, day=str(start) if end == start else f"{start} 至 {end}",
                  source=source, link=link, official=False, detail=detail, topic="赛历",
                  kind="越野" if kind == "trail" else "马拉松")
    groups = divisions(kind, row)
    if groups:
        result["groups"] = groups
    timing = {}
    if kind == "trail" and row.get("regDeadline"):
        cutoff = datetime.strptime(row["regDeadline"], "%Y-%m-%d %H:%M")
        if cutoff.date() < start and row.get("province") != "海外":
            timing["close"] = cutoff.isoformat() + "+08:00"
    if kind == "road":
        for field, src in (("open", "reg_open"), ("close", "reg_close")):
            if row.get(src):
                timing[field] = str(date.fromisoformat(row[src]))
        if timing.get("open", "") > timing.get("close", str(start)) or timing.get("close", "") > str(start):
            timing.clear()
    if timing:
        timing["note"] = "报名时间为来源平台所列渠道时间，组别和其他渠道可能不同。"
    if row.get("status") in ("cancelled", "canceled"):
        timing["cancelled"] = True
    if timing:
        result["timing"] = timing
    return result
