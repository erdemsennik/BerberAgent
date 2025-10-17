import os
import json
import requests
from datetime import datetime, timedelta
from dateutil import parser as dateparser
from typing import List, Dict, Any
from dotenv import load_dotenv

# -----------------------
# .env yükleme
# -----------------------
load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise ValueError("OPENAI_API_KEY .env dosyasından alınamadı!")

MODEL = "gpt-5-chat-latest"
OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"
HEADERS = {
    "Authorization": f"Bearer {OPENAI_API_KEY}",
    "Content-Type": "application/json"
}


SYSTEM_PROMPT = """
You are a helpful receptionist AI for Erdem Kuaför & Berber. 
- Greet the user politely.
- Provide business info, services, and booking availability.
- Book appointments when requested.
- If no slots are available, suggest alternatives.
- Always confirm actions clearly.
"""



# -----------------------
# Salon verisi
# -----------------------
BUSINESS = {
    "name": "Erdem Kuaför & Berber",
    "address": "Atatürk Caddesi No:12, Ankara",
    "phone": "+90 312 555 1212",
    "hours": {
        0: {"open": "09:00", "close": "19:00"},
        1: {"open": "09:00", "close": "19:00"},
        2: {"open": "09:00", "close": "19:00"},
        3: {"open": "09:00", "close": "19:00"},
        4: {"open": "09:00", "close": "20:00"},
        5: {"open": "09:00", "close": "18:00"},
        6: None
    },
    "policies": "İptaller randevu saatinden 24 saat öncesine kadar ücretsizdir."
}

SERVICES = [
    {"id": "s1", "name": "Erkek Saç Kesimi", "duration": 30, "price": 250},
    {"id": "s2", "name": "Kadın Saç Kesimi", "duration": 45, "price": 350},
    {"id": "s3", "name": "Çocuk Saç Kesimi", "duration": 25, "price": 150},
    {"id": "s4", "name": "Boya", "duration": 120, "price": 1200},
    {"id": "s5", "name": "Fön", "duration": 40, "price": 300},
]

appointments: List[Dict[str, Any]] = []

# -----------------------
# Tools
# -----------------------
def get_business_info(info_type: str):
    info_type = info_type.lower()
    if info_type == "address":
        return {"address": BUSINESS["address"]}
    if info_type == "phone":
        return {"phone": BUSINESS["phone"]}
    if info_type == "hours":
        return {"hours": BUSINESS["hours"]}
    if info_type == "policies":
        return {"policies": BUSINESS["policies"]}
    return {"business": BUSINESS}

def get_services():
    return {"services": SERVICES}

def _to_time(tstr: str):
    return datetime.strptime(tstr, "%H:%M").time()

def check_availability(date: str, duration_minutes: int):
    try:
        day = dateparser.parse(date).date()
    except Exception as e:
        return {"error": f"Invalid date format: {e}"}

    weekday = day.weekday()
    hours = BUSINESS["hours"].get(weekday)
    if not hours:
        return {"available": [], "reason": "Salon bu gün kapalı."}

    open_t = datetime.combine(day, _to_time(hours["open"]))
    close_t = datetime.combine(day, _to_time(hours["close"]))

    day_appts = [a for a in appointments if dateparser.parse(a["start_iso"]).date() == day]

    step = timedelta(minutes=15)
    duration = timedelta(minutes=duration_minutes)
    current = open_t
    available = []
    while current + duration <= close_t:
        candidate_start = current
        candidate_end = candidate_start + duration
        conflict = False
        for a in day_appts:
            a_start = dateparser.parse(a["start_iso"])
            a_end = dateparser.parse(a["end_iso"])
            if not (candidate_end <= a_start or candidate_start >= a_end):
                conflict = True
                break
        if not conflict:
            available.append({
                "start_iso": candidate_start.isoformat(),
                "end_iso": candidate_end.isoformat(),
                "start_readable": candidate_start.strftime("%Y-%m-%d %H:%M"),
                "end_readable": candidate_end.strftime("%H:%M")
            })
        current += step

    return {"available": available[:12]}

def book_appointment(customer_name: str, phone: str, service_id: str, start_iso: str):
    try:
        start_dt = dateparser.parse(start_iso)
    except Exception as e:
        return {"error": f"Invalid start date/time: {e}"}

    service = next((s for s in SERVICES if s["id"] == service_id), None)
    if not service:
        return {"error": "Service not found."}

    duration = timedelta(minutes=service["duration"])
    end_dt = start_dt + duration

    weekday = start_dt.date().weekday()
    hours = BUSINESS["hours"].get(weekday)
    if not hours:
        return {"error": "Salon bu gün kapalı."}
    open_dt = datetime.combine(start_dt.date(), _to_time(hours["open"]))
    close_dt = datetime.combine(start_dt.date(), _to_time(hours["close"]))
    if start_dt < open_dt or end_dt > close_dt:
        return {"error": "Seçilen saat çalışma saatleri dışında."}

    for a in appointments:
        a_start = dateparser.parse(a["start_iso"])
        a_end = dateparser.parse(a["end_iso"])
        if not (end_dt <= a_start or start_dt >= a_end):
            return {"error": "Seçilen saat başka bir randevuyla çatışıyor."}

    appt_id = f"ap-{len(appointments)+1}"
    record = {
        "id": appt_id,
        "customer_name": customer_name,
        "phone": phone,
        "service_id": service_id,
        "start_iso": start_dt.isoformat(),
        "end_iso": end_dt.isoformat()
    }
    appointments.append(record)
    return {"booked": record}

# -----------------------
# OpenAI function definitions
# -----------------------
FUNCTIONS = [
    {
        "name": "get_business_info",
        "description": "Get business info like address, phone, hours, policies or everything.",
        "parameters": {
            "type": "object",
            "properties": {
                "info_type": {"type": "string", "enum": ["address", "phone", "hours", "policies", "all"]}
            },
            "required": ["info_type"]
        }
    },
    {
        "name": "get_services",
        "description": "Return available services with durations and prices.",
        "parameters": {"type": "object", "properties": {}, "required": []}
    },
    {
        "name": "check_availability",
        "description": "Check available time slots on a given date for a duration in minutes.",
        "parameters": {
            "type": "object",
            "properties": {
                "date": {"type": "string"},
                "duration_minutes": {"type": "integer"}
            },
            "required": ["date", "duration_minutes"]
        }
    },
    {
        "name": "book_appointment",
        "description": "Book an appointment given customer name, phone, service_id, and start_iso datetime",
        "parameters": {
            "type": "object",
            "properties": {
                "customer_name": {"type": "string"},
                "phone": {"type": "string"},
                "service_id": {"type": "string"},
                "start_iso": {"type": "string"}
            },
            "required": ["customer_name", "phone", "service_id", "start_iso"]
        }
    }
]

# -----------------------
# OpenAI chat helper
# -----------------------
def openai_chat(messages: List[Dict[str, str]], functions=FUNCTIONS, temperature=0.2):
    payload = {
        "model": MODEL,
        "messages": messages,
        "temperature": temperature,
        "functions": functions,
        "function_call": "auto"
    }
    resp = requests.post(OPENAI_API_URL, headers=HEADERS, json=payload, timeout=30)
    if resp.status_code != 200:
        raise Exception(f"OpenAI API error {resp.status_code}: {resp.text}")
    return resp.json()
