from contextlib import asynccontextmanager

from prisma import Prisma


db = Prisma(auto_register=True)


@asynccontextmanager
async def lifespan(_app):
    await db.connect()
    try:
        yield
    finally:
        await db.disconnect()
