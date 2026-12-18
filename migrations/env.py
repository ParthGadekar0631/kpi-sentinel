from alembic import context

from kpi_intelligence.db import connect

with connect("postgres").begin() as c:
    c.exec_driver_sql("select pg_advisory_xact_lock(70231)")
    context.configure(connection=c)
    with context.begin_transaction():
        context.run_migrations()
