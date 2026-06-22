from fastapi import APIRouter, Query

from app.models.schemas import RankingEntry
from app.services.ranking_service import get_ranking

router = APIRouter()


@router.get("/ranking", response_model=list[RankingEntry])
async def get_ranking_endpoint(
    limit: int = Query(10, ge=1, le=100),
):
    return await get_ranking(limit)
