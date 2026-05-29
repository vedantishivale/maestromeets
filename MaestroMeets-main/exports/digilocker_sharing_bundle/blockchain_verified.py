"""
Blockchain integration for MedInsight AI DigiLocker.
Anchors report hashes on Ethereum Sepolia testnet for tamper-proof verification.
"""

import hashlib
import json
import os
import time
from typing import Optional, Dict
from eth_account import Account
from web3 import Web3

STORAGE_DIR = os.path.join(os.path.dirname(__file__), "data")
LEDGER_FILE = os.path.join(STORAGE_DIR, "blockchain_ledger.json")
ENV_FILE = os.path.join(os.path.dirname(__file__), ".env")

# Sepolia chain ID
SEPOLIA_CHAIN_ID = 11155111


def _ensure_dir():
    os.makedirs(STORAGE_DIR, exist_ok=True)


# ──────────────────────────────────
# Wallet Management
# ──────────────────────────────────

def _read_env() -> dict:
    """Read .env file into a dict."""
    env = {}
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE, "r") as f:
            for line in f:
                line = line.strip()
                if "=" in line and not line.startswith("#"):
                    key, val = line.split("=", 1)
                    env[key.strip()] = val.strip()
    return env


def _env(key: str, default: str = "") -> str:
    """Prefer process env (e.g. project-root .env loaded by FastAPI), then digilocker .env file."""
    v = os.environ.get(key, "").strip()
    if v:
        return v
    return _read_env().get(key, default) or ""


def _write_env(env: dict):
    """Write dict back to .env file, preserving existing keys."""
    existing = _read_env()
    existing.update(env)
    with open(ENV_FILE, "w") as f:
        for key, val in existing.items():
            f.write(f"{key}={val}\n")


def get_or_create_wallet() -> Dict:
    """
    Returns {address, private_key}. 
    Auto-generates a new wallet if one doesn't exist in .env.
    """
    address = _env("BLOCKCHAIN_WALLET_ADDRESS")
    private_key = _env("BLOCKCHAIN_PRIVATE_KEY")

    if address and private_key:
        return {"address": address, "private_key": private_key}

    # Generate new wallet
    acct = Account.create()
    wallet = {
        "address": acct.address,
        "private_key": acct.key.hex() if isinstance(acct.key, bytes) else acct.key,
    }

    _write_env({
        "BLOCKCHAIN_WALLET_ADDRESS": wallet["address"],
        "BLOCKCHAIN_PRIVATE_KEY": wallet["private_key"],
    })

    print(f"\n{'='*60}")
    print(f"  NEW BLOCKCHAIN WALLET GENERATED")
    print(f"  Address: {wallet['address']}")
    print(f"  Send free Sepolia ETH to this address from a faucet:")
    print(f"  https://www.alchemy.com/faucets/ethereum-sepolia")
    print(f"{'='*60}\n")

    return wallet


def _get_web3() -> Optional[Web3]:
    """Connect to Sepolia via SEPOLIA_RPC_URL (process env or digilocker .env)."""
    rpc_url = _env("SEPOLIA_RPC_URL")
    if not rpc_url:
        return None
    w3 = Web3(Web3.HTTPProvider(rpc_url))
    if not w3.is_connected():
        print("[Blockchain] WARNING: Cannot connect to Sepolia RPC.")
        return None
    return w3


# ──────────────────────────────────
# Ledger (local cache of tx hashes)
# ──────────────────────────────────

def _load_ledger() -> dict:
    _ensure_dir()
    if os.path.exists(LEDGER_FILE):
        with open(LEDGER_FILE, "r") as f:
            return json.load(f)
    return {}


def _save_ledger(ledger: dict):
    _ensure_dir()
    with open(LEDGER_FILE, "w") as f:
        json.dump(ledger, f, indent=2)


# ──────────────────────────────────
# Hashing
# ──────────────────────────────────

def compute_report_hash(report_data: dict) -> str:
    """
    Compute a deterministic SHA-256 hash of the report's key medical data.
    We hash the parameters + risk_summary to detect any tampering.
    """
    hashable = {
        "parameters": report_data.get("parameters", []),
        "risk_summary": report_data.get("risk_summary", {}),
        "filename": report_data.get("filename", ""),
    }
    canonical = json.dumps(hashable, sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# ──────────────────────────────────
# Blockchain Operations
# ──────────────────────────────────

def anchor_report_hash(report_id: str, report_data: dict) -> Optional[Dict]:
    """
    Anchor a report's SHA-256 hash on the Ethereum Sepolia blockchain.
    Returns {tx_hash, block_number, report_hash, etherscan_url} or None on failure.
    """
    w3 = _get_web3()
    if not w3:
        print("[Blockchain] Skipping anchor — no RPC URL configured.")
        return None

    wallet = get_or_create_wallet()
    address = wallet["address"]
    private_key = wallet["private_key"]

    # Compute hash
    report_hash = compute_report_hash(report_data)
    # Prefix with report_id for on-chain identification
    data_payload = f"MedInsight:{report_id}:{report_hash}"
    data_hex = "0x" + data_payload.encode("utf-8").hex()

    try:
        nonce = w3.eth.get_transaction_count(address)
        
        # Estimate gas
        base_gas = 21000
        data_gas = len(data_payload) * 16  # 16 gas per non-zero data byte
        gas_limit = base_gas + data_gas + 5000  # buffer

        # Get current gas price
        gas_price = w3.eth.gas_price

        tx = {
            "nonce": nonce,
            "to": address,  # self-transaction (storing data only)
            "value": 0,
            "gas": gas_limit,
            "gasPrice": gas_price,
            "chainId": SEPOLIA_CHAIN_ID,
            "data": data_hex,
        }

        signed = w3.eth.account.sign_transaction(tx, private_key)
        tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
        
        print(f"[Blockchain] Transaction sent: {tx_hash.hex()}")
        print(f"[Blockchain] Waiting for confirmation...")

        # Wait synchronously for confirmation (user chose sync mode)
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)

        result = {
            "tx_hash": receipt.transactionHash.hex(),
            "block_number": receipt.blockNumber,
            "report_hash": report_hash,
            "etherscan_url": f"https://sepolia.etherscan.io/tx/{receipt.transactionHash.hex()}",
            "status": "confirmed" if receipt.status == 1 else "failed",
            "timestamp": int(time.time()),
        }

        # Save to local ledger cache
        ledger = _load_ledger()
        ledger[report_id] = result
        _save_ledger(ledger)

        print(f"[Blockchain] ✓ Confirmed in block {receipt.blockNumber}")
        return result

    except Exception as e:
        print(f"[Blockchain] ERROR anchoring hash: {e}")
        return None


def verify_report(report_id: str, report_data: dict) -> Dict:
    """
    Verify a report against the blockchain.
    Returns verification status + blockchain proof.
    """
    ledger = _load_ledger()
    ledger_entry = ledger.get(report_id)

    if not ledger_entry:
        return {
            "available": True,
            "verified": False,
            "reason": "not_anchored",
            "message": "This report has not been anchored on the blockchain yet.",
        }

    # Re-compute hash from current data
    current_hash = compute_report_hash(report_data)
    stored_hash = ledger_entry.get("report_hash", "")

    if current_hash != stored_hash:
        return {
            "available": True,
            "verified": False,
            "reason": "hash_mismatch",
            "message": "WARNING: Report data has been modified since it was anchored on the blockchain!",
            "expected_hash": stored_hash,
            "current_hash": current_hash,
            "blockchain": ledger_entry,
        }

    # Optionally verify on-chain (if RPC is available)
    on_chain_verified = False
    w3 = _get_web3()
    if w3 and ledger_entry.get("tx_hash"):
        try:
            tx = w3.eth.get_transaction(ledger_entry["tx_hash"])
            on_chain_data = tx.input.hex() if hasattr(tx.input, 'hex') else tx.input
            # Remove 0x prefix and decode
            raw = bytes.fromhex(on_chain_data[2:] if on_chain_data.startswith("0x") else on_chain_data)
            decoded = raw.decode("utf-8")
            if report_id in decoded and stored_hash in decoded:
                on_chain_verified = True
        except Exception as e:
            print(f"[Blockchain] On-chain verification skipped: {e}")

    return {
        "available": True,
        "verified": True,
        "on_chain_verified": on_chain_verified,
        "message": "✓ Report integrity verified — matches blockchain record.",
        "report_hash": current_hash,
        "blockchain": ledger_entry,
    }


def get_blockchain_status() -> Dict:
    """Return blockchain configuration status and wallet balance."""
    rpc_url = _env("SEPOLIA_RPC_URL")
    wallet = get_or_create_wallet()

    status = {
        "configured": bool(rpc_url),
        "wallet_address": wallet["address"],
        "network": "Ethereum Sepolia Testnet",
        "chain_id": SEPOLIA_CHAIN_ID,
        "rpc_connected": False,
        "balance_eth": "0",
        "faucet_url": "https://www.alchemy.com/faucets/ethereum-sepolia",
    }

    w3 = _get_web3()
    if w3:
        status["rpc_connected"] = True
        try:
            balance_wei = w3.eth.get_balance(wallet["address"])
            status["balance_eth"] = str(w3.from_wei(balance_wei, "ether"))
        except Exception:
            pass

    return status
