"""Optional offline Chromium checks. Run in the project root after a release build."""
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import subprocess
from playwright.sync_api import sync_playwright, expect


def sample_runs(root):
    for name, mode in [('serial','serial'), ('adaptive','adaptive'), ('controlled','adaptive')]:
        flags = ['--estimate-ns','500','--dispatch-ns','1000'] if name=='controlled' else []
        subprocess.run(['build/paralleltrade','simulate','--input','fixtures/competing_cash.csv',
                        '--cash-paise','160000','--mode',mode,'--output',root/name,*flags],
                       check=True,stdout=subprocess.DEVNULL)
    for name in ['bad','missing']:
        shutil.copytree(root/'adaptive',root/name)
    d=root/'bad/decisions.csv'
    d.write_text(d.read_text().replace(',BUY,',',HOLD,',1))
    (root/'bad/comparison.txt').write_text('MATCH serial vs adaptive\n')
    (root/'missing/ledger.csv').write_text('sequence,event\n')


def check(page,root):
    errors,requests=[],[]
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request', lambda r: requests.append(r.url))
    page.context.set_offline(True)
    page.set_content(Path('viewer/index.html').read_text())
    page.set_default_timeout(12000)
    run=page.get_by_label('Select run')
    def click(label):
        page.get_by_role('button',name=label,exact=True).click()
    def select(name):
        item=run.locator('option').filter(has_text=name).first
        run.select_option(item.get_attribute('value'))
    def contains(css,text):
        expect(page.locator(css)).to_contain_text(text)
    contains('.badge','Serial match')
    contains('.stats','₹1,00,427.40')
    expect(page.locator('.stats .spark')).to_have_count(4)
    graph=page.locator('.graph')
    for period, maximum in [('30m','29'), ('60m','59'), ('Day','374')]:
        click(period)
        expect(graph).to_have_attribute('aria-valuemax',maximum)
        graph.press('Home')
        expect(graph).to_have_attribute('aria-valuenow','0')
        graph.press('End')
        expect(graph).to_have_attribute('aria-valuenow',maximum)
    click('Expand chart')
    expect(page.locator('.breakdown')).to_be_hidden()
    click('Restore chart')
    expect(page.locator('.breakdown')).to_be_visible()
    click('P&L')
    page.locator('.graph').press('ArrowLeft')
    expect(page.locator('.cursor')).to_be_visible()
    page.locator('.history summary').click()
    page.get_by_label('Portfolio minute').select_option('4')
    contains('.history','09:20')
    contains('.inspector','09:20')
    click('Next page')
    page.get_by_label('Find symbol').fill('alpha')
    page.get_by_label('Filter signals').select_option('SELL')
    contains('.inspector','ALPHA')
    contains('.inspector','SELL')
    click('Trades')
    contains('.records','Entry')
    select('ALPHA & BETA')
    for phrase in ['₹100.00','₹101.00','₹100.50','₹1,020.00 reserved','₹102.25','₹101.50','₹99,992.50']:
        contains('.inspector',phrase)
    page.locator('.records tbody tr').nth(7).press('Enter')
    contains('.inspector','Volume 499 < 500')
    contains('.inspector','HOLD')
    click('View task execution')
    expect(page.locator('table').first.locator('tbody tr')).to_have_count(5)
    contains('.taskhead','BETA')
    contains('.taskDetail','Combine')
    page.locator('.taskDetail button').first.click()
    contains('.taskDetail','Above prior')
    select('Stealing on')
    page.locator('.transfers button').first.click()
    contains('.taskDetail','Stolen from')
    contains('main','Amortize dispatch')
    select('Stealing off')
    contains('main','Stealing disabled')
    select('Split tasks')
    expect(page.locator('table').first.locator('tbody tr')).to_have_count(5)
    click('Performance')
    expect(page.locator('tbody tr')).to_have_count(5)
    contains('.scaling', 'Offline scaling')
    click('Batch')
    contains('.scaling','Eight breakout portfolios')
    click('Robust 31')
    click('Paced')
    click('P99')
    contains('.analysis','18,750')
    select('Signal mismatch')
    contains('[role="alert"]','Record 7 · signal expected BUY, found HOLD')
    expect(page.locator('.bar')).to_have_count(0)
    select('Interrupted run')
    contains('[role="alert"]','Incomplete')
    expect(page.locator('.bar')).to_have_count(0)
    print('Offline samples, chart, keyboard, inspection, traces, performance and invalid states passed')
    upload=page.locator('input[type=file]')
    upload.set_input_files(root/'adaptive')
    contains('.badge','Unverified')
    expect(page.locator('.bar')).to_have_count(0)
    upload.set_input_files(root)
    expect(run.locator('option')).to_have_count(20)
    select('runs/adaptive')
    contains('.badge','Serial match')
    expect(page.locator('.bar')).to_have_count(2)
    assert page.locator('tbody tr').nth(0).locator('td').nth(1).inner_text()=='1'
    click('Trading results')
    click('Rejected')
    contains('.records','Insufficient cash')
    contains('.inspector','BETA')
    click('Task execution')
    contains('main','No trace')
    click('Performance')
    select('runs/controlled')
    contains('.banner','Controlled')
    expect(page.locator('.bar')).to_have_count(2)
    select('runs/bad')
    contains('.banner','Mismatch')
    expect(page.locator('.bar')).to_have_count(0)
    select('runs/missing')
    contains('.banner','Incomplete')
    expect(page.locator('.bar')).to_have_count(0)
    print('Folder import, missing reference, rejection, missing trace, controlled, stale and truncated runs passed')
    select('Market replay')
    for width in [320,390,768,936,1280]:
        page.set_viewport_size({'width':width,'height':844})
        for name in ['Trading results','Performance','Task execution']:
            click(name)
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), (width,name)
    assert not errors and not requests,(errors,requests)
    print('Five viewport widths passed with zero network requests and zero page errors')


if __name__=='__main__':
    with TemporaryDirectory(dir='build') as directory, sync_playwright() as playwright:
        root=Path(directory).resolve()/'runs'
        sample_runs(root)
        browser=playwright.chromium.launch(executable_path=shutil.which('chromium'))
        check(browser.new_page(),root)
        browser.close()
