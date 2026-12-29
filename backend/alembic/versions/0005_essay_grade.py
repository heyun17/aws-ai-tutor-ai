"""Install only the approved initial essay grading procedure."""
from pathlib import Path
from alembic import op
revision = "0005_essay_grade"
down_revision = "0004_learning_plan"
branch_labels = None
depends_on = None

def upgrade():
    conn = op.get_bind().connection.driver_connection
    with conn.cursor() as cursor:
        cursor.execute(Path(__file__).with_name("save_essay_grade.sql").read_text(encoding="utf-8"))

def downgrade():
    op.execute("DROP PROCEDURE IF EXISTS save_essay_grade(uuid,uuid,uuid,uuid,text,jsonb,jsonb)")
