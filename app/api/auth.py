from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.auth import require_operator, verify_password

auth_router = APIRouter(prefix="/api")


class LoginRequest(BaseModel):
    password: str


@auth_router.post("/login")
def login(payload: LoginRequest, request: Request) -> dict[str, bool]:
    stored = request.app.state.config.operator_password_hash
    if not verify_password(payload.password, stored):
        raise HTTPException(status_code=401, detail="Неверный пароль")
    request.session["operator"] = True
    return {"operator": True}


@auth_router.post("/logout")
def logout(request: Request) -> dict[str, bool]:
    request.session.clear()
    return {"operator": False}


@auth_router.get("/me")
def me(_: None = Depends(require_operator)) -> dict[str, bool]:
    return {"operator": True}
