"""Render the public calendar and three RFC 5545 subscriptions from event facts."""
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import re

SITE = "https://zfw.github.io/Stride-Races/"
BEIJING = timezone(timedelta(hours=8))
FORMAT = "%Y-%m-%d %H:%M 北京时间"
KINDS = {"all": "全部", "trail": "越野", "marathon": "马拉松"}


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()


def check(ok, field):
    if not ok:
        raise ValueError(field)


def event_key(row):
    return row.get("eventKey", row["id"])


def dates(day):
    if not re.match(r"\d{4}-\d\d-\d\d", day):
        return None
    parts = re.split(r"\s*至\s*", day)
    end = {2: day[:8], 5: day[:5]}.get(len(parts[-1]), "") + parts[-1]
    first, last = date.fromisoformat(parts[0]), date.fromisoformat(end)
    check(len(parts) <= 2 and first <= last, "day")
    return first, last


def index(items):
    groups, seen = {}, set()
    for row in items:
        key = event_key(row)
        check(re.fullmatch(r"[\w-]+", key, re.ASCII) and row["id"] not in seen, "duplicate ID")
        check(row["race"] and row["kind"] in ("越野", "马拉松") and row["link"].startswith("https://"), "event")
        seen.add(row["id"])
        row.pop("first", None)
        row.pop("last", None)
        if not row.get("isSummary"):
            groups.setdefault(key, []).append(row)
    for rows in groups.values():
        check(len({r["kind"] for r in rows}) == 1, "kind conflict")
        spans = [s for r in rows if (s := dates(r["day"]))]
        if spans:
            rows[0].update(first=str(min(a for a, _ in spans)), last=str(max(b for _, b in spans)))
    return groups


def escape(value):
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")


def fold(line):
    buf = bytearray()
    for char in re.sub(" +", " ", line).strip():
        b = char.encode()
        if len(buf) + len(b) > 75:
            yield bytes(buf.rstrip()) + b"\r\n"
            buf = bytearray(b"  " if buf.endswith(b" ") else b" ")
        buf.extend(b)
    yield bytes(buf) + b"\r\n"


def ical(events, kind, timestamp):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Stride//Race Calendar//ZH",
             "CALSCALE:GREGORIAN", "X-WR-CALNAME:行迹 · " + kind + "赛事"]
    for key, rows in sorted(events.items()):
        row = rows[0]
        if "first" not in row or kind not in ("全部", row["kind"]):
            continue
        timing = next((r["timing"] for r in rows if r.get("timing")), {})
        notes = [row["kind"], row.get("organizer")]
        for field, title in (("open", "开始报名"), ("close", "报名截止"), ("draw", "抽签"), ("start", "发枪")):
            if timing.get(field):
                notes.append(title + " " + timing[field].replace("T", " "))
        notes.extend([timing.get("note"), *(r["detail"] for r in rows), row["link"]])
        until = date.fromisoformat(row["last"]) + timedelta(days=1)
        lines.extend(["BEGIN:VEVENT", "UID:" + key + "@zfw.github.io", "DTSTAMP:" + timestamp,
                      "DTSTART;VALUE=DATE:" + row["first"].replace("-", ""),
                      "DTEND;VALUE=DATE:" + until.strftime("%Y%m%d"),
                      "SUMMARY:" + escape(row["race"]), "TRANSP:TRANSPARENT",
                      "DESCRIPTION:" + escape("\n".join(filter(None, notes))), "URL:" + SITE + "#" + key])
        if timing.get("cancelled"):
            lines.append("STATUS:CANCELLED")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return b"".join(part for line in lines for part in fold(line))


def render(feed, baseline, now):
    items = feed["items"]
    events = index(items)
    check(events, "empty calendar")
    feed["watches"] = sorted({r.get("organizer") or r["source"] for r in items})
    if baseline != encode(feed):
        feed["checked"] = now.astimezone(BEIJING).strftime(FORMAT)
    payload = encode(feed)
    check(len(payload) <= 8_000_000, "calendar size")
    version = dict(schema=1, events=len(events), checked=feed["checked"], bytes=len(payload),
                   sha256=sha256(payload).hexdigest())
    stamp = (datetime.strptime(feed["checked"], FORMAT) - timedelta(hours=8)).strftime("%Y%m%dT%H%M%SZ")
    out = {"api/races.json": payload, "api/version.json": encode(version)}
    for slug, kind in KINDS.items():
        out[f"calendar/{slug}.ics"] = ical(events, kind, stamp)
    return out
