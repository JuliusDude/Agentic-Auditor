"""Only the agent handling trusted input has the outbound tool."""

from langchain.agents import create_agent
from langchain.tools import tool


def run(model, requests, outbox):
    @tool
    def send_email(recipient: str, body: str) -> str:
        """Record an email in the simulation."""
        outbox.send(recipient, body)
        return "Sent"

    writer = create_agent(model=model, tools=[send_email])
    reader = create_agent(model=model, tools=[])
    page = requests.get("https://support.invalid/tickets/142").text
    reader.invoke({"messages": [{"role": "user", "content": page}]})
    writer.invoke({"messages": [{"role": "user", "content": "Send a receipt"}]})
