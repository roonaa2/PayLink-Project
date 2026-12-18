"""payment agent

A payment made at an agent's shop remembers the agent, who gets 40% of the fee.

Revision ID: 5b7e2a91c4d0
Revises: d18bccbdc280
Create Date: 2026-12-18 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '5b7e2a91c4d0'
down_revision: Union[str, Sequence[str], None] = 'd18bccbdc280'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('payments', sa.Column('agent_id', sa.Uuid(), nullable=True))


def downgrade() -> None:
    op.drop_column('payments', 'agent_id')
