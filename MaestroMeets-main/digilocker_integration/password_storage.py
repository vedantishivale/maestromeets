import json
import os

STORAGE_DIR = "data"

def set_report_password(report_id, password):
    filepath = os.path.join(STORAGE_DIR, f"report_{report_id}.json")
    if not os.path.exists(filepath): return False
    with open(filepath, "r") as f: data = json.load(f)
    data["share_password"] = password
    with open(filepath, "w") as f: json.dump(data, f, indent=2)
    return True
