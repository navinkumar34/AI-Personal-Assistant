"""Initialize the database."""
import asyncio
from app.core.database import init_db, AsyncSessionLocal
from app.core.models import User
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def create_test_user():
    """Create a test user for development."""
    async with AsyncSessionLocal() as session:
        # Check if test user exists
        from sqlalchemy import select
        result = await session.execute(
            select(User).where(User.email == "test@example.com")
        )
        existing_user = result.scalar_one_or_none()
        
        if not existing_user:
            user = User(
                email="test@example.com",
                name="Test User"
            )
            session.add(user)
            await session.commit()
            logger.info("✅ Test user created: test@example.com")
        else:
            logger.info("Test user already exists")


async def main():
    """Main initialization function."""
    logger.info("Starting database initialization...")
    
    # Create tables
    await init_db()
    
    # Create test user
    await create_test_user()
    
    logger.info("✅ Database initialization complete!")


if __name__ == "__main__":
    asyncio.run(main())
