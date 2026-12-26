"""One writer for the calendar, verified close and intraday prices."""

import os
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from . import schedule, research, feed
from .collect import DATA, INDEX, IST, collect


def update(target, session, start, previous=None):
    # Discard the staging directory on any failure. Readers retain the old complete file.
    with tempfile.TemporaryDirectory(dir=DATA, prefix=".refresh-") as tmp:
        stage = Path(tmp)
        collect(start, target, session, refresh=True, directory=stage, automatic=True)
        new = schedule.read_json(stage / "snapshot.json")
        days = [bar[0] for bar in new["history"][INDEX]]
        if days[-1] != target or new["session"] != session or new["checks"][target]["matched"] != 50:
            raise ValueError("Incomplete close")
        if previous:
            old = {bar[0] for bar in previous["history"][INDEX]}
            if not old.issubset(days) or max(old) > target:
                raise ValueError("History regressed")
        (stage / "snapshot.json").replace(DATA / "snapshot.json")


def bootstrap(start="2021-12-01", force=False):
    DATA.mkdir(exist_ok=True, parents=True)
    now = datetime.now(IST)
    cal = schedule.calendar(now)
    schedule.write_json(DATA / "calendar.json", cal)
    info = schedule.state(cal, now)
    old = research.snapshot() if (DATA / "snapshot.json").exists() else None
    if old and not force and old["history"][INDEX][-1][0] >= info["target"]:
        return
    if now.timestamp() < info["due"]:
        if old:
            return
        prior = now.replace(hour=0, minute=0, second=0, microsecond=0)
        info = schedule.state(schedule.calendar(prior), prior)
    try:
        update(info["target"], info["session"], start, old)
    except (ValueError, OSError, KeyError):
        if old or info["target"] != now.date().isoformat():
            raise
        prior = now.replace(hour=0, minute=0, second=0, microsecond=0)
        prev = schedule.state(schedule.calendar(prior), prior)
        update(prev["target"], prev["session"], start)


class Scheduler:
    def __init__(self):
        self.retry = 0
        self.target = None
        self.cal_retry = 0
        self.cal = schedule.read_json(DATA / "calendar.json")
        self.phase = None

    def step(self, now):
        ts = now.timestamp()
        info = schedule.state(self.cal, now)
        if ts >= self.cal_retry and (
            info["phase"] != self.phase
            or ts - self.cal.get("asof", 0) >= 600
            or info["phase"] == "unknown"
        ):
            self.cal_retry = ts + 60
            try:
                self.cal = schedule.calendar(now)
                schedule.write_json(DATA / "calendar.json", self.cal)
                info = schedule.state(self.cal, now)
                self.phase = info["phase"]
            except (OSError, ValueError, KeyError, TypeError, OverflowError):
                print("Calendar unavailable. Retrying.", flush=True)
        if info["phase"] == "unknown":
            return
        target = info["target"]
        if self.target != target:
            self.target, self.retry = target, 0
        if ts < max(self.retry, info["due"]):
            return
        old = research.snapshot()
        if old["history"][INDEX][-1][0] >= target:
            return
        self.retry = ts + 600
        path = DATA / "refresh.json"
        schedule.write_json(path, dict(target=target, status="updating"))
        try:
            update(target, info["session"], old.get("start", old["history"][INDEX][0][0]), old)
        except Exception as error:
            schedule.write_json(path, dict(target=target, status="retry"))
            print("Close not ready for", target, type(error).__name__, flush=True)
            return
        schedule.write_json(path, dict(target=target, status="current"))
        print("Published verified NSE close", target, flush=True)


def run(stop):
    scheduler = Scheduler()
    thread = threading.Thread(target=feed.Quotes().run, args=(stop,), daemon=True)
    thread.start()
    while not stop.is_set():
        try:
            scheduler.step(datetime.now(IST))
        except Exception as error:
            print("Market updater retry:", type(error).__name__, flush=True)
        stop.wait(15)


def start():
    stop = threading.Event()
    if os.getenv("PT_AUTO_UPDATE", "1") != "0":
        threading.Thread(target=run, args=(stop,), daemon=True).start()
    return stop


if __name__ == "__main__":
    if os.getenv("UPSTOX_ACCESS_TOKEN") and not os.getenv("UPSTOX_ACCESS_TOKEN_FILE"):
        raise SystemExit("Mount the broker token as a file for deployment.")
    if os.getenv("PT_DATA_RIGHTS") != "confirmed":
        raise SystemExit("Confirm market data rights for the deployment.")
    if not (DATA / "snapshot.json").exists():
        bootstrap()
    run(threading.Event())
