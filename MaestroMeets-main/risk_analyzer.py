"""
Risk Analysis Engine.
Correlates parameters to identify health risks and compute health score.
"""

from typing import List, Dict


RISK_RULES = [
    {
        "name": "Diabetes Risk",
        "icon": "🩸",
        "conditions": [
            {"keys": ["blood_sugar_fasting"], "check": "high"},
            {"keys": ["blood_sugar_pp"], "check": "high"},
            {"keys": ["hba1c"], "check": "high"},
            {"keys": ["blood_sugar_random"], "check": "high"},
        ],
        "min_matches": 1,
        "advice": "Your blood sugar levels suggest diabetes or pre-diabetes risk. Maintain a healthy diet low in refined sugars, exercise 30 minutes daily, monitor blood sugar regularly, and consult an endocrinologist.",
    },
    {
        "name": "Anemia Risk",
        "icon": "🫀",
        "conditions": [
            {"keys": ["hemoglobin"], "check": "low"},
            {"keys": ["rbc"], "check": "low"},
            {"keys": ["iron"], "check": "low"},
            {"keys": ["ferritin"], "check": "low"},
            {"keys": ["hematocrit"], "check": "low"},
        ],
        "min_matches": 1,
        "advice": "Your results suggest possible anemia. Eat iron-rich foods (spinach, red meat, lentils), take vitamin C to improve absorption, and consult your doctor about iron supplements.",
    },
    {
        "name": "Heart Disease Risk",
        "icon": "❤️",
        "conditions": [
            {"keys": ["total_cholesterol"], "check": "high"},
            {"keys": ["ldl_cholesterol"], "check": "high"},
            {"keys": ["hdl_cholesterol"], "check": "low"},
            {"keys": ["triglycerides"], "check": "high"},
        ],
        "min_matches": 2,
        "advice": "Multiple lipid markers are abnormal, indicating increased cardiovascular risk. Adopt a heart-healthy diet, exercise regularly, maintain healthy weight, and consult a cardiologist.",
    },
    {
        "name": "Liver Concern",
        "icon": "🟤",
        "conditions": [
            {"keys": ["sgot"], "check": "high"},
            {"keys": ["sgpt"], "check": "high"},
            {"keys": ["bilirubin_total"], "check": "high"},
            {"keys": ["alkaline_phosphatase"], "check": "high"},
        ],
        "min_matches": 1,
        "advice": "Liver enzymes are elevated. Avoid alcohol and unnecessary medications, eat a balanced diet, and get a liver function evaluation from your doctor.",
    },
    {
        "name": "Kidney Concern",
        "icon": "🟡",
        "conditions": [
            {"keys": ["creatinine"], "check": "high"},
            {"keys": ["urea", "bun"], "check": "high"},
            {"keys": ["uric_acid"], "check": "high"},
        ],
        "min_matches": 1,
        "advice": "Kidney function markers are elevated. Stay well hydrated, limit protein and salt intake, avoid NSAIDs, and consult a nephrologist.",
    },
    {
        "name": "Thyroid Disorder",
        "icon": "🦋",
        "conditions": [
            {"keys": ["tsh"], "check": "any_abnormal"},
            {"keys": ["t3"], "check": "any_abnormal"},
            {"keys": ["t4"], "check": "any_abnormal"},
        ],
        "min_matches": 1,
        "advice": "Thyroid values are abnormal. This affects metabolism, energy, and mood. Consult an endocrinologist for thyroid management.",
    },
    {
        "name": "Vitamin Deficiency",
        "icon": "💊",
        "conditions": [
            {"keys": ["vitamin_d"], "check": "low"},
            {"keys": ["vitamin_b12"], "check": "low"},
            {"keys": ["calcium"], "check": "low"},
            {"keys": ["iron"], "check": "low"},
        ],
        "min_matches": 1,
        "advice": "You have vitamin or mineral deficiencies. Improve your diet, get adequate sunlight, and consider supplements as recommended by your doctor.",
    },
    {
        "name": "Infection / Inflammation",
        "icon": "🔥",
        "conditions": [
            {"keys": ["wbc"], "check": "high"},
            {"keys": ["esr"], "check": "high"},
        ],
        "min_matches": 1,
        "advice": "Elevated markers suggest active infection or inflammation. Rest, stay hydrated, and see your doctor if symptoms persist.",
    },
    {
        "name": "Electrolyte Imbalance",
        "icon": "⚡",
        "conditions": [
            {"keys": ["sodium"], "check": "any_abnormal"},
            {"keys": ["potassium"], "check": "any_abnormal"},
            {"keys": ["chloride"], "check": "any_abnormal"},
        ],
        "min_matches": 1,
        "advice": "Electrolyte levels are abnormal. Stay hydrated, maintain a balanced diet, and consult your doctor.",
    },
]


def _is_abnormal(param: Dict, check: str) -> bool:
    status = param.get("status", "Normal")
    if check == "high":
        return "High" in status
    elif check == "low":
        return "Low" in status
    elif check == "any_abnormal":
        return status != "Normal"
    return False


def analyze_risks(parameters: List[Dict]) -> Dict:
    param_map = {p["key"]: p for p in parameters}
    risks = []
    total_severity = 0
    total_params = len(parameters)

    for rule in RISK_RULES:
        matches = 0
        matched_params = []
        for condition in rule["conditions"]:
            for key in condition["keys"]:
                if key in param_map and _is_abnormal(param_map[key], condition["check"]):
                    matches += 1
                    matched_params.append(param_map[key]["name"])
                    break

        if matches >= rule["min_matches"]:
            severity = "moderate" if matches == rule["min_matches"] else "high"
            risks.append({
                "name": rule["name"],
                "icon": rule["icon"],
                "severity": severity,
                "matched_params": matched_params,
                "advice": rule["advice"],
                "match_count": matches,
            })

    # Calculate health score (100 = perfect, 0 = critical)
    if total_params == 0:
        health_score = 100
    else:
        normal_count = sum(1 for p in parameters if p["status"] == "Normal")
        borderline_count = sum(1 for p in parameters if "Borderline" in p["status"])
        abnormal_count = total_params - normal_count - borderline_count

        health_score = max(0, min(100, int(
            (normal_count * 100 + borderline_count * 60 + abnormal_count * 20) / total_params
        )))

        # Reduce score for high-severity risks
        for risk in risks:
            if risk["severity"] == "high":
                health_score = max(0, health_score - 10)

    # Map risks to approximate organ-level flags for 3D visualization.
    organ_map = {
        "Diabetes Risk": "metabolic",
        "Anemia Risk": "blood",
        "Heart Disease Risk": "heart",
        "Liver Concern": "liver",
        "Kidney Concern": "kidney",
        "Thyroid Disorder": "thyroid",
        "Vitamin Deficiency": "body",
        "Infection / Inflammation": "immune",
        "Electrolyte Imbalance": "electrolytes",
    }
    organ_flags = []
    for r in risks:
        organ = organ_map.get(r["name"])
        if not organ:
            continue
        organ_flags.append(
            {
                "organ": organ,
                "risk_name": r["name"],
                "severity": r["severity"],
                "matched_params": r.get("matched_params", []),
                "advice": r.get("advice", ""),
            }
        )

    # Summary stats
    summary = {
        "total_parameters": total_params,
        "normal_count": sum(1 for p in parameters if p["status"] == "Normal"),
        "borderline_count": sum(1 for p in parameters if "Borderline" in p["status"]),
        "abnormal_count": sum(1 for p in parameters if p["status"] not in ["Normal"] and "Borderline" not in p["status"]),
        "health_score": health_score,
        "risks": sorted(risks, key=lambda r: -r["match_count"]),
        "score_label": _score_label(health_score),
        "score_color": _score_color(health_score),
        "organ_flags": organ_flags,
    }

    return summary


def _score_label(score: int) -> str:
    if score >= 85:
        return "Excellent"
    elif score >= 70:
        return "Good"
    elif score >= 55:
        return "Fair"
    elif score >= 40:
        return "Needs Attention"
    else:
        return "Critical"


def _score_color(score: int) -> str:
    if score >= 85:
        return "#00C853"
    elif score >= 70:
        return "#64DD17"
    elif score >= 55:
        return "#FFD600"
    elif score >= 40:
        return "#FF9100"
    else:
        return "#FF1744"
