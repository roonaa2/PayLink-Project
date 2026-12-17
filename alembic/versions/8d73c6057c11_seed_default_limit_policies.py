"""Seed BASIC and VERIFIED limit policies.

Revision ID: 8d73c6057c11
Revises: ba491d869439
Create Date: 2026-12-17 19:32:00

"""
from decimal import Decimal
import uuid

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "8d73c6057c11"
down_revision: str | None = "ba491d869439"
branch_labels: str | None = None
depends_on: str | None = None


_BASIC_ID = uuid.UUID("cc6d5f31-5961-4f33-a665-000000000001")
_VERIFIED_ID = uuid.UUID("cc6d5f31-5961-4f33-a665-000000000002")


def upgrade() -> None:
    limit_policies = sa.table(
        "limit_policies",
        sa.column("id", sa.Uuid()),
        sa.column("verification_level", sa.String(length=10)),
        sa.column("min_single_payment", sa.Numeric(12, 2)),
        sa.column("max_single_payment", sa.Numeric(12, 2)),
        sa.column("daily_limit", sa.Numeric(12, 2)),
    )
    op.bulk_insert(
        limit_policies,
        [
            {
                "id": _BASIC_ID,
                "verification_level": "BASIC",
                "min_single_payment": Decimal("5.00"),
                "max_single_payment": Decimal("10000.00"),
                "daily_limit": Decimal("5000.00"),
            },
            {
                "id": _VERIFIED_ID,
                "verification_level": "VERIFIED",
                "min_single_payment": Decimal("5.00"),
                "max_single_payment": Decimal("10000.00"),
                "daily_limit": Decimal("30000.00"),
            },
        ],
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM limit_policies "
        "WHERE id IN ("
        "'cc6d5f31-5961-4f33-a665-000000000001', "
        "'cc6d5f31-5961-4f33-a665-000000000002'"
        ")"
    )
