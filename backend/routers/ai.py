# routers/ai.py
from fastapi import APIRouter, HTTPException, UploadFile, File
from models import ChatRequest, AISuggestionRequest
from utils.ai_helpers import call_llm, transcribe_audio, synthesize_speech, fetch_user, fetch_expense, build_ai_prompt, CEREBRAS_API_URL, CEREBRAS_API_KEY, CEREBRAS_MODEL
from db import db, objid_to_str
from datetime import datetime

router = APIRouter()

@router.post("/chat")
async def chat(body: ChatRequest):
    try:
        reply = await call_llm(body.user_id, body.text, body.context_expense_id)
        return {"message": reply}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/status")
async def ai_status():
    # Do not expose secrets; only configuration state
    return {
        "provider": "cerebras",
        "configured": bool(CEREBRAS_API_URL and CEREBRAS_API_KEY),
        "api_url": CEREBRAS_API_URL,
        "model": CEREBRAS_MODEL,
    }

@router.post("/suggestion")
async def suggestion(body: AISuggestionRequest):
    try:
        user = await fetch_user(body.user_id)
        expense = await fetch_expense(body.expense_id)
        if not expense:
            raise HTTPException(status_code=404, detail="Expense not found")
        prompt = await build_ai_prompt(user, expense)
        msg = await call_llm(body.user_id, prompt, body.expense_id)
        # Store suggestion
        doc = {
            "user_id": body.user_id,
            "expense_id": body.expense_id,
            "message": msg,
            "created_at": datetime.utcnow(),
        }
        res = await db["ai_suggestions"].insert_one(doc)
        saved = await db["ai_suggestions"].find_one({"_id": res.inserted_id})
        return objid_to_str(saved)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Backwards compatibility: simple ask endpoint
@router.post("/ask")
async def ask_agent(prompt: str):
    try:
        reply = await call_llm(user_id="", text=prompt)
        return {"message": reply}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Optional: transcription and TTS endpoints for completeness
@router.post("/transcribe")
async def transcribe(file: UploadFile = File(...)):
    try:
        text = await transcribe_audio(file)
        return {"text": text}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/tts")
async def tts(text: str):
    try:
        url = await synthesize_speech(text)
        return {"audio_url": url}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
