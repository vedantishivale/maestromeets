# DigiLocker-style sharing + Sepolia blockchain verification (bundle)

This bundle is extracted from **MedInsight AI** so you can integrate **password-protected share links** and **Ethereum Sepolia hash anchoring** into another FastAPI app.

## Contents

| Path | Purpose |
|------|---------|
| `blockchain_verified.py` | SHA-256 report hashing, local ledger, wallet auto-create, Sepolia anchor + verify |
| `sharing_router.py` | FastAPI routes: share create, `/api/shared-data/...`, unlock, blockchain status/anchor/verify |
| `frontend/shared.html` | Standalone viewer: locked state, password unlock, blockchain proof card |
| `frontend/create_share_link_snippet.js` | Client snippet to create a share link from the dashboard |
| `requirements.txt` | `web3`, `eth-account`, `python-dotenv` |
| `env.example.txt` | Copy/rename variables into your `.env` |
| `INTEGRATION_GUIDE.md` | Step-by-step wiring |

## Quick install

```bash
pip install -r requirements.txt
```

Copy this folder into your project (or keep it as a subfolder), set `SEPOLIA_RPC_URL`, fund the generated wallet with [Sepolia ETH](https://sepoliafaucet.com/), then include the router as described in `INTEGRATION_GUIDE.md`.

## Security notes

- Share passwords are stored as **SHA-256** (demo-grade). For production, use a slow password hash (e.g. Argon2) and a database.
- The private key is stored in `.env` next to `blockchain_verified.py` (or in process env). Protect that file.

## License

Use and modify as needed for your integration; retain notices from the original project if applicable.
