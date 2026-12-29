"""Tutor monetary reservation, harness event metadata and LangGraph checkpoints."""
import asyncio
import os
from pathlib import Path
from alembic import op
from sqlalchemy.engine import make_url

revision = "0006_tutor_runtime"
down_revision = "0005_essay_grade"
branch_labels = None
depends_on = None

def upgrade():
    conn=op.get_bind().connection.driver_connection
    with conn.cursor() as cursor:
        for name in ("reserve_llm_usage.sql","harness_review.sql"):
            cursor.execute(Path(__file__).with_name(name).read_text(encoding="utf-8"))
    # The checkpointer manages its own transactional migration ledger.
    from app.ai.engine.workflow import setup_postgres
    dsn=make_url(os.environ["DATABASE_URL"]).set(drivername="postgresql").render_as_string(hide_password=False)
    asyncio.run(setup_postgres(dsn))

def downgrade():
    raise RuntimeError("Tutor metering and audit history require forward repair")
