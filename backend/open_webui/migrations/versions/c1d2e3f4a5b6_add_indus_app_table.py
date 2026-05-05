"""Add indus_app table

Revision ID: c1d2e3f4a5b6
Revises: b2c3d4e5f6a7
Create Date: 2026-04-27 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from open_webui.migrations.util import get_existing_tables

revision: str = 'c1d2e3f4a5b6'
down_revision: Union[str, None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    existing_tables = set(get_existing_tables())

    if 'indus_app' not in existing_tables:
        op.create_table(
            'indus_app',
            sa.Column('id', sa.String(), nullable=False, primary_key=True),
            sa.Column('user_id', sa.String(), nullable=False),
            sa.Column('name', sa.Text(), nullable=False),
            sa.Column('description', sa.Text(), nullable=False),
            sa.Column('category', sa.Text(), nullable=False),
            sa.Column('model_id', sa.Text(), nullable=False),
            sa.Column('system_prompt', sa.Text(), nullable=False),
            sa.Column('tags', sa.JSON(), nullable=True),
            sa.Column('status', sa.Text(), nullable=False),
            sa.Column('uses', sa.Text(), nullable=False),
            sa.Column('is_active', sa.Boolean(), nullable=False),
            sa.Column('updated_at', sa.BigInteger(), nullable=False),
            sa.Column('created_at', sa.BigInteger(), nullable=False),
        )
        op.create_index('idx_indus_app_user_id', 'indus_app', ['user_id'])
        op.create_index('idx_indus_app_updated_at', 'indus_app', ['updated_at'])


def downgrade() -> None:
    op.drop_index('idx_indus_app_updated_at', table_name='indus_app')
    op.drop_index('idx_indus_app_user_id', table_name='indus_app')
    op.drop_table('indus_app')
