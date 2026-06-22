from app.db import db
from app.models.schemas import RankingEntry


async def get_ranking(limit: int) -> list[RankingEntry]:
    users = await db.user.find_many(
        order={"score": "desc"},
        take=limit,
        where={"totalCount": {"gt": 0}},
    )
    out: list[RankingEntry] = []
    for i, u in enumerate(users, start=1):
        sr = u.successCount / u.totalCount if u.totalCount else 0.0
        out.append(
            RankingEntry(
                rank=i,
                userId=u.id,
                username=u.username,
                score=u.score,
                totalAmount=round(u.totalAmount, 2),
                totalCount=u.totalCount,
                successRate=round(sr, 4),
            )
        )
    return out
