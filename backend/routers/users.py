# routers/users.py
from fastapi import APIRouter, HTTPException
from models import UserCreate, UserOut, UserRegister, UserLogin, Token
from db import db, objid_to_str, to_object_id
from datetime import datetime
from passlib.context import CryptContext
from jose import jwt
import os

router = APIRouter()

# Auth config
SECRET_KEY = os.getenv("JWT_SECRET", "dev-secret-change-me")
ALGORITHM = "HS256"
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return pwd_context.verify(plain, hashed)
    except Exception:
        return False


def create_access_token(sub: str) -> str:
    payload = {"sub": sub, "iat": int(datetime.utcnow().timestamp())}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


@router.post("/", response_model=UserOut)
async def create_user(u: UserCreate):
    doc = u.dict()
    doc["created_at"] = datetime.utcnow()
    res = await db["users"].insert_one(doc)
    out = await db["users"].find_one({"_id": res.inserted_id})
    return objid_to_str(out)


@router.post("/register", response_model=Token)
async def register(u: UserRegister):
    # Enforce unique email
    try:
        existing = await db["users"].find_one({"email": u.email})
    except Exception:
        raise HTTPException(status_code=503, detail="Database unavailable. Please try again later.")
    if existing:
        raise HTTPException(400, "Email already registered")
    doc = u.dict()
    password = doc.pop("password")
    doc["password_hash"] = hash_password(password)
    doc["created_at"] = datetime.utcnow()
    try:
        res = await db["users"].insert_one(doc)
    except Exception:
        raise HTTPException(status_code=503, detail="Database unavailable. Please try again later.")
    user_id = str(res.inserted_id)
    token = create_access_token(user_id)
    return Token(access_token=token)


@router.post("/login", response_model=Token)
async def login(creds: UserLogin):
    try:
        user = await db["users"].find_one({"email": creds.email})
    except Exception:
        raise HTTPException(status_code=503, detail="Database unavailable. Please try again later.")
    if not user or not verify_password(creds.password, user.get("password_hash", "")):
        raise HTTPException(401, "Invalid email or password")
    token = create_access_token(str(user["_id"]))
    return Token(access_token=token)


@router.get("/{user_id}", response_model=UserOut)
async def get_user(user_id: str):
    oid = to_object_id(user_id)
    if not oid:
        raise HTTPException(status_code=400, detail="Invalid user_id format")
    out = await db["users"].find_one({"_id": oid})
    if not out:
        raise HTTPException(404, "User not found")
    return objid_to_str(out)


@router.post("/{user_id}/set-goal")
async def set_goal(user_id: str, monthly_budget: float = 0.0, goal_amount: float = 0.0):
    oid = to_object_id(user_id)
    if not oid:
        raise HTTPException(400, "Invalid user_id")
    updates = {"monthly_budget": monthly_budget, "goal_amount": goal_amount}
    await db["users"].update_one({"_id": oid}, {"$set": updates})
    out = await db["users"].find_one({"_id": oid})
    return objid_to_str(out)
