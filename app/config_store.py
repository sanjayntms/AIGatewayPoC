"""Thread-safe JSON configuration store for AI Gateway and Direct Foundry profiles."""

from __future__ import annotations

import json
import os
import threading
import uuid
from pathlib import Path
from typing import Any

_LOCK = threading.Lock()


def _data_file() -> Path:
    data_dir = Path(os.getenv("DATA_DIR", "./data"))
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "config.json"


def _mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "•" * len(key)
    return f"{key[:4]}{'•' * 8}{key[-4:]}"


def _default_config() -> dict[str, Any]:
    """Seed initial config from environment variables if present."""
    gw_url = os.getenv("AIGATEWAY_BASE_URL", "").strip()
    gw_key = os.getenv("AIGATEWAY_API_KEY", "").strip()
    gw_model = os.getenv("AIGATEWAY_MODEL", "ntmsai/gpt-4o").strip()

    direct_url = os.getenv("DIRECT_AZURE_OPENAI_ENDPOINT", "").strip()
    direct_key = os.getenv("DIRECT_AZURE_OPENAI_API_KEY", "").strip()
    direct_dep = os.getenv("DIRECT_AZURE_OPENAI_DEPLOYMENT", "gpt-4o").strip()
    direct_ver = os.getenv("DIRECT_AZURE_OPENAI_API_VERSION", "2024-10-21").strip()

    gw_profiles = []
    if gw_url:
        gw_profiles.append(
            {
                "id": "default-gateway",
                "name": "Default AI Gateway",
                "base_url": gw_url,
                "api_key": gw_key,
                "model": gw_model,
            }
        )

    direct_profiles = []
    if direct_url:
        direct_profiles.append(
            {
                "id": "default-direct",
                "name": "Default AI Foundry",
                "endpoint": direct_url,
                "api_key": direct_key,
                "deployment": direct_dep,
                "api_version": direct_ver,
            }
        )

    return {
        "active_gateway_id": gw_profiles[0]["id"] if gw_profiles else None,
        "active_direct_id": direct_profiles[0]["id"] if direct_profiles else None,
        "gateway_profiles": gw_profiles,
        "direct_profiles": direct_profiles,
    }


def load_config() -> dict[str, Any]:
    with _LOCK:
        path = _data_file()
        if not path.exists():
            cfg = _default_config()
            _save_unlocked(path, cfg)
            return cfg
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)


def _save_unlocked(path: Path, cfg: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2)
    tmp.replace(path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def save_config(cfg: dict[str, Any]) -> None:
    with _LOCK:
        _save_unlocked(_data_file(), cfg)


def get_public_config() -> dict[str, Any]:
    """Return config with API keys masked for safe display in the Admin UI."""
    cfg = load_config()
    return {
        "active_gateway_id": cfg.get("active_gateway_id"),
        "active_direct_id": cfg.get("active_direct_id"),
        "gateway_profiles": [
            {
                "id": p["id"],
                "name": p["name"],
                "base_url": p["base_url"],
                "model": p["model"],
                "has_api_key": bool(p.get("api_key")),
                "api_key_masked": _mask_key(p.get("api_key", "")),
            }
            for p in cfg.get("gateway_profiles", [])
        ],
        "direct_profiles": [
            {
                "id": p["id"],
                "name": p["name"],
                "endpoint": p["endpoint"],
                "deployment": p["deployment"],
                "api_version": p.get("api_version", "2024-10-21"),
                "has_api_key": bool(p.get("api_key")),
                "api_key_masked": _mask_key(p.get("api_key", "")),
            }
            for p in cfg.get("direct_profiles", [])
        ],
    }


def upsert_gateway_profile(payload: dict[str, Any]) -> dict[str, Any]:
    cfg = load_config()
    profiles = cfg.setdefault("gateway_profiles", [])
    pid = (payload.get("id") or "").strip() or f"gw-{uuid.uuid4().hex[:8]}"

    existing = next((p for p in profiles if p["id"] == pid), None)
    new_key = (payload.get("api_key") or "").strip()
    if existing:
        existing["name"] = payload.get("name", existing["name"]).strip()
        existing["base_url"] = payload.get("base_url", existing["base_url"]).strip().rstrip("/")
        existing["model"] = payload.get("model", existing["model"]).strip()
        if new_key:
            existing["api_key"] = new_key
    else:
        profiles.append(
            {
                "id": pid,
                "name": (payload.get("name") or "AI Gateway").strip(),
                "base_url": (payload.get("base_url") or "").strip().rstrip("/"),
                "api_key": new_key,
                "model": (payload.get("model") or "").strip(),
            }
        )

    if payload.get("set_active", True) or not cfg.get("active_gateway_id"):
        cfg["active_gateway_id"] = pid
    save_config(cfg)
    return get_public_config()


def upsert_direct_profile(payload: dict[str, Any]) -> dict[str, Any]:
    cfg = load_config()
    profiles = cfg.setdefault("direct_profiles", [])
    pid = (payload.get("id") or "").strip() or f"dir-{uuid.uuid4().hex[:8]}"

    existing = next((p for p in profiles if p["id"] == pid), None)
    new_key = (payload.get("api_key") or "").strip()
    if existing:
        existing["name"] = payload.get("name", existing["name"]).strip()
        existing["endpoint"] = payload.get("endpoint", existing["endpoint"]).strip().rstrip("/")
        existing["deployment"] = payload.get("deployment", existing["deployment"]).strip()
        existing["api_version"] = (payload.get("api_version") or "2024-10-21").strip()
        if new_key:
            existing["api_key"] = new_key
    else:
        profiles.append(
            {
                "id": pid,
                "name": (payload.get("name") or "Direct AI Foundry").strip(),
                "endpoint": (payload.get("endpoint") or "").strip().rstrip("/"),
                "api_key": new_key,
                "deployment": (payload.get("deployment") or "gpt-4o").strip(),
                "api_version": (payload.get("api_version") or "2024-10-21").strip(),
            }
        )

    if payload.get("set_active", True) or not cfg.get("active_direct_id"):
        cfg["active_direct_id"] = pid
    save_config(cfg)
    return get_public_config()


def set_active_profile(kind: str, profile_id: str) -> dict[str, Any]:
    cfg = load_config()
    if kind == "gateway":
        if any(p["id"] == profile_id for p in cfg.get("gateway_profiles", [])):
            cfg["active_gateway_id"] = profile_id
    elif kind == "direct":
        if any(p["id"] == profile_id for p in cfg.get("direct_profiles", [])):
            cfg["active_direct_id"] = profile_id
    save_config(cfg)
    return get_public_config()


def delete_profile(kind: str, profile_id: str) -> dict[str, Any]:
    cfg = load_config()
    if kind == "gateway":
        cfg["gateway_profiles"] = [p for p in cfg.get("gateway_profiles", []) if p["id"] != profile_id]
        if cfg.get("active_gateway_id") == profile_id:
            cfg["active_gateway_id"] = cfg["gateway_profiles"][0]["id"] if cfg["gateway_profiles"] else None
    elif kind == "direct":
        cfg["direct_profiles"] = [p for p in cfg.get("direct_profiles", []) if p["id"] != profile_id]
        if cfg.get("active_direct_id") == profile_id:
            cfg["active_direct_id"] = cfg["direct_profiles"][0]["id"] if cfg["direct_profiles"] else None
    save_config(cfg)
    return get_public_config()


def get_active_profile(kind: str) -> dict[str, Any] | None:
    cfg = load_config()
    if kind == "gateway":
        pid = cfg.get("active_gateway_id")
        profiles = cfg.get("gateway_profiles", [])
    else:
        pid = cfg.get("active_direct_id")
        profiles = cfg.get("direct_profiles", [])
    if not profiles:
        return None
    return next((p for p in profiles if p["id"] == pid), profiles[0])
