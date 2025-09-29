# routers/expenses.py
from fastapi import APIRouter, HTTPException
from models import ExpenseCreate, ExpenseOut
from db import db, objid_to_str, to_object_id
from datetime import datetime
from utils.ai_helpers import generate_proactive_alert

router = APIRouter()

@router.post("/", response_model=ExpenseOut)
async def add_expense(exp: ExpenseCreate):
    doc = exp.dict()
    doc["date"] = doc.get("date") or datetime.utcnow()
    res = await db["expenses"].insert_one(doc)
    inserted = await db["expenses"].find_one({"_id": res.inserted_id})
    # run proactive alert logic
    alert_msg = await generate_proactive_alert(inserted)
    # store suggestion if exists
    if alert_msg and inserted:
        suggestion_doc = {
            "user_id": inserted.get("user_id"),
            "expense_id": str(inserted.get("_id")),
            "message": alert_msg,
            "created_at": datetime.utcnow()
        }
        await db["ai_suggestions"].insert_one(suggestion_doc)
    return objid_to_str(inserted)

@router.get("/")
async def list_expenses(user_id: str = None):
    q = {}
    if user_id:
        q["user_id"] = user_id
    cursor = db["expenses"].find(q).sort("date", -1)
    out = []
    async for d in cursor:
        out.append(objid_to_str(d))
    return out

@router.delete("/{expense_id}")
async def delete_expense(expense_id: str):
    oid = to_object_id(expense_id)
    if not oid:
        raise HTTPException(status_code=400, detail="Invalid expense_id format")
    res = await db["expenses"].delete_one({"_id": oid})
    if res.deleted_count == 0:
        raise HTTPException(404, "Expense not found")
    return {"status": "deleted"}
