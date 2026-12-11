from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..security import create_token, current_user, verify_password
from ..serializers import ok, user_out

router = APIRouter(prefix="/user", tags=["user"])


class LoginIn(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email.ilike(body.username.strip())))
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Email or password is incorrect")
    token, exp = create_token(user)
    return ok({"access_token": token, "access_token_expire_at": exp, "user": user_out(user)})


@router.get("/me")
def me(user: User = Depends(current_user)):
    return ok({"user": user_out(user)})
