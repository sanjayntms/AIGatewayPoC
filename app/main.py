"""FastAPI backend for the NTMS Azure AI Gateway PoC Web Chat & Admin UI."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from openai import APIStatusError, AzureOpenAI, OpenAI
from pydantic import BaseModel, Field

from app.config_store import (
    delete_profile,
    get_active_profile,
    get_public_config,
    set_active_profile,
    upsert_direct_profile,
    upsert_gateway_profile,
)

load_dotenv()

STATIC_DIR = Path(__file__).parent / "static"
SESSION_COOKIE = "ntms_session"
SESSION_TTL_SECONDS = 60 * 60 * 12  # 12 hours

_SESSION_SECRET = (os.getenv("SESSION_SECRET") or secrets.token_hex(32)).encode("utf-8")


def _expected_credentials() -> tuple[str, str]:
    username = os.getenv("WEB_USERNAME", "admin")
    password = os.getenv("WEB_PASSWORD", "Ntms@2026!")
    return username, password


def _sign_session(username: str) -> str:
    payload = json.dumps({"u": username, "exp": int(time.time()) + SESSION_TTL_SECONDS}).encode("utf-8")
    b64 = base64.urlsafe_b64encode(payload).decode("ascii")
    sig = hmac.new(_SESSION_SECRET, b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def _verify_session(token: str | None) -> str | None:
    if not token or "." not in token:
        return None
    b64, sig = token.split(".", 1)
    expected_sig = hmac.new(_SESSION_SECRET, b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return str(data.get("u"))
    except Exception:
        return None


def require_user(request: Request) -> str:
    user = _verify_session(request.cookies.get(SESSION_COOKIE))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return user


app = FastAPI(title="NTMS Azure AI Gateway PoC", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class LoginRequest(BaseModel):
    username: str
    password: str


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    mode: Literal["gateway", "direct"]
    messages: list[ChatMessage] = Field(min_length=1)
    max_tokens: int = Field(default=800, ge=1, le=4096)


class GatewayProfileInput(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1, max_length=80)
    base_url: str = Field(min_length=1)
    api_key: str = ""
    model: str = Field(min_length=1)
    set_active: bool = True


class DirectProfileInput(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1, max_length=80)
    endpoint: str = Field(min_length=1)
    api_key: str = ""
    deployment: str = Field(min_length=1)
    api_version: str = "2024-10-21"
    set_active: bool = True


class ActivateRequest(BaseModel):
    kind: Literal["gateway", "direct"]
    profile_id: str


class TestConnectionRequest(BaseModel):
    mode: Literal["gateway", "direct"]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/login")
def login_page(request: Request):
    if _verify_session(request.cookies.get(SESSION_COOKIE)):
        return RedirectResponse(url="/", status_code=302)
    return FileResponse(STATIC_DIR / "login.html")


@app.get("/")
def index_page(request: Request):
    if not _verify_session(request.cookies.get(SESSION_COOKIE)):
        return RedirectResponse(url="/login", status_code=302)
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/login")
def api_login(payload: LoginRequest, response: Response) -> dict[str, Any]:
    expected_user, expected_pass = _expected_credentials()
    if not (
        hmac.compare_digest(payload.username, expected_user)
        and hmac.compare_digest(payload.password, expected_pass)
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")

    token = _sign_session(payload.username)
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=SESSION_TTL_SECONDS,
    )
    return {"ok": True, "username": payload.username}


@app.post("/api/logout")
def api_logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


@app.get("/api/me")
def api_me(user: str = Depends(require_user)) -> dict[str, Any]:
    return {"username": user, "config": get_public_config()}


@app.get("/api/admin/config")
def api_get_config(_: str = Depends(require_user)) -> dict[str, Any]:
    return get_public_config()


@app.post("/api/admin/gateway")
def api_save_gateway(payload: GatewayProfileInput, _: str = Depends(require_user)) -> dict[str, Any]:
    return upsert_gateway_profile(payload.model_dump())


@app.post("/api/admin/direct")
def api_save_direct(payload: DirectProfileInput, _: str = Depends(require_user)) -> dict[str, Any]:
    return upsert_direct_profile(payload.model_dump())


@app.post("/api/admin/activate")
def api_activate(payload: ActivateRequest, _: str = Depends(require_user)) -> dict[str, Any]:
    return set_active_profile(payload.kind, payload.profile_id)


@app.delete("/api/admin/{kind}/{profile_id}")
def api_delete(kind: Literal["gateway", "direct"], profile_id: str, _: str = Depends(require_user)) -> dict[str, Any]:
    return delete_profile(kind, profile_id)


def _client_ip(request: Request) -> str:
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if forwarded:
        return forwarded
    real_ip = (request.headers.get("x-real-ip") or "").strip()
    if real_ip:
        return real_ip
    return request.client.host if request.client else ""


def _run_completion(
    mode: Literal["gateway", "direct"],
    messages: list[dict[str, str]],
    max_tokens: int,
    client_ip: str = "",
) -> dict[str, Any]:
    profile = get_active_profile(mode)
    if not profile:
        raise HTTPException(
            status_code=400,
            detail=f"No {mode} profile configured. Open Admin Settings to add one.",
        )

    if mode == "gateway":
        base_url = profile.get("base_url", "").rstrip("/")
        api_key = profile.get("api_key", "")
        model = profile.get("model", "")
        if not base_url or not api_key or not model:
            raise HTTPException(status_code=400, detail="Active AI Gateway profile is incomplete.")
        client = OpenAI(base_url=base_url, api_key=api_key, max_retries=0)
        route_name = profile.get("name", "AI Gateway")
    else:
        endpoint = profile.get("endpoint", "").strip().rstrip("/")
        parsed = urlparse(endpoint)
        if parsed.scheme and parsed.netloc:
            endpoint = f"{parsed.scheme}://{parsed.netloc}"
        api_key = profile.get("api_key", "")
        model = profile.get("deployment", "")
        api_version = profile.get("api_version", "2024-10-21")
        if not endpoint or not api_key or not model:
            raise HTTPException(status_code=400, detail="Active Direct Foundry profile is incomplete.")
        client = AzureOpenAI(azure_endpoint=endpoint, api_key=api_key, api_version=api_version, max_retries=0)
        route_name = profile.get("name", "Direct Foundry")

    start = time.perf_counter()
    extra_headers = {"X-Forwarded-For": client_ip, "X-Real-IP": client_ip} if client_ip else None
    try:
        completion = client.chat.completions.create(
            model=model,
            messages=messages,  # type: ignore[arg-type]
            max_tokens=max_tokens,
            extra_headers=extra_headers,
        )
    except APIStatusError as exc:
        raise HTTPException(status_code=exc.status_code, detail=f"{mode.upper()} error: {exc.message}") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Connection error: {exc}") from exc

    latency_ms = round((time.perf_counter() - start) * 1000)
    reply = completion.choices[0].message.content or ""
    usage = None
    if completion.usage:
        usage = {
            "prompt_tokens": completion.usage.prompt_tokens,
            "completion_tokens": completion.usage.completion_tokens,
            "total_tokens": completion.usage.total_tokens,
        }

    return {
        "reply": reply,
        "mode": mode,
        "profile_name": route_name,
        "model": model,
        "latency_ms": latency_ms,
        "usage": usage,
    }


@app.post("/api/chat")
def api_chat(payload: ChatRequest, request: Request, _: str = Depends(require_user)) -> dict[str, Any]:
    messages = [{"role": "system", "content": "You are the NTMS AI Assistant. Be clear, concise, and helpful."}]
    messages.extend({"role": m.role, "content": m.content} for m in payload.messages)
    return _run_completion(payload.mode, messages, payload.max_tokens, client_ip=_client_ip(request))


@app.post("/api/admin/test")
def api_admin_test(payload: TestConnectionRequest, request: Request, _: str = Depends(require_user)) -> dict[str, Any]:
    return _run_completion(
        payload.mode,
        [{"role": "user", "content": "Reply with the single word: OK"}],
        max_tokens=10,
        client_ip=_client_ip(request),
    )
