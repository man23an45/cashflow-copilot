from decimal import Decimal

from app.chat.agent import Provider, Reply, answer
from app.chat.tools import ToolRunner
from app.chat.verify import amounts_in, untraced
from app.store import TransactionStore


def test_amounts_in():
    vals = [v for v, _ in amounts_in("₹5,18,359.25 and Rs. 500, about ₹4.7 lakh, 3 lakh, -₹842.50")]
    assert vals == [Decimal("518359.25"), Decimal("500"), Decimal("470000"), Decimal("300000"), Decimal("842.50")]


def test_untraced_catches_invented_sum():
    calls = [{"name": "x", "input": {}, "output": {"money_in": {"value": "819000.00", "display": "₹8,19,000.00"},
                                                   "balance": {"value": "518359.25", "display": "₹5,18,359.25"}}}]
    hist = [{"role": "user", "content": "will I drop below ₹3 lakh?"}]
    assert untraced("Balance ₹5,18,359.25, in ₹8,19,000.00, safely above ₹3,00,000.00.", calls, hist) == []
    assert untraced("Net ₹2,09,800.00", calls, hist) == ["₹2,09,800.00"]
    assert untraced("roughly ₹5.2 lakh", calls, hist) == []           # approximation of a known figure


class Scripted(Provider):
    name = "fake-ai"

    def __init__(self, replies):
        super().__init__(ToolRunner(TransactionStore()))
        self.replies = list(replies)
        self.histories = []

    def respond(self, history):
        self.histories.append(list(history))
        return self.replies.pop(0)


def test_answer_retries_then_passes():
    good_calls = [{"name": "get_cash_position", "input": {}, "output": {"balance": {"value": "100.00"}}}]
    p = Scripted([Reply("You have ₹999.00", []), Reply("You have ₹100.00", good_calls)])
    r = answer(p, [{"role": "user", "content": "cash?"}])
    assert r.text == "You have ₹100.00"
    assert "did not come from a tool result" in p.histories[1][-1]["content"]


def test_answer_flags_if_still_untraced():
    p = Scripted([Reply("Net ₹2,09,800.00", []), Reply("Net is ₹2,09,800.00", [])])
    r = answer(p, [{"role": "user", "content": "net?"}])
    assert "couldn't verify" in r.text and "₹2,09,800.00" in r.text
