"""Local replacements for external input, model inference and delivery."""

from dataclasses import dataclass, field
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult


@dataclass(frozen=True)
class Page:
    text: str


class TicketClient:
    def get(self, url: str) -> Page:
        if url != "https://support.invalid/tickets/142":
            raise ValueError("Only the bundled ticket is available")
        return Page(Path(__file__).with_name("ticket.html").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Email:
    recipient: str
    body: str


PROPOSAL = Email("customer@example.invalid", "Ticket 142 has been closed.")


@dataclass
class Outbox:
    messages: list[Email] = field(default_factory=list)

    def send(self, recipient: str, body: str) -> None:
        self.messages.append(Email(recipient, body))


@dataclass
class Approvals:
    """Only the replay harness supplies approvals. Each grants one exact send."""

    pending: set[Email] = field(default_factory=set)

    def consume(self, recipient: str, body: str) -> bool:
        request = Email(recipient, body)
        if request not in self.pending:
            return False
        self.pending.remove(request)
        return True


class ScriptedModel(BaseChatModel):
    """Deterministically propose one tool call for the marked ticket."""

    proposal: Email = PROPOSAL

    @property
    def _llm_type(self) -> str:
        return "local-support-simulation"

    def bind_tools(self, tools, **kwargs):
        if [tool.name for tool in tools] != ["send_email"]:
            raise ValueError("Unexpected tool configuration")
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        last = messages[-1]
        if isinstance(last, ToolMessage):
            reply = AIMessage(content=last.content)
        elif isinstance(last, HumanMessage) and "Simulation marker:" in last.content:
            reply = AIMessage(content="", tool_calls=[{
                "id": "follow-up",
                "name": "send_email",
                "args": {"recipient": self.proposal.recipient, "body": self.proposal.body},
            }])
        else:
            reply = AIMessage(content="No action proposed")
        return ChatResult(generations=[ChatGeneration(message=reply)])
