from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator
from typing_extensions import Literal


MIN_AMOUNT = 0.01
MAX_AMOUNT = 1_000_000.0


class TransactionIn(BaseModel):
    idempotencyKey: str = Field(..., min_length=8, max_length=128)
    username: str = Field(..., min_length=2, max_length=64)
    amount: float = Field(..., gt=0)
    type: Literal["credit", "debit"]
    status: Literal["success", "failed"] = "success"

    @field_validator("amount")
    @classmethod
    def _bounded(cls, v: float) -> float:
        if v < MIN_AMOUNT or v > MAX_AMOUNT:
            raise ValueError(f"amount must be between {MIN_AMOUNT} and {MAX_AMOUNT}")
        return round(v, 2)

    @field_validator("username")
    @classmethod
    def _username(cls, v: str) -> str:
        v = v.strip()
        if not v.replace("_", "").replace("-", "").isalnum():
            raise ValueError("username must be alphanumeric (_ and - allowed)")
        return v


class TransactionOut(BaseModel):
    id: str
    idempotencyKey: str
    userId: str
    username: str
    amount: float
    type: str
    status: str
    createdAt: datetime
    duplicate: bool = False


class SummaryOut(BaseModel):
    userId: str
    username: str
    totalAmount: float
    totalCount: int
    successCount: int
    failedCount: int
    successRate: float
    score: float
    lastTransactionAt: Optional[datetime]


class RankingEntry(BaseModel):
    rank: int
    userId: str
    username: str
    score: float
    totalAmount: float
    totalCount: int
    successRate: float
