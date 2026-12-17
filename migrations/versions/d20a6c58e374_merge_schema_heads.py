"""Merge Accounts/Wallet and biller catalog migration histories.

Revision ID: d20a6c58e374
Revises: 8d73c6057c11, ca87ce45ce45
"""

from collections.abc import Sequence

revision: str = "d20a6c58e374"
down_revision: tuple[str, str] = ("8d73c6057c11", "ca87ce45ce45")
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
