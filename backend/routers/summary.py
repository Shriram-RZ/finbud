# routers/summary.py
from fastapi import APIRouter
from db import db
from datetime import datetime
from bson import ObjectId
from fastapi.params import Query
from utils.ai_helpers import build_summary_text

router = APIRouter()

@router.get("/range")
async def summary_range(user_id: str, start: str, end: str):
    # start/end ISO date strings
    s = datetime.fromisoformat(start)
    e = datetime.fromisoformat(end)
    cursor = db["expenses"].find({
        "user_id": user_id,
        "date": {"$gte": s, "$lte": e}
    })
    total = 0.0
    cat_totals = {}
    items = []
    async for d in cursor:
        amount = float(d.get("amount", 0))
        total += amount
        cat = d.get("category", "Other")
        cat_totals[cat] = cat_totals.get(cat, 0) + amount
        items.append({"id": str(d["_id"]), "category": cat, "amount": amount, "date": d["date"]})
    summary_text = await build_summary_text(user_id, start, end, total, cat_totals)
    return {"total": total, "by_category": cat_totals, "items": items, "summary_text": summary_text}
