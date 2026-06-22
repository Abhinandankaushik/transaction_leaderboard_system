from fastapi import APIRouter, Path

from app.models.schemas import SummaryOut
from app.services.summary_service import get_summary

router = APIRouter()


@router.get("/summary/{user_id}", response_model=SummaryOut)
async def get_summary_endpoint(user_id: str = Path(..., min_length=1)):
    return await get_summary(user_id)
