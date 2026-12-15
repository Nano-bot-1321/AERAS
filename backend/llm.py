import os
import json
from dotenv import load_dotenv

load_dotenv()


def analyze_emergency(
    emergency_type,
    description,
    victim_count=1,
    severity=3
):
    mode = os.getenv("LLM_MODE", "mock").lower()

    if mode == "gemini":
        try:
            import google.generativeai as genai

            api_key = os.getenv("GEMINI_API_KEY")
            if not api_key:
                raise ValueError("Gemini API key not configured")

            genai.configure(api_key=api_key)
            model_name = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")
            model = genai.GenerativeModel(model_name)

            prompt = f"""
            Analyze this emergency report and return STRICT JSON ONLY.
            
            Emergency Type: {emergency_type}
            Description: {description}
            Victims: {victim_count}
            Severity: {severity}/5

            Required JSON format:
            {{
                "summary": "<short 1-2 sentence emergency summary>",
                "required_resources": ["<resource1>", "<resource2>"],
                "safety_recommendations": ["<safety tip 1>", "<safety tip 2>", "<safety tip 3>"]
            }}

            Choose required_resources strictly from:
            ["Ambulance", "Fire Truck", "Rescue Team", "Rescue Boat", "Drone", "Medical Team", "Emergency Command Unit"].
            """

            response = model.generate_content(prompt)
            text = response.text.strip()
            if text.startswith("```json"):
                text = text[7:]
            if text.startswith("```"):
                text = text[3:]
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()

            result = json.loads(text)
            result["mode_used"] = "Gemini AI"
            return result

        except Exception as error:
            print(f"[AERAS LLM] Gemini call failed ({error}), falling back to mock rule-based analyzer.")

    res = mock_analysis(emergency_type, description, victim_count, severity)
    res["mode_used"] = "Mock Rule-Engine"
    return res


def mock_analysis(
    emergency_type,
    description,
    victim_count=1,
    severity=3
):
    required_resources = detect_required_resources(
        emergency_type,
        victim_count,
        severity
    )

    return {
        "summary": (
            f"{emergency_type} situation at reported site involving "
            f"{victim_count} victim(s) at severity level {severity}/5."
        ),
        "required_resources": required_resources,
        "safety_recommendations": [
            "Evacuate civilians from immediate perimeter to a safe zone.",
            "Establish clear access pathways for dispatched emergency vehicles.",
            "Administer on-site first aid if trained and conditions are secure.",
            "Maintain live communication with the central emergency dispatch hub."
        ]
    }


def detect_required_resources(
    emergency_type,
    victim_count=1,
    severity=3
):
    emergency_key = str(emergency_type).strip().lower()

    resource_mapping = {
        "fire": ["Fire Truck", "Ambulance", "Rescue Team"],
        "flood": ["Rescue Boat", "Drone", "Rescue Team", "Ambulance"],
        "road accident": ["Ambulance", "Medical Team", "Rescue Team"],
        "accident": ["Ambulance", "Medical Team", "Rescue Team"],
        "earthquake": [
            "Rescue Team", "Ambulance", "Drone",
            "Medical Team", "Emergency Command Unit"
        ],
        "medical emergency": ["Ambulance", "Medical Team"],
        "building collapse": [
            "Rescue Team", "Ambulance", "Drone",
            "Medical Team", "Emergency Command Unit"
        ],
        "cyclone": [
            "Rescue Team", "Ambulance", "Drone",
            "Emergency Command Unit"
        ],
        "industrial accident": [
            "Ambulance", "Fire Truck", "Medical Team",
            "Rescue Team"
        ],
        "chemical leak": [
            "Fire Truck", "Ambulance",
            "Medical Team", "Emergency Command Unit"
        ],
        "landslide": [
            "Rescue Team", "Ambulance", "Drone",
            "Medical Team"
        ]
    }

    resources = list(resource_mapping.get(
        emergency_key,
        ["Ambulance", "Rescue Team"]
    ))

    if int(victim_count) >= 10 and "Emergency Command Unit" not in resources:
        resources.append("Emergency Command Unit")

    if int(severity) >= 4 and "Medical Team" not in resources:
        resources.append("Medical Team")

    return resources