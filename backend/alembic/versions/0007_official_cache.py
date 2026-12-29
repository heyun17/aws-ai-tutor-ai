"""Create the optional AWS official documentation parent/child vector cache.

Data is ingested separately with the same 1024-dimensional embedding model.
Do not populate it with fabricated content in production.
"""
from alembic import op
revision="0007_official_cache"
down_revision="0006_tutor_runtime"
branch_labels=None
depends_on=None

def upgrade():
    op.execute("CREATE SCHEMA IF NOT EXISTS tutor_aws")
    op.execute("""CREATE TABLE IF NOT EXISTS tutor_aws.pages (
        id text PRIMARY KEY, parent text NOT NULL,
        url text NOT NULL CHECK (url LIKE 'https://docs.aws.amazon.com/%'),
        title text NOT NULL, raw_text text NOT NULL, UNIQUE(parent,url))""")
    op.execute("""CREATE TABLE IF NOT EXISTS tutor_aws.chunks (
        page text NOT NULL REFERENCES tutor_aws.pages(id) ON DELETE CASCADE,
        seq int NOT NULL CHECK(seq>=0), body text NOT NULL,
        embedding vector(1024) NOT NULL, PRIMARY KEY(page,seq))""")

def downgrade():
    raise RuntimeError("Preserve official document ingestion data")
