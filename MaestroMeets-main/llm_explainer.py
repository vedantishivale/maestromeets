"""
LLM-based Medical Explanation Generator.
Uses Google Gemini API when available, falls back to rule-based explanations.
"""

import os
from typing import List, Dict, Optional

EXPLANATIONS = {
    "hemoglobin": {
        "low": "Your hemoglobin is lower than normal, meaning your blood isn't carrying enough oxygen. You might feel tired or weak. Eat iron-rich foods like spinach and lentils. Consult your doctor about iron supplements.",
        "high": "Your hemoglobin is higher than normal. This might be due to dehydration or smoking. Stay hydrated and discuss with your doctor.",
        "normal": "Your hemoglobin is normal. Your blood is carrying oxygen properly. Keep eating a balanced diet."
    },
    "wbc": {
        "low": "Your white blood cell count is low, meaning your immune system is weaker. Practice good hygiene and see your doctor.",
        "high": "Your white blood cell count is high, indicating your body is fighting an infection or inflammation. If you have fever, consult your doctor.",
        "normal": "Your white blood cell count is normal. Your immune system is functioning well."
    },
    "platelets": {
        "low": "Your platelet count is low. You may bruise easily or bleed more. Avoid injury-prone activities and consult your doctor.",
        "high": "Your platelet count is high, increasing blood clot risk. Stay hydrated and discuss with your doctor.",
        "normal": "Your platelet count is normal. Your blood clotting ability is healthy."
    },
    "blood_sugar_fasting": {
        "low": "Your fasting blood sugar is low (hypoglycemia). Eat regular meals and keep snacks handy.",
        "high": "Your fasting blood sugar is elevated, indicating pre-diabetes or diabetes risk. Reduce sugary foods and exercise regularly.",
        "normal": "Your fasting blood sugar is normal. Your body processes sugar properly."
    },
    "blood_sugar_pp": {
        "low": "Your post-meal blood sugar is lower than expected. Discuss with your doctor.",
        "high": "Your blood sugar is elevated after meals, possibly indicating insulin resistance. Limit sugary foods and stay active.",
        "normal": "Your post-meal blood sugar is normal."
    },
    "hba1c": {
        "low": "Your HbA1c is low, indicating consistently low blood sugar. Discuss with your doctor.",
        "high": "Your HbA1c is elevated, meaning poor blood sugar control over 2-3 months. Work with your doctor on management.",
        "normal": "Your HbA1c is normal, indicating good long-term blood sugar control."
    },
    "total_cholesterol": {
        "low": "Your cholesterol is within a healthy range.",
        "high": "Your total cholesterol is high, increasing heart disease risk. Reduce saturated fats and exercise regularly.",
        "normal": "Your total cholesterol is within the desirable range."
    },
    "ldl_cholesterol": {
        "low": "Your LDL cholesterol is at a good level.",
        "high": "Your LDL ('bad') cholesterol is elevated, increasing heart disease risk. Reduce fried foods and eat more vegetables.",
        "normal": "Your LDL cholesterol is optimal."
    },
    "hdl_cholesterol": {
        "low": "Your HDL ('good') cholesterol is low. Exercise more and eat healthy fats (olive oil, nuts).",
        "high": "Your HDL is at a good protective level.",
        "normal": "Your HDL cholesterol is healthy and protecting your heart."
    },
    "triglycerides": {
        "low": "Your triglyceride level is healthy.",
        "high": "Your triglycerides are elevated. Reduce sugary foods, alcohol, and eat omega-3 rich foods.",
        "normal": "Your triglyceride level is normal."
    },
    "sgot": {
        "low": "Your SGOT/AST level is normal.",
        "high": "Your SGOT liver enzyme is elevated, possibly indicating liver issues. Avoid alcohol and see your doctor.",
        "normal": "Your liver enzyme SGOT is normal."
    },
    "sgpt": {
        "low": "Your SGPT/ALT level is normal.",
        "high": "Your SGPT liver enzyme is elevated, indicating possible liver inflammation. Avoid alcohol and consult your doctor.",
        "normal": "Your liver enzyme SGPT is normal."
    },
    "creatinine": {
        "low": "Your creatinine is slightly low, usually not concerning.",
        "high": "Your creatinine is high, suggesting kidney filtration issues. Stay hydrated and see your doctor.",
        "normal": "Your creatinine is normal. Your kidneys are working well."
    },
    "urea": {
        "low": "Your blood urea is low. Usually not concerning.",
        "high": "Your blood urea is elevated, possibly indicating kidney problems or dehydration. Drink plenty of water.",
        "normal": "Your blood urea is normal."
    },
    "tsh": {
        "low": "Your TSH is low, suggesting an overactive thyroid. See your doctor for evaluation.",
        "high": "Your TSH is high, suggesting an underactive thyroid. You may feel tired or cold. See your doctor.",
        "normal": "Your TSH is normal. Your thyroid is functioning properly."
    },
    "vitamin_d": {
        "low": "Your Vitamin D is low. Get more sun (15-20 min daily), eat fatty fish, and consider supplements.",
        "high": "Your Vitamin D is higher than normal. Reduce supplements and discuss with your doctor.",
        "normal": "Your Vitamin D is within the healthy range."
    },
    "vitamin_b12": {
        "low": "Your B12 is low, which can cause fatigue and nerve problems. Eat more meat, fish, dairy or take supplements.",
        "high": "Your B12 is high. Usually not harmful.",
        "normal": "Your Vitamin B12 is normal."
    },
    "calcium": {
        "low": "Your calcium is low. Increase dairy and leafy greens. Consider supplements with vitamin D.",
        "high": "Your calcium is high. Could indicate parathyroid issues. See your doctor.",
        "normal": "Your calcium is normal."
    },
    "iron": {
        "low": "Your iron is low, which can cause fatigue and anemia. Eat iron-rich foods and vitamin C to help absorption.",
        "high": "Your iron is high. Excess iron can damage organs. See your doctor.",
        "normal": "Your iron level is normal."
    },
    "uric_acid": {
        "low": "Your uric acid is low. Generally not concerning.",
        "high": "Your uric acid is high, increasing gout and kidney stone risk. Reduce red meat and alcohol.",
        "normal": "Your uric acid is normal."
    },
    "sodium": {
        "low": "Your sodium is low. Can cause confusion and weakness. Consult your doctor.",
        "high": "Your sodium is high, usually from dehydration. Drink more water and reduce salt.",
        "normal": "Your sodium is normal."
    },
    "potassium": {
        "low": "Your potassium is low. Eat bananas, oranges, and potatoes.",
        "high": "Your potassium is high, which can affect heart rhythm. See your doctor.",
        "normal": "Your potassium is normal."
    },
}


def get_explanation(param: Dict) -> str:
    key = param["key"]
    status = param["status"]
    if "Low" in status:
        direction = "low"
    elif "High" in status:
        direction = "high"
    else:
        direction = "normal"

    if key in EXPLANATIONS:
        return EXPLANATIONS[key].get(direction, _generic(param, direction))
    return _generic(param, direction)


def _generic(param: Dict, direction: str) -> str:
    name, value, unit = param["name"], param["value"], param["unit"]
    nmin, nmax = param["normal_min"], param["normal_max"]
    risk = param.get("risk", "")
    if direction == "normal":
        return f"Your {name} ({value} {unit}) is within normal range ({nmin}-{nmax} {unit})."
    word = "lower" if direction == "low" else "higher"
    base = f"Your {name} ({value} {unit}) is {word} than normal ({nmin}-{nmax} {unit})."
    if risk:
        base += f" This may indicate: {risk}."
    base += " Consult your doctor."
    return base


def explain_all_parameters(parameters: List[Dict]) -> List[Dict]:
    for param in parameters:
        param["explanation"] = get_explanation(param)
    return parameters


async def explain_with_gemini(parameters: List[Dict], api_key: str = None) -> List[Dict]:
    if not api_key:
        api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return explain_all_parameters(parameters)
    try:
        import google.generativeai as genai
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel("gemini-1.5-flash")
        param_text = "\n".join([
            f"- {p['name']}: {p['value']} {p['unit']} (Normal: {p['normal_min']}-{p['normal_max']}, Status: {p['status']})"
            for p in parameters
        ])
        prompt = f"""Explain these blood test results simply for a patient. 2-3 sentences each.
{param_text}
Respond as JSON: {{"explanations": {{"parameter_name": "text"}}}}"""
        response = model.generate_content(prompt)
        import json
        text = response.text.strip().removeprefix("```json").removesuffix("```").strip()
        result = json.loads(text)
        for param in parameters:
            if param["name"] in result.get("explanations", {}):
                param["explanation"] = result["explanations"][param["name"]]
            else:
                param["explanation"] = get_explanation(param)
        return parameters
    except Exception as e:
        print(f"Gemini API error: {e}")
        return explain_all_parameters(parameters)


async def generate_chat_response(message: str, report: Optional[Dict] = None, api_key: str = None) -> str:
    if not api_key:
        api_key = os.getenv("GEMINI_API_KEY")
        
    if not api_key:
        return "I am the MedInsight AI assistant. I am currently running in offline-demo mode without a Google Gemini API key, so I cannot answer custom questions right now. Please provide an API key for full chat capabilities."
        
    try:
        import google.generativeai as genai
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel("gemini-1.5-flash")
        
        system_prompt = "You are a helpful, reassuring medical AI assistant helping a patient understand their medical reports. Keep answers concise, simple, and easy to understand for a patient without medical training."
        
        if report and "parameters" in report:
            param_text = "\n".join([
                f"- {p['name']}: {p['value']} {p['unit']} (Normal: {p['normal_min']}-{p['normal_max']}, Status: {p['status']})"
                for p in report["parameters"]
            ])
            system_prompt += f"\n\nHere is the patient's current medical report data:\n{param_text}"
            
        prompt = f"{system_prompt}\n\nPatient asks: {message}\n\nAssistant response:"
        
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        print(f"Chat API error: {e}")
        return "I'm having trouble connecting to my AI core right now. Mismatched API key or network error."
