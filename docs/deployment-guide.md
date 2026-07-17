# Deployment Guide

AstraMind Agent is Windows-first for packaged deployment, but the FastAPI service can run anywhere Python 3.12 dependencies are available.

## Windows Setup

1. Install Git, Git LFS, Python 3.12 64-bit, and optionally Node.js 18+.
2. Clone your new repository.
3. Run `git lfs pull` when offline packages are stored with LFS.
4. Run `setup_deploy.bat`.
5. Edit `.env` and set model provider secrets plus the admin password.
6. Start with `launch_astramind.bat` or `run_server.bat`.

## First Login

Use the bootstrap admin username from `config.yaml` and the password from `ASTRAMIND_ADMIN_PASSWORD`. Create additional users from the Admin page after login.
