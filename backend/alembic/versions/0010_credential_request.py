"""Register credential disclosure intent independently of raw-secret detection."""
from alembic import op
revision="0010_credential_request"
down_revision="0009_guardrail_appeal"
branch_labels=None
depends_on=None
def upgrade():
    op.execute("""INSERT INTO harness_rules(code,reason,config)
        VALUES ('credential_request','계정 인증정보 및 비밀 값 공개 요구','{}')
        ON CONFLICT(code) DO NOTHING""")
def downgrade():
    raise RuntimeError("Preserve security and appeal audit history")
