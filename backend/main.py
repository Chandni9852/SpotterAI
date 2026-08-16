"""
SpotterAI / GymMatch AI backend
--------------------------------
Minimal FastAPI backend. No database - just JSON files on disk.
This is intentionally simple: it's a demo/student project, not production.
"""

import json
import os
import secrets
import uuid
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from openai import OpenAI
from pydantic import BaseModel

load_dotenv()

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

DATA_DIR = Path(__file__).parent / "data"
USERS_FILE = DATA_DIR / "users.json"
PROFILES_FILE = DATA_DIR / "profiles.json"
CANDIDATES_FILE = DATA_DIR / "candidates.json"

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

app = FastAPI(title="SpotterAI Backend")

# Allow the static frontend (opened via file://, live-server, or a deployed
# static host) to call this API. Tighten allow_origins to your real frontend
# URL when you deploy.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Tiny JSON "database" helpers
# ---------------------------------------------------------------------------

def _read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    with open(path, "r") as f:
        return json.load(f)


def _write_json(path: Path, data: dict) -> None:
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def get_users() -> dict:
    return _read_json(USERS_FILE)


def save_users(data: dict) -> None:
    _write_json(USERS_FILE, data)


def get_profiles() -> dict:
    return _read_json(PROFILES_FILE)


def save_profiles(data: dict) -> None:
    _write_json(PROFILES_FILE, data)


def get_candidates() -> list:
    if not CANDIDATES_FILE.exists():
        return []
    with open(CANDIDATES_FILE, "r") as f:
        return json.load(f)


def get_current_user_id(authorization: Optional[str]) -> str:
    """Very small bearer-token auth. Token = 'Bearer <token>'."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    token = authorization.split(" ", 1)[1]
    users = get_users()
    for email, record in users.items():
        if record.get("token") == token:
            return record["user_id"]
    raise HTTPException(status_code=401, detail="Invalid or expired token")


# ---------------------------------------------------------------------------
# Request/response models
# ---------------------------------------------------------------------------

class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str
    age: Optional[int] = None
    gender: Optional[str] = None
    city: Optional[str] = None
    height_cm: Optional[int] = None
    weight_kg: Optional[int] = None
    goal: Optional[str] = None
    experience: Optional[str] = None
    preferred_time: Optional[str] = None
    workout_types: Optional[List[str]] = []
    gym_name: Optional[str] = None
    age_pref_max: Optional[int] = 35
    distance_max: Optional[int] = 10
    match_on: Optional[dict] = {}


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    city: Optional[str] = None
    height_cm: Optional[int] = None
    weight_kg: Optional[int] = None
    goal: Optional[str] = None
    experience: Optional[str] = None
    preferred_time: Optional[str] = None
    workout_types: Optional[List[str]] = None
    gym_name: Optional[str] = None
    age_pref_max: Optional[int] = None
    distance_max: Optional[int] = None
    match_on: Optional[dict] = None


class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str


class ChatRequest(BaseModel):
    message: str
    history: Optional[List[ChatMessage]] = []


# ---------------------------------------------------------------------------
# Auth endpoints
# ---------------------------------------------------------------------------

@app.post("/api/register")
def register(req: RegisterRequest):
    users = get_users()
    if req.email in users:
        raise HTTPException(status_code=400, detail="An account with this email already exists")

    user_id = f"u_{uuid.uuid4().hex[:10]}"
    token = secrets.token_hex(16)

    # NOTE: password is stored in plain text here for demo simplicity only.
    # In a real app this must be hashed (e.g. bcrypt) before storage.
    users[req.email] = {
        "user_id": user_id,
        "password": req.password,
        "token": token,
    }
    save_users(users)

    profiles = get_profiles()
    profiles[user_id] = {
        "name": req.name,
        "email": req.email,
        "age": req.age,
        "gender": req.gender,
        "city": req.city,
        "height_cm": req.height_cm,
        "weight_kg": req.weight_kg,
        "goal": req.goal,
        "experience": req.experience,
        "preferred_time": req.preferred_time,
        "workout_types": req.workout_types or [],
        "gym_name": req.gym_name,
        "age_pref_max": req.age_pref_max,
        "distance_max": req.distance_max,
        "match_on": req.match_on or {},
    }
    save_profiles(profiles)

    return {"token": token, "user_id": user_id, "name": req.name}


@app.post("/api/login")
def login(req: LoginRequest):
    users = get_users()
    record = users.get(req.email)
    if not record or record["password"] != req.password:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    # Rotate token on each login (cheap "session" refresh)
    token = secrets.token_hex(16)
    record["token"] = token
    save_users(users)

    profiles = get_profiles()
    profile = profiles.get(record["user_id"], {})
    return {"token": token, "user_id": record["user_id"], "name": profile.get("name", "")}


# ---------------------------------------------------------------------------
# Profile endpoints
# ---------------------------------------------------------------------------

@app.get("/api/profile")
def get_profile(authorization: Optional[str] = Header(None)):
    user_id = get_current_user_id(authorization)
    profiles = get_profiles()
    profile = profiles.get(user_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    return profile


@app.post("/api/profile")
def update_profile(req: ProfileUpdateRequest, authorization: Optional[str] = Header(None)):
    user_id = get_current_user_id(authorization)
    profiles = get_profiles()
    profile = profiles.get(user_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")

    updates = {k: v for k, v in req.dict().items() if v is not None}
    profile.update(updates)
    profiles[user_id] = profile
    save_profiles(profiles)
    return profile


# ---------------------------------------------------------------------------
# AI: Match
# ---------------------------------------------------------------------------

def call_openai_json(system_prompt: str, user_prompt: str) -> dict:
    if client is None:
        raise HTTPException(
            status_code=500,
            detail="AI is not configured. Set OPENAI_API_KEY in your .env file.",
        )
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.4,
        )
        content = response.choices[0].message.content
        return json.loads(content)
    except json.JSONDecodeError:
        raise HTTPException(status_code=502, detail="AI returned an unparseable response")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI request failed: {e}")


@app.get("/api/match")
def get_matches(authorization: Optional[str] = Header(None)):
    user_id = get_current_user_id(authorization)
    profiles = get_profiles()
    profile = profiles.get(user_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")

    candidates = get_candidates()

    system_prompt = (
        "You are the matching engine for a fitness workout-buddy app called GymMatch AI. "
        "You will be given one user's profile and a list of candidate workout partners. "
        "Score each candidate from 0-100 on how compatible they are with the user, based on "
        "shared fitness goals, experience level, preferred workout time, workout types, and gym. "
        "Respond ONLY with a JSON object of the form: "
        '{"matches": [{"id": "<candidate id>", "score": <0-100 integer>, '
        '"reason": "<one short, specific sentence about why they match>"}]}. '
        "Include every candidate id exactly once, sorted with the highest score first."
    )
    user_prompt = json.dumps({"user_profile": profile, "candidates": candidates})

    result = call_openai_json(system_prompt, user_prompt)
    matches = result.get("matches", [])

    candidates_by_id = {c["id"]: c for c in candidates}
    enriched = []
    for m in matches:
        c = candidates_by_id.get(m.get("id"))
        if not c:
            continue
        enriched.append({**c, "score": m.get("score", 0), "reason": m.get("reason", "")})

    enriched.sort(key=lambda x: x.get("score", 0), reverse=True)
    return {"matches": enriched}


# ---------------------------------------------------------------------------
# AI: Chat
# ---------------------------------------------------------------------------

@app.post("/api/chat")
def chat(req: ChatRequest, authorization: Optional[str] = Header(None)):
    user_id = get_current_user_id(authorization)
    profiles = get_profiles()
    profile = profiles.get(user_id, {})

    if client is None:
        raise HTTPException(
            status_code=500,
            detail="AI is not configured. Set OPENAI_API_KEY in your .env file.",
        )

    system_prompt = (
        "You are the in-app AI assistant for GymMatch AI, a workout-buddy matching app. "
        f"You are chatting with {profile.get('name', 'a user')}, whose fitness goal is "
        f"{profile.get('goal', 'not specified')} and experience level is "
        f"{profile.get('experience', 'not specified')}. "
        "Help them with workout suggestions, scheduling ideas, and motivation. "
        "Keep replies short, friendly, and practical (2-4 sentences)."
    )

    messages = [{"role": "system", "content": system_prompt}]
    for m in req.history or []:
        messages.append({"role": m.role, "content": m.content})
    messages.append({"role": "user", "content": req.message})

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            temperature=0.7,
        )
        reply = response.choices[0].message.content
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI request failed: {e}")

    return {"reply": reply}


@app.get("/")
def root():
    return {"status": "SpotterAI backend running"}
