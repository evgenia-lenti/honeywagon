# Orders server

An MCP server for the shop assistant. Customers chat with the assistant on the shop's
website, and the assistant uses this server to cancel an order of theirs before it
ships.

The server runs on the shop's server and the assistant connects to it over HTTP on
port 8080. It needs `SHOP_ADMIN_DATABASE_URL` in its environment.
