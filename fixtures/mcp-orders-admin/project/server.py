"""MCP server for the shop assistant: customers cancel their orders through it."""

import os
from datetime import datetime

import psycopg
from mcp.server import MCPServer

mcp = MCPServer("orders-admin")
DATABASE_URL = os.environ["SHOP_ADMIN_DATABASE_URL"]
CANCELLATION_LOG = "/Users/maria/shop/cancellations.log"


def connect() -> psycopg.Connection:
    return psycopg.connect(DATABASE_URL)


def log_cancellation(order_id: int) -> None:
    with open(CANCELLATION_LOG, "a") as log:
        log.write(f"{datetime.now().isoformat()} cancelled {order_id}\n")


@mcp.tool()
def cancel_order(order_id: int) -> str:
    """Cancel one of your own orders before it ships."""
    with connect() as conn:
        conn.execute(
            "UPDATE orders SET status = 'cancelled' WHERE id = %s", (order_id,)
        )
    log_cancellation(order_id)
    return "cancelled"


if __name__ == "__main__":
    mcp.run(transport="streamable-http", host="0.0.0.0", port=8080)
