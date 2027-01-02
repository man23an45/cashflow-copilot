"""What the app does when the network or the phone misbehaves. The book must never be lost, and "Saved" never said wrongly.

    python demo/general-store/bad_network_check.py [app address, default http://localhost:3000]

Needs playwright with chromium. Runs as a guest: nothing leaves the browser.
"""
import json, re, sys
from playwright.sync_api import sync_playwright
U = (sys.argv[1:] or ["http://localhost:3000"])[0].rstrip("/"); bad = []
BOOK, CHAT = "cashflow-copilot:book:v1", "cashflow-copilot:v1"
def ok(n, c, x=""):
    print("PASS" if c else "FAIL", n, "" if c else repr(x)[:300])
    if not c: bad.append(n)
def start(b):
    c = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True); pg = c.new_page(); pg.errs = []
    pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    pg.goto(U); pg.wait_for_function(f"!!localStorage.getItem('{BOOK}')", timeout=20000); pg.wait_for_timeout(600); return c, pg
def send(pg, q):
    pg.fill("#question", q); pg.press("#question", "Enter"); pg.wait_for_timeout(300)
    pg.wait_for_selector(".msg-working", state="detached", timeout=60000); pg.wait_for_timeout(250)
def log(pg): return pg.evaluate(f"()=>{{try{{return JSON.parse(localStorage.getItem('{BOOK}')).log.length}}catch{{return -1}}}}")
text = lambda pg: re.sub(r"\s+", " ", pg.inner_text("body"))
BODIES = {"cut off": '{"book": {"busi', "a web page": "<html>Sign in to Wi-Fi</html>", "empty object": "{}", "null": "null", "nothing": ""}
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, body in BODIES.items():
        c, pg = start(b); send(pg, "Sold ₹700 cash"); pg.locator(".slip .confirm-bar .btn-primary").first.click(); pg.wait_for_selector(".slip.is-saved"); had = log(pg)
        send(pg, "Received ₹5,000 from Sharma Stores")
        pg.route("**/api/ledger/confirm", lambda r, _q, body=body: r.fulfill(status=200, body=body, content_type="application/json"))
        pg.locator(".slip.is-open .confirm-bar .btn-primary").last.click(); pg.wait_for_timeout(900)
        ok(f"confirm, reply {name}: book kept", log(pg) == had, log(pg)); ok(f"confirm, reply {name}: not called saved", pg.locator(".slip.is-saved").count() == 1)
        pg.unroute("**/api/ledger/confirm"); pg.reload(); pg.wait_for_timeout(2500)
        ok(f"confirm, reply {name}: saved once when the network is back", log(pg) == had + 1, log(pg)); ok(f"confirm, reply {name}: no crash", not pg.errs, pg.errs); c.close()
        c, pg = start(b); pg.route("**/api/chat", lambda r, _q, body=body: r.fulfill(status=200, body=body, content_type="application/json"))
        send(pg, "Who owes me money?"); ok(f"question, reply {name}: Retry offered", pg.get_by_role("button", name=re.compile("Retry|try again", re.I)).count() >= 1, text(pg)[-300:])
        ok(f"question, reply {name}: no crash, no inner words", not pg.errs and "Cannot read" not in text(pg) and "undefined" not in text(pg), pg.errs)
        pg.unroute("**/api/chat"); pg.get_by_role("button", name=re.compile("Retry|try again", re.I)).first.click(); pg.wait_for_timeout(1800)
        ok(f"question, reply {name}: Retry works", "owe you" in text(pg), text(pg)[-300:]); c.close()
    c, pg = start(b); pg.route("**/api/overview", lambda r: r.fulfill(status=200, body="{}")); pg.route("**/api/brief", lambda r: r.fulfill(status=200, body="{}"))
    for path in ("/today", "/records/stock", "/records/parties", "/insights"):
        pg.goto(U + path); pg.wait_for_timeout(1500); ok(f"{path} with an empty reply: still standing", not pg.errs and len(text(pg)) > 80, pg.errs or text(pg)); pg.errs.clear()
    c.close()
    c, pg = start(b); pg.route("**/api/chat", lambda r: None); pg.fill("#question", "Who owes me money?"); pg.press("#question", "Enter"); pg.wait_for_timeout(600); pg.reload(); pg.wait_for_timeout(1500)  # still held: letting it go first would deliver the answer
    ok("closed before the answer came: Retry on return", pg.get_by_role("button", name=re.compile("Retry|try again", re.I)).count() >= 1, text(pg)[-200:]); c.close()
    c, pg = start(b)
    for q in ("Sold 2 bags sugar to Sharma at 2100 each", "to Gupta", "make it 3", "it was atta not sugar"): send(pg, q)
    last = re.sub(r"\s+", " ", pg.locator(".slip").last.inner_text())
    ok("slip changed three times: the last one holds every change, the others are set aside", "3 bags of Wheat atta" in last and "Gupta" in last and pg.locator(".slip.is-open").count() == 1, last)
    pg.locator(".slip.is-open .confirm-bar .btn-primary").click(); pg.wait_for_selector(".slip.is-saved"); send(pg, "no make it 5")
    ok("a change after saving points to Cancel E0001", "Cancel E0001" in text(pg) and pg.locator(".slip.is-open").count() == 0, text(pg)[-250:]); c.close()
    c, pg = start(b); pg.fill("#question", "a" * 2050); pg.wait_for_timeout(200)
    ok("too long: nothing cut, Send waits, reason shown", len(pg.input_value("#question")) == 2050 and pg.locator(".send").is_disabled() and "Too long by 50" in text(pg), text(pg)[-200:]); c.close()
    c, pg = start(b)
    pg.evaluate(f"""()=>{{localStorage.setItem('{CHAT}', JSON.stringify({{statements:[{{name:1}},null],messages:[null,5,{{role:'assistant',text:'old'}},{{role:'assistant',text:'x',toolCalls:[null,{{}}],pending:{{id:1}},pendingState:'open'}},{{role:'boss',text:'y'}}]}})); sessionStorage.setItem('cashflow-copilot:draft','5');}}""")
    pg.reload(); pg.wait_for_timeout(1500); ok("odd things in storage: still opens", not pg.errs and pg.locator("#question").count() == 1, pg.errs); c.close()
    c, pg = start(b); pg.locator("input[type=file]").first.set_input_files([{"name": f"s{i}.csv", "mimeType": "text/csv", "buffer": f"Date,Description,Amount\n{i % 27 + 1:02d}/11/2026,Shop {i},{100 + i}.00\n".encode()} for i in range(14)]); pg.wait_for_timeout(5000)
    ok("14 statements: says which were left out", "up to 12 bank statements" in text(pg), text(pg)[:300]); send(pg, "How much cash do I have?"); ok("14 statements: questions still work", "Couldn't get" not in text(pg), text(pg)[-200:]); c.close()
    b.close()
print(f"{len(bad)} problem(s).", *bad, sep="\n  "); sys.exit(bool(bad))
