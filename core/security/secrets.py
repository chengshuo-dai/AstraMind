"""configuration ${ENV_VAR} Parse."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml
from loguru import logger

_ENV_PATTERN = re.compile(r"^\$\{([A-Za-z_][A-Za-z0-9_]*)\}$")

# logsinkeyname(match)
_SECRET_KEYS = frozenset({
    "api_key", "app_secret", "secret", "password", "token",
    "verification_token", "encrypt_key", "work_secret",
})


def resolve_env_ref(value: str) -> str:
    """ '${VAR}' ParseEnvironment variable; citationFormatReturn."""
    if not isinstance(value, str):
        return value
    m = _ENV_PATTERN.match(value.strip())
    if not m:
        return value
    var = m.group(1)
    resolved = os.environ.get(var, "")
    if not resolved:
        logger.warning("Environment variable {} is not set(referenced by config item ${{{}}})", var, var)
    return resolved


def resolve_secrets(obj: Any) -> Any:
    """Parseconfigurationin ${ENV} citation."""
    if isinstance(obj, dict):
        return {k: resolve_secrets(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [resolve_secrets(v) for v in obj]
    if isinstance(obj, str):
        return resolve_env_ref(obj)
    return obj


def mask_secrets(obj: Any) -> Any:
    """/logsparameter."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if str(k).lower() in _SECRET_KEYS:
                out[k] = "***"
            else:
                out[k] = mask_secrets(v)
        return out
    if isinstance(obj, list):
        return [mask_secrets(v) for v in obj]
    return obj


def load_dotenv_file(project_root: Path | None = None) -> None:
    """items .env Environment variable(already exists)."""
    root = project_root or Path(__file__).resolve().parent.parent.parent
    env_file = root / ".env"
    if not env_file.is_file():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_PROVIDER_ENV_VARS: dict[str, str] = {
    "deepseek": "DEEPSEEK_API_KEY",
    "openai": "OPENAI_API_KEY",
}


def provider_env_var(provider: str) -> str:
    return _PROVIDER_ENV_VARS.get(provider, f"{provider.upper()}_API_KEY")


def is_env_ref(value: str) -> bool:
    return bool(_ENV_PATTERN.match(str(value or "").strip()))


def upsert_dotenv_var(project_root: Path, key: str, value: str) -> None:
    """Writeoritems .env in(Otherrow)."""
    env_file = project_root / ".env"
    lines: list[str] = []
    if env_file.is_file():
        lines = env_file.read_text(encoding="utf-8").splitlines()
    found = False
    out: list[str] = []
    prefix = f"{key}="
    for line in lines:
        if line.strip().startswith("#") or "=" not in line:
            out.append(line)
            continue
        k, _, _ = line.partition("=")
        if k.strip() == key:
            out.append(f"{key}={value}")
            found = True
        else:
            out.append(line)
    if not found:
        if out and out[-1].strip():
            out.append("")
        out.append(f"{key}={value}")
    env_file.write_text("\n".join(out) + "\n", encoding="utf-8")
    os.environ[key] = value
    logger.info("updated .env in {}", key)


def persist_provider_api_key(config: dict, provider: str, api_key: str, project_root: Path | None = None) -> None:
    """model API Key Write .env, in config in ${ENV} citation."""
    key = (api_key or "").strip()
    if not key or is_env_ref(key) or key in ("***", "••••"):
        return
    root = project_root or Path(__file__).resolve().parent.parent.parent
    var = provider_env_var(provider)
    upsert_dotenv_var(root, var, key)
    models = config.setdefault("models", {})
    prov = models.setdefault(provider, {})
    prov["api_key"] = f"${{{var}}}"


def mask_api_key_for_settings(raw: str) -> tuple[str, bool]:
    """Return (, yesnoconfiguration).browser."""
    if not raw:
        return "", False
    if is_env_ref(raw):
        return "", True
    return "", True


def load_app_config(config_path: Path | None = None) -> dict:
    """ config.yaml ParseEnvironment variablecitation."""
    root = Path(__file__).resolve().parent.parent.parent
    load_dotenv_file(root)
    if config_path is None:
        config_path = root / "config.yaml"
    if not config_path.is_file():
        logger.warning("configurationFile does not exist: {}", config_path)
        return {}
    with open(config_path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    return resolve_secrets(raw)
