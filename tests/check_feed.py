"""Offline NSE clock, authenticated stream protocol, close rollover and browser checks."""

import json
import shutil
import sys
import tempfile
import threading
import unittest
from contextlib import ExitStack
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch, Mock
from playwright.sync_api import sync_playwright, expect
from websockets.sync.server import serve

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dashboard
from market import feed, research, schedule, service, sync
from market.collect import DATA, IST, INDEX
from market.ticks_pb2 import FeedResponse


def when(stamp):
    return datetime.fromisoformat(stamp).replace(tzinfo=IST)


def exchange(endpoint):
    if endpoint == "holidays":
        return [{"date": "2026-12-25", "closed_exchanges": ["NSE"], "description": "Christmas"}]
    day = endpoint.split("/")[-1]
    if day == "2026-12-25":
        return []
    if day == "2026-11-08":
        start, end = "18:00", "19:00"
    elif date.fromisoformat(day).weekday() >= 5:
        return []
    else:
        start, end = "09:15", "15:30"
    return [
        dict(
            exchange="NSE",
            start_time=when(day + "T" + start).timestamp() * 1000,
            end_time=when(day + "T" + end).timestamp() * 1000,
        )
    ]


class Clock(datetime):
    now_at = when("2026-12-28T10:00:00")

    @classmethod
    def now(cls, tz=None):
        return cls.now_at


class TestFeed(unittest.TestCase):
    def setUp(self):
        ctx = ExitStack()
        self.addCleanup(ctx.close)
        self.root = Path(ctx.enter_context(tempfile.TemporaryDirectory()))
        self.path = self.root / "snapshot.json"
        shutil.copyfile(DATA / "snapshot.json", self.path)
        for mod in (feed, research, service, sync, dashboard):
            ctx.enter_context(patch.object(mod, "DATA", self.root))
        ctx.enter_context(patch.object(schedule, "rows", exchange))
        ctx.enter_context(patch.object(feed, "datetime", Clock))
        Clock.now_at = when("2026-12-28T10:00")
        self.now = Clock.now_at
        # Keep the rollover deterministic even when run against newer private data.
        raw = schedule.read_json(self.path)
        if raw["history"][INDEX][-1][0] >= "2026-12-28":
            for k, rows in raw["history"].items():
                raw["history"][k] = [row for row in rows if row[0] <= "2026-12-24"]
            schedule.write_json(self.path, raw)
        self.data = research.snapshot()
        self.key = self.data["members"]["RELIANCE"]["key"]
        self.cal = schedule.calendar(self.now)
        self.session = schedule.state(self.cal, self.now)
        schedule.write_json(self.root / "calendar.json", self.cal)

    def test_calendar(self):
        for day, phase, target in [
            ("25T10:00", "holiday", "24"),
            ("26T12:00", "holiday", "24"),
            ("27T09:15", "holiday", "24"),
            ("28T09:14", "preopen", "24"),
            ("28T09:15", "open", "24"),
            ("28T15:29:59", "open", "24"),
            ("28T15:30", "closed", "28"),
        ]:
            now = when("2026-12-" + day)
            info = schedule.state(schedule.calendar(now), now)
            self.assertEqual((info["phase"], info["target"]), (phase, "2026-12-" + target))
            if phase == "holiday":
                self.assertTrue(info["nextOpen"].startswith("2026-12-28T09:15"))
            if day.startswith("25"):
                self.assertEqual(info["holiday"], "Christmas")
        now = when("2026-11-08T18:25")
        cal = schedule.calendar(now)
        self.assertEqual(schedule.state(cal, now)["phase"], "open")
        now = when("2026-11-08T19:00")
        info = schedule.state(schedule.calendar(now), now)
        self.assertEqual((info["target"], info["session"]), ("2026-11-08", "2026-11-06"))
        self.assertEqual(schedule.state(self.cal, self.now + timedelta(hours=1))["phase"], "unknown")

    def packet(self, lag=0):
        frame = FeedResponse()
        tick = frame.feeds[self.key].ltpc
        tick.ltp = 1234.56
        tick.cp = 1200
        tick.ltt = int((self.now.timestamp() - lag) * 1000)
        return frame.SerializeToString()

    def test_stream(self):
        messages = []

        def gateway(connection):
            messages.append(connection.recv(timeout=5))
            connection.send(self.packet())
            for _ in connection:
                pass

        with serve(gateway, "127.0.0.1", 0) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            url = "ws://127.0.0.1:" + str(server.socket.getsockname()[1])
            with (
                patch.object(feed, "authorize", return_value=url),
                patch.object(feed, "token", return_value="test"),
            ):
                worker = feed.Quotes()
                try:
                    worker.step(self.now, self.session, self.data)
                    self.assertIsInstance(messages[0], bytes)
                    request = json.loads(messages[0])
                    self.assertEqual(request["data"]["mode"], "ltpc")
                    self.assertEqual(len(request["data"]["instrumentKeys"]), 51)
                    self.assertEqual(request["method"], "sub")
                    self.assertEqual(feed.read()["source"], "websocket")
                    self.assertEqual(feed.latest("RELIANCE")["price"], 123456)
                    self.assertEqual(feed.latest("RELIANCE")["previous"], 120000)
                    for lag in (-10, 31, 600):
                        self.assertFalse(
                            feed.decode(self.packet(lag), {self.key: "RELIANCE"}, self.session, self.now)
                        )
                    state = service.initial()
                    order = dict(
                        mode="live", version=0, symbol="RELIANCE", side="Buy", qty=1, price=123456
                    )
                    quote = feed.latest("RELIANCE")
                    service.update(state, "order", order, quote)
                    self.assertEqual(state["books"]["live"]["cash"], 10000000 - 123456)
                    Clock.now_at += timedelta(seconds=31)
                    with self.assertRaises(ValueError):
                        feed.latest("RELIANCE")
                    with self.assertRaises(ValueError):
                        service.update(state, "order", order | {"version": 1}, quote)
                    worker.step(Clock.now_at, {"phase": "closed"}, self.data)
                    self.assertIsNone(worker.ws)
                finally:
                    worker.disconnect()
            server.shutdown()

    def test_fallback_and_reconnect(self):
        data = json.dumps(
            {
                "data": {
                    "candles": [
                        ["2026-12-28T10:00:00+05:30", 100, 101, 99, 101, 500],
                        ["2026-12-28T09:59:00+05:30", 100, 101, 99, 100.25, 550],
                    ]
                }
            }
        ).encode()
        with patch.object(feed, "fetch", return_value=data):
            item = feed.minute(self.key, "RELIANCE", self.session, self.now)
            self.assertEqual(item["price"], 10025)
            self.assertFalse(item["broker"])
            self.assertFalse(feed.fresh(item, self.session, self.now + timedelta(seconds=151)))
        worker = feed.Quotes()
        ws = Mock()
        ws.recv.return_value = self.packet()
        with (
            patch.object(feed, "token", return_value="demo"),
            patch.object(feed, "minute", return_value=item),
            patch.object(feed, "subscribe", side_effect=[OSError(), ws]) as connect,
        ):
            worker.step(self.now, self.session, self.data)
            self.assertEqual(feed.read()["source"], "minute")
            for job in worker.jobs:
                job.result(timeout=3)
            worker.step(self.now, self.session, self.data)
            self.assertEqual(connect.call_count, 1)
            worker.retry = 0
            worker.step(self.now, self.session, self.data)
            self.assertEqual(feed.read()["source"], "websocket")
            worker.disconnect()
            worker.pool.shutdown()
        with patch.object(feed, "open_provider") as req:
            req.return_value.__enter__.return_value.read.return_value = (
                b'{"data":{"authorized_redirect_uri":"wss://example.net/invalid"}}'
            )
            with self.assertRaises(ValueError):
                feed.authorize("demo")

    def roll(self, start, target, session, *, directory, **kwargs):
        data = schedule.read_json(self.path)
        for rows in data["history"].values():
            rows.append([target, *rows[-1][1:]])
        for rows in data["minutes"].values():
            for bar in rows:
                bar[0] = session + bar[0][10:]
        data.update(
            end=target, session=session, checks={target: {"matched": 50, "url": "https://example.org"}}
        )
        schedule.write_json(directory / "snapshot.json", data)

    def test_retry_and_cache(self):
        before = research.minute_csv()
        initial = self.path.read_bytes()
        scheduler = sync.Scheduler()
        with patch.object(sync, "collect", side_effect=ValueError("incomplete")) as fetch:
            scheduler.step(when("2026-12-28T15:39"))
            fetch.assert_not_called()
            scheduler.step(when("2026-12-28T15:40"))
            scheduler.step(when("2026-12-28T15:41"))
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(initial, self.path.read_bytes())
            self.assertEqual(schedule.read_json(self.root / "refresh.json")["status"], "retry")
        with patch.object(sync, "collect", side_effect=self.roll) as fetch:
            scheduler.step(when("2026-12-28T15:50"))
            scheduler.step(when("2026-12-28T15:55"))
            self.assertEqual(fetch.call_count, 1)
        self.assertEqual(research.catalog()["end"], "2026-12-28")
        self.assertNotEqual(research.minute_csv(), before)
        self.assertIn(b"2026-12-28T09:15", research.minute_csv())
        self.assertIn("2026-12-28", research.snapshot()["lookup"][INDEX])

    def test_browser(self):
        quote = feed.decode(self.packet(), {self.key: "RELIANCE"}, self.session, self.now)
        schedule.write_json(
            self.root / "prices.json",
            dict(
                time=self.now.timestamp(),
                prices=quote,
                source="websocket",
                revision=self.data["revision"],
            ),
        )
        with (
            dashboard.ThreadingHTTPServer(("127.0.0.1", 0), dashboard.Handler) as server,
            sync_playwright() as pw,
        ):
            server.transfer = None
            threading.Thread(target=server.serve_forever, daemon=True).start()
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            try:
                page = browser.new_page(viewport={"width": 390, "height": 844})
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(f"http://127.0.0.1:{server.server_port}")
                page.get_by_text("Continue as guest").click()
                expect(page.locator(".feed-chip")).to_have_text("Live prices", timeout=15000)
                expect(page.locator(".quote strong")).to_have_text("₹1,234.56")
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
                Clock.now_at = self.now + timedelta(seconds=31)
                expect(page.locator(".feed-chip")).to_contain_text("awaiting", timeout=10000)
                expect(page.locator(".quote strong")).not_to_have_text("₹1,234.56")
                Clock.now_at = when("2026-12-28T15:45")
                schedule.write_json(self.root / "calendar.json", schedule.calendar(Clock.now_at))
                with patch.object(sync, "collect", side_effect=self.roll):
                    sync.update("2026-12-28", "2026-12-28", self.data["history"][INDEX][0][0], self.data)
                page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
                expect(page.locator(".heading")).to_contain_text("28 Dec 2026", timeout=15000)
                expect(page.locator(".feed-chip")).to_have_text("Market closed")
                self.assertFalse(errors, errors)
            finally:
                browser.close()
                server.shutdown()


if __name__ == "__main__":
    unittest.main(verbosity=2)
