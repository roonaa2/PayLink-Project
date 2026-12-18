"""seed the PayLink fee income wallet

Revision ID: 8c2f6d14a903
Revises: 57a4c8391f2b
Create Date: 2026-12-18

"""
import uuid
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8c2f6d14a903"
down_revision: str | Sequence[str] | None = "57a4c8391f2b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COMPANY_USER_ID = uuid.UUID("cc6d5f31-5961-4f33-a665-000000000003")
_COMPANY_WALLET_ID = uuid.UUID("cc6d5f31-5961-4f33-a665-000000000004")


def upgrade() -> None:
    op.drop_constraint("ck_users_user_type", "users", type_="check")
    op.create_check_constraint(
        "ck_users_user_type",
        "users",
        "user_type IN ('CUSTOMER','AGENT','EMPLOYEE','COMPANY')",
    )

    users = sa.table(
        "users",
        sa.column("id", sa.Uuid()),
        sa.column("name", sa.String(length=100)),
        sa.column("phone", sa.String(length=20)),
        sa.column("user_type", sa.String(length=10)),
        sa.column("status", sa.String(length=10)),
    )
    op.bulk_insert(
        users,
        [
            {
                "id": _COMPANY_USER_ID,
                "name": "PayLink Fee Income",
                "phone": "PAYLINK-FEE-INCOME",
                "user_type": "COMPANY",
                "status": "ACTIVE",
            }
        ],
    )

    wallets = sa.table(
        "wallets",
        sa.column("id", sa.Uuid()),
        sa.column("user_id", sa.Uuid()),
        sa.column("currency", sa.String(length=3)),
    )
    op.bulk_insert(
        wallets,
        [
            {
                "id": _COMPANY_WALLET_ID,
                "user_id": _COMPANY_USER_ID,
                "currency": "EGP",
            }
        ],
    )


def downgrade() -> None:
    op.execute(
        sa.text("DELETE FROM wallets WHERE id = :wallet_id").bindparams(
            wallet_id=_COMPANY_WALLET_ID
        )
    )
    op.execute(
        sa.text("DELETE FROM users WHERE id = :user_id").bindparams(
            user_id=_COMPANY_USER_ID
        )
    )
    op.drop_constraint("ck_users_user_type", "users", type_="check")
    op.create_check_constraint(
        "ck_users_user_type",
        "users",
        "user_type IN ('CUSTOMER','AGENT','EMPLOYEE')",
    )
