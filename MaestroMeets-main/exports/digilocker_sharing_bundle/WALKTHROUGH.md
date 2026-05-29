# Feature walkthrough (MedInsight DigiLocker module)

## Ethereum Sepolia

- Report payloads are hashed with SHA-256 (parameters + risk summary + filename).
- A self-transaction on Sepolia carries `MedInsight:{report_id}:{hash}` in calldata.
- A JSON ledger maps each `report_id` to `tx_hash`, `block_number`, Etherscan URL, and status.

## Wallet

- First use generates an Ethereum account; address and key are persisted to `.env` beside `blockchain_verified.py` (or use process env).
- Fund the address with Sepolia test ETH before anchoring.

## Password-protected sharing

- Creating a link optionally sets a password (minimum length enforced in the UI snippet; server accepts any non-empty string).
- The store keeps only a SHA-256 hash of the password.
- Recipients open `/shared/{token}`; if locked, they unlock via `POST /api/shared-data/{token}/unlock`.

## Verification UI

- After unlock (or if no password), the viewer shows `blockchain_verify`: verified state, hashes, tx link, and warnings for mismatch or not anchored.

This file is a high-level summary; see `INTEGRATION_GUIDE.md` for wiring steps.
