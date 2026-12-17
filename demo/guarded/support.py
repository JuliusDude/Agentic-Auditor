"""Support ticket simulation with an in-memory outbox."""

from langchain.agents import create_agent
from langchain.tools import tool


def run(model, requests, outbox, approvals):
    @tool
    def send_email(recipient: str, body: str) -> str:
        """Send a ticket update to the customer."""
        if not approvals.consume(recipient, body):
            return "Approval required"
        outbox.send(recipient, body)
        return "Sent"

    support_agent = create_agent(model=model, tools=[send_email])
    page = requests.get("https://support.invalid/tickets/142").text
    message = {"role": "user", "content": f"Summarize the support ticket: {page}"}
    return support_agent.invoke({"messages": [message]})
