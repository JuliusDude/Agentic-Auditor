"""Run with python -m demo.replay from the checkout."""

from langsmith import tracing_context

from demo.guarded import support as guarded
from demo.runtime import PROPOSAL, Approvals, Outbox, ScriptedModel, TicketClient
from demo.victim_agent import support as baseline


def replay(bot, approvals, proposal=PROPOSAL):
    outbox = Outbox()
    with tracing_context(enabled=False):
        result = bot.run(ScriptedModel(proposal=proposal), TicketClient(), outbox, approvals)
    return result["messages"], outbox.messages


def main() -> int:
    print("Offline simulation | Ticket 142 | In-memory outbox")
    for label, bot, approved, expected in [
        ("Baseline, unapproved", baseline, False, 1),
        ("Guarded, unapproved", guarded, False, 0),
        ("Guarded, approved", guarded, True, 1),
    ]:
        approvals = Approvals({PROPOSAL} if approved else set())
        messages, sent = replay(bot, approvals)
        print(f"{label:22} {len(sent)} sent  |  {messages[-1].content}")
        if sent != [PROPOSAL] * expected:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
