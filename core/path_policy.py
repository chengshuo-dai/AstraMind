"""File path:  MCP filesystem total config.mcp ."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from core.mcp_paths import _project_root, resolve_filesystem_allowed_dirs

_BOUNDARY_NOTE = (
    "(: accessSettingsinconfigurationFile, "
    "in'Settings → MCP File access scope'in)"
)


class PathPolicyError(PermissionError):
    """Pathin."""


def is_sandbox_enabled(config: dict | None = None) -> bool:
    if config is None:
        config = _load_config()
    sec = config.get("security") or {}
    if "filesystem_sandbox" in sec:
        return bool(sec.get("filesystem_sandbox"))
    return True


def _load_config() -> dict:
    from core.security.secrets import load_app_config
    return load_app_config(_project_root() / "config.yaml")


def get_allowed_roots(config: dict | None = None, project_root: Path | None = None) -> list[Path]:
    if config is None:
        config = _load_config()
    root = project_root or _project_root()
    try:
        from core.security.permissions import resolve_current_user
        from core.workspace import (
            ensure_layout,
            is_workspace_enabled,
            shared_dir,
            use_workspace_for_user,
            user_dir,
            workspace_root,
        )

        user = resolve_current_user()
        if user and use_workspace_for_user(user):
            ensure_layout()
            if user.is_admin:
                dirs = [workspace_root()]
                if is_sandbox_enabled(config):
                    for p in resolve_filesystem_allowed_dirs(config, root):
                        if not any(str(p).lower() == str(d).lower() for d in dirs):
                            dirs.append(p)
                return dirs
            return [shared_dir(), user_dir(user.id)]
    except Exception:
        pass
    if not is_sandbox_enabled(config):
        return []
    dirs = list(resolve_filesystem_allowed_dirs(config, root))
    try:
        from core.workspace import is_workspace_enabled, policy_roots, ensure_layout

        if is_workspace_enabled(config):
            ensure_layout()
            ws = policy_roots()[0]
            if not any(str(ws).lower() == str(d).lower() for d in dirs):
                dirs.append(ws)
    except Exception:
        pass
    return dirs


def is_under(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def resolve_user_path(path: str, project_root: Path | None = None) -> Path:
    if not path or not str(path).strip():
        raise PathPolicyError("path was not provided")
    root = project_root or _project_root()
    p = Path(str(path).strip()).expanduser()
    if not p.is_absolute():
        p = root / p
    return p.resolve()


def assert_path_allowed(
    path: str,
    config: dict | None = None,
    project_root: Path | None = None,
    *,
    must_exist: bool = False,
    must_be_dir: bool = False,
    must_be_file: bool = False,
    write: bool = False,
) -> Path:
    """Pathin; allowReturnPath."""
    resolved = resolve_user_path(path, project_root)
    try:
        from core.security.permissions import resolve_current_user
        from core.workspace import use_workspace_for_user, assert_access as ws_assert

        user = resolve_current_user()
        if user and use_workspace_for_user(user):
            return ws_assert(
                str(resolved),
                user,
                must_exist=must_exist,
                must_be_dir=must_be_dir,
                must_be_file=must_be_file,
                write=write,
            )
    except Exception as e:
        if isinstance(e, PermissionError):
            raise PathPolicyError(str(e)) from e
        raise
    roots = get_allowed_roots(config, project_root)
    if roots and not any(is_under(resolved, r) for r in roots):
        allowed_hint = ", ".join(str(r) for r in roots[:5])
        if len(roots) > 5:
            allowed_hint += " …"
        raise PathPolicyError(
            f"Path'{resolved}'inaccess.: {allowed_hint} {_BOUNDARY_NOTE}"
        )
    if must_exist and not resolved.exists():
        raise PathPolicyError(f"Path does not exist: {resolved}")
    if must_be_dir and resolved.exists() and not resolved.is_dir():
        raise PathPolicyError(f"yesFolder: {resolved}")
    if must_be_file and resolved.exists() and not resolved.is_file():
        raise PathPolicyError(f"yesFile: {resolved}")
    return resolved


def check_path(
    path: str,
    config: dict | None = None,
    project_root: Path | None = None,
    **kwargs,
) -> tuple[str | None, str | None]:
    """ToolsAPI: SuccessReturn (abspath, None), failedReturn (None, Error)."""
    if not path or not str(path).strip():
        if kwargs.get("allow_empty"):
            roots = get_allowed_roots(config, project_root)
            if roots:
                return str(roots[0]), None
        return None, "Error: path was not provided"
    try:
        resolved = assert_path_allowed(path, config, project_root, **kwargs)
        return str(resolved), None
    except PathPolicyError as e:
        return None, f"Error: {e}"


def format_allowed_directories_text(
    config: dict | None = None,
    project_root: Path | None = None,
) -> str:
    """PromptorToolsReturncategorylist."""
    if config is None:
        config = _load_config()
    try:
        from core.security.permissions import resolve_current_user, role_permission_hint
        from core.workspace import use_workspace_for_user

        user = resolve_current_user()
        if user and use_workspace_for_user(user):
            roots = get_allowed_roots(config, project_root)
            lines = "\n".join(f"- {p}" for p in roots)
            hint = role_permission_hint(user)
            return f"allowed directories(total {len(roots)} ): \n{lines}\n{hint}"
    except Exception:
        pass
    if not is_sandbox_enabled(config):
        return "FileClose: accesslocal machinePath(operationpermission)."
    roots = get_allowed_roots(config, project_root)
    if not roots:
        return "File, configuration; inSettings → File access scopein."
    lines = "\n".join(f"- {p}" for p in roots)
    return f"allowed directories(total {len(roots)} ): \n{lines}\n{_BOUNDARY_NOTE}"


def list_allowed_directories() -> str:
    """AstraMindTools: Returnfirst."""
    return format_allowed_directories_text()


def default_browse_path(config: dict | None = None, project_root: Path | None = None) -> str:
    roots = get_allowed_roots(config, project_root)
    if roots:
        return str(roots[0])
    return os.path.expanduser("~\\Desktop")


def run_code_sandbox_preamble(project_root: Path) -> str:
    """ run_code subprocess,  open() Path."""
    roots = get_allowed_roots(project_root=project_root)
    if not roots:
        return ""
    roots_repr = repr([str(p) for p in roots])
    return f"""
# --- AstraMindFile()---
import os as _os
from pathlib import Path as _Path

_SANDBOX_ROOTS = [{", ".join(repr(str(p)) for p in roots)}]

def _astramind_under(_p, _root):
    try:
        _p.resolve().relative_to(_Path(_root).resolve())
        return True
    except ValueError:
        return False

def _astramind_guard_path(_file):
    _p = _Path(_file)
    if not _p.is_absolute():
        _p = _Path({str(project_root)!r}) / _p
    _p = _p.resolve()
    if not any(_astramind_under(_p, _r) for _r in _SANDBOX_ROOTS):
        raise PermissionError(
            "Path " + str(_p) + " in.: " + ", ".join(_SANDBOX_ROOTS)
        )
    return _p

_orig_open = open
def open(file, mode="r", *args, **kwargs):
    if isinstance(file, (str, _Path)):
        _m = mode or "r"
        if any(c in _m for c in "rwa+x"):
            _astramind_guard_path(file)
    return _orig_open(file, mode, *args, **kwargs)
# ---  ---
"""
