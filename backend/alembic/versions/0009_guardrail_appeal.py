"""Persist the original learning mode for safe single-use guardrail replay."""
from alembic import op
revision="0009_guardrail_appeal"
down_revision="0008_grade_appeal"
branch_labels=None
depends_on=None
def upgrade():
    op.execute("ALTER TABLE harness_events ADD COLUMN practice boolean NOT NULL DEFAULT false")
    op.execute("UPDATE harness_events SET practice=true WHERE rule_code='answer_request'")
def downgrade():
    raise RuntimeError("Preserve replay and approval history")
