"""Reconcile validated public records into the existing calendar without rebuilding its IDs."""
from copy import deepcopy
from datetime import datetime
import json
import os
from pathlib import Path
import re
import unicodedata

from render import BEIJING, check, dates, encode, event_key, index, render
from sources import FEEDS, digest, facts, fetch, rows

ROOT = Path(__file__).resolve().parents[1]
STATE = "collector/state.json"


def identity(row):
    return digest([row["day"][:4], row["link"]])


def title(name):
    name = unicodedata.normalize("NFKC", name).casefold()
    return re.sub(r"20\d\d年?|第[一二三四五六七八九十百\d]+届|[\W_]", "", name)


def candidates(events, row):
    name, day = title(row["race"]), row["day"]
    direct, same = set(), set()
    for key, entries in events.items():
        for entry in entries:
            if entry["day"][:4] != day[:4]:
                continue
            if entry["link"] == row["link"]:
                direct.add(key)
            if entry["kind"] != row["kind"]:
                continue
            other = title(entry["race"])
            span = dates(entry["day"])
            on_date = (str(span[0]) <= day[:10] <= str(span[1]) if span else entry["day"][:7] == day[:7])
            if on_date and (name == other or (min(len(name), len(other)) >= 6 and
                                             (other.endswith(name) or name.endswith(other)))):
                same.add(key)
    return sorted(direct or same)


def reconcile(item, row, previous):
    if item["official"] or item["kind"] != row["kind"]:
        return
    own = item["link"] == row["link"]
    timing = item.get("timing", {})
    def transferable(field, old):
        return own and previous.get(field) == digest(old)

    for field in ("race", "detail"):
        if transferable(field, item[field]):
            item[field] = row[field]
    if not timing.get("start") and not any(g.get("start") for g in item.get("groups", [])):
        if transferable("day", item["day"]) or (not dates(item["day"]) and item["day"][:7] == row["day"][:7]):
            item["day"] = row["day"]
    if not item.get("groups") or transferable("groups", item["groups"]):
        if row.get("groups"):
            item["groups"] = row["groups"]
    if not own or timing.get("source"):
        return
    merged = dict(timing)
    for field, value in row.get("timing", {}).items():
        if field not in timing or transferable(field, timing[field]):
            merged[field] = value
    if merged and merged.get("open", "")[:10] <= merged.get("close", item["day"])[:10] <= item["day"][:10]:
        item["timing"] = merged


def record(row, keys):
    tracked = {k: digest(row[k]) for k in ("day", "groups", "race", "detail") if k in row}
    tracked.update({k: digest(v) for k, v in row.get("timing", {}).items()})
    return dict(keys=keys, sig=digest(row), previous=tracked)


def apply(feed, state, kind, data, today):
    entries = rows(kind, data)
    check(0 < len(entries) <= 30000 and len(entries) * 2 >= state.get("count", 0), "source count")
    active = {}
    for raw in entries:
        row = facts(kind, raw, today)
        if row:
            token = identity(row)
            check(token not in active or active[token] == row, "conflicting link")
            active[token] = row
    check(active, "no active records")
    known = state.setdefault("records", {})
    events = index(feed["items"])
    added = updated = review = 0
    for token, row in sorted(active.items()):
        last = known.get(token, {})
        keys = last.get("keys") or candidates(events, row)
        check(set(keys) <= events.keys(), "missing event key")
        if last.get("sig") == digest(row):
            known[token] = record(row, keys)
            continue
        if not keys:
            key = "race-" + row["day"][:4] + "-" + token[:16]
            check(key not in events, "key conflict")
            item = dict(row, id=key, eventKey=key)
            feed["items"].append(item)
            events[key] = [item]
            keys = [key]
            added += 1
        elif len(keys) == 1 and len(events[keys[0]]) == 1:
            item = events[keys[0]][0]
            before = deepcopy(item)
            reconcile(item, row, last.get("previous", {}))
            if item != before:
                updated += 1
            elif item["day"] != row["day"]:
                review += 1
                print("::warning::Review race date for " + keys[0])
        else:
            review += 1
            print("::warning::Review grouped events " + ", ".join(keys))
            if not last:
                continue
        known[token] = record(row, keys)
    check(added <= max(50, len(entries) // 5), "unexpected number of additions")
    state["count"] = len(entries)
    return f"{kind} | {len(entries)} | {len(active)} | {added} | {updated} | {review}"


def refresh(feed, state, now, download=fetch):
    reports = []
    for kind in FEEDS:
        candidate, history = deepcopy(feed), deepcopy(state.get(kind, {}))
        try:
            report = apply(candidate, history, kind, download(kind), now.date())
        except (ValueError, KeyError, AttributeError, TypeError, OSError, OverflowError) as exc:
            print(f"::warning::{kind} unavailable ({type(exc).__name__}), preserving previous records")
            continue
        reports.append(report)
        feed, state[kind] = candidate, history
    check(reports, "neither source usable")
    summary = "来源 | 原始 | 有效 | 新增 | 更新 | 待核对\n---|---:|---:|---:|---:|---:\n" + "\n".join(reports)
    print(summary)
    return feed, state, summary


def main():
    baseline = (ROOT / "api/races.json").read_bytes()
    now = datetime.now(BEIJING)
    feed, state, summary = refresh(json.loads(baseline), json.loads((ROOT / STATE).read_bytes()), now)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
            print(summary, file=out)
    output = render(feed, baseline, now)
    output[STATE] = (json.dumps(state, sort_keys=True, indent=2) + "\n").encode()
    for name, body in output.items():
        if (ROOT / name).read_bytes() != body:
            (ROOT / name).write_bytes(body)


if __name__ == "__main__":
    main()
