"""
Portable FastAPI routes: password-protected share tokens + Ethereum Sepolia anchoring/verification.

Wire into your app:

    import sys
    from pathlib import Path

    bundle = Path(__file__).resolve().parent / "digilocker_sharing_bundle"
    sys.path.insert(0, str(bundle))

    from sharing_router import create_sharing_router

    app.include_router(
        create_sharing_router(
            get_report=your_get_report_callable,
            share_store_file="/path/to/share_links.json",
            shared_html_path="/path/to/frontend/shared.html",  # optional
        )
    )

Your `get_report(report_id: str) -> dict | None` must return the same report dict shape this app uses
(id, filename, parameters, risk_summary, ...).
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import uuid
from typing import Any, Callable, Dict, Optional

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import FileResponse

_bundle_dir = os.path.dirname(os.path.abspath(__file__))
if _bundle_dir not in sys.path:
    sys.path.insert(0, _bundle_dir)

BC_IMPORT_ERROR = ""
bc_anchor_report_hash = None
bc_verify_report = None
bc_get_blockchain_status = None

try:
    from blockchain_verified import (
        anchor_report_hash as bc_anchor_report_hash,
        verify_report as bc_verify_report,
        get_blockchain_status as bc_get_blockchain_status,
    )
except Exception as e:
    BC_IMPORT_ERROR = str(e)


def _hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def _make_shared_verify():
    def _shared_blockchain_verify(report: dict) -> dict:
        if not bc_verify_report:
            msg = "Blockchain module not loaded (install web3 eth-account)."
            if BC_IMPORT_ERROR:
                msg = f"{msg} Import error: {BC_IMPORT_ERROR}"
            return {
                "available": False,
                "verified": False,
                "reason": "module_unavailable",
                "message": msg,
            }
        try:
            return bc_verify_report(report.get("id", ""), report)
        except Exception as e:
            return {
                "available": True,
                "verified": False,
                "reason": "verify_error",
                "message": str(e),
            }

    return _shared_blockchain_verify


def create_sharing_router(
    get_report: Callable[[str], Optional[Dict[str, Any]]],
    *,
    share_store_file: str,
    shared_html_path: Optional[str] = None,
) -> APIRouter:
    """
    :param get_report: Callable that loads a report by id, or returns None.
    :param share_store_file: JSON file path for token -> metadata (created automatically).
    :param shared_html_path: If set, registers GET /shared/{token} to serve the viewer page.
    """
    router = APIRouter(tags=["digilocker-sharing"])
    _shared_blockchain_verify = _make_shared_verify()

    def _load_share_store() -> dict:
        try:
            if os.path.exists(share_store_file):
                with open(share_store_file, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def _save_share_store(store: dict) -> None:
        d = os.path.dirname(share_store_file)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(share_store_file, "w", encoding="utf-8") as f:
            json.dump(store, f, indent=2, ensure_ascii=False)

    if shared_html_path:

        @router.get("/shared/{token}")
        async def shared_report_page(token: str):
            if os.path.exists(shared_html_path):
                return FileResponse(shared_html_path)
            raise HTTPException(status_code=404, detail="Shared report page not found")

    @router.post("/api/share/create")
    async def create_share_link(data: dict = Body(...)):
        report_id = str(data.get("report_id", "")).strip()
        if not report_id:
            raise HTTPException(status_code=400, detail="report_id is required")
        report = get_report(report_id)
        if not report:
            raise HTTPException(status_code=404, detail="Report not found")

        password = str(data.get("password", "")).strip()
        expires_hours = int(data.get("expires_hours", 24 * 7))
        expires_hours = max(1, min(24 * 30, expires_hours))
        now = int(time.time())
        expires_at = now + (expires_hours * 3600)

        token = uuid.uuid4().hex[:20]
        store = _load_share_store()
        store[token] = {
            "report_id": report_id,
            "created_at": now,
            "expires_at": expires_at,
            "has_password": bool(password),
            "password_hash": _hash_password(password) if password else "",
        }
        _save_share_store(store)

        anchor_proof = None
        if bc_anchor_report_hash:
            try:
                anchor_proof = bc_anchor_report_hash(report_id, report)
            except Exception:
                anchor_proof = None

        return {
            "token": token,
            "share_url": f"/shared/{token}",
            "expires_at": expires_at,
            "has_password": bool(password),
            "blockchain_anchor": anchor_proof,
        }

    @router.get("/api/shared-data/{token}")
    async def get_shared_data(token: str):
        store = _load_share_store()
        entry = store.get(token)
        if not entry:
            raise HTTPException(status_code=404, detail="Share link not found")
        if int(time.time()) > int(entry.get("expires_at", 0)):
            raise HTTPException(status_code=410, detail="Share link expired")

        report = get_report(entry.get("report_id", ""))
        if not report:
            raise HTTPException(status_code=404, detail="Original report not found")

        if entry.get("has_password"):
            return {
                "locked": True,
                "filename": report.get("filename"),
                "timestamp": report.get("timestamp"),
                "report_id": report.get("id"),
            }

        verify_result = _shared_blockchain_verify(report)
        return {"locked": False, "report": report, "blockchain_verify": verify_result}

    @router.post("/api/shared-data/{token}/unlock")
    async def unlock_shared_data(token: str, data: dict = Body(...)):
        password = str(data.get("password", "")).strip()
        if not password:
            raise HTTPException(status_code=400, detail="password is required")

        store = _load_share_store()
        entry = store.get(token)
        if not entry:
            raise HTTPException(status_code=404, detail="Share link not found")
        if int(time.time()) > int(entry.get("expires_at", 0)):
            raise HTTPException(status_code=410, detail="Share link expired")
        if not entry.get("has_password"):
            raise HTTPException(status_code=400, detail="This link is not password protected")

        if _hash_password(password) != entry.get("password_hash", ""):
            raise HTTPException(status_code=401, detail="Invalid password")

        report = get_report(entry.get("report_id", ""))
        if not report:
            raise HTTPException(status_code=404, detail="Original report not found")

        verify_result = _shared_blockchain_verify(report)
        return {"locked": False, "report": report, "blockchain_verify": verify_result}

    @router.get("/api/blockchain/status")
    async def blockchain_status():
        if not bc_get_blockchain_status:
            raise HTTPException(status_code=503, detail="Blockchain integration module not available")
        try:
            return bc_get_blockchain_status()
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to fetch blockchain status: {e}")

    @router.post("/api/blockchain/anchor/{report_id}")
    async def anchor_report_on_blockchain(report_id: str):
        if not bc_anchor_report_hash:
            raise HTTPException(status_code=503, detail="Blockchain integration module not available")
        report = get_report(report_id)
        if not report:
            raise HTTPException(status_code=404, detail="Report not found")
        try:
            proof = bc_anchor_report_hash(report_id, report)
            if not proof:
                raise HTTPException(
                    status_code=502,
                    detail="Failed to anchor hash (check RPC URL and wallet funding)",
                )
            return {"anchored": True, "report_id": report_id, "proof": proof}
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Blockchain anchor failed: {e}")

    @router.get("/api/blockchain/verify/{report_id}")
    async def verify_report_on_blockchain(report_id: str):
        if not bc_verify_report:
            raise HTTPException(status_code=503, detail="Blockchain integration module not available")
        report = get_report(report_id)
        if not report:
            raise HTTPException(status_code=404, detail="Report not found")
        try:
            result = bc_verify_report(report_id, report)
            return {"report_id": report_id, **result}
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Blockchain verify failed: {e}")

    return router
