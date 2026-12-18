import os
import re
from pathlib import Path

from alembic import op

revision = "001"
down_revision = None


def upgrade():
    sql = (
        Path("docs/schema.sql").read_text(encoding="utf8").split("BEGIN;", 1)[1].split("COMMIT;")[0]
    )
    op.get_bind().exec_driver_sql(sql)
    for role, key in [("analyst", "APP_SECRET"), ("reporter", "BI_SECRET")]:
        password = os.environ[key]
        assert re.fullmatch("[0-9a-f]{48}", password)
        op.get_bind().exec_driver_sql(
            f"DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='{role}') THEN CREATE ROLE {role} LOGIN PASSWORD '{password}'; END IF; END $$"
        )
    op.execute("GRANT SELECT ON v_current_kpi,v_anomaly_register TO reporter")
    op.execute("GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA public TO analyst")
    op.execute("REVOKE ALL ON alembic_version FROM analyst")
    op.execute("GRANT UPDATE (is_current) ON kpi_observation TO analyst")
    op.execute("GRANT UPDATE (is_active) ON detection_rule TO analyst")
    op.execute("GRANT UPDATE (status) ON anomaly_event TO analyst")
    op.execute("GRANT UPDATE ON ingestion_run,alert_delivery TO analyst")
    op.execute("GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO analyst")
