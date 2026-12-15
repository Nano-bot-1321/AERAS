import os
import re
from dotenv import load_dotenv

load_dotenv()

# Built-in Emergency Triage & First-Aid Protocols
EMERGENCY_KNOWLEDGE_BASE = {
    "cpr": {
        "topic": "Cardiopulmonary Resuscitation (CPR)",
        "reply": (
            "⚠️ **EMERGENCY CPR PROTOCOL (Adult)**:\n\n"
            "1. **Check Responsiveness & Breathing**: Shake shoulders gently and shout 'Are you okay?'. Check for normal breathing.\n"
            "2. **Call for Help**: Shout for nearby help and immediately request an Ambulance.\n"
            "3. **Chest Compressions**:\n"
            "   - Place heel of one hand in the center of the victim's chest; place other hand on top and interlock fingers.\n"
            "   - Push hard and fast: **100–120 compressions per minute** (approx. 2 inches deep).\n"
            "   - Allow full chest recoil between compressions.\n"
            "4. **Rescue Breaths (if trained)**:\n"
            "   - Give 30 compressions followed by 2 rescue breaths (tilt head back, pinch nose, blow for 1 second).\n"
            "   - If untrained in rescue breaths, provide **Hands-Only CPR** continuously until medical teams arrive."
        ),
        "safety_tips": [
            "Push hard and fast in the center of the chest (beat of 'Stayin' Alive').",
            "Do not stop CPR until the victim shows signs of life or medics take over.",
            "Ask someone to fetch an AED (Automated External Defibrillator) if nearby."
        ],
        "emergency_recommended": True
    },
    "bleeding": {
        "topic": "Severe Bleeding & Hemorrhage Control",
        "reply": (
            "🩹 **SEVERE BLEEDING MANAGEMENT**:\n\n"
            "1. **Protect Yourself**: Put on protective gloves or use a clean plastic barrier if available.\n"
            "2. **Apply Direct Pressure**: Firmly press a clean cloth, sterile gauze, or clothing directly onto the bleeding wound.\n"
            "3. **Maintain Continuous Pressure**: Do not remove the initial dressing even if soaked; add more layers on top.\n"
            "4. **Elevate**: If safe and no bone fracture is suspected, elevate the wounded limb above heart level.\n"
            "5. **Tourniquet Protocol (Life-Threatening Limb Bleeding)**:\n"
            "   - Apply 2–3 inches above the wound (never over a joint). Tighten until bleeding stops and record the time applied."
        ),
        "safety_tips": [
            "Never remove embedded objects; stabilize them in place with rolled bandages.",
            "Keep the patient lying down, warm, and calm to prevent hypovolemic shock.",
            "File an AERAS emergency report immediately for rapid ambulance dispatch."
        ],
        "emergency_recommended": True
    },
    "burn": {
        "topic": "Burns & Scalds First Aid",
        "reply": (
            "🔥 **BURN TREATMENT FIRST-AID**:\n\n"
            "1. **Cool the Burn**: Hold the burned area under gentle, cool running water for **10 to 20 minutes**.\n"
            "2. **Remove Restrictions**: Gently remove rings, tight clothing, or jewelry near the burn before swelling begins.\n"
            "3. **Cover Loosely**: Cover the area with sterile non-stick gauze or clean plastic wrap.\n"
            "4. **What NOT to Do**:\n"
            "   - ❌ DO NOT apply ice, iced water, butter, oils, or toothpaste.\n"
            "   - ❌ DO NOT pop any blisters."
        ),
        "safety_tips": [
            "Cool with clean tap water; avoid freezing cold water which can worsen tissue damage.",
            "For electrical burns, ensure power is switched off before approaching victim.",
            "Seek immediate medical attention for burns larger than 3 inches or on face/joints."
        ],
        "emergency_recommended": True
    },
    "choking": {
        "topic": "Choking (Airway Obstruction)",
        "reply": (
            "🚨 **CHOKING PROTOCOL (Heimlich Maneuver)**:\n\n"
            "1. **Confirm Choking**: Ask 'Are you choking? Can you speak?'. If they cannot speak, cough, or breathe, act immediately.\n"
            "2. **5 Back Blows**: Stand behind them, support their chest with one hand, lean them forward, and deliver 5 firm blows between the shoulder blades with the heel of your hand.\n"
            "3. **5 Abdominal Thrusts**:\n"
            "   - Stand behind the victim and wrap your arms around their waist.\n"
            "   - Make a fist with one hand, place thumb-side just above the navel.\n"
            "   - Grasp fist with your other hand and pull sharply inward and upward.\n"
            "4. **Repeat 5 and 5** until the blockage is dislodged.\n"
            "5. If the person loses consciousness, lower them gently to the floor and start CPR."
        ),
        "safety_tips": [
            "Do not perform blind finger sweeps in the mouth as it may push the object deeper.",
            "For pregnant or obese victims, perform chest thrusts instead of abdominal thrusts."
        ],
        "emergency_recommended": True
    },
    "flood": {
        "topic": "Flash Flood Safety & Evacuation",
        "reply": (
            "🌊 **FLOOD SURVIVAL & EVACUATION PROTOCOL**:\n\n"
            "1. **Move to Higher Ground**: Immediately seek elevated terrain or upper floors of concrete buildings.\n"
            "2. **Never Walk or Drive in Floodwaters**: Just 6 inches of moving water can knock an adult down; 12 inches can sweep away a car.\n"
            "3. **Turn Off Utilities**: Shut off main electricity breaker and gas supplies if safe to reach.\n"
            "4. **Avoid Contact with Water**: Floodwater can carry hazardous live electrical currents, raw sewage, and debris.\n"
            "5. **Signal for Rescue**: Wave bright clothing, flashlights, or sound a whistle from rooftops."
        ),
        "safety_tips": [
            "Do not shelter in closed attics where you can be trapped by rising water; access the roof.",
            "Report stranded victims through AERAS specifying coordinates and rooftop accessibility."
        ],
        "emergency_recommended": True
    },
    "fire": {
        "topic": "Building & Structure Fire Safety",
        "reply": (
            "🚒 **FIRE EVACUATION PROTOCOL**:\n\n"
            "1. **Get Out & Stay Out**: Evacuate immediately via designated emergency stairs. Never use elevators.\n"
            "2. **Stay Low**: Smoke and lethal toxic gases rise. Crawl on hands and knees where air is cleaner.\n"
            "3. **Feel Doors**: Before opening any interior door, touch the knob and door with the back of your hand. If hot, do NOT open; find an alternate exit.\n"
            "4. **If Trapped**: Close doors, stuff cracks with towels/cloth, and call emergency services with your exact room number.\n"
            "5. **Stop, Drop, and Roll**: If your clothing catches fire, immediately stop, drop to the ground, cover your face, and roll."
        ),
        "safety_tips": [
            "Never re-enter a burning structure for personal possessions.",
            "Close doors behind you as you evacuate to slow fire propagation."
        ],
        "emergency_recommended": True
    },
    "heart": {
        "topic": "Suspected Heart Attack / Cardiac Event",
        "reply": (
            "❤️ **SUSPECTED HEART ATTACK SIGNS & ACTIONS**:\n\n"
            "**Key Symptoms**: Crushing chest pressure or tightness, pain radiating down left arm, neck, jaw, or back, shortness of breath, cold sweat, nausea.\n\n"
            "**Immediate Action Steps**:\n"
            "1. Call for emergency dispatch immediately.\n"
            "2. Have the victim sit down in a comfortable position (half-sitting with knees bent is optimal).\n"
            "3. Loosen tight clothing around neck and chest.\n"
            "4. If not allergic, victim may chew one adult aspirin (325 mg) or two low-dose aspirins.\n"
            "5. Be prepared to start CPR immediately if victim loses consciousness and stops breathing."
        ),
        "safety_tips": [
            "Keep the patient calm and still; avoid allowing them to walk or exert energy.",
            "Do not give food or drink other than chewable aspirin."
        ],
        "emergency_recommended": True
    },
    "stroke": {
        "topic": "Stroke Recognition (F.A.S.T.)",
        "reply": (
            "🧠 **STROKE IDENTIFICATION: THE F.A.S.T. PROTOCOL**:\n\n"
            "- **F (Face Drooping)**: Ask the person to smile. Does one side of the face droop?\n"
            "- **A (Arm Weakness)**: Ask them to raise both arms. Does one arm drift downward?\n"
            "- **S (Speech Difficulty)**: Ask them to repeat a simple sentence. Is their speech slurred or strange?\n"
            "- **T (Time to Call Emergency)**: If they show ANY of these symptoms, call emergency services immediately.\n\n"
            "**Care while waiting**:\n"
            "1. Keep victim lying down with head and shoulders slightly elevated.\n"
            "2. Do NOT give them food, water, or medication (they may choke).\n"
            "3. Note the exact time symptoms first began (crucial for clot-busting medication)."
        ),
        "safety_tips": [
            "Time is brain: Every minute delay destroys millions of brain cells.",
            "Turn victim gently onto their side if vomiting occurs to prevent aspiration."
        ],
        "emergency_recommended": True
    }
}


def chat_with_assistant(user_message: str, chat_history: list = None) -> dict:
    """
    Emergency AI Assistant: Responds with life-saving first-aid steps,
    evacuation protocols, and emergency guidance.
    """
    clean_msg = user_message.strip()
    msg_lower = clean_msg.lower()
    mode = os.getenv("LLM_MODE", "mock").lower()

    # Detect any location mentioned in the user message
    from backend.location import extract_location_from_text
    detected_loc = extract_location_from_text(clean_msg)
    loc_banner = ""
    if detected_loc:
        loc_banner = (
            f"\n\n📍 **Detected Location:** `{detected_loc['name']}` "
            f"(GPS: `{detected_loc['latitude']}, {detected_loc['longitude']}`)\n"
        )

    # Check for Gemini AI invocation
    if mode == "gemini":
        try:
            import google.generativeai as genai
            api_key = os.getenv("GEMINI_API_KEY")

            if api_key:
                genai.configure(api_key=api_key)
                model_name = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")
                model = genai.GenerativeModel(model_name)

                system_instruction = (
                    "You are the AERAS AI Emergency Assistant, an empathetic, highly trained emergency triage "
                    "and first-aid specialist. Provide clear, numbered, action-oriented instructions. "
                    "Always prioritize life safety and instruct the user to call emergency response or file an SOS "
                    "if someone is in critical danger."
                )

                prompt = f"{system_instruction}\n\nUser Question: {clean_msg}"
                response = model.generate_content(prompt)
                ai_reply = response.text.strip() + loc_banner

                return {
                    "reply": ai_reply,
                    "safety_tips": [
                        "Always ensure scene safety before administering aid.",
                        "If in doubt, call emergency dispatch immediately via AERAS."
                    ],
                    "emergency_recommended": any(w in msg_lower for w in ["help", "blood", "fire", "die", "cpr", "pain", "unconscious"]),
                    "detected_location": detected_loc,
                    "mode_used": "Gemini AI"
                }
        except Exception as error:
            print(f"[AERAS Assistant] Gemini fallback ({error}). Using emergency rule engine.")

    # Rule-Based Expert Knowledge Engine
    for key, data in EMERGENCY_KNOWLEDGE_BASE.items():
        if key in msg_lower:
            return {
                "reply": data["reply"] + loc_banner,
                "safety_tips": data["safety_tips"],
                "emergency_recommended": data["emergency_recommended"],
                "topic": data["topic"],
                "detected_location": detected_loc,
                "mode_used": "AERAS Emergency Knowledge Base"
            }

    # Reporting / How to use AERAS
    if any(w in msg_lower for w in ["report", "dispatch", "how to", "sos", "call", "send"]):
        return {
            "reply": (
                "🚨 **HOW TO REPORT AN INCIDENT ON AERAS**:\n\n"
                "1. Go to the **'🚨 Citizen Emergency SOS'** tab in the sidebar.\n"
                "2. Select the **Emergency Type** (e.g. *Fire, Road Accident, Medical Emergency, Flood*).\n"
                "3. Type ANY city, landmark, or address — or click directly on the map / **Auto-Detect My Location**.\n"
                "4. Set the **Severity** (1–5) and specify the approximate number of **Victims**.\n"
                "5. Describe details (e.g. trapped casualties, smoke color, blocked roads).\n"
                "6. Click **'⚡ Submit Incident & Dispatch Resources'**.\n\n"
                "The Hungarian algorithm will instantly mobilize and route the nearest available response vehicles."
                + loc_banner
            ),
            "safety_tips": [
                "AERAS supports worldwide location detection — just type any landmark or click on the map.",
                "Keep your phone line free after reporting for dispatcher callbacks."
            ],
            "emergency_recommended": False,
            "topic": "Incident Reporting Guide",
            "detected_location": detected_loc,
            "mode_used": "AERAS Emergency Knowledge Base"
        }

    if detected_loc:
        return {
            "reply": (
                f"📍 I detected the location: **{detected_loc['name']}** (`{detected_loc['latitude']}, {detected_loc['longitude']}`).\n\n"
                "If an active emergency is happening at this location, head to the **'🚨 Citizen Emergency SOS'** tab, "
                "enter this location in the search bar (or click **Detect Location**), and submit your report for instant vehicle dispatch."
            ),
            "safety_tips": [
                "Move to a safe perimeter away from hazards while waiting for responders.",
                "Specify exact floor or nearby landmark details in the incident description."
            ],
            "emergency_recommended": True,
            "topic": f"Location Triage: {detected_loc['short_name']}",
            "detected_location": detected_loc,
            "mode_used": "AERAS Location & Emergency Engine"
        }

    # General Helpful Emergency Welcome
    return {
        "reply": (
            f"Hello, I am the **AERAS Emergency AI Assistant**.\n\n"
            f"I can provide immediate first-aid guidance, disaster safety checklists, or automatically detect any emergency location you mention.\n\n"
            f"**Common Emergency Topics You Can Ask About:**\n"
            f"- 🫀 *'How do I perform CPR?'*\n"
            f"- 🩹 *'How to stop severe bleeding?'*\n"
            f"- 🔥 *'First aid for second-degree burns'* or *'Building fire evacuation'*\n"
            f"- 🌊 *'What to do during a flash flood?'*\n"
            f"- 🚨 *'How to identify a stroke or heart attack?'*\n"
            f"- 📍 *'Fire near Marina Beach, Chennai'* *(auto-detects GPS coordinates!)*\n\n"
            f"If someone is currently in critical medical danger, please submit an SOS report immediately on the dashboard."
        ),
        "safety_tips": [
            "Stay calm and assess the environment for immediate dangers before assisting.",
            "Ensure emergency access ways remain clear for incoming ambulances and fire engines."
        ],
        "emergency_recommended": False,
        "topic": "Emergency Guidance",
        "detected_location": None,
        "mode_used": "AERAS Emergency Knowledge Base"
    }

