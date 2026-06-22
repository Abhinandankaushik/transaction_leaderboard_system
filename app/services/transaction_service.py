import math
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from prisma.errors import UniqueViolationError

from app.db import db
from app.models.schemas import TransactionIn, TransactionOut

MAX_TXN_PER_MINUTE = 30
SCORE_AMOUNT_CAP = 10_000.0
PRIOR_TXNS = 5
PRIOR_SUCCESS_RATE = 0.8


def compute_score(
    total_amount_capped: float,
    total_count: int,
    success_count: int,
    failed_count: int,
    last_at: datetime | None,
) -> float:
    volume = math.log1p(total_amount_capped)
    activity = math.log1p(success_count)
    smoothed = (success_count + PRIOR_SUCCESS_RATE * PRIOR_TXNS) / (
        max(total_count, 0) + PRIOR_TXNS
    )

    if last_at is None:
        recency = 0.0
    else:
        now = datetime.now(timezone.utc)
        if last_at.tzinfo is None:
            last_at = last_at.replace(tzinfo=timezone.utc)
        days = max((now - last_at).total_seconds() / 86400.0, 0.0)
        recency = math.pow(0.5, days / 7.0)

    raw = (volume + activity) * smoothed * recency - 0.5 * failed_count
    return round(max(raw, 0.0), 4)


async def create_transaction(payload: TransactionIn) -> TransactionOut:
    existing = await db.transaction.find_unique(
        where={"idempotencyKey": payload.idempotencyKey},
        include={"user": True},
    )
    if existing:
        return TransactionOut(
            id=existing.id,
            idempotencyKey=existing.idempotencyKey,
            userId=existing.userId,
            username=existing.user.username if existing.user else "",
            amount=existing.amount,
            type=existing.type,
            status=existing.status,
            createdAt=existing.createdAt,
            duplicate=True,
        )

    try:
        async with db.tx() as tx:
            user = await tx.user.upsert(
                where={"username": payload.username},
                data={"create": {"username": payload.username}, "update": {}},
            )

            window_start = datetime.now(timezone.utc) - timedelta(minutes=1)
            recent = await tx.transaction.count(
                where={"userId": user.id, "createdAt": {"gte": window_start}}
            )
            if recent >= MAX_TXN_PER_MINUTE:
                raise HTTPException(429, "Rate limit exceeded for user")

            txn = await tx.transaction.create(
                data={
                    "idempotencyKey": payload.idempotencyKey,
                    "userId": user.id,
                    "amount": payload.amount,
                    "type": payload.type,
                    "status": payload.status,
                }
            )

            is_success = payload.status == "success"
            new_total_amount = user.totalAmount + (payload.amount if is_success else 0.0)
            new_total_count = user.totalCount + 1
            new_success = user.successCount + (1 if is_success else 0)
            new_failed = user.failedCount + (0 if is_success else 1)
            last_at = txn.createdAt
            capped_amount = min(new_total_amount, SCORE_AMOUNT_CAP * max(new_success, 1))
            new_score = compute_score(
                total_amount_capped=capped_amount,
                total_count=new_total_count,
                success_count=new_success,
                failed_count=new_failed,
                last_at=last_at,
            )

            await tx.user.update(
                where={"id": user.id},
                data={
                    "totalAmount": new_total_amount,
                    "totalCount": new_total_count,
                    "successCount": new_success,
                    "failedCount": new_failed,
                    "lastTransactionAt": last_at,
                    "score": new_score,
                },
            )

        return TransactionOut(
            id=txn.id,
            idempotencyKey=txn.idempotencyKey,
            userId=user.id,
            username=user.username,
            amount=txn.amount,
            type=txn.type,
            status=txn.status,
            createdAt=txn.createdAt,
            duplicate=False,
        )
    except UniqueViolationError:
        existing = await db.transaction.find_unique(
            where={"idempotencyKey": payload.idempotencyKey},
            include={"user": True},
        )
        if not existing:
            raise HTTPException(409, "Duplicate request, but no record found")
        return TransactionOut(
            id=existing.id,
            idempotencyKey=existing.idempotencyKey,
            userId=existing.userId,
            username=existing.user.username if existing.user else "",
            amount=existing.amount,
            type=existing.type,
            status=existing.status,
            createdAt=existing.createdAt,
            duplicate=True,
        )
