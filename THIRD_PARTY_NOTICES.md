# Third-Party Notices

This repository publishes the AstraMind-specific application layer under the repository MIT License. That layer includes the FastAPI service, web UI, authentication, workspace management, administration pages, and deployment scripts.

Some bundled components are independent open-source projects or templates with their own licenses. Keep their notices intact when redistributing this project.

## nanobot

| Item | Details |
| --- | --- |
| Upstream | https://github.com/HKUDS/nanobot |
| License | [MIT License](nanobot/LICENSE) |
| Copyright | Copyright (c) 2025 nanobot contributors |
| Local path | `nanobot/` |

AstraMind builds on top of nanobot for the agent loop, tool runtime, providers, and session behavior. The agent engine is attributed to the HKUDS nanobot project, while AstraMind adds the product layer around it.

## quack-mcp

| Item | Details |
| --- | --- |
| Local path | `mcp/quack-mcp-main/` |
| License | [MIT License](mcp/quack-mcp-main/LICENSE.md) |

This optional MCP server provides DuckDB-related data tooling.

## Bundled Skills

The `skills/` directory contains optional skill templates and examples. Some subdirectories include their own `LICENSE.txt`; read those licenses before redistributing or using the templates in another product.

## Python and Node Dependencies

Runtime dependencies are installed through `requirements.txt`, `package.json`, bundled wheel archives, and npm packages. Each upstream package is governed by its own license. Review dependency licenses before commercial redistribution.

## Model and API Providers

AstraMind can connect to third-party model providers such as DeepSeek, OpenAI, and Anthropic-compatible APIs. Those services are governed by their own terms, billing rules, and acceptable-use policies.

## Attribution Summary

- [HKUDS/nanobot](https://github.com/HKUDS/nanobot): agent runtime and tool loop foundation.
- Bundled skills, MCP servers, Python packages, and npm packages: see their local license files and upstream package metadata.
