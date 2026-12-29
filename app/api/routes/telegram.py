"""Telegram auth & status API — redacted, no secrets in responses."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core.config import settings

router = APIRouter(prefix="/integrations/telegram", tags=["integrations"])


class StartAuthRequest(BaseModel):
    phone: str


class CompleteAuthRequest(BaseModel):
    phone: str
    code: str
    phone_code_hash: str | None = None
    password: str | None = None


@router.get("/status")
async def telegram_status():
    from app.integrations.telegram_auth import check_auth_status
    from app.integrations.telegram_mcp import check_telegram_connection

    status = await check_auth_status()
    # Add MCP reachability without leaking secrets
    mcp = await check_telegram_connection(timeout=5)
    status["mcp"] = {"reachable": mcp["reachable"], "tool_count": mcp["tool_count"], "error": mcp.get("error")}
    # Never expose api_hash, session bytes, phone
    return status


@router.post("/auth/start")
async def telegram_auth_start(req: StartAuthRequest):
    if not settings.telegram_has_credentials:
        raise HTTPException(status_code=400, detail="Telegram not configured — set TELEGRAM_API_ID / TELEGRAM_API_HASH")
    if not req.phone or len(req.phone.strip()) < 5:
        raise HTTPException(status_code=400, detail="Invalid phone — include country code, e.g. +1234567890")
    from app.integrations.telegram_auth import start_auth

    result = await start_auth(req.phone.strip())
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"]["message"])
    return result


@router.post("/auth/complete")
async def telegram_auth_complete(req: CompleteAuthRequest):
    from app.integrations.telegram_auth import complete_auth

    result = await complete_auth(req.phone.strip(), req.code.strip(), req.phone_code_hash, req.password)
    if "error" in result:
        code = result["error"]["code"]
        status = 401 if code in ("PASSWORD_REQUIRED", "AUTH_FAILED") else 400
        raise HTTPException(status_code=status, detail=result["error"]["message"])
    return result


@router.post("/auth/signout")
async def telegram_signout(confirm: bool = False):
    if not confirm:
        return {
            "preview": True,
            "requires_confirmation": True,
            "message": "This will revoke Telegram authorization and delete the encrypted session. Repeat with confirm=true to execute.",
        }
    from app.integrations.telegram_auth import sign_out

    return await sign_out()


@router.post("/reconnect")
async def telegram_reconnect():
    from app.services.telegram_service import manage_connection_recovery

    return await manage_connection_recovery()
