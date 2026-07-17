# AstraMind Agent

AstraMind Agent is a local and LAN-friendly AI assistant for personal and small-team use. It provides a browser-based chat interface, account-based access control, shared workspaces, file upload and browsing, optional knowledge-base retrieval, and MCP-powered tools.

The agent runtime is based on the open-source [nanobot](https://github.com/HKUDS/nanobot) project. AstraMind adds the web application, authentication, workspace management, administration screens, and deployment scripts around that runtime. See [Third-Party Notices](THIRD_PARTY_NOTICES.md) for attribution and license notes.

## What It Does

- Browser chat with streaming responses and persistent conversations.
- Shared and per-user workspaces for uploaded files.
- Role-based access for administrators, members, and read-only users.
- Optional document generation, spreadsheet analysis, knowledge retrieval, database tools, OCR, archive handling, and MCP integrations.
- Windows-first deployment scripts, with the FastAPI service runnable on macOS or Linux when dependencies are installed manually.

## Quick Start on Windows

### 1. Install prerequisites

| Software | Required | Notes |
| --- | --- | --- |
| Git + Git LFS | Yes | Used to clone the repository and fetch offline dependency bundles. |
| Python 3.12 64-bit | Yes | Matches the bundled offline wheels. Enable "Add to PATH" during installation. |
| Node.js 18+ | Optional | Needed for the full MCP tool set. Basic chat can run without it. |

### 2. Clone and fetch assets

```powershell
git clone <your-new-repository-url>
cd astramind-agent
git lfs install
git lfs pull
```

### 3. Install the local runtime

Double-click `setup_deploy.bat`.

The script creates `venv`, installs dependencies from local wheels when available, creates `config.yaml` and `.env`, and prepares runtime data folders.

### 4. Configure secrets

Open `.env` and set at least:

```env
DEEPSEEK_API_KEY=sk-your-deepseek-key
ASTRAMIND_ADMIN_PASSWORD=your-admin-password
```

You can switch providers and models in `config.yaml`.

### 5. Start the app

| Script | Purpose |
| --- | --- |
| `launch_astramind.bat` | Starts the service in the background and opens the browser. |
| `run_server.bat` | Starts the service with a visible console for troubleshooting. |

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) on the host machine. Other devices on the same LAN can use `http://<server-ip>:8000/` when the firewall allows port `8000`.

### 6. Sign in

The default bootstrap username is defined in `config.yaml` under `security.bootstrap_admin.username` and is normally `admin`. The password is the value of `ASTRAMIND_ADMIN_PASSWORD` in `.env`.

## Local Development on macOS or Linux

The original deployment flow is Windows-first. For development on macOS or Linux, create a Python 3.12 virtual environment and install the service dependencies manually. A minimal local run looks like this:

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python fastapi 'uvicorn[standard]' loguru pydantic pydantic-settings PyYAML python-multipart PyJWT bcrypt httpx openai aiohttp requests rich sse-starlette chromadb qdrant-client tiktoken jinja2 cryptography pandas numpy scikit-learn scipy
cp config.example.yaml config.yaml
ASTRAMIND_API_KEY=local-dev-key ASTRAMIND_JWT_SECRET=local-dev-jwt-secret ASTRAMIND_ADMIN_PASSWORD=admin123 DEEPSEEK_API_KEY=sk-your-key .venv/bin/python main.py
```

## Configuration Files

| File | Purpose | Commit? |
| --- | --- | --- |
| `.env` | API keys, admin password, JWT secret | No |
| `config.yaml` | Local model, MCP, security, and workspace settings | No |
| `config.example.yaml` | Safe configuration template | Yes |
| `requirements.txt` | Full dependency lock used by deployment scripts | Yes |

Never commit populated secrets or private local configuration.

## Roles

| Role | Chat and tools | Files |
| --- | --- | --- |
| `admin` | Full tool access | Full workspace access |
| `member` | Write-capable tools | Shared workspace and own user folder |
| `readonly` | Read/query tools only | Shared and own folder in read-only mode |

Workspace folders are stored under `data/workspace/shared/` and `data/workspace/users/<user-id>/`.

## Stopping the Service

- If started with `run_server.bat`, press `Ctrl+C` in the console.
- If started with `launch_astramind.bat`, stop the Python process from Task Manager or run:

```powershell
Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
```

## Documentation

- [Deployment Guide](docs/deployment-guide.md)
- [Offline Deployment](docs/offline-deployment.md)
- [User Guide](docs/user-guide.md)
- [Project Structure](docs/project-structure.md)
- [Architecture Notes](docs/architecture-notes.md)
- [Roadmap](docs/roadmap.md)

## Tech Stack

FastAPI, nanobot, SQLite, JWT authentication, Chroma vector storage, optional MCP servers, and a browser-based HTML/CSS/JavaScript frontend.

## License and Attribution

AstraMind-specific application code is released under the repository [MIT License](LICENSE). The bundled nanobot runtime keeps its own MIT license under `nanobot/LICENSE`. Additional bundled skills and dependencies may have their own licenses; see [Third-Party Notices](THIRD_PARTY_NOTICES.md).
