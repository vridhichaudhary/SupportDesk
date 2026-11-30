"""Read-only deployment check: run ``python -m src.verify_database`` from the backend."""

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Enum, create_engine, text

from src.core.config import settings
from src.core.permissions import PERMISSION_REGISTRY
from src.models import Base


class DatabaseVerificationError(Exception):
    """Contains only a static check label safe to display in deployment logs."""


def verify_database() -> list[str]:
    """Check migration/model coverage and retrieval prerequisites without reading user data."""
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    expected_heads = set(ScriptDirectory.from_config(config).get_heads())
    engine = create_engine(
        settings.DIRECT_URL or settings.DATABASE_URL,
        connect_args={"connect_timeout": 10},
    )
    checks = []
    try:
        with engine.begin() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            connection.execute(text("SET LOCAL statement_timeout = 10000"))

            def require(condition: bool, label: str) -> None:
                if not condition:
                    raise DatabaseVerificationError(label)
                checks.append(label)

            versions = set(
                connection.execute(text("SELECT version_num FROM public.alembic_version")).scalars()
            )
            require(versions == expected_heads, "Migration version matches repository head")

            columns: dict[str, set[str]] = {}
            for table, column in connection.execute(
                text(
                    "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'public'"
                )
            ):
                columns.setdefault(table, set()).add(column)
            require(
                all(
                    set(table.columns.keys()) <= columns.get(table.name, set())
                    for table in Base.metadata.tables.values()
                ),
                "All model tables and columns exist",
            )

            enums: dict[str, set[str]] = {}
            for name, value in connection.execute(
                text(
                    "SELECT t.typname, e.enumlabel FROM pg_type t "
                    "JOIN pg_namespace n ON n.oid = t.typnamespace "
                    "JOIN pg_enum e ON e.enumtypid = t.oid WHERE n.nspname = 'public'"
                )
            ):
                enums.setdefault(name, set()).add(value)
            require(
                all(
                    set(column.type.enums) <= enums.get(column.type.name, set())
                    for table in Base.metadata.tables.values()
                    for column in table.columns
                    if isinstance(column.type, Enum)
                ),
                "All model enum values exist",
            )
            require(
                connection.execute(
                    text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
                ).scalar_one(),
                "pgvector is enabled",
            )
            require(
                connection.execute(
                    text(
                        "SELECT EXISTS (SELECT 1 FROM pg_attribute "
                        "WHERE attrelid = 'public.knowledge_vectors'::regclass "
                        "AND attname = 'embedding' AND atttypmod = 768 AND NOT attisdropped)"
                    )
                ).scalar_one(),
                "Knowledge embeddings use 768 dimensions",
            )
            require(
                connection.execute(
                    text(
                        "SELECT EXISTS (SELECT 1 FROM pg_index i "
                        "JOIN pg_class c ON c.oid = i.indexrelid "
                        "JOIN pg_am a ON a.oid = c.relam "
                        "WHERE i.indrelid = 'public.knowledge_vectors'::regclass "
                        "AND c.relname = 'ix_knowledge_vectors_embedding_hnsw' "
                        "AND a.amname = 'hnsw' AND i.indisvalid AND i.indisready)"
                    )
                ).scalar_one(),
                "Knowledge HNSW index is ready",
            )
            permissions = set(
                connection.execute(text("SELECT codename FROM public.permissions")).scalars()
            )
            require(
                {permission.codename for permission in PERMISSION_REGISTRY} <= permissions,
                "Permission registry is seeded",
            )
        return checks
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        for check in verify_database():
            print(f"PASS: {check}")
    except DatabaseVerificationError as exc:
        print(f"FAIL: {exc}")
        raise SystemExit(1) from None
    except Exception as exc:
        # Driver errors can include credentials or connection URLs. Never print them.
        print(f"FAIL: Database verification could not complete ({type(exc).__name__})")
        raise SystemExit(1) from None
