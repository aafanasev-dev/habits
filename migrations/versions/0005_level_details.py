"""level description and level tags

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-20 10:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('habit_levels', sa.Column('description', sa.Text(), nullable=True))
    op.create_table('level_tags',
    sa.Column('level_id', sa.Integer(), nullable=False),
    sa.Column('tag_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['level_id'], ['habit_levels.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['tag_id'], ['tags.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('level_id', 'tag_id')
    )


def downgrade() -> None:
    op.drop_table('level_tags')
    with op.batch_alter_table('habit_levels', schema=None) as batch_op:
        batch_op.drop_column('description')
