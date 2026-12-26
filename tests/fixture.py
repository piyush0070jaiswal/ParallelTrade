"""Make a deterministic synthetic CI snapshot only in the ignored work directory."""

from datetime import date, datetime, timedelta
from pathlib import Path
import json
import random


def generate():
    root = Path("work/ci-data")
    root.mkdir(exist_ok=True, parents=True)
    names = ["RELIANCE", "TCS", "INFY", "HDFCBANK", "SBIN"] + [f"TEST{i}" for i in range(45)]
    days = [date(2024, 1, 1) + timedelta(days=i) for i in range(500)]
    days = [d.isoformat() for d in days if d.weekday() < 5]
    rng = random.Random(812)

    def bars(stamps):
        price = rng.randint(9000, 13000)
        data = []
        for stamp in stamps:
            start = max(2500, price + rng.randint(-100, 100))
            price = start + rng.randint(-200, 200)
            data.append([stamp, start, max(price, start) + 2, min(price, start) - 2, price, 750])
        return data

    start = datetime.fromisoformat(days[-1] + "T09:15")
    stamps = [(start + timedelta(minutes=i)).isoformat(timespec="minutes") for i in range(375)]
    sample = dict(
        session=days[-1],
        members={n: dict(name=n, sector="Synthetic", key="CI|" + n) for n in names},
        history={n: bars(days) for n in names + ["NIFTY 50"]},
        minutes={n: bars(stamps) for n in names},
        checks={days[-1]: dict(matched=50, url="https://example.org")},
        sources=[],
    )
    (root / "snapshot.json").write_text(json.dumps(sample))


if __name__ == "__main__":
    generate()
