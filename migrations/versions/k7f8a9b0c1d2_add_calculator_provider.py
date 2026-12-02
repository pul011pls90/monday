"""add calculator_provider to student_profile

Revision ID: k7f8a9b0c1d2
Revises: j6e7f8a9b0c1
Create Date: 2026-12-02 22:48:30.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "k7f8a9b0c1d2"
down_revision = "j6e7f8a9b0c1"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("student_profile", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("calculator_provider", sa.String(length=16), nullable=False, server_default="jsxgraph")
        )


def downgrade():
    with op.batch_alter_table("student_profile", schema=None) as batch_op:
        batch_op.drop_column("calculator_provider")
