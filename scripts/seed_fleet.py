import asyncio
from app.db.session import AsyncSessionLocal
from app.models import Fleet, Vessel, FleetAssignment, User


async def seed_fleet_and_vessels():
    async with AsyncSessionLocal() as session:
        # Ensure the demo user exists (used for assignments)
        result = await session.execute(
            "SELECT id FROM users WHERE email = :email",
            {"email": "demo_user@example.com"},
        )
        user_row = result.first()
        if not user_row:
            raise RuntimeError("Demo user not found – run create_user script first.")
        user_id = user_row[0]

        # 1️⃣ Create a test fleet (optional – not directly linked to vessels)
        fleet = Fleet(name="Test Fleet")
        session.add(fleet)
        await session.flush()  # obtain fleet.id if needed later

        # 2️⃣ Create mock vessels (no fleet_id column)
        vessels = [
            Vessel(
                mmsi="123456789",
                length=150.0,
                vessel_type=70,
                lat=4.5,
                lon=6.2,
                heading=90,
                speed=12.5,
            ),
            Vessel(
                mmsi="987654321",
                length=120.0,
                vessel_type=70,
                lat=4.52,
                lon=6.18,
                heading=270,
                speed=8.0,
            ),
            Vessel(
                mmsi="219000010",
                length=110.0,
                vessel_type=70,
                lat=6.3,
                lon=3.6,
                heading=45,
                speed=5.0,
            ),
        ]
        session.add_all(vessels)
        await session.flush()  # ensure vessels are persisted

        # 3️⃣ Create FleetAssignment entries linking demo user to each vessel
        assignments = [
            FleetAssignment(user_id=user_id, mmsi=v.mmsi) for v in vessels
        ]
        session.add_all(assignments)

        await session.commit()
        print("🚢 Seeded Test Fleet, vessels, and assignments.")


if __name__ == "__main__":
    asyncio.run(seed_fleet_and_vessels())
