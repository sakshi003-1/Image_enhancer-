"""Initial migration — creates image_records table

Revision ID: 0001_initial
Revises:
Create Date: 2025-01-01 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

# revision identifiers
revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "image_records",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("upload_path", sa.String(512), nullable=False),
        sa.Column("processed_path", sa.String(512), nullable=True),
        sa.Column("file_size_bytes", sa.Integer, nullable=False),
        sa.Column("mime_type", sa.String(50), nullable=False),
        sa.Column("enhancements", sa.String(200), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_image_records_id", "image_records", ["id"])
    op.create_index("ix_image_records_status", "image_records", ["status"])
    op.create_index("ix_image_records_created_at", "image_records", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_image_records_created_at")
    op.drop_index("ix_image_records_status")
    op.drop_index("ix_image_records_id")
    op.drop_table("image_records")
