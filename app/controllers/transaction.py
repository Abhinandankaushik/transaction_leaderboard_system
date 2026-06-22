from fastapi import APIRouter

from app.models.schemas import TransactionIn, TransactionOut
from app.services.transaction_service import create_transaction

router = APIRouter()


@router.post("/transaction", response_model=TransactionOut, status_code=201)
async def create_transaction_endpoint(payload: TransactionIn):
    return await create_transaction(payload)
