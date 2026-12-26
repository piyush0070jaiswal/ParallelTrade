"""Integration checks use the real private snapshot and throwaway accounts."""

from pathlib import Path
import sys, tempfile, shutil
from threading import Thread
from datetime import datetime, timedelta
from playwright.sync_api import sync_playwright, expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dashboard
from market import service, research
from market.collect import IST


def engine():
    d = research.snapshot()
    assert len(d["members"]) == 50 and len(d["minutes"]) > 0
    for key, rows in d["minutes"].items():
        assert len(rows) == 375 and rows[0][0].endswith("09:15") and rows[-1][0].endswith("15:29")
    meta = research.catalog()
    cfg = dict(start=meta["start"], end=meta["end"])
    for rule in research.RULES:
        r = research.backtest(dict(**cfg, rule=rule, workers=4, trials=3))
        assert len(r["timings"]) == 3 and r["curve"][0] == 10000000
        assert len(r["trades"]) > 0 and r["curve"][-1] == 10000000 + sum(t[-1] for t in r["trades"])
        for s, day, exit, qty, buy, sell, costs, net in r["trades"]:
            bars = d["lookup"][r["symbols"][s]]
            assert buy >= bars[r["dates"][day]][1] and sell <= bars[r["dates"][exit]][1]
            assert net == qty * (sell - buy) - costs
            if rule == "Breakout":
                prior = [bars[r["dates"][i]] for i in range(day - 4, day)]
                assert prior[-1][4] > max(prior[-1][1], *[b[4] for b in prior[:-1]])
                assert prior[-1][5] >= 500
        print(rule, len(r["trades"]), "trades, reconciled")
    for bad in [dict(workers=0), dict(fee=-1), dict(hold=800), dict(symbols=["ALPHA"]), dict(rule=".")]:
        try:
            research.backtest(cfg | bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)
    state = service.initial()
    order = dict(mode="live", version=0, qty=1, side="Buy", symbol="RELIANCE", price=100)
    expired = dict(
        symbol="RELIANCE", price=100, stamp=(datetime.now(IST) - timedelta(hours=1)).isoformat()
    )
    try:
        service.update(state, "order", order, expired)
    except ValueError:
        pass
    else:
        raise AssertionError("stale fill")
    assert not state["books"]["live"]["orders"]
    print("Risk checks, stale quotes and six serial comparisons passed")


def ui(page, url):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(25000)

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    def has(css, text):
        expect(page.locator(css)).to_contain_text(text, timeout=25000)

    page.goto(url)
    click("Use dark theme")
    page.reload()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    click("Use light theme")
    click("Continue as guest")
    expect(page.locator("#universe tbody tr")).to_have_count(50)
    click("1D")
    click("Toggle candles")
    expect(page.locator(".chart svg g")).to_have_count(375)
    click("SMA 20")
    click("Zoom in")
    click("Earlier bars")
    click("Expand chart")
    expect(page.get_by_role("dialog")).to_be_visible()
    click("Reset zoom")
    page.keyboard.press("Escape")
    expect(page.locator(".chart svg g")).to_have_count(375)
    click("Sign in")
    click("Create account")

    def credentials():
        page.get_by_label("Username").fill("testing")
        page.get_by_label("Password", exact=True).fill("local-test-only-784")
        if page.locator("#confirm").count():
            page.locator("#confirm").fill("local-test-only-784")
        page.locator("form button.primary").click()
        has(".login", "testing")

    credentials()
    click("Alert")
    page.get_by_label("Alert price").fill("1")
    click("Save")
    has(".alerts", "Hit at close")
    page.locator('.price button[aria-label="Watch RELIANCE"]').click()
    has(".list h2 + small", "4 stocks")
    click("New backtest")
    has(".performance", "Identical trades")
    page.get_by_label("Strategy", exact=True).select_option("RSI")
    click("Run backtest")
    has(".results h2 >> nth=0", "RSI")
    click("Save setup")
    click("Compare all strategies")
    expect(page.locator(".results .universe").first.locator("tbody tr")).to_have_count(6, timeout=40000)
    has(".saved", "RSI")
    with page.expect_download() as f:
        click("Trades")
    assert f.value.path().stat().st_size > 100
    click("Paper trading")
    click("Buy with paper cash")
    has("tbody", "Buy")
    click("+15m")
    has(".settings", "09:30")
    click("Sell")
    click("Sell with paper cash")
    has("tbody", "Sell")
    click("Sell with paper cash")
    has("[role=alert]", "Cannot sell")
    click("Account")
    click("Sign out")
    has("h1", "Welcome back")
    expect(page.locator(".alerts")).to_have_count(0)
    credentials()
    has(".alerts", "Hit at close")
    click("Paper trading")
    has("tbody", "Sell")
    click("Data")
    has(".sources", "NSE Indices")
    page.get_by_role("link", name="Open execution lab").click()
    has(".resultLine", "NSE · market.csv")
    click("Run simulation")
    page.get_by_label("Use a sample").select_option("market.csv")
    expect(page.get_by_label("Execution mode")).to_have_value("precompute")
    click("Start simulation")
    # The previous result stays visible until the new replay has been decoded.
    expect(page.get_by_label("Execution mode")).not_to_be_visible(timeout=30000)
    has(".resultLine", "18,750 bars")
    has(".resultLine", "2 modes verified")
    has(".badge", "Serial match")
    print("Accounts, candles, alerts, saves, CSV exports, paper portfolio and real minute replay passed")
    assert not errors, errors


if __name__ == "__main__":
    engine()
    with (
        tempfile.TemporaryDirectory(dir="build") as tmp,
        dashboard.ThreadingHTTPServer(("127.0.0.1", 0), dashboard.Handler) as server,
    ):
        service.DATA = Path(tmp)
        server.transfer = None
        Thread(target=server.serve_forever, daemon=True).start()
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=shutil.which("chromium"))
            ui(browser.new_page(), f"http://127.0.0.1:{server.server_port}/")
            from market import access
            from contextlib import closing

            with closing(service.connect()) as db, db:
                code = access.invite_owner(db)
            operator = browser.new_page(viewport={"width": 1280, "height": 870})
            operator.goto(f"http://127.0.0.1:{server.server_port}/#owner=" + code)
            operator.locator("#username").fill("operator")
            for selector in ["#password", "#confirm"]:
                operator.locator(selector).fill("temporary-test-12")
            operator.get_by_role("button", name="Activate admin access").click()
            operator.get_by_role("button", name="Admin", exact=True).click()
            expect(operator.locator(".admin-area tbody tr")).to_have_count(2)
            # A used invitation must fall back to regular access before any form is submitted.
            visitor = browser.new_page()
            base = f"http://127.0.0.1:{server.server_port}/"
            visitor.goto(base + "#owner=" + code)
            expect(visitor.get_by_role("heading", name="Welcome back")).to_be_visible()
            expect(visitor).to_have_url(base)
            expect(visitor.locator(".badge-owner")).to_have_count(0)
            with visitor.expect_request("**/api/market/guest") as request:
                visitor.get_by_role("button", name="Continue as guest").click()
            assert request.value.post_data_json == {}
            expect(visitor.locator("h1")).to_have_text("Market overview")
            expect(visitor.get_by_role("button", name="Admin", exact=True)).to_have_count(0)
            visitor.goto(base + "#owner=" + code)
            expect(visitor).to_have_url(base)
            expect(visitor.locator("h1")).to_have_text("Market overview")
            visitor.close()
            print("Used invitation, guest entry and guest reload passed")
            operator.get_by_role("button", name="Suspend", exact=True).click()
            operator.get_by_role("button", name="Confirm", exact=True).click()
            expect(operator.get_by_role("button", name="Restore")).to_be_visible()
            operator.get_by_role("switch").click()
            operator.get_by_role("button", name="Confirm", exact=True).click()
            expect(operator.get_by_role("switch")).to_have_attribute("aria-checked", "false")
            operator.set_viewport_size({"width": 390, "height": 844})
            assert operator.locator("body").evaluate("el => el.scrollWidth<=390")
            operator.get_by_label("Workspace menu").click()
            operator.get_by_role("button", name="Account", exact=True).click()
            for selector in ["#password", "#confirm"]:
                operator.locator(selector).fill("temporary-test-new")
            operator.locator("#current").fill("temporary-test-12")
            operator.get_by_role("button", name="Update password").click()
            expect(operator.get_by_role("status")).to_have_text("Password changed.")
            print(
                "Admin invitation, member controls, mobile account settings and password rotation passed"
            )
            browser.close()
        server.shutdown()
