from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ConfigDict, field_validator
import re
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User
from ..security import hash_password, verify_password, create_access_token, get_current_user

router = APIRouter(prefix='/api/auth', tags=['authentication'])
class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=255)
    @field_validator("email")
    @classmethod
    def valid_email(cls, value):
        value = value.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value): raise ValueError("Enter a valid email address.")
        return value
    organization: str = Field(min_length=2, max_length=180)
    password: str = Field(min_length=10, max_length=128)
class LoginIn(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    @field_validator("email")
    @classmethod
    def valid_email(cls, value):
        value = value.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value): raise ValueError("Enter a valid email address.")
        return value
    password: str = Field(min_length=1, max_length=128)
class UserOut(BaseModel):
    id: int; full_name: str; email: str; organization: str
    model_config = ConfigDict(from_attributes=True)
def auth_response(user):
    return {'access_token': create_access_token(user.id), 'token_type':'bearer', 'user':UserOut.model_validate(user).model_dump()}
@router.post('/register')
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    if db.query(User).filter(User.email == email).first(): raise HTTPException(409, 'An account with this email already exists.')
    user = User(full_name=payload.full_name.strip(), email=email, organization=payload.organization.strip(), password_hash=hash_password(payload.password))
    db.add(user); db.commit(); db.refresh(user)
    return auth_response(user)
@router.post('/login')
def login(payload: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if not user or not verify_password(payload.password, user.password_hash): raise HTTPException(401, 'Email or password is incorrect.')
    return auth_response(user)
@router.get('/me', response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
