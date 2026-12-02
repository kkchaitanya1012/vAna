"""session source

Records where a session came from: "vana" for calls made in vAna, or a short
tag such as "pipecat" for calls sent in through /ingest. Additive; existing
rows become "vana".

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa


revision = '0004'
down_revision = '0003'


def upgrade() -> None:
    op.add_column('sessions', sa.Column('source', sa.String(), nullable=False, server_default='vana'))


def downgrade() -> None:
    op.drop_column('sessions', 'source')
