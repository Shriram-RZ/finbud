# main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routers import expenses, ai, summary, users
from models import ExpenseCreate, UserRegister, UserLogin

app = FastAPI(title="FinBud - Backend")

# CORS for local dev
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(users.router, prefix="/users", tags=["Users"])
app.include_router(expenses.router, prefix="/expenses", tags=["Expenses"])
app.include_router(summary.router, prefix="/summary", tags=["Summary"])
app.include_router(ai.router, prefix="/ai", tags=["AI"])

# Spec-required alias routes
@app.post("/register")
async def alias_register(body: UserRegister):
    return await users.register(body)

@app.post("/login")
async def alias_login(body: UserLogin):
    return await users.login(body)

@app.post("/add-expense")
async def alias_add_expense(exp: ExpenseCreate):
    return await expenses.add_expense(exp)

@app.get("/get-expenses")
async def alias_get_expenses(user_id: str = None):
    return await expenses.list_expenses(user_id)

@app.get("/get-summary")
async def alias_get_summary(user_id: str, start: str, end: str):
    return await summary.summary_range(user_id, start, end)

@app.post("/set-goal")
async def alias_set_goal(user_id: str, monthly_budget: float = 0.0, goal_amount: float = 0.0):
    return await users.set_goal(user_id, monthly_budget, goal_amount)

@app.get("/")
async def root():
    return {"message": "FinBud backend running 🚀"}
