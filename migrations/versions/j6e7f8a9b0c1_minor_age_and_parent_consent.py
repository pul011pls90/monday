"""minor age and parent email 6-digit verification fields

Revision ID: j6e7f8a9b0c1
Revises: i5d6e7f8a9b0
Create Date: 2026-12-01 13:28:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "j6e7f8a9b0c1"
down_revision = "i5d6e7f8a9b0"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("student_profile", schema=None) as batch_op:
        batch_op.add_column(sa.Column("age", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("parent_email", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("parent_code_hash", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("parent_code_expires_at", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("parent_code_sent_at", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("parent_code_attempts", sa.Integer(), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("parent_verified_at", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("parent_consent_version", sa.String(length=32), nullable=True))


def downgrade():
    with op.batch_alter_table("student_profile", schema=None) as batch_op:
        batch_op.drop_column("parent_consent_version")
        batch_op.drop_column("parent_verified_at")
        batch_op.drop_column("parent_code_attempts")
        batch_op.drop_column("parent_code_sent_at")
        batch_op.drop_column("parent_code_expires_at")
        batch_op.drop_column("parent_code_hash")
        batch_op.drop_column("parent_email")
        batch_op.drop_column("age")
