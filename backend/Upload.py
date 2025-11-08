from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Dict
import sqlite3
import random
import string
import os
from dotenv import load_dotenv
import google.generativeai as genai
import json

# =========================
# 🔹 FastAPI & Configuration
# =========================
app = FastAPI()

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================
# 🔹 Gemini API Setup
# =========================
load_dotenv()  # load .env file
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

# =========================
# 🔹 Database Setup
# =========================
user_states: Dict[str, Dict] = {}
conn = sqlite3.connect("suppliers.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute('''CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT,
    pan_id TEXT,
    uid_number TEXT,
    gst_invoice TEXT,
    company_name TEXT,
    email TEXT,
    status TEXT DEFAULT 'pending',
    risk_level TEXT
)''')
conn.commit()

# =========================
# 🔹 Helper Functions
# =========================
def generate_uid():
    return "UID" + ''.join(random.choices(string.digits, k=6))

def validate_input_with_gemini(field_name: str, field_value: str) -> bool:
    """Validate user input using Gemini API."""
    prompt = f"""
    You are a validation system for supplier onboarding. 
    Check if the following input for '{field_name}' is valid.

    Input: "{field_value}"

    Validation rules:
    - username: short, meaningful, min 3 chars
    - PAN ID: 10 chars, 5 letters + 4 digits + 1 letter
    - GST invoice: 15 chars, proper GST format
    - company name: proper company name
    - email: valid email format

    Reply ONLY in JSON:
    {{
        "valid": true or false,
        "reason": "brief explanation"
    }}
    """
    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = model.generate_content(prompt)
        text = response.text.strip()
        start = text.find("{")
        end = text.rfind("}") + 1
        if start != -1 and end != -1:
            parsed = json.loads(text[start:end])
            return parsed.get("valid", False), parsed.get("reason", "No reason provided.")
        return False, "Could not parse validation response."
    except Exception as e:
        return False, f"Gemini Error: {str(e)}"

def perform_risk_check(state):
    """Assess supplier risk using Gemini API."""
    prompt = f"""
    You are a supplier risk assessment system. Analyze the details and assign a risk level ('low', 'medium', 'high').

    Supplier Details:
    - Username: {state.get('username')}
    - PAN ID: {state.get('pan_id')}
    - GST Invoice: {state.get('gst_invoice')}
    - Company Name: {state.get('company_name')}
    - Email: {state.get('email')}

    Respond ONLY in JSON:
    {{
        "risk": "low" | "medium" | "high",
        "reason": "short reason"
    }}
    """
    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = model.generate_content(prompt)
        text = response.text.strip()
        start = text.find("{")
        end = text.rfind("}") + 1
        if start != -1 and end != -1:
            parsed = json.loads(text[start:end])
            return parsed.get("risk", "unknown").lower(), parsed.get("reason", "No reason provided.")
        return "unknown", "Could not parse response."
    except Exception as e:
        return "unknown", f"Error: {str(e)}"

# =========================
# 🔹 Models
# =========================
class ChatMessage(BaseModel):
    message: str
    user_id: str

class ChatResponse(BaseModel):
    message: str

class PANRequest(BaseModel):
    pan_number: str

SANDBOX_API_KEY = os.getenv("SANDBOX_API_KEY")
if not SANDBOX_API_KEY:
    raise RuntimeError("SANDBOX_API_KEY not found in .env")

# =========================
# 🔹 PAN Verification Function
# =========================
def verify_pan_with_gemini(request: PANRequest):
    pan = request.pan_number.strip().upper()
    if len(pan) != 10:
        raise HTTPException(status_code=400, detail="PAN Number must be 10 characters")

    prompt = f"""
    You are a PAN verification system. 
    Check if the following PAN is valid according to Indian PAN rules:

    PAN: "{pan}"

    Rules:
    - Must be exactly 10 characters
    - First 5 letters, next 4 digits, last 1 letter

    Respond ONLY in JSON:
    {{
        "valid": true or false,
        "message": "Reason if invalid"
    }}
    """
    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = model.generate_content(prompt)
        text = response.text.strip()
        start = text.find("{")
        end = text.rfind("}") + 1
        if start == -1 or end == -1:
            raise HTTPException(status_code=500, detail="Gemini returned invalid response")
        data = json.loads(text[start:end])
        if data.get("valid", False):
            return {"success": True, "message": "PAN verified successfully", "pan_number": pan}
        else:
            return {"success": False, "message": data.get("message", "PAN is invalid")}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gemini PAN validation error: {str(e)}")

# =========================
# 🔹 Chatbot Endpoint with PAN-first Flow
# =========================
main_prompt = "Are you a registered supplier or want to onboard? Type 'status' or 'new'."

@app.post("/chat", response_model=ChatResponse)
async def chat(msg: ChatMessage):
    uid = msg.user_id
    message = msg.message.strip()
    state = user_states.get(uid, {"step": "start"})

    # START CONVERSATION
    if state["step"] == "start":
        if message.lower() != "hello":
            return ChatResponse(message="Please write 'hello' to start the conversation.")
        state["step"] = "pan_verification"
        user_states[uid] = state
        return ChatResponse(message="Welcome! Please enter your PAN number:")

    # PAN VERIFICATION
    if state["step"] == "pan_verification":
        try:
            pan_data = verify_pan_with_gemini(PANRequest(pan_number=message))
            if pan_data["success"]:
                state["pan_id"] = message.upper()
                state["step"] = 0  # Continue onboarding
                user_states[uid] = state
                return ChatResponse(message=f"✅ PAN verified successfully! Please enter your username:")
            else:
                return ChatResponse(message=f"❌ {pan_data['message']}\nPlease enter a valid PAN number:")
        except HTTPException as e:
            return ChatResponse(message=f"❌ PAN verification error: {e.detail}\nPlease enter a valid PAN number:")

    # ONBOARDING FLOW AFTER PAN VERIFIED
    if isinstance(state.get("step"), int):

        # Step 0 - Username
        if state["step"] == 0 and not state.get("username"):
            valid, reason = validate_input_with_gemini("username", message)
            if not valid:
                return ChatResponse(message=f"❌ Invalid username: {reason}\nPlease enter again:")
            state["username"] = message
            state["step"] = 1
            user_states[uid] = state
            return ChatResponse(message="Got it! Please enter your GST invoice number.")

        # Step 1 - GST Invoice
        elif state["step"] == 1 and not state.get("gst_invoice"):
            valid, reason = validate_input_with_gemini("GST invoice", message)
            if not valid:
                return ChatResponse(message=f"❌ Invalid GST invoice: {reason}\nPlease re-enter a valid GST invoice number:")
            state["gst_invoice"] = message
            state["step"] = 2
            user_states[uid] = state
            return ChatResponse(message="Enter your company name.")

        # Step 2 - Company Name
        elif state["step"] == 2 and not state.get("company_name"):
            valid, reason = validate_input_with_gemini("company name", message)
            if not valid:
                return ChatResponse(message=f"❌ Invalid company name: {reason}\nPlease re-enter your company name:")
            state["company_name"] = message
            state["step"] = 3
            user_states[uid] = state
            return ChatResponse(message="Finally, please enter your email address.")

        # Step 3 - Email
        elif state["step"] == 3 and not state.get("email"):
            valid, reason = validate_input_with_gemini("email", message)
            if not valid:
                return ChatResponse(message=f"❌ Invalid email: {reason}\nPlease re-enter your email address:")
            state["email"] = message

            risk_level, risk_reason = perform_risk_check(state)
            uid_number = generate_uid()

            cursor.execute(
                "INSERT INTO suppliers (username, pan_id, uid_number, gst_invoice, company_name, email, status, risk_level) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    state["username"],
                    state["pan_id"],
                    uid_number,
                    state["gst_invoice"],
                    state["company_name"],
                    state["email"],
                    "pending" if risk_level == "low" else "under review",
                    risk_level,
                ),
            )
            conn.commit()

            user_states[uid] = {"step": "start"}  # Reset conversation
            return ChatResponse(
                message=(
                    f"✅ Supplier onboarded successfully!\n"
                    f"Assigned UID: {uid_number}\n"
                    f"Risk Level: {risk_level}\n"
                    f"Reason: {risk_reason}\n"
                    f"Status: {'pending' if risk_level == 'low' else 'under review'}.\n\n"
                    f"To start a new session, please type 'hello'."
                )
            )

    # Default fallback
    user_states[uid] = {"step": "start"}
    return ChatResponse(message="Please write 'hello' to start the conversation.")
