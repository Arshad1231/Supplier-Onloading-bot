from fastapi import FastAPI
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
import requests
import uuid
from fastapi import HTTPException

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

# =========================
# 🔹 Gemini-based Validation
# =========================
def validate_input_with_gemini(field_name: str, field_value: str) -> bool:
    """
    Uses Gemini to check if the user's input for a specific field is valid.
    Gemini returns {"valid": true/false, "reason": "explanation"}.
    """
    prompt = f"""
    You are a validation system for supplier onboarding. 
    Check if the following input for '{field_name}' is valid.

    Input: "{field_value}"

    Validation rules:
    - username: should be a short, meaningful name (no symbols, min 3 characters)
    - PAN ID: 10 characters (5 letters, 4 digits, 1 letter)
    - GST invoice: 15 characters, valid GST format (2 digits, PAN, 1 letter, 1 digit/alphabet, Z, 1 check code)
    - company name: must be a proper company name (not too short, no random strings)
    - email: must be a valid email address format.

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
        else:
            return False, "Could not parse validation response."
    except Exception as e:
        return False, f"Gemini Error: {str(e)}"

# =========================
# 🔹 Gemini-based Risk Check
# =========================
def perform_risk_check(state):
    """
    Uses Gemini API to analyze supplier details and assign a risk level.
    """
    prompt = f"""
    You are a supplier risk assessment system. Analyze the following details and assign a risk level 
    ('low', 'medium', or 'high') with a short reason.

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
        else:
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

# =========================
# 🔹 Chatbot Logic
# =========================
main_prompt = (
    "Are you a registered supplier looking for your status, or would you like to onboard as a new supplier?\n"
    "Type 'status' to check your status or 'new' to start onboarding."
)

@app.post("/chat", response_model=ChatResponse)
async def chat(msg: ChatMessage):
    uid = msg.user_id
    message = msg.message.strip()
    state = user_states.get(uid, {"step": "main_menu"})

    # === MAIN MENU ===
    if state["step"] == "main_menu":
        if message.lower() == "new":
            state = {"step": 0}
            user_states[uid] = state
            return ChatResponse(message="Let's start onboarding! Please enter your username.")
        elif message.lower() == "status":
            state = {"step": "status_id"}
            user_states[uid] = state
            return ChatResponse(message="Enter your PAN ID or Email to check status.")
        else:
            return ChatResponse(message=main_prompt)

    # === NEW ONBOARDING FLOW ===
    if isinstance(state.get("step"), int):

        # Step 0 - Username
        if state["step"] == 0 and not state.get("username"):
            valid, reason = validate_input_with_gemini("username", message)
            if not valid:
                return ChatResponse(message=f"❌ Invalid username: {reason}\nPlease enter again:")
            state["username"] = message
            state["step"] = 1
            user_states[uid] = state
            return ChatResponse(message="Got it! Please enter your PAN ID.")

        # Step 1 - PAN ID
        elif state["step"] == 1 and not state.get("pan_id"):
            valid, reason = validate_input_with_gemini("PAN ID", message)
            if not valid:
                return ChatResponse(message=f"❌ Invalid PAN ID: {reason}\nPlease re-enter a valid PAN ID:")
            state["pan_id"] = message
            state["step"] = 2
            user_states[uid] = state
            return ChatResponse(message="Please enter your GST invoice number.")

        # Step 2 - GST Invoice
        elif state["step"] == 2 and not state.get("gst_invoice"):
            valid, reason = validate_input_with_gemini("GST invoice", message)
            if not valid:
                return ChatResponse(message=f"❌ Invalid GST invoice: {reason}\nPlease re-enter a valid GST invoice number:")
            state["gst_invoice"] = message
            state["step"] = 3
            user_states[uid] = state
            return ChatResponse(message="Enter your company name.")

        # Step 3 - Company Name
        elif state["step"] == 3 and not state.get("company_name"):
            valid, reason = validate_input_with_gemini("company name", message)
            if not valid:
                return ChatResponse(message=f"❌ Invalid company name: {reason}\nPlease re-enter your company name:")
            state["company_name"] = message
            state["step"] = 4
            user_states[uid] = state
            return ChatResponse(message="Finally, please enter your email address.")

        # Step 4 - Email
        elif state["step"] == 4 and not state.get("email"):
            valid, reason = validate_input_with_gemini("email", message)
            if not valid:
                return ChatResponse(message=f"❌ Invalid email: {reason}\nPlease re-enter your email address:")
            state["email"] = message

            # Risk check using Gemini
            risk_level, risk_reason = perform_risk_check(state)
            uid_number = generate_uid()

            # Insert into DB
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

            user_states[uid] = {"step": "main_menu"}
            return ChatResponse(
                message=(
                    f"✅ Supplier onboarded successfully!\n"
                    f"Assigned UID: {uid_number}\n"
                    f"Risk Level: {risk_level}\n"
                    f"Reason: {risk_reason}\n"
                    f"Status: {'pending' if risk_level == 'low' else 'under review'}.\n\n" + main_prompt
                )
            )

    # === STATUS CHECK ===
    if state["step"] == "status_id":
        search_val = message.strip().lower()
        cursor.execute(
            "SELECT username, uid_number, status, risk_level FROM suppliers WHERE lower(pan_id)=? OR lower(email)=? ORDER BY id DESC LIMIT 1",
            (search_val, search_val),
        )
        row = cursor.fetchone()
        user_states[uid] = {"step": "main_menu"}
        if row:
            name, uid_number, status, risk = row
            return ChatResponse(
                message=f"Supplier '{name}' (UID: {uid_number}) → Status: {status}, Risk: {risk}\n" + main_prompt
            )
        else:
            return ChatResponse(message="No supplier found with those details.\n" + main_prompt)

    user_states[uid] = {"step": "main_menu"}
    return ChatResponse(message=main_prompt)

# =========================
# 🔹 PAN Verification Integration (Sandbox) — API Key Only
# =========================

class PANRequest(BaseModel):
    pan_number: str

SANDBOX_BASE_URL = "https://api.sandbox.co.in"  # Base URL for Sandbox
SANDBOX_API_KEY = os.getenv("SANDBOX_API_KEY")  # Add to your .env file
if not SANDBOX_API_KEY:
    raise RuntimeError("SANDBOX_API_KEY not found in .env")

# =========================
# 🔹 Verify PAN Endpoint
# =========================
@app.post("/verify-pan")
def verify_pan_with_gemini(request: PANRequest):
    pan = request.pan_number.strip().upper()

    # Step 1: PAN format check before Gemini call
    if len(pan) != 10:
        raise HTTPException(status_code=400, detail="PAN Number must be 10 characters")

    # Step 2: Ask Gemini to validate PAN
    prompt = f"""
    You are a PAN verification system. 
    Check if the following PAN is valid according to Indian PAN rules:

    PAN: "{pan}"

    Rules:
    - Must be exactly 10 characters
    - First 5 characters letters (A-Z)
    - Next 4 characters digits (0-9)
    - Last character a letter (A-Z)

    Respond ONLY in JSON:
    {{
        "valid": true or false,
        "message": "Short reason or error message if invalid"
    }}
    """

    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = model.generate_content(prompt)
        text = response.text.strip()

        # Parse JSON from Gemini
        start = text.find("{")
        end = text.rfind("}") + 1
        if start == -1 or end == -1:
            raise HTTPException(status_code=500, detail="Gemini returned invalid response")

        data = json.loads(text[start:end])

        if data.get("valid", False):
            return {
                "success": True,
                "message": "PAN verified successfully",
                "pan_number": pan
            }
        else:
            return {
                "success": False,
                "message": data.get("message", "PAN is invalid")
            }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gemini PAN validation error: {str(e)}")