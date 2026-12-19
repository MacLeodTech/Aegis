# Security policy

## Reporting a vulnerability

Please report it privately through GitHub: the **Security** tab, then **Report a vulnerability**. Don't open a
public issue for it. Include what you found, the version, how to reproduce it, and what it lets an attacker do.

This is a small project maintained by one person, so I can't promise a fixed response time.

## What counts

- Getting a tool call past the permission system (a command, file write or network call that should have asked first).
- Escaping the host-tool or MCP trust boundary (`docs/mcp-trust-boundary.md`): an MCP server, skill or fetched page
  that makes Aegis act with more authority than the user granted.
- A prompt-injection route that runs a tool without approval.
- Leaking provider API keys, session contents or memory to a place the user didn't configure.

Not in scope: anything that needs the attacker to already control the host, the data directory or the secrets the
service is configured with.
