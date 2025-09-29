# models.py
from pydantic import BaseModel, Field, EmailStr
from typing import Optional, List
from datetime import datetime

class UserCreate(BaseModel):
    name: str
    email: EmailStr
    monthly_budget: Optional[float] = 0.0
    goal_amount: Optional[float] = 0.0

class UserRegister(UserCreate):
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

class UserOut(UserCreate):
    id: str
    created_at: datetime

class ExpenseCreate(BaseModel):
    user_id: str
    amount: float
    category: str
    description: Optional[str] = None
    date: Optional[datetime] = None

class ExpenseOut(ExpenseCreate):
    id: str
    date: datetime

class AISuggestionOut(BaseModel):
    id: str
    user_id: str
    expense_id: Optional[str] = None
    message: str
    created_at: datetime

class ChatRequest(BaseModel):
    user_id: str
    text: str
    context_expense_id: Optional[str] = None

class AISuggestionRequest(BaseModel):
    user_id: str
    expense_id: str
