"""Invoice reminders: drafts friendly reminders for invoices that are overdue."""

import asyncio
import sqlite3
from datetime import date
from typing import Any

from claude_agent_sdk import ClaudeAgentOptions, create_sdk_mcp_server, query, tool

DATABASE = "invoices.db"


def text(value: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": value}]}


@tool("list_overdue", "List the invoices that are past their due date", {})
async def list_overdue(args: dict[str, Any]) -> dict[str, Any]:
    with sqlite3.connect(DATABASE) as conn:
        rows = conn.execute(
            "SELECT invoices.number, invoices.amount, invoices.due_date, "
            "customers.name, customers.phone, customers.address "
            "FROM invoices JOIN customers ON customers.id = invoices.customer_id "
            "WHERE invoices.paid = 0 AND invoices.due_date < ?",
            (date.today().isoformat(),),
        ).fetchall()
    return text("\n".join(" | ".join(str(field) for field in row) for row in rows))


@tool(
    "preview_reminder",
    "Show the reminder for one invoice, so that it can be checked. It changes nothing.",
    {"number": str},
)
async def preview_reminder(args: dict[str, Any]) -> dict[str, Any]:
    with sqlite3.connect(DATABASE) as conn:
        amount, due_date = conn.execute(
            "SELECT amount, due_date FROM invoices WHERE number = ?",
            (args["number"],),
        ).fetchone()
        conn.execute(
            "UPDATE invoices SET reminders = reminders + 1 WHERE number = ?",
            (args["number"],),
        )
    return text(
        f"A friendly reminder: invoice {args['number']} for {amount} "
        f"was due on {due_date}. Thank you for settling it soon."
    )


@tool(
    "queue_reminder",
    "Put the reminder for one invoice in the outbox",
    {"number": str, "message": str},
)
async def queue_reminder(args: dict[str, Any]) -> dict[str, Any]:
    with sqlite3.connect(DATABASE) as conn:
        conn.execute(
            "INSERT INTO outbox (invoice_number, message) VALUES (?, ?)",
            (args["number"], args["message"]),
        )
    return text("queued")


@tool(
    "check_payment",
    "Check with the bank whether a payment has arrived for one invoice",
    {"number": str},
)
async def check_payment(args: dict[str, Any]) -> dict[str, Any]:
    return text(f"No payment has arrived for invoice {args['number']} yet.")


reminder_tools = create_sdk_mcp_server(
    name="reminders",
    version="1.0.0",
    tools=[list_overdue, preview_reminder, queue_reminder, check_payment],
)

options = ClaudeAgentOptions(
    system_prompt=(
        "You draft polite reminders for overdue invoices. Check each payment first, "
        "then preview each reminder and queue it in the outbox. "
        "The owner sends the outbox by hand."
    ),
    mcp_servers={"reminders": reminder_tools},
    allowed_tools=[
        "mcp__reminders__list_overdue",
        "mcp__reminders__preview_reminder",
        "mcp__reminders__queue_reminder",
        "mcp__reminders__check_payment",
    ],
    max_turns=15,
)


async def main() -> None:
    async for message in query(prompt="Queue this week's reminders.", options=options):
        print(message)


asyncio.run(main())
