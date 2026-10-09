from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from health_api.models import Base


def _only_our_tables(obj, name, type_, reflected, compare_to) -> bool:
    """Das PostGIS-Image bringt eigene Tabellen mit (tiger, topology, ...); die gehören nicht zu uns."""
    if type_ == "table":
        return name in Base.metadata.tables
    table = getattr(obj, "table", None)
    return table is None or table.name in Base.metadata.tables


async def test_migration_matches_models(engine):
    """Die Alembic-Migration muss exakt dem SQLAlchemy-Modell entsprechen."""
    opts = {"compare_type": True, "include_object": _only_our_tables}
    async with engine.connect() as conn:
        diffs = await conn.run_sync(
            lambda c: compare_metadata(MigrationContext.configure(c, opts=opts), Base.metadata)
        )
    assert diffs == []
