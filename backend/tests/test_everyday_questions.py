"""Ordinary questions a shop owner asked that the assistant didn't understand (UX round, 31 Dec 2026)."""
import pytest

from app.chat.hinglish import normalise
from app.chat.hinglish_out import to_hinglish


@pytest.mark.parametrize("said, means", [
    ("Paisa kahan gaya?", "Where did my money go?"),
    ("paise kahan ja rahe hain", "Where did my money go?"),
    ("cash kam padega kya", "Will I run short in the next 30 days?"),
    ("kya paisa khatam ho jayega", "Will I run short in the next 30 days?"),
    ("aaj kitna kharcha hua", "What were my expenses today?"),
])
def test_money_questions(said, means):
    assert normalise(said).rstrip("?") == means.rstrip("?")


def test_ab_in_a_dues_question_changes_nothing():
    assert normalise("sharma ka ab kitna baaki hai") == normalise("sharma ka kitna baaki hai")


@pytest.mark.parametrize("entry", ["paisa kahan gaya 500", "aaj kitna kharcha hua 200", "aaj 2000 ka kharcha hua"])
def test_a_line_with_an_amount_is_left_for_the_entry_rules(entry):
    assert normalise(entry) not in ("Where did my money go?", "What were my expenses today?")


def test_answers_stay_in_hinglish():
    said = to_hinglish("Sales today: **₹8,500.00**\n- Paid on the spot: ₹8,500.00 (cash ₹8,500.00)\n- On credit (invoices): ₹0.00\n"
                       "Expenses today: **₹2,000.00**\nThese are from entries saved in your book; bank-statement spending is separate.")
    assert "Aaj ki bikri: **₹8,500.00**" in said and "Aaj ka kharcha: **₹2,000.00**" in said
    assert not any(w in said for w in ("Sales", "Paid", "credit", "These"))
    assert to_hinglish("You owe **Patel Traders** **₹34,000.00**:") == "**Patel Traders** ko aapko **₹34,000.00** dene hain:"
    assert to_hinglish("**Ramesh** has nothing outstanding.") == "**Ramesh** ka kuch baaki nahi hai."


# ---- "Gupta & Sons" is one business, never the shop's Gupta Kirana (31 Dec 2026) ----
from fastapi.testclient import TestClient  # noqa: E402

from app.api.main import create_app  # noqa: E402
from app.ledger.book import Party  # noqa: E402
from app.ledger.sample import sample_book  # noqa: E402


def _ask(text, *known, lang="en"):
    b = sample_book()
    b.parties += [Party(name=n, kind="customer") for n in known]
    r = TestClient(create_app()).post("/api/chat", json={"message": text, "book": b.model_dump(mode="json"), "statements": [], "lang": lang})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize("text, name", [
    ("Gupta & Sons paid 5000", "Gupta & Sons"),
    ("Gupta & Sons ne 5000 diye", "Gupta & Sons"),
    ("Sold 2 bags of sugar to Gupta and Sons on credit at 2100 each", "Gupta and Sons"),
    ("Gupta & Sons ko 2 bag cheeni udhaar diya 2100 wali", "Gupta & Sons"),
    ("Paid 5000 to Patel & Co", "Patel & Co"),
    ("Received 5 bags of sugar from Patel and Company", "Patel and Company"),
    ("How much does Gupta & Sons owe me?", "Gupta & Sons"),
    ("Sold 2 bags of sugar to R.K. & Sons at 2100 each", "R.K. & Sons"),
])
def test_a_joined_business_name_is_not_someone_else(text, name):
    j = _ask(text)
    assert not j["pending"] and f"“{name}”" in j["reply"], j["reply"]


def test_a_joined_name_that_is_known_is_used():
    assert _ask("Sold 2 bags of sugar to Gupta & Sons on credit at 2100 each", "Gupta & Sons")["pending"]["data"]["party"] == "Gupta & Sons"
    assert _ask("Gupta Kirana paid 5000", "Gupta & Sons")["pending"]["data"]["party"] == "Gupta Kirana"


def test_first_names_and_two_people_still_work_as_before():
    assert _ask("Gupta paid 5000")["pending"]["data"]["party"] == "Gupta Kirana"
    assert "one entry at a time" in _ask("Sharma and Gupta paid 5000")["reply"]


def test_everyone_together_and_past_statements():
    assert normalise("sab ka ab kitna baaki hai") == "Who owes me money?"
    for past in ("paisa khatam ho gaya, sau rupaye nikale", "cash kam pad gaya to Sharma se liya"):
        assert "run short" not in normalise(past)


def test_a_quantity_is_never_old_dues():
    j = _ask("Sharma ko 2 bori cheeni di ab kitna baaki", lang="hinglish")
    assert not j["pending"] and "ek-ek karke" in j["reply"], j["reply"]
    assert _ask("Ramesh owes me 8000 from before", "Ramesh")["pending"]["data"]["amount"] in ("8000", "8000.00", 8000)


def test_a_hinglish_correction_names_the_entry_in_hinglish():
    assert to_hinglish("- Cancels: E0001 (Goods sold: 2 bags of Sugar)") == "- Cancel hogi: E0001 (Maal becha: Sugar, 2 bags)"
