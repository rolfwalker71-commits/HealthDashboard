from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from health_api.models import Base


async def test_migration_matches_models(engine):
    """Die Alembic-Migration muss exakt dem SQLAlchemy-Modell entsprechen."""
    async with engine.connect() as conn:
        diffs = await conn.run_sync(
            lambda c: compare_metadata(MigrationContext.configure(c, opts={"compare_type": True}), Base.metadata)
        )
    assert diffs == []
