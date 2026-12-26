"""Run real uploads against an ephemeral loopback server from the project root."""
import csv
import io
from pathlib import Path
import shutil
import sys
import tempfile
from threading import Thread
import zipfile
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from playwright.sync_api import sync_playwright, expect

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import dashboard


def run(url, capture=False):
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=shutil.which("chromium"))
        page=browser.new_page(viewport={"width":1360,"height":900})
        page.set_default_timeout(12000)
        errors=[]
        page.on("pageerror",lambda err:errors.append(str(err)))
        page.goto(url+"/lab?demo=1")
        def button(t):
            page.get_by_role('button',name=t,exact=True).click()
        def check(css,text):
            expect(page.locator(css)).to_contain_text(text)
        button("Run simulation")
        if capture:
            page.screenshot(path='work/new.png')
        input_file=page.locator('dialog input[type=file]')
        input_file.set_input_files("fixtures/competing_cash.csv")
        page.get_by_label("Starting cash").fill("1600.00")
        page.get_by_label("Execution mode").select_option("dag")
        button('Start simulation')
        check('.resultLine','6 modes verified')
        check('.stats','₹1,592.50')
        check('.stats','1 rejected')
        if capture:
            page.screenshot(path='work/result.png')
        with page.expect_download() as dl:
            page.get_by_text('Save results').click()
        with zipfile.ZipFile(dl.value.path()) as z:
            assert z.testzip() is None
            for variant in [*dashboard.MODES,'dag-trace']:
                assert z.read(variant+'/comparison.txt').startswith(b'MATCH ')
                for table in ['trades','decisions','ledger','portfolio']:
                    assert z.read(variant+'/'+table+'.csv')==z.read('serial/'+table+'.csv')
            assert len(z.read('dag-trace/trace.csv').splitlines())==61
            assert b'REJECT' in z.read('dag/ledger.csv')
        button("Performance")
        expect(page.locator('.bar')).to_have_count(6)
        button("Task execution")
        expect(page.locator('table').first.locator('tbody tr')).to_have_count(5)
        if capture:
            page.screenshot(path='work/tasks.png')
        print("Verified all modes, separate trace, exact cash, rejection and downloaded records.")
        button("Run simulation")
        def upload(body):
            input_file.set_input_files(dict(name="prices.csv",mimeType="text/csv",buffer=body.encode()))
            button("Start simulation")
        upload("wrong,header\n")
        check('.formError','header')
        header='timestamp,symbol,open,high,low,close,volume\n'
        upload(header+'2026-12-15 09:15,A,103,99,91,92,700\n')
        check('.formError','high_p')
        page.get_by_label('Execution mode').select_option('serial')
        page.get_by_label('Compare all').uncheck()
        page.get_by_label('Capture task').uncheck()
        page.get_by_label('Starting cash').fill('50.70')
        upload(header+'2026-12-15 09:15,A,100.12,102,91,92,700\r\n')
        check('.resultLine','1 mode verified')
        check('.stats','₹50.70')
        check('.records','₹92.00')
        button("Task execution")
        check('main','No trace')
        print("Header and OHLC errors recovered. INR conversion and serial without tracing passed.")
        page.set_viewport_size({'width':390,'height':844})
        button("Run simulation")
        page.get_by_label('Use a sample').select_option('burst500.csv')
        if capture:
            page.screenshot(path='work/phone.png')
        button("Start simulation")
        check('.resultLine','3,000 bars')
        check('.meta','500 symbols')
        for view in ['Trading results','Performance','Task execution']:
            button(view)
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),view
        assert not errors,errors
        print("Mobile 500-symbol replay passed with no page errors.")
        button("Run simulation")
        page.get_by_label("Use a sample").select_option("day.csv")
        page.get_by_label("Execution mode").select_option("precompute")
        page.get_by_label("Strategy",exact=True).select_option("robust31")
        button("Start simulation")
        check(".resultLine","Robust 31")
        button("Task execution")
        check("main","Worker")
        button("Run simulation")
        page.get_by_label("Use a sample").select_option("burst500.csv")
        page.get_by_label("Execution mode").select_option("batch")
        button("Start simulation")
        check(".batchReport","8 portfolio summaries matched")
        expect(page.locator(".batchReport tbody tr")).to_have_count(8)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if capture:
            page.screenshot(path="work/batch.png")
        assert not errors,errors
        page.get_by_label("Use a sample").select_option("breakout-day.csv")
        expect(page.get_by_label("Execution mode")).to_have_value("precompute")
        expect(page.get_by_label("Strategy",exact=True)).to_have_value("breakout")
        expect(page.get_by_label("Workers",exact=True)).to_have_value("2")
        expect(page.get_by_label("Compare all")).not_to_be_checked()
        expect(page.get_by_label("Capture task")).not_to_be_checked()
        if "--full" in sys.argv:
            page.set_viewport_size({"width":1360,"height":900})
            button("Start simulation")
            expect(page.locator(".resultLine")).to_contain_text("187,500 bars",timeout=120000)
            check(".resultLine","2 modes verified")
            button("Performance")
            expect(page.locator(".bar")).to_have_count(2)
            if capture:
                page.screenshot(path="work/full-day.png")
            print("Checked full-day results and performance comparison.")
        assert not errors, errors
        print("Precompute, robust31, batch and the full-day preset passed.")
        browser.close()


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp, dashboard.ThreadingHTTPServer(('127.0.0.1',0),dashboard.Handler) as server:
        dashboard.service.DATA=Path(tmp)
        server.transfer=None
        Thread(target=server.serve_forever,daemon=True).start()
        url=f'http://127.0.0.1:{server.server_port}/'
        for path,code,token in [('api/simulate',403,''),('api/simulate?mode=bad',422,dashboard.TOKEN),
                                ('../README.md',404,'')]:
            try:
                req=Request(url+path,data=b'x' if code!=404 else None,
                            headers={'X-ParallelTrade':token,'Content-Type':'text/csv'})
                urlopen(req)
                raise AssertionError('Expected request rejection')
            except HTTPError as e:
                assert e.code==code
        run(url, '--capture' in sys.argv)
        server.shutdown()
