from fastapi import HTTPException

from app.db import db
from app.models.schemas import SummaryOut


async def get_summary(user_id: str) -> SummaryOut:
    user = await db.user.find_unique(where={"id": user_id})
    if not user:
        user = await db.user.find_unique(where={"username": user_id})
    if not user:
        raise HTTPException(404, "User not found")

    success_rate = user.successCount / user.totalCount if user.totalCount else 0.0
    return SummaryOut(
        userId=user.id,
        username=user.username,
        totalAmount=round(user.totalAmount, 2),
        totalCount=user.totalCount,
        successCount=user.successCount,
        failedCount=user.failedCount,
        successRate=round(success_rate, 4),
        score=user.score,
        lastTransactionAt=user.lastTransactionAt,
    )
