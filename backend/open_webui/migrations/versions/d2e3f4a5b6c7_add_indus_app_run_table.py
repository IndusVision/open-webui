"""Add indus_app_run table

Revision ID: d2e3f4a5b6c7
Revises: c1d2e3f4a5b6
Create Date: 2026-04-27 13:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from open_webui.migrations.util import get_existing_tables

revision: str = 'd2e3f4a5b6c7'
down_revision: Union[str, None] = 'c1d2e3f4a5b6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    existing_tables = set(get_existing_tables())

    if 'indus_app_run' not in existing_tables:
        op.create_table(
            'indus_app_run',
            sa.Column('id', sa.String(), nullable=False, primary_key=True),
            sa.Column('app_id', sa.String(), nullable=False),
            sa.Column('user_id', sa.String(), nullable=False),
            sa.Column('model_id', sa.Text(), nullable=False),
            sa.Column('job_description', sa.Text(), nullable=False),
            sa.Column('resumes', sa.JSON(), nullable=True),
            sa.Column('result', sa.JSON(), nullable=True),
            sa.Column('created_at', sa.BigInteger(), nullable=False),
        )
        op.create_index('idx_indus_app_run_app_id', 'indus_app_run', ['app_id'])
        op.create_index('idx_indus_app_run_user_id', 'indus_app_run', ['user_id'])
        op.create_index('idx_indus_app_run_created_at', 'indus_app_run', ['created_at'])


def downgrade() -> None:
    existing_tables = set(get_existing_tables())
    if 'indus_app_run' in existing_tables:
        op.drop_index('idx_indus_app_run_created_at', table_name='indus_app_run')
        op.drop_index('idx_indus_app_run_user_id', table_name='indus_app_run')
        op.drop_index('idx_indus_app_run_app_id', table_name='indus_app_run')
        op.drop_table('indus_app_run')
