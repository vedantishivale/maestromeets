# Integration guide: DigiLocker + password-protected links

## What you get

1. **Share tokens** — `POST /api/share/create` creates a random token; optional password hashes to `password_hash` in a JSON store.
2. **Locked fetch** — `GET /api/shared-data/{token}` returns `locked: true` and metadata only when a password is set; no report body until unlock.
3. **Unlock** — `POST /api/shared-data/{token}/unlock` with `{ "password": "..." }` returns the full report + `blockchain_verify`.
4. **Blockchain** — Report content is hashed (parameters + risk summary + filename). Anchors a self-transaction on **Sepolia** with payload `MedInsight:{report_id}:{hash}`. Local `data/blockchain_ledger.json` maps `report_id` → tx proof.

## Environment

- Set `SEPOLIA_RPC_URL` in your **process environment** or project-root `.env` (your app should load dotenv before importing routes), or place a `.env` file **beside** `blockchain_verified.py` (that module reads both).
- On first anchor, `blockchain_verified.py` may append `BLOCKCHAIN_WALLET_ADDRESS` and `BLOCKCHAIN_PRIVATE_KEY` to its local `.env`. Fund the address with Sepolia test ETH from any faucet.

See `env.example.txt` for variable names.

## FastAPI wiring

1. Copy the entire `digilocker_sharing_bundle` folder into your repo, e.g. `vendor/digilocker_sharing_bundle/`.

2. Ensure your app loads environment variables **before** the router is imported (so `blockchain_verified` sees `SEPOLIA_RPC_URL`).

3. Register the router:

```python
import sys
from pathlib import Path

from fastapi import FastAPI
from storage import get_report  # your function: (report_id) -> dict | None

app = FastAPI()

BUNDLE = Path(__file__).resolve().parent / "vendor" / "digilocker_sharing_bundle"
sys.path.insert(0, str(BUNDLE))

from sharing_router import create_sharing_router  # noqa: E402

app.include_router(
    create_sharing_router(
        get_report=get_report,
        share_store_file=str(Path(__file__).parent / "data" / "share_links.json"),
        shared_html_path=str(BUNDLE / "frontend" / "shared.html"),
    )
)
```

4. **`get_report` contract** — Must return a dict with at least: `id`, `filename`, `parameters`, `risk_summary` (same shape as MedInsight reports). If your schema differs, adapt in a thin wrapper before passing to `get_report`.

## Frontend

- Serve `frontend/shared.html` at the path your links use: `GET /shared/{token}` is registered when you pass `shared_html_path` (see above).
- The viewer calls:
  - `GET /api/shared-data/{token}` — if locked, show password UI.
  - `POST /api/shared-data/{token}/unlock` — `{ "password": "..." }` — then render full report + `blockchain_verify`.

## Dashboard “Share” button

Copy `frontend/create_share_link_snippet.js` into your SPA and define `API_BASE` (often `''` or `http://localhost:8000`). Wire `createShareLink(reportId)` to your Share button.

## API summary

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/share/create` | Body: `{ report_id, password?, expires_hours? }` → token, share_url, blockchain_anchor |
| GET | `/api/shared-data/{token}` | Locked preview or full report + verify |
| POST | `/api/shared-data/{token}/unlock` | Body: `{ password }` |
| GET | `/api/blockchain/status` | RPC + wallet + balance |
| POST | `/api/blockchain/anchor/{report_id}` | Manual anchor |
| GET | `/api/blockchain/verify/{report_id}` | Verify saved report |

## Troubleshooting

- **Module not loaded** — `pip install web3 eth-account` in the same Python interpreter as uvicorn.
- **Anchor returns null** — Missing `SEPOLIA_RPC_URL`, RPC down, or wallet has **0 Sepolia ETH**.
- **not_anchored** on shared view — Create a new share link after RPC + funding; sharing triggers a best-effort anchor in MedInsight’s main app (same behavior if you call `anchor_report_hash` after save).
