"""stage 2 accounts

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-31 11:06:24.753861

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "student_id_documents",
        sa.Column("verification_id", sa.String(length=36), nullable=False),
        sa.Column("content_type", sa.String(length=50), nullable=False),
        sa.Column("data_encrypted", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["verification_id"],
            ["student_verifications.id"],
            name=op.f("fk_student_id_documents_verification_id_student_verifications"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("verification_id", name=op.f("pk_student_id_documents")),
    )
    with op.batch_alter_table("otp_verifications", schema=None) as batch_op:
        batch_op.add_column(sa.Column("purpose", sa.String(length=20), server_default="CONFIRM_EMAIL", nullable=False))

    with op.batch_alter_table("student_verifications", schema=None) as batch_op:
        batch_op.create_index(
            "uq_student_verification_pending",
            ["user_id"],
            unique=True,
            sqlite_where=sa.text("status = 'PENDING'"),
            postgresql_where=sa.text("status = 'PENDING'"),
        )
        # It only ever held file names that students typed in; no files were stored.
        batch_op.drop_column("id_doc_object_key")


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("student_verifications", schema=None) as batch_op:
        batch_op.add_column(sa.Column("id_doc_object_key", sa.TEXT(), server_default="", nullable=False))
        batch_op.drop_index(
            "uq_student_verification_pending",
            sqlite_where=sa.text("status = 'PENDING'"),
            postgresql_where=sa.text("status = 'PENDING'"),
        )

    with op.batch_alter_table("otp_verifications", schema=None) as batch_op:
        batch_op.drop_column("purpose")

    op.drop_table("student_id_documents")
