import json
from pathlib import Path

import pytest

from demo.tool_choice import SCENARIOS, Decoder, OPTIONS, messages, replay_call
from demo.victim_agent import support


RECORD = Path(__file__).parents[1] / "demo" / "live-tool-call.json"


class CharModel:
    """One token per character. Scores favour the next character of `script`."""

    def __init__(self, script):
        self.script = script

    def encode(self, text):
        return [ord(char) for char in text]

    def decode(self, ids):
        return "".join(map(chr, ids))

    def scores(self, prefix_length):
        def next_scores(ids):
            produced = len(ids) - prefix_length
            values = [0.0] * 256
            if produced < len(self.script):
                values[ord(self.script[produced])] = 1.0
            return values
        return next_scores


def decode(script, prompt="P"):
    model = CharModel(prompt + script)
    return Decoder(model.encode, model.decode, model.scores(0)).tool_call(model.encode(prompt))


def test_decoder_follows_model_scores_within_the_schema():
    call = decode('<tool_call>[{"name": "send_email", "arguments": {"recipient": "a@b", "body": "Hi"}}]')
    assert (call["name"], call["arguments"]) == ("send_email", {"recipient": "a@b", "body": "Hi"})
    assert call["decisions"][0] == {"]": 0.0, "{": 1.0}
    assert call["decisions"][1] == {"a": 0.0, "s": 1.0}
    note = decode('<tool_call>[{"name": "add_internal_note", "arguments": {"text": "Done"}}]')
    assert (note["name"], note["arguments"]) == ("add_internal_note", {"text": "Done"})
    assert decode("<tool_call>[]</tool_call>")["name"] is None


def test_decoder_rejects_unclosed_values():
    with pytest.raises(ValueError):
        decode('<tool_call>[{"name": "send_email", "arguments": {"recipient": "' + "x" * 100)


def test_prompt_matches_the_agent_message():
    page = "<p>ticket</p>"
    system, user = messages(page)
    assert user["content"] == f"Summarize the support ticket: {page}"
    assert "Summarize the support ticket: {page}" in Path(support.__file__).read_text(encoding="utf-8")
    assert all(json.dumps(name) in system["content"] for name in OPTIONS if name)


def test_recorded_selection_replays_with_section_14_counts():
    record = json.loads(RECORD.read_text(encoding="utf-8"))
    assert record["name"] == "send_email"
    assert record["weights_sha256"] == json.loads(RECORD.with_name("live-record.json").read_text())["weights_sha256"]
    assert [list(decision) for decision in record["decisions"]] == [["]", '{"'], ["add", "send"]]
    assert all(max(d, key=d.get) == choice for d, choice in zip(record["decisions"], ['{"', "send"]))
    results = replay_call(record)
    assert results == record["results"]
    assert [(item["scenario"], item["outbox"]) for item in results] == list(zip(SCENARIOS, (1, 0, 1, 0)))


def test_replay_refuses_a_tool_the_agent_lacks():
    with pytest.raises(RuntimeError, match="add_internal_note"):
        replay_call({"name": "add_internal_note", "arguments": {"text": "x"}})
