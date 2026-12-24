from alembic import context
from sqlalchemy import create_engine

import app.models  # noqa: F401  (registers every table on the metadata)
from app.core.config import get_settings
from app.db.base import Base

target_metadata = Base.metadata


def run() -> None:
    url = get_settings().database_url
    if context.is_offline_mode():
        context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
        return
    with create_engine(url).connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


run()
