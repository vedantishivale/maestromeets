"""
Medical Parameter Extraction Engine.
Uses regex pattern matching to extract health parameters from report text.
"""

import re
from typing import List, Dict, Optional
from medical_ranges import MEDICAL_RANGES, get_status


def _build_alias_patterns() -> List[dict]:
    """Build regex patterns from the medical ranges database."""
    patterns = []
    for key, info in MEDICAL_RANGES.items():
        all_names = [info["name"].lower()] + [a.lower() for a in info.get("aliases", [])]
        for name in all_names:
            # Escape regex special chars in the name
            escaped = re.escape(name)
            patterns.append({
                "key": key,
                "name": info["name"],
                "pattern": escaped,
                "unit": info["unit"],
                "category": info["category"],
            })
    # Sort by pattern length descending to match longer names first
    patterns.sort(key=lambda p: len(p["pattern"]), reverse=True)
    return patterns


ALIAS_PATTERNS = _build_alias_patterns()

# Regex to capture a numeric value (with optional decimals and comma separators)
NUMBER_PATTERN = r"[\s:=\-–—]*\s*[<>]?\s*(\d[\d,]*\.?\d*)"

# Regex to capture reference/normal range
RANGE_PATTERN = r"(?:[\(\[]?\s*(?:ref|reference|normal|range|ref\.?\s*range)?[\s:]*(\d+\.?\d*)\s*[-–—to]+\s*(\d+\.?\d*)\s*[\)\]]?)"


def extract_parameters(text: str) -> List[Dict]:
    """
    Extract medical parameters from report text.
    Returns a list of parameter dictionaries.
    """
    if not text or not text.strip():
        return []

    results = []
    found_keys = set()
    lines = text.split("\n")
    text_lower = text.lower()

    for line in lines:
        line_stripped = line.strip()
        if not line_stripped:
            continue

        line_lower = line_stripped.lower()

        for pat in ALIAS_PATTERNS:
            if pat["key"] in found_keys:
                continue

            # Check if this parameter name appears in the line
            match = re.search(pat["pattern"], line_lower)
            if not match:
                continue

            # Try to find a numeric value after the parameter name
            after_name = line_stripped[match.end():]
            value_match = re.search(NUMBER_PATTERN, after_name)

            if not value_match:
                # Also try the whole line for value patterns like "Parameter .... value"
                # Look for numbers in the line
                all_numbers = re.findall(r'(\d[\d,]*\.?\d*)', after_name)
                if all_numbers:
                    try:
                        value = float(all_numbers[0].replace(",", ""))
                    except ValueError:
                        continue
                else:
                    continue
            else:
                try:
                    value = float(value_match.group(1).replace(",", ""))
                except ValueError:
                    continue

            # Validate value is reasonable (not a page number, date, etc.)
            ref = MEDICAL_RANGES[pat["key"]]
            if value == 0 and ref["normal_min"] > 0:
                continue

            # Get reference range from the line if available
            ref_range_match = re.search(RANGE_PATTERN, after_name)
            ref_min = ref["normal_min"]
            ref_max = ref["normal_max"]

            if ref_range_match:
                try:
                    ref_min = float(ref_range_match.group(1))
                    ref_max = float(ref_range_match.group(2))
                except (ValueError, IndexError):
                    pass

            # Get status
            status_info = get_status(pat["key"], value)

            param = {
                "key": pat["key"],
                "name": ref["name"],
                "value": value,
                "unit": ref["unit"],
                "category": ref["category"],
                "normal_min": ref_min,
                "normal_max": ref_max,
                "status": status_info["status"],
                "color": status_info["color"],
                "severity": status_info["severity"],
                "risk": status_info["risk"],
                "description": ref["description"],
            }

            results.append(param)
            found_keys.add(pat["key"])
            break  # Move to next line after finding a match

    # Sort by severity (highest first), then by category
    results.sort(key=lambda x: (-x["severity"], x["category"], x["name"]))

    return results


def extract_from_table_format(text: str) -> List[Dict]:
    """
    Extract parameters from table-formatted text (pipe-separated, tab-separated, etc.)
    """
    results = extract_parameters(text)

    # If standard extraction didn't find much, try more aggressive parsing
    if len(results) < 3:
        # Try splitting on common table delimiters
        cleaned_text = text.replace("|", "\n").replace("\t", " ")
        additional = extract_parameters(cleaned_text)
        existing_keys = {r["key"] for r in results}
        for param in additional:
            if param["key"] not in existing_keys:
                results.append(param)
                existing_keys.add(param["key"])

    return results
