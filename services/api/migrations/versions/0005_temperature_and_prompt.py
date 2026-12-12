"""llm temperature and edited prompt

Adds two nullable columns to sessions:
- llm_temperature: the sampling temperature sent to the language model, or
  NULL when the provider default was used.
- system_prompt: the prompt text, stored only when it was edited for that
  call (a saved persona file is identified by its name and prompt_hash).

Additive; existing rows keep NULL, which means "provider default" and
"unedited persona". Downgrade drops both columns and their data.

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa


revision = '0005'
down_revision = '0004'


def upgrade() -> None:
    op.add_column('sessions', sa.Column('llm_temperature', sa.Float(), nullable=True))
    op.add_column('sessions', sa.Column('system_prompt', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('sessions', 'system_prompt')
    op.drop_column('sessions', 'llm_temperature')
