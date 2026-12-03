"""A scripted stand-in for the Anthropic client, so tests need no key or network."""
import copy
from types import SimpleNamespace


def text(t):
    return SimpleNamespace(type="text", text=t)


def tool_use(id_, name, input_):
    return SimpleNamespace(type="tool_use", id=id_, name=name, input=input_)


class FakeClient:
    def __init__(self, script):
        self.script = list(script)       # list of (stop_reason, [blocks])
        self.calls = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(copy.deepcopy(kwargs))  # snapshot, like a real API call
        stop, blocks = self.script.pop(0)
        return SimpleNamespace(stop_reason=stop, content=blocks)
