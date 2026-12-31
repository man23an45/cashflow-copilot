"""Opens the app with the full demo shop as a guest (nothing leaves the browser) and checks the busy screens.

    python demo/general-store/rehearse.py --save
    python demo/general-store/ui_check.py [app address, default http://localhost:3000]

Needs playwright with chromium. Screenshots go to a temporary folder, printed at the end.
"""
import re, sys, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
book=(Path(__file__).parent/"book.json").read_text(); U=(sys.argv[1:] or ["http://localhost:3000"])[0].rstrip("/"); OUT=tempfile.mkdtemp(); bad=[]
def ok(n, c, x=""):
    print("PASS" if c else "FAIL", n, "" if c else x)
    if not c: bad.append(n)
with sync_playwright() as p:
    b=p.chromium.launch()
    for nm,vp in (("phone",(390,844)),("desk",(1280,860))):
        c=b.new_context(viewport={"width":vp[0],"height":vp[1]},color_scheme="dark" if nm=="phone" else "light",has_touch=nm=="phone"); pg=c.new_page(); errs=[]
        pg.on("pageerror",lambda e:errs.append(str(e)))
        pg.goto(U); pg.evaluate("b=>localStorage.setItem('cashflow-copilot:book:v1',b)",book); pg.goto(U); pg.wait_for_timeout(2500)
        sug=pg.locator(".suggestions li").all_inner_texts(); print(sug)
        pg.screenshot(path=f"{OUT}/{nm}_chat.png")
        rec=[s for s in sug if "eceived" in s]
        for s in rec:
            pg.locator(".suggestions button",has_text=s).first.click(); pg.wait_for_selector(".slip.is-open",timeout=15000); ok(f"{nm}: tap gives a slip: {s}",True)
            pg.locator(".slip.is-open .confirm-bar .btn-secondary").first.click(); pg.wait_for_timeout(400)
            if s!=rec[-1]: pg.get_by_role("button",name=re.compile("New chat",re.I)).first.click(); pg.wait_for_timeout(700)
        for q,w in (("Khan Caterers paid 5000 on 31 Feb","date doesn't exist"),("Imran Bhai ko 500 g jeera udhaar","How many packs"),("asdf","didn't get that")):
            pg.fill("#question",q); pg.locator(".composer .send").click(); pg.wait_for_timeout(1500); t=pg.locator(".thread-list > li").last.inner_text(); ok(f"{nm}: {q}",w in t,t[:90] if w not in t else "")
        pg.screenshot(path=f"{OUT}/{nm}_lost.png")
        pg.goto(U+"/records/stock"); pg.wait_for_selector("#find-item"); pg.wait_for_timeout(900); pg.screenshot(path=f"{OUT}/{nm}_stock.png")
        ok(f"{nm}: size once","500 ml (500 ml)" not in pg.locator("main").inner_text())
        pg.fill("#find-item","sugar"); ok(f"{nm}: find item",pg.locator(".ledger-row").count()==2,pg.locator(".ledger-row").count())
        pg.fill("#find-item","zzz"); ok(f"{nm}: none","No name matches" in pg.locator("main").inner_text())
        pg.goto(U+"/records/parties"); pg.wait_for_selector("#find-party"); pg.fill("#find-party","sharma"); pg.wait_for_timeout(500); pg.screenshot(path=f"{OUT}/{nm}_parties.png")
        ok(f"{nm}: find party, no empty supplier group",pg.get_by_role("heading",name="Suppliers",exact=True).count()==0)
        ok(f"{nm}: no sideways scroll",pg.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        pg.goto(U+"/today"); pg.wait_for_timeout(2500); print(pg.locator(".suggestions li").all_inner_texts()); pg.screenshot(path=f"{OUT}/{nm}_today.png",full_page=True)
        ok(f"{nm}: no errors",not errs,errs); c.close()
print(f"{len(bad)} problem(s). Screenshots: {OUT}")
sys.exit(bool(bad))
