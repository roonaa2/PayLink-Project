"""index ledger entries by payment id

Revision ID: 57a4c8391f2b
Revises: d20a6c58e374
Create Date: 2026-12-18

"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "57a4c8391f2b"
down_revision: str | Sequence[str] | None = "d20a6c58e374"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_ledger_entries_payment_id",
        "ledger_entries",
        ["payment_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_ledger_entries_payment_id",
        table_name="ledger_entries",
    )
