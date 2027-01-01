"""Is Cashflow Copilot working? Used by .github/workflows/uptime.yml every 15 minutes; standard library only.

Asks the live app the way a visitor would, with the made-up sample shop. Each check is tried three times before it
counts as broken. Prints one line per problem (no shop's data is involved) and exits 1 if there are any.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

APP = (os.environ.get("APP_URL") or "https://cashflow-copilot-tawny.vercel.app").rstrip("/")
SITE = (os.environ.get("SITE_URL") or "https://cashflow-copilot-site.vercel.app").rstrip("/")
WAIT = float(os.environ.get("UPTIME_WAIT", "20"))
SLOW = 15            # seconds: slower than this, three times in a row, counts as broken


def get(url, body=None):
    req = urllib.request.Request(url, headers={"User-Agent": "cashflow-copilot-uptime", "Content-Type": "application/json"},
                                 data=None if body is None else json.dumps(body).encode())
    with urllib.request.urlopen(req, timeout=SLOW) as r:
        return r.read().decode("utf-8", "replace")


def page(url, words):
    def check():
        assert words in get(url), "the page opened without its usual text"
    return check


def answer():
    book = json.loads(get(f"{APP}/api/ledger/sample"))
    book = book.get("book", book)
    out = json.loads(get(f"{APP}/api/chat", {"message": "How much Basmati rice is left?", "book": book, "history": [], "free_only": True}))
    assert "in stock" in out.get("reply", ""), "the answer to a stock question was wrong"


CHECKS = [
    ("The app's page", page(f"{APP}/", "Cashflow Copilot")),
    ("The app's server", lambda: json.loads(get(f"{APP}/api/health"))["status"]),
    ("Signed-in shops' records", lambda: json.loads(get(f"{APP}/api/health/records"))["ok"]),
    ("An answer in Chat", answer),
    ("The website", page(f"{SITE}/", "Cashflow Copilot")),
    ("The website in English", page(f"{SITE}/en", "Cashflow Copilot")),
]


def main():
    bad = []
    for name, check in CHECKS:
        for n in range(3):
            try:
                start = time.monotonic()
                check()
                print(f"ok    {name} ({time.monotonic() - start:.1f} s)")
                break
            except Exception as exc:  # noqa: BLE001
                why = f"error {exc.code}" if isinstance(exc, urllib.error.HTTPError) else str(exc)[:120] or type(exc).__name__
                print(f"retry {name}: {why}")
                if n == 2:
                    bad.append(f"- {name}: {why}")
                else:
                    time.sleep(WAIT)
    if out := os.environ.get("GITHUB_OUTPUT"):
        with open(out, "a") as f:
            f.write(f"bad={'yes' if bad else 'no'}\nproblems<<END\n" + "\n".join(bad) + "\nEND\n")
    print("\n".join(bad) if bad else "Everything works.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
