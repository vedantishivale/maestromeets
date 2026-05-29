"""
JSON file-based storage for report history.
"""

import json
import os
import uuid
from datetime import datetime
from typing import List, Dict, Optional

STORAGE_DIR = os.path.join(os.path.dirname(__file__), "data")


def _ensure_dir():
    os.makedirs(STORAGE_DIR, exist_ok=True)


def save_report(report_data: Dict) -> str:
    """Save a processed report and return its ID."""
    _ensure_dir()
    report_id = str(uuid.uuid4())[:8]
    report_data["id"] = report_id
    report_data["timestamp"] = datetime.now().isoformat()

    filepath = os.path.join(STORAGE_DIR, f"report_{report_id}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2, ensure_ascii=False)

    return report_id


def get_report(report_id: str) -> Optional[Dict]:
    """Get a specific report by ID."""
    filepath = os.path.join(STORAGE_DIR, f"report_{report_id}.json")
    if os.path.exists(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    return None


def get_all_reports() -> List[Dict]:
    """Get all saved reports, sorted by timestamp."""
    _ensure_dir()
    reports = []
    for fname in os.listdir(STORAGE_DIR):
        if fname.startswith("report_") and fname.endswith(".json"):
            filepath = os.path.join(STORAGE_DIR, fname)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    report = json.load(f)
                    # Return summary only
                    reports.append({
                        "id": report.get("id"),
                        "timestamp": report.get("timestamp"),
                        "filename": report.get("filename", "Unknown"),
                        "total_parameters": report.get("risk_summary", {}).get("total_parameters", 0),
                        "health_score": report.get("risk_summary", {}).get("health_score", 0),
                        "score_label": report.get("risk_summary", {}).get("score_label", "Unknown"),
                    })
            except Exception:
                continue

    reports.sort(key=lambda r: r.get("timestamp", ""), reverse=True)
    return reports


def get_trend_data(param_key: str) -> List[Dict]:
    """Get historical values for a specific parameter across all reports."""
    _ensure_dir()
    trend = []
    for fname in sorted(os.listdir(STORAGE_DIR)):
        if fname.startswith("report_") and fname.endswith(".json"):
            filepath = os.path.join(STORAGE_DIR, fname)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    report = json.load(f)
                    for param in report.get("parameters", []):
                        if param["key"] == param_key:
                            trend.append({
                                "date": report.get("timestamp", "")[:10],
                                "value": param["value"],
                                "status": param["status"],
                                "normal_min": param["normal_min"],
                                "normal_max": param["normal_max"],
                            })
            except Exception:
                continue

    trend.sort(key=lambda t: t["date"])
    return trend


def delete_report(report_id: str) -> bool:
    """Delete a report by ID."""
    filepath = os.path.join(STORAGE_DIR, f"report_{report_id}.json")
    if os.path.exists(filepath):
        os.remove(filepath)
        return True
    return False
