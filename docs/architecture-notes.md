# Architecture Notes

AstraMind Agent has three main layers.

## Web Application

`main.py` creates the FastAPI app, mounts static frontend assets, registers API routers, initializes security, and starts the nanobot adapter.

## Application Layer

`core/` contains routes, authentication, workspace management, document parsing, knowledge-base access, database helpers, tool wrappers, and audit behavior.

## Agent Runtime

`nanobot/` provides the agent loop, provider abstraction, tool registry, MCP integration, prompt templates, sessions, and channel adapters. AstraMind uses this runtime through `nanobot.adapter.AstraMindAdapter`.

## Frontend

`web/` contains the browser UI. It is a static HTML/CSS/JavaScript application served by FastAPI.
