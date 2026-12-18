"""notification log payment reference

Payments send their reference ("PL-..."), which is text, so payment_id cannot be an integer.

Revision ID: d18bccbdc280
Revises: 9cab28513bdc
Create Date: 2026-12-18 15:42:22.110674

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd18bccbdc280'
down_revision: Union[str, Sequence[str], None] = '9cab28513bdc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column('notification_log', 'payment_id',
               existing_type=sa.INTEGER(),
               type_=sa.String(length=40),
               existing_nullable=False)


def downgrade() -> None:
    # A reference like "PL-..." cannot become a number, so the log (history only) is cleared first.
    op.execute("DELETE FROM notification_log")
    op.alter_column('notification_log', 'payment_id',
               existing_type=sa.String(length=40),
               type_=sa.INTEGER(),
               existing_nullable=False,
               postgresql_using='payment_id::integer')
