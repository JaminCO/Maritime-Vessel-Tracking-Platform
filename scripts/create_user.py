import asyncio
from app.db.session import AsyncSessionLocal
from app.services import user_service

async def create_test_user():
    async with AsyncSessionLocal() as db:
        email = "demo_user@example.com"
        password = "DemoPass!2026"
        role = "user"
        # The service handles password hashing and duplicate checks
        await user_service.create_user(db, email, password, role)
        await db.commit()
        print(f"✅ Created user {email}")

if __name__ == "__main__":
    asyncio.run(create_test_user())
