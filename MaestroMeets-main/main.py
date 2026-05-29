"""
FastAPI Application - AI-Powered Medical Report Analyzer.
"""

from fastapi import FastAPI, UploadFile, File, HTTPException, Body, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
import os
import sys
import time
import json
import base64
import hmac
import hashlib
from urllib import request as urlrequest
import uuid

# Add server dir to path
sys.path.insert(0, os.path.dirname(__file__))

from ocr_engine import extract_text
from parameter_extractor import extract_parameters, extract_from_table_format
from llm_explainer import explain_all_parameters, explain_with_gemini
from risk_analyzer import analyze_risks
from storage import save_report, get_report, get_all_reports, get_trend_data, delete_report
from pdf_generator import generate_report_pdf, generate_clinician_report_pdf, generate_pro_report_pdf

app = FastAPI(title="MedInsight AI", description="AI-Powered Medical Report Analyzer")

# Load env vars from project-root .env (simple parser; no extra dependency).
def _load_dotenv_file() -> None:
    root_dir = os.path.dirname(os.path.dirname(__file__))
    env_path = os.path.join(root_dir, ".env")
    if not os.path.exists(env_path):
        return
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                key = k.strip()
                val = v.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = val
    except Exception:
        # If env parsing fails, service still starts with existing process env.
        pass


_load_dotenv_file()

# Payments (Razorpay)
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "")
SIMPLIFIED_PDF_AMOUNT_PAISE = int(os.getenv("SIMPLIFIED_PDF_AMOUNT_PAISE", "4900"))  # Rs 49
CLINICIAN_PDF_AMOUNT_PAISE = int(os.getenv("CLINICIAN_PDF_AMOUNT_PAISE", "7900"))    # Rs 79
PRO_PDF_AMOUNT_PAISE = int(os.getenv("PRO_PDF_AMOUNT_PAISE", "12900"))                # Rs 129

# In-memory payment state (sufficient for demo/test; move to DB/Redis for production)
_ORDER_CONTEXT: dict[str, dict] = {}
_PAID_ACCESS: dict[tuple[str, str], dict] = {}

# DigiLocker blockchain integration (optional)
BLOCKCHAIN_AUTO_ANCHOR = os.getenv("BLOCKCHAIN_AUTO_ANCHOR", "false").lower() == "true"

PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))
DIGILOCKER_DIR = os.path.join(PROJECT_ROOT, "digilocker_integration")
if os.path.isdir(DIGILOCKER_DIR) and DIGILOCKER_DIR not in sys.path:
    sys.path.insert(0, DIGILOCKER_DIR)
try:
    from blockchain_verified import (
        anchor_report_hash as bc_anchor_report_hash,
        verify_report as bc_verify_report,
        get_blockchain_status as bc_get_blockchain_status,
    )
    BC_IMPORT_ERROR = ""
except Exception as e:
    bc_anchor_report_hash = None
    bc_verify_report = None
    bc_get_blockchain_status = None
    BC_IMPORT_ERROR = str(e)

SHARE_STORE_FILE = os.path.join(os.path.dirname(__file__), "data", "share_links.json")

# MongoDB – patient auth
MONGODB_DIR = os.path.join(PROJECT_ROOT, "mongodb")
if os.path.isdir(MONGODB_DIR) and PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
try:
    from mongodb.patient_model import create_patient, authenticate_patient, get_patient
    from mongodb.history_model import save_report_to_history, get_patient_history, get_report_from_history, delete_report_from_history, get_patient_trends
    from mongodb.connection import check_connection as mongo_check_connection
    MONGO_AVAILABLE = True
except Exception as _mongo_err:
    create_patient = None
    authenticate_patient = None
    get_patient = None
    save_report_to_history = None
    get_patient_history = None
    get_report_from_history = None
    delete_report_from_history = None
    get_patient_trends = None
    mongo_check_connection = None
    MONGO_AVAILABLE = False




def _load_share_store() -> dict:
    try:
        if os.path.exists(SHARE_STORE_FILE):
            with open(SHARE_STORE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {}


def _save_share_store(store: dict) -> None:
    os.makedirs(os.path.dirname(SHARE_STORE_FILE), exist_ok=True)
    with open(SHARE_STORE_FILE, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=2, ensure_ascii=False)


def _hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve frontend
FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")
if os.path.exists(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/")
async def root():
    """Serve auth/login page as the landing page."""
    auth_path = os.path.join(FRONTEND_DIR, "auth.html")
    if os.path.exists(auth_path):
        return FileResponse(auth_path)
    return {"message": "AI Medical Dashboard API is running"}


@app.get("/login")
async def login_page():
    auth_path = os.path.join(FRONTEND_DIR, "auth.html")
    if os.path.exists(auth_path):
        return FileResponse(auth_path)
    return {"message": "Auth page not found"}


@app.get("/dashboard")
async def dashboard_page():
    """Serve the main dashboard (only accessible after login)."""
    index_path = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "Dashboard page not found"}


@app.post("/api/auth/signup")
async def signup(data: dict = Body(...)):
    """Register a new patient via MongoDB and return a unique Patient ID."""
    if not MONGO_AVAILABLE or not create_patient:
        raise HTTPException(status_code=503, detail="Database not available. Please try again later.")

    name = str(data.get("name", "")).strip()
    phone = str(data.get("phone", "")).strip()
    email = str(data.get("email", "")).strip()
    password = str(data.get("password", "")).strip()
    age = str(data.get("age", "")).strip()

    try:
        result = create_patient(name, phone, email, age, password)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Registration failed: {e}")


@app.post("/api/auth/login")
async def login(data: dict = Body(...)):
    """Login with Patient ID and password via MongoDB."""
    if not MONGO_AVAILABLE or not authenticate_patient:
        raise HTTPException(status_code=503, detail="Database not available. Please try again later.")

    patient_id = str(data.get("patient_id", "")).strip()
    password = str(data.get("password", "")).strip()

    try:
        result = authenticate_patient(patient_id, password)
        return result
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Login failed: {e}")


@app.get("/api/db/status")
async def db_status():
    """Check MongoDB connection status."""
    if not MONGO_AVAILABLE or not mongo_check_connection:
        return {"connected": False, "message": f"MongoDB module not loaded. Error: {_mongo_err if not MONGO_AVAILABLE else 'N/A'}"}
    return mongo_check_connection()

@app.get("/shared/{token}")
async def shared_report_page(token: str):
    shared_path = os.path.join(FRONTEND_DIR, "shared.html")
    if os.path.exists(shared_path):
        return FileResponse(shared_path)
    raise HTTPException(status_code=404, detail="Shared report page not found")


@app.post("/api/upload")
async def upload_report(file: UploadFile = File(...), patient_id: str = Form("")):
    """Upload a medical report (PDF, image, or text) for analysis."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    allowed_ext = {".pdf", ".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".txt", ".csv"}
    ext = os.path.splitext(file.filename.lower())[1]
    if ext not in allowed_ext:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {ext}")

    file_bytes = await file.read()
    if len(file_bytes) == 0:
        raise HTTPException(status_code=400, detail="Empty file")

    # Step 1: Extract text
    raw_text = extract_text(file_bytes, file.filename)
    if not raw_text.strip():
        raise HTTPException(status_code=422, detail="Could not extract text from file. Please ensure the file contains readable text.")

    # Step 2: Extract parameters
    parameters = extract_from_table_format(raw_text)
    if not parameters:
        raise HTTPException(status_code=422, detail="No medical parameters found in the report. Please upload a valid medical/lab report.")

    # Step 3: Generate explanations
    api_key = os.getenv("GEMINI_API_KEY")
    if api_key:
        parameters = await explain_with_gemini(parameters, api_key)
    else:
        parameters = explain_all_parameters(parameters)

    # Step 4: Analyze risks
    risk_summary = analyze_risks(parameters)

    # Step 5: Save report (local storage)
    report_data = {
        "filename": file.filename,
        "raw_text": raw_text[:2000],
        "parameters": parameters,
        "risk_summary": risk_summary,
    }
    report_id = save_report(report_data)
    report_data["id"] = report_id

    # Step 6: Save to MongoDB history (if patient is logged in)
    if patient_id and MONGO_AVAILABLE and save_report_to_history:
        try:
            save_report_to_history(patient_id, report_data)
        except Exception:
            pass  # Don't fail upload if history save fails

    # Optional: auto-anchor on blockchain
    if BLOCKCHAIN_AUTO_ANCHOR and bc_anchor_report_hash:
        try:
            bc_anchor_report_hash(report_id, report_data)
        except Exception:
            pass

    return report_data


@app.post("/api/analyze-text")
async def analyze_text(data: dict):
    """Analyze raw text input (for demo/testing without file upload)."""
    text = data.get("text", "")
    patient_id = str(data.get("patient_id", "")).strip()
    if not text.strip():
        raise HTTPException(status_code=400, detail="No text provided")

    parameters = extract_from_table_format(text)
    if not parameters:
        raise HTTPException(status_code=422, detail="No medical parameters found in the text.")

    parameters = explain_all_parameters(parameters)
    risk_summary = analyze_risks(parameters)

    report_data = {
        "filename": "Text Input",
        "raw_text": text[:2000],
        "parameters": parameters,
        "risk_summary": risk_summary,
    }
    report_id = save_report(report_data)
    report_data["id"] = report_id

    # Save to MongoDB history
    if patient_id and MONGO_AVAILABLE and save_report_to_history:
        try:
            save_report_to_history(patient_id, report_data)
        except Exception:
            pass

    if BLOCKCHAIN_AUTO_ANCHOR and bc_anchor_report_hash:
        try:
            bc_anchor_report_hash(report_id, report_data)
        except Exception:
            pass

    return report_data


@app.get("/api/history")
async def get_history(patient_id: str = ""):
    """Get report history. If patient_id provided, returns only that patient's reports from MongoDB."""
    if patient_id and MONGO_AVAILABLE and get_patient_history:
        try:
            return get_patient_history(patient_id)
        except Exception:
            pass
    # Fallback to local storage
    return get_all_reports()


@app.get("/api/report/{report_id}")
async def get_report_detail(report_id: str):
    """Get a specific report by ID."""
    report = get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return report


@app.post("/api/share/create")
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


@app.get("/api/shared-data/{token}")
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


@app.post("/api/shared-data/{token}/unlock")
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


def _streaming_pdf_response(report: dict) -> StreamingResponse:
    """Build PDF bytes and StreamingResponse for a report dict (must include parameters)."""
    try:
        pdf_bytes = generate_report_pdf(report)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate PDF: {e}")

    report_id = report.get("id") or "report"
    original_name = report.get("filename") or f"report_{report_id}"
    # Avoid double extension like "...file.pdf.pdf"
    if isinstance(original_name, str) and original_name.lower().endswith(".pdf"):
        original_name = original_name[:-4]
    safe = "".join(ch for ch in original_name if ch.isalnum() or ch in (" ", "-", "_", ".")).strip()
    safe = safe.replace(" ", "_")
    download_name = f"simplified_{safe or report_id}.pdf"

    # Best-effort: also write to the local machine Downloads folder.
    try:
        downloads_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        os.makedirs(downloads_dir, exist_ok=True)
        out_path = os.path.join(downloads_dir, download_name)
        with open(out_path, "wb") as f:
            f.write(pdf_bytes)
    except Exception:
        pass

    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{download_name}"'},
    )


def _streaming_clinician_pdf_response(report: dict) -> StreamingResponse:
    """Build clinician PDF bytes and StreamingResponse for a report dict."""
    try:
        pdf_bytes = generate_clinician_report_pdf(report)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate clinician PDF: {e}")

    report_id = report.get("id") or "report"
    original_name = report.get("filename") or f"report_{report_id}"
    # Avoid double extension like "...file.pdf.pdf"
    if isinstance(original_name, str) and original_name.lower().endswith(".pdf"):
        original_name = original_name[:-4]
    safe = "".join(ch for ch in original_name if ch.isalnum() or ch in (" ", "-", "_", ".")).strip()
    safe = safe.replace(" ", "_")
    download_name = f"clinician_{safe or report_id}.pdf"

    # Best-effort: also write to the local machine Downloads folder.
    try:
        downloads_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        os.makedirs(downloads_dir, exist_ok=True)
        out_path = os.path.join(downloads_dir, download_name)
        with open(out_path, "wb") as f:
            f.write(pdf_bytes)
    except Exception:
        pass

    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{download_name}"'},
    )


def _streaming_pro_pdf_response(report: dict) -> StreamingResponse:
    """Build detailed pro PDF bytes and StreamingResponse for a report dict."""
    try:
        pdf_bytes = generate_pro_report_pdf(report)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate pro PDF: {e}")

    report_id = report.get("id") or "report"
    original_name = report.get("filename") or f"report_{report_id}"
    if isinstance(original_name, str) and original_name.lower().endswith(".pdf"):
        original_name = original_name[:-4]
    safe = "".join(ch for ch in original_name if ch.isalnum() or ch in (" ", "-", "_", ".")).strip()
    safe = safe.replace(" ", "_")
    download_name = f"pro_detailed_{safe or report_id}.pdf"

    try:
        downloads_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        os.makedirs(downloads_dir, exist_ok=True)
        out_path = os.path.join(downloads_dir, download_name)
        with open(out_path, "wb") as f:
            f.write(pdf_bytes)
    except Exception:
        pass

    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{download_name}"'},
    )


def _validate_report_payload(report: dict) -> None:
    if not isinstance(report, dict) or not report.get("parameters"):
        raise HTTPException(
            status_code=422,
            detail="Invalid report: open a report on the dashboard, then download again.",
        )
    if not report.get("risk_summary"):
        raise HTTPException(
            status_code=422,
            detail="Invalid report: missing risk_summary. Reload the report and try again.",
        )


def _product_amount_paise(product: str) -> int:
    if product == "simplified":
        return SIMPLIFIED_PDF_AMOUNT_PAISE
    if product == "clinician":
        return CLINICIAN_PDF_AMOUNT_PAISE
    if product == "pro":
        return PRO_PDF_AMOUNT_PAISE
    raise HTTPException(status_code=400, detail="Unsupported product type")


def _razorpay_create_order(amount_paise: int, receipt: str) -> dict:
    if not RAZORPAY_KEY_ID or not RAZORPAY_KEY_SECRET:
        raise HTTPException(
            status_code=500,
            detail="Razorpay keys are not configured. Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET in .env",
        )
    payload = {
        "amount": int(amount_paise),
        "currency": "INR",
        "receipt": receipt,
        "payment_capture": 1,
    }
    raw = json.dumps(payload).encode("utf-8")
    req = urlrequest.Request(
        "https://api.razorpay.com/v1/orders",
        data=raw,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    token = base64.b64encode(f"{RAZORPAY_KEY_ID}:{RAZORPAY_KEY_SECRET}".encode("utf-8")).decode("utf-8")
    req.add_header("Authorization", f"Basic {token}")
    try:
        with urlrequest.urlopen(req, timeout=15) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to create Razorpay order: {e}")


def _verify_razorpay_signature(order_id: str, payment_id: str, signature: str) -> bool:
    if not RAZORPAY_KEY_SECRET:
        return False
    message = f"{order_id}|{payment_id}".encode("utf-8")
    digest = hmac.new(RAZORPAY_KEY_SECRET.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(digest, signature)


def _require_paid_access(report_id: str, product: str) -> None:
    info = _PAID_ACCESS.get((report_id, product))
    if not info:
        raise HTTPException(status_code=402, detail="Payment required before downloading this PDF.")


@app.post("/api/payments/create-order")
async def create_payment_order(data: dict = Body(...)):
    report_id = str(data.get("report_id", "")).strip()
    product = str(data.get("product", "")).strip().lower()
    if not report_id:
        raise HTTPException(status_code=400, detail="report_id is required")
    if product not in {"simplified", "clinician", "pro"}:
        raise HTTPException(status_code=400, detail="product must be simplified, clinician, or pro")

    amount = _product_amount_paise(product)
    receipt = f"rpt:{report_id}:{product}:{int(time.time())}"
    order = _razorpay_create_order(amount, receipt)
    order_id = order.get("id")
    if not order_id:
        raise HTTPException(status_code=500, detail="Razorpay did not return an order id")

    _ORDER_CONTEXT[order_id] = {
        "report_id": report_id,
        "product": product,
        "receipt": receipt,
        "created_at": int(time.time()),
    }
    return {
        "key_id": RAZORPAY_KEY_ID,
        "order_id": order_id,
        "amount": amount,
        "currency": "INR",
        "product": product,
        "report_id": report_id,
        "description": f"{product.title()} PDF download",
    }


@app.post("/api/payments/verify")
async def verify_payment(data: dict = Body(...)):
    order_id = str(data.get("razorpay_order_id", "")).strip()
    payment_id = str(data.get("razorpay_payment_id", "")).strip()
    signature = str(data.get("razorpay_signature", "")).strip()
    if not order_id or not payment_id or not signature:
        raise HTTPException(status_code=400, detail="Missing Razorpay verification fields")

    ctx = _ORDER_CONTEXT.get(order_id)
    if not ctx:
        raise HTTPException(status_code=400, detail="Unknown order id")
    if not _verify_razorpay_signature(order_id, payment_id, signature):
        raise HTTPException(status_code=400, detail="Invalid payment signature")

    _PAID_ACCESS[(ctx["report_id"], ctx["product"])] = {
        "payment_id": payment_id,
        "verified_at": int(time.time()),
    }
    return {"status": "verified", "report_id": ctx["report_id"], "product": ctx["product"]}


@app.post("/api/simplified-report-pdf")
async def download_simplified_report_pdf_alias(report: dict = Body(...)):
    """Distinct URL for PDF download (avoids proxies / stale route lists). Same as POST /api/report-download."""
    _validate_report_payload(report)
    report_id = str(report.get("id", "")).strip()
    if not report_id:
        raise HTTPException(status_code=422, detail="Invalid report: missing id for payment-gated download.")
    _require_paid_access(report_id, "simplified")
    return _streaming_pdf_response(report)


@app.post("/api/report-download")
async def download_report_pdf_from_session(report: dict = Body(...)):
    """Generate PDF from the report JSON in the request (same data as on-screen). Avoids disk lookup issues."""
    _validate_report_payload(report)
    report_id = str(report.get("id", "")).strip()
    if not report_id:
        raise HTTPException(status_code=422, detail="Invalid report: missing id for payment-gated download.")
    _require_paid_access(report_id, "simplified")
    return _streaming_pdf_response(report)


@app.post("/api/clinician-report-pdf")
async def download_clinician_report_pdf_from_session(report: dict = Body(...)):
    """Generate clinician PDF from the current report JSON (avoids disk lookup issues)."""
    _validate_report_payload(report)
    report_id = str(report.get("id", "")).strip()
    if not report_id:
        raise HTTPException(status_code=422, detail="Invalid report: missing id for payment-gated download.")
    _require_paid_access(report_id, "clinician")
    return _streaming_clinician_pdf_response(report)


@app.post("/api/pro-report-pdf")
async def download_pro_report_pdf_from_session(report: dict = Body(...)):
    """Generate detailed pro PDF from the current report JSON (paid)."""
    _validate_report_payload(report)
    report_id = str(report.get("id", "")).strip()
    if not report_id:
        raise HTTPException(status_code=422, detail="Invalid report: missing id for payment-gated download.")
    _require_paid_access(report_id, "pro")
    return _streaming_pro_pdf_response(report)


@app.get("/api/report/{report_id}/download-clinician")
async def download_clinician_report_pdf(report_id: str):
    """Generate and download a clinician-ready PDF report by saved id."""
    _require_paid_access(report_id, "clinician")
    loaded = get_report(report_id)
    if not loaded:
        raise HTTPException(status_code=404, detail="Report not found")
    return _streaming_clinician_pdf_response(loaded)


@app.get("/api/report/{report_id}/download-pro")
async def download_pro_report_pdf(report_id: str):
    """Generate and download a detailed pro PDF report by saved id."""
    _require_paid_access(report_id, "pro")
    loaded = get_report(report_id)
    if not loaded:
        raise HTTPException(status_code=404, detail="Report not found")
    return _streaming_pro_pdf_response(loaded)


@app.get("/api/report/{report_id}/download")
@app.get("/api/report-download/{report_id}")
async def download_report_pdf(report_id: str):
    """Generate and download a simplified PDF report (by saved id)."""
    _require_paid_access(report_id, "simplified")
    loaded = get_report(report_id)
    if not loaded:
        raise HTTPException(status_code=404, detail="Report not found")
    return _streaming_pdf_response(loaded)

@app.post("/api/chat")
async def chat_with_bot(data: dict):
    """Chat with the medical AI assistant."""
    from llm_explainer import generate_chat_response
    message = data.get("message", "")
    report_id = data.get("report_id")
    
    if not message:
        raise HTTPException(status_code=400, detail="Message is required")
        
    report = None
    if report_id:
        report = get_report(report_id)
        
    response = await generate_chat_response(message, report)
    return {"response": response}


@app.get("/api/trends/{param_key}")
async def get_trends(param_key: str, patient_id: str = ""):
    """Get trend data for a specific parameter from the patient's MongoDB history."""
    if patient_id and MONGO_AVAILABLE and get_patient_trends:
        try:
            data = get_patient_trends(patient_id, param_key)
            return {"parameter": param_key, "trends": data}
        except Exception:
            pass
    # Fallback to local storage
    data = get_trend_data(param_key)
    return {"parameter": param_key, "trends": data}


@app.delete("/api/report/{report_id}")
async def delete_report_endpoint(report_id: str):
    """Delete a report."""
    if delete_report(report_id):
        return {"message": "Report deleted"}
    raise HTTPException(status_code=404, detail="Report not found")


@app.get("/api/demo")
async def demo_data(patient_id: str = ""):
    """Return demo data for testing the dashboard without uploading."""
    demo_text = """
    Complete Blood Count (CBC)
    Hemoglobin: 9.5 g/dL (Normal: 12-17.5)
    RBC Count: 3.8 million/mcL
    WBC Count: 12500 cells/mcL
    Platelet Count: 180000 cells/mcL
    Hematocrit: 32%
    MCV: 78 fL
    MCH: 26 pg

    Blood Sugar
    Fasting Blood Sugar: 145 mg/dL
    HbA1c: 6.8%

    Lipid Profile
    Total Cholesterol: 240 mg/dL
    LDL Cholesterol: 160 mg/dL
    HDL Cholesterol: 35 mg/dL
    Triglycerides: 210 mg/dL

    Liver Function
    SGOT (AST): 55 U/L
    SGPT (ALT): 62 U/L
    Total Bilirubin: 0.9 mg/dL

    Kidney Function
    Creatinine: 1.4 mg/dL
    Blood Urea: 28 mg/dL
    Uric Acid: 8.5 mg/dL

    Thyroid
    TSH: 5.8 mIU/L

    Vitamins
    Vitamin D: 15 ng/mL
    Vitamin B12: 180 pg/mL

    Electrolytes
    Sodium: 140 mEq/L
    Potassium: 4.2 mEq/L
    Calcium: 9.0 mg/dL
    """

    parameters = extract_from_table_format(demo_text)
    parameters = explain_all_parameters(parameters)
    risk_summary = analyze_risks(parameters)

    report_data = {
        "filename": "Demo Report",
        "raw_text": demo_text.strip(),
        "parameters": parameters,
        "risk_summary": risk_summary,
    }
    report_id = save_report(report_data)
    report_data["id"] = report_id

    # Save to MongoDB history
    if patient_id and MONGO_AVAILABLE and save_report_to_history:
        try:
            save_report_to_history(patient_id, report_data)
        except Exception:
            pass

    if BLOCKCHAIN_AUTO_ANCHOR and bc_anchor_report_hash:
        try:
            bc_anchor_report_hash(report_id, report_data)
        except Exception:
            pass

    return report_data



@app.get("/api/blockchain/status")
async def blockchain_status():
    """Get blockchain integration status (wallet, RPC connectivity, balance)."""
    if not bc_get_blockchain_status:
        raise HTTPException(status_code=503, detail="Blockchain integration module not available")
    try:
        return bc_get_blockchain_status()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch blockchain status: {e}")


@app.post("/api/blockchain/anchor/{report_id}")
async def anchor_report_on_blockchain(report_id: str):
    """Anchor a saved report hash on Sepolia for tamper-proof integrity."""
    if not bc_anchor_report_hash:
        raise HTTPException(status_code=503, detail="Blockchain integration module not available")
    report = get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    try:
        proof = bc_anchor_report_hash(report_id, report)
        if not proof:
            raise HTTPException(status_code=502, detail="Failed to anchor hash (check RPC URL and wallet funding)")
        return {"anchored": True, "report_id": report_id, "proof": proof}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Blockchain anchor failed: {e}")


@app.get("/api/blockchain/verify/{report_id}")
async def verify_report_on_blockchain(report_id: str):
    """Verify report integrity by comparing current hash against anchored blockchain record."""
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


@app.get("/api/ping")
async def api_ping():
    """Small health check to confirm the running backend contains download routes."""
    return {
        "status": "ok",
        "download_routes": [
            "POST /api/payments/create-order",
            "POST /api/payments/verify",
            "POST /api/simplified-report-pdf",
            "POST /api/report-download",
            "POST /api/clinician-report-pdf",
            "POST /api/pro-report-pdf",
            "GET /api/report/{report_id}/download",
            "GET /api/report-download/{report_id}",
            "GET /api/report/{report_id}/download-clinician",
            "GET /api/report/{report_id}/download-pro",
        ],
        "blockchain_routes": [
            "GET /api/blockchain/status",
            "POST /api/blockchain/anchor/{report_id}",
            "GET /api/blockchain/verify/{report_id}",
        ],
        "blockchain_auto_anchor": BLOCKCHAIN_AUTO_ANCHOR,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)
