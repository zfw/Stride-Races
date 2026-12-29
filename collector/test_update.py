from datetime import datetime
import json
import unittest
from unittest.mock import patch

from render import BEIJING, encode, render
from sources import rows
from update import apply, refresh

NOW = datetime(2026, 12, 29, 22, 37, tzinfo=BEIJING)
ROAD = dict(name="2027 青山马拉松", official_url="https://zuicool.com/event/1",
            race_date="2027-01-23", reg_close="2027-01-01", distances=["全程"])


class CalendarTests(unittest.TestCase):
    def setUp(self):
        muted = patch("builtins.print")
        muted.start()
        self.addCleanup(muted.stop)
        self.feed = dict(items=[], checked="2026-12-28 00:00 北京时间")
        self.state = {}

    def collect(self, *items):
        apply(self.feed, self.state, "road", encode(items), NOW.date())

    def test_replay_and_reschedule(self):
        self.collect(ROAD)
        batch = render(self.feed, b"", NOW)
        self.collect(dict(ROAD, updated_at="x"), ROAD)
        self.assertEqual(batch, render(self.feed, batch["api/races.json"], NOW.replace(day=30)))
        first = self.feed["items"][0]
        key = first["id"]
        self.collect(dict(ROAD, race_date="2027-02-01", reg_close="2027-01-11"))
        self.assertEqual(first["day"], "2027-02-01")
        self.assertEqual(first["timing"]["close"], "2027-01-11")
        self.assertEqual(first["id"], key)
        self.assertEqual(len(self.feed["items"]), 1)
        first["day"] = "2027-02-03"
        self.collect(dict(ROAD, race_date="2027-02-05"))
        self.assertEqual(first["day"], "2027-02-03")

    def test_corrections_keep_editorial_details(self):
        self.collect(ROAD)
        first = self.feed["items"][0]
        first["detail"] = "组委会确认过的起点"
        self.collect(dict(ROAD, name="2027 青山春季马拉松", venue="体育场"))
        self.assertEqual(first["race"], "2027 青山春季马拉松")
        self.assertEqual(first["detail"], "组委会确认过的起点")
        self.assertEqual(len(self.feed["items"]), 1)

    def test_alias_and_official(self):
        self.collect(ROAD)
        first = self.feed["items"][0]
        first["official"] = True
        self.collect(dict(ROAD, race_date="2027-01-27"),
                     dict(ROAD, name="青山·马拉松", official_url="https://zuicool.com/event/2"))
        self.assertEqual(first["day"], ROAD["race_date"])
        self.assertEqual(len(self.feed["items"]), 1)
        self.collect(dict(ROAD, race_date="2028-01-23"))
        self.assertEqual(len(self.feed["items"]), 2)

    def test_source_outage(self):
        self.collect(ROAD)
        old = encode(self.feed)
        def download(kind):
            if kind == "trail":
                raise OSError()
            return encode([dict(ROAD, reg_close="2027-01-10")])
        after, state, _ = refresh(self.feed, {"road": self.state}, NOW, download)
        self.assertEqual(after["items"][0]["timing"]["close"], "2027-01-10")
        self.assertNotIn("trail", state)
        with self.assertRaises(ValueError):
            refresh(self.feed, {}, NOW, lambda _: b"[]")
        self.assertEqual(old, encode(self.feed))

    def test_validation(self):
        with self.assertRaises(ValueError):
            self.collect(dict(ROAD, official_url="https://example.org/event/1"))
        with self.assertRaises(ValueError):
            self.collect(dict(ROAD, name="<script>"))
        with self.assertRaises(ValueError):
            self.collect(ROAD, dict(ROAD, race_date="2027-02-02"))
        with self.assertRaises(ValueError):
            rows("trail", b'module.exports = [\n{name:run()},\n];')
        self.state["count"] = 100
        with self.assertRaises(ValueError):
            self.collect(ROAD)

    def test_trail(self):
        data = 'module.exports = [\n{name:"山径越野赛",link:"https://zuicool.com/event/9",date:"2027-01-31",endDate:"2027-02-01",distances:[{d:"30K",climb:"1540m"}]},\n];'
        apply(self.feed, {}, "trail", data.encode(), NOW.date())
        self.collect(ROAD, dict(ROAD, name="酒店套餐"), dict(ROAD, name="急救培训"))
        output = render(self.feed, b"", NOW)
        self.assertEqual(json.loads(output["api/version.json"])["events"], 2)
        self.assertIn(b"DTEND;VALUE=DATE:20270202", output["calendar/trail.ics"])
        self.assertEqual(self.feed["items"][0]["groups"][0]["gain"], 1540)
        self.assertEqual(output["calendar/all.ics"].count(b"BEGIN:VEVENT"), 2)
