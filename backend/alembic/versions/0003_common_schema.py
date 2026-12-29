from pathlib import Path
from alembic import op
import re
revision = '0003_common_schema'
down_revision = '0002_auth_sessions'
branch_labels = None
depends_on = None

def upgrade():
    sql = Path(__file__).with_name('0003_schema.sql').read_text(encoding='utf-8')
    # Original DDL uses $$ bodies and statement terminators at line ends.
    sql = sql.replace('BEGIN;', '', 1).rsplit('COMMIT;', 1)[0]
    parts = re.split(r'(\$\$)', sql)
    buf = ''
    for i, part in enumerate(parts):
        if i % 4 != 0:
            buf += part
            continue
        for j, segment in enumerate(re.split(r';[ \t]*(?:\n|$)', part)):
            if j:
                statement = buf.strip()
                if statement and not all(line.strip().startswith('--') or not line.strip() for line in statement.splitlines()):
                    op.get_bind().exec_driver_sql(statement)
                buf = ''
            buf += segment
    if buf.strip():
        raise RuntimeError('Unexpected trailing SQL')

def downgrade():
    raise RuntimeError('Destructive baseline downgrade disabled')
