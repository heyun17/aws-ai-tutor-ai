"""Grade appeal admission, durable review status and instructor correction."""
from pathlib import Path
from alembic import op
revision="0008_grade_appeal"
down_revision="0007_official_cache"
branch_labels=None
depends_on=None

def upgrade():
    op.execute("ALTER TABLE approvals ADD COLUMN review_status text NOT NULL DEFAULT 'queued' CHECK (review_status IN ('queued','ready','deferred'))")
    op.execute("ALTER TABLE approvals ADD COLUMN review_reason text")
    op.execute("CREATE UNIQUE INDEX grade_one_appeal ON appeals(answer_id) WHERE answer_id IS NOT NULL")
    conn=op.get_bind().connection.driver_connection
    with conn.cursor() as cursor:
        cursor.execute(Path(__file__).with_name("apply_grade_correction.sql").read_text(encoding="utf-8"))

def downgrade():
    raise RuntimeError("Preserve grading appeals and audit history")
