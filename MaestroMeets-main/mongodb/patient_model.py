"""
Patient model — CRUD operations on the 'patients' collection.

Each patient document structure:
{
    "patient_id": "PID-2026-A3X7K",   # unique, indexed
    "name": "John Doe",
    "phone": "+919876543210",
    "email": "john@example.com",
    "age": "28",
    "password_hash": "sha256...",
    "created_at": 1712345678
}
"""

import time
import random
import string
import hashlib

from .connection import get_database


def _get_collection():
    """Get the 'patients' collection."""
    db = get_database()
    return db["patients"]


def _hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def _generate_patient_id() -> str:
    """Generate a unique Patient ID like PID-2026-XXXXX."""
    year = time.strftime("%Y")
    chars = string.ascii_uppercase + string.digits
    suffix = "".join(random.choices(chars, k=5))
    return f"PID-{year}-{suffix}"


def create_patient(name: str, phone: str, email: str, age: str, password: str) -> dict:
    """
    Register a new patient.
    Returns dict with success, patient_id, name, message.
    Raises ValueError on validation or duplicate errors.
    """
    col = _get_collection()

    # Ensure unique index on patient_id (idempotent)
    col.create_index("patient_id", unique=True)
    col.create_index("email", unique=True)
    col.create_index("phone", unique=True)

    # Validate
    if not name or not phone or not email or not password or not age:
        raise ValueError("All fields are required: name, phone, email, password, age")
    if len(password) < 4:
        raise ValueError("Password must be at least 4 characters")

    # Check duplicates
    if col.find_one({"email": email.lower()}):
        raise ValueError("Email already registered. Please login with your Patient ID.")
    if col.find_one({"phone": phone}):
        raise ValueError("Phone number already registered. Please login with your Patient ID.")

    # Generate unique patient ID
    patient_id = _generate_patient_id()
    while col.find_one({"patient_id": patient_id}):
        patient_id = _generate_patient_id()

    doc = {
        "patient_id": patient_id,
        "name": name,
        "phone": phone,
        "email": email.lower(),
        "age": age,
        "password_hash": _hash_password(password),
        "created_at": int(time.time()),
    }

    col.insert_one(doc)

    return {
        "success": True,
        "patient_id": patient_id,
        "name": name,
        "message": f"Account created! Your Patient ID is {patient_id}. Please save it for login.",
    }


def authenticate_patient(patient_id: str, password: str) -> dict:
    """
    Authenticate a patient by Patient ID and password.
    Returns user info on success.
    Raises ValueError on failure.
    """
    col = _get_collection()

    if not patient_id or not password:
        raise ValueError("Patient ID and password are required")

    user = col.find_one({"patient_id": patient_id.upper()})
    if not user:
        raise ValueError("Invalid Patient ID. Please check and try again.")
    if user.get("password_hash") != _hash_password(password):
        raise ValueError("Incorrect password. Please try again.")

    return {
        "success": True,
        "patient_id": user["patient_id"],
        "name": user.get("name", ""),
        "email": user.get("email", ""),
        "age": user.get("age", ""),
        "message": f"Welcome back, {user.get('name', 'Patient')}!",
    }


def get_patient(patient_id: str) -> dict | None:
    """Get patient info by Patient ID (without password_hash)."""
    col = _get_collection()
    user = col.find_one({"patient_id": patient_id.upper()}, {"_id": 0, "password_hash": 0})
    return user


def get_all_patients() -> list:
    """Get all patients (admin/debug — no passwords returned)."""
    col = _get_collection()
    return list(col.find({}, {"_id": 0, "password_hash": 0}))
