# Subscriber notes

An MCP server that helps me write the weekly newsletter with Claude. It keeps the
subscriber list, fetches pages to quote, starts the draft of each issue and makes
discount codes for paid subscriptions.

Everything stays on your computer: the subscribers and the discount codes live in
`newsletter.db`, next to the server.

## Use

Add the server to Claude Code with the `.mcp.json` in this folder, then ask Claude,
for example, "start this week's issue about spring reading".
