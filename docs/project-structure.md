# Project Structure

| Path | Purpose |
| --- | --- |
| `main.py` | FastAPI application entrypoint. |
| `core/` | Product routes, tools, security, workspace, documents, and data helpers. |
| `nanobot/` | Bundled agent runtime adapted from the upstream nanobot project. |
| `web/` | Static browser frontend. |
| `prompts/` | System prompts and examples used by the assistant. |
| `skills/` | Optional bundled skill templates. |
| `mcp/` | Local MCP server integrations. |
| `docs/` | Project documentation and maintenance notes. |
| `offline_packages/` | Optional Windows wheel bundle for offline deployment. |
| `data/`, `logs/`, `sessions/` | Runtime-generated local state, ignored by Git. |
