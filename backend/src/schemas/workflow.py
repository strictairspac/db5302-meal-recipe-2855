from typing import Any

from pydantic import BaseModel, Field


class LoginForm(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=128)


class CaseForm(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    payload: dict[str, Any]


class ReviewForm(BaseModel):
    note: str = Field(min_length=1, max_length=500)


class CheckoutForm(BaseModel):
    # 可选：指定领稿基线版号；缺省或 0 表示最新已入库版本。
    version: int = Field(default=0, ge=0)


class SubmitForm(BaseModel):
    client_token: str = Field(min_length=1, max_length=64)
    base_version: int = Field(ge=1)
    payload: dict[str, Any]
    message: str = Field(default='', max_length=200)
