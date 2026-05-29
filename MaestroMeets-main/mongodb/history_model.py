"""
History model — CRUD operations on the 'history' collection.

Each history document structure:
{
    "report_id": "abc123",            # unique report identifier
    "patient_id": "PID-2026-A3X7K",  # links report to patient
    "filename": "blood_report.pdf",
    "parameters": [...],
    "risk_summary": {...},
    "raw_text": "...",
    "created_at": 1712345678
}
"""

import time
from .connection import get_database


def _get_collection():
    """Get the 'history' collection."""
    db = get_database()
    return db["history"]


def save_report_to_history(patient_id: str, report_data: dict) -> str:
    """
    Save an analyzed report to a patient's history.
    Returns the report_id.
    """
    col = _get_collection()

    # Ensure indexes (idempotent)
    col.create_index("patient_id")
    col.create_index("report_id", unique=True)
    col.create_index([("patient_id", 1), ("created_at", -1)])

    report_id = report_data.get("id", "")

    doc = {
        "report_id": report_id,
        "patient_id": patient_id.upper(),
        "filename": report_data.get("filename", "Unknown"),
        "parameters": report_data.get("parameters", []),
        "risk_summary": report_data.get("risk_summary", {}),
        "raw_text": report_data.get("raw_text", "")[:2000],
        "created_at": int(time.time()),
    }

    # Upsert — if same report_id exists, update it
    col.update_one(
        {"report_id": report_id},
        {"$set": doc},
        upsert=True,
    )

    return report_id


def get_patient_history(patient_id: str) -> list:
    """
    Get all reports for a patient, sorted newest first.
    Returns a list of report summaries (without raw_text for brevity).
    """
    col = _get_collection()
    cursor = col.find(
        {"patient_id": patient_id.upper()},
        {
            "_id": 0,
            "raw_text": 0,  # exclude raw_text for list view
        },
    ).sort("created_at", -1)

    results = []
    for doc in cursor:
        # Reshape to match what the frontend expects
        results.append({
            "id": doc.get("report_id", ""),
            "filename": doc.get("filename", "Unknown"),
            "timestamp": doc.get("created_at"),
            "parameters": doc.get("parameters", []),
            "risk_summary": doc.get("risk_summary", {}),
            "patient_id": doc.get("patient_id", ""),
        })

    return results


def get_report_from_history(report_id: str, patient_id: str = None) -> dict | None:
    """
    Get a specific report from history by report_id.
    Optionally filter by patient_id for security.
    """
    col = _get_collection()
    query = {"report_id": report_id}
    if patient_id:
        query["patient_id"] = patient_id.upper()

    doc = col.find_one(query, {"_id": 0})
    if not doc:
        return None

    return {
        "id": doc.get("report_id", ""),
        "filename": doc.get("filename", "Unknown"),
        "timestamp": doc.get("created_at"),
        "parameters": doc.get("parameters", []),
        "risk_summary": doc.get("risk_summary", {}),
        "raw_text": doc.get("raw_text", ""),
        "patient_id": doc.get("patient_id", ""),
    }


def delete_report_from_history(report_id: str, patient_id: str = None) -> bool:
    """Delete a report from history. Returns True if deleted."""
    col = _get_collection()
    query = {"report_id": report_id}
    if patient_id:
        query["patient_id"] = patient_id.upper()

    result = col.delete_one(query)
    return result.deleted_count > 0


def get_patient_trends(patient_id: str, param_key: str) -> list:
    """
    Get historical trend data for a specific parameter
    from a patient's reports in MongoDB history.
    Returns list of {date, value, status, normal_min, normal_max} sorted by date.
    """
    col = _get_collection()
    cursor = col.find(
        {"patient_id": patient_id.upper()},
        {"_id": 0, "parameters": 1, "created_at": 1},
    ).sort("created_at", 1)

    from datetime import datetime

    trend = []
    for doc in cursor:
        created_at = doc.get("created_at", 0)
        # Convert epoch to date string
        try:
            date_str = datetime.fromtimestamp(created_at).strftime("%Y-%m-%d")
        except Exception:
            date_str = "Unknown"

        for param in doc.get("parameters", []):
            if param.get("key") == param_key:
                trend.append({
                    "date": date_str,
                    "value": param.get("value"),
                    "status": param.get("status", "Unknown"),
                    "normal_min": param.get("normal_min", 0),
                    "normal_max": param.get("normal_max", 0),
                })
                break  # one match per report

    return trend
