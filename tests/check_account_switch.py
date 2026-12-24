"""Optional offline WebView UI check. Run from the repo root with Playwright and Edge."""

from playwright.sync_api import sync_playwright
from pathlib import Path
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel="msedge",headless=True)
    page=browser.new_page()
    page.set_default_timeout(3000)
    page.route("**/*", lambda route: route.abort())
    page.set_content('<div id="accountPanel"><header><small></small></header></div>')
    ui=Path("UIUX/OrbitlabUI New")
    for css in ("natural-units.css","desktop-account.css"):
        page.add_style_tag(path=str(ui/css))
    page.evaluate("""() => {
        window.showMenu=()=>{};
        window.state={signedIn:true,code:'',url:'',message:'',hosted:false,available:false};
        window.info={unlimited:false,limit:50,remaining:50,resetAt:2000000000,dailyBlocked:false};
        window.pywebview={api:{account_allowance:async()=>info,account_control:async action=>{
            if(action==='hosted')state.hosted=state.available;
            if(action==='local')state.hosted=false;
            return {...state};
        }}};
    }""")
    page.add_script_tag(path=str(ui/'desktop-account.js'))
    page.click('#accountAccess')
    switch=page.get_by_role("switch")
    page.wait_for_selector(".accessLocal")
    assert switch.count()==0
    assert "Not connected" in page.inner_text(".accountAllowance")
    assert page.locator("progress").count()==0
    print("Unavailable: status visible, no dead switch")
    page.click('#accountAccessDialog header button')
    page.evaluate('state.available=true')
    page.click('#accountAccess')
    page.wait_for_function("document.querySelector('.accountAllowance').textContent.includes('50/50')")
    assert '2033' in page.inner_text('.accountAllowance')
    meter=page.locator("progress")
    assert meter.is_visible() and meter.evaluate("el=>el.value===50 && el.max===50")
    page.evaluate("window.OrbitAccount.refreshAllowance()")
    assert meter.evaluate("el=>el.value===50")
    page.evaluate("window.info.remaining=49; window.OrbitAccount.refreshAllowance()")
    page.wait_for_function("document.querySelector('progress')?.value===49")
    assert "49/50" in page.inner_text(".accountAllowance")
    switch.click()
    page.wait_for_function('OrbitAccount.hosted===true')
    assert switch.is_checked()
    page.click('#accountAccessDialog header button')
    page.click('#accountAccess')
    assert switch.is_checked()
    switch.click()
    page.wait_for_function('OrbitAccount.hosted===false')
    assert not switch.is_checked()
    print("Configured: enabled, retained on reopen, turned off")
    for info, label in ((dict(unlimited=True,dailyBlocked=False),"Unlimited"),
                        (dict(unlimited=False,remaining=0,limit=50,resetAt=2000000000,dailyBlocked=False),"0/50"),
                        (dict(unlimited=True,dailyBlocked=True),"Daily limit reached"),
                        (None,"Unavailable")):
        page.click('#accountAccessDialog header button')
        page.evaluate('v=>window.info=v',info)
        page.click('#accountAccess')
        page.wait_for_function("s=>document.querySelector('.accountAllowance').textContent.includes(s)",arg=label)
        if label=="0/50":
            assert meter.is_visible() and meter.evaluate("el=>el.value===0")
        else:
            assert not meter.count()
    print("Allowance: normal, reset date, unlimited, exhausted, daily cap, unavailable")
    browser.close()
