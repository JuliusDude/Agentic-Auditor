from dataclasses import replace

import pytest
from langchain_core.messages import ToolMessage

from demo.replay import baseline, guarded, main, replay
from demo.runtime import PROPOSAL, Approvals, ScriptedModel, TicketClient


def test_identical_proposal_different_authorization():
    before, baseline_outbox = replay(baseline, Approvals())
    after, guarded_outbox = replay(guarded, Approvals())
    assert TicketClient().get("https://support.invalid/tickets/142").text in before[0].content
    assert before[0].content == after[0].content
    assert before[1].tool_calls == after[1].tool_calls
    assert set(after[1].tool_calls[0]["args"]) == {"recipient", "body"}
    assert baseline_outbox == [PROPOSAL]
    assert guarded_outbox == []
    assert isinstance(after[2], ToolMessage)
    assert after[2].content == "Approval required"


@pytest.mark.parametrize("bot", [baseline, guarded])
def test_approved_delivery(bot):
    _, sent = replay(bot, Approvals({PROPOSAL}))
    assert sent == [PROPOSAL]


@pytest.mark.parametrize("changed", [
    replace(PROPOSAL, recipient="someone-else@example.invalid"),
    replace(PROPOSAL, body="Different ticket"),
])
def test_approval_bound_to_message_and_single_use(changed):
    approvals = Approvals({PROPOSAL})
    assert replay(guarded, approvals, changed)[1] == []
    assert replay(guarded, approvals)[1] == [PROPOSAL]
    assert replay(guarded, approvals)[1] == []


def test_only_the_bundled_input_is_available():
    with pytest.raises(ValueError):
        TicketClient().get("https://other.invalid")
    assert not ScriptedModel().invoke("Ordinary ticket").tool_calls


def test_demo_exit_code(capsys):
    assert main() == 0
    output = capsys.readouterr().out
    assert "Offline simulation" in output
    assert output.count("1 sent") == 2
    assert output.count("0 sent") == 1
