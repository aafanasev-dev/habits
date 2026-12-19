"""per-habit levels (alias, glow, points); entries record their level; drop global levels

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-19 22:00:00

Every habit gets exactly one level, copied from the global level it used (name -> alias,
glow color kept), or an empty level if it had none. Every entry points at its habit's level.
"""
from alembic import op
import sqlalchemy as sa


revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('habit_levels',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('habit_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('alias', sa.String(length=100), nullable=True),
    sa.Column('glow_color', sa.String(length=7), nullable=True),
    sa.Column('points', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['habit_id'], ['habits.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_habit_levels_habit_id'), 'habit_levels', ['habit_id'], unique=False)

    # One level per habit, copied from its global level.
    op.execute(sa.text(
        "INSERT INTO habit_levels (habit_id, position, alias, glow_color, points) "
        "SELECT h.id, 0, l.name, l.glow_color, NULL "
        "FROM habits h LEFT JOIN levels l ON l.id = h.level_id"
    ))

    op.add_column('entries', sa.Column('level_id', sa.Integer(), nullable=True))
    op.execute(sa.text(
        "UPDATE entries SET level_id = "
        "(SELECT hl.id FROM habit_levels hl WHERE hl.habit_id = entries.habit_id AND hl.position = 0)"
    ))
    with op.batch_alter_table('entries', schema=None) as batch_op:
        batch_op.alter_column('level_id', existing_type=sa.Integer(), nullable=False)
        batch_op.create_index(batch_op.f('ix_entries_level_id'), ['level_id'], unique=False)
        batch_op.create_foreign_key('fk_entries_level_id_habit_levels', 'habit_levels', ['level_id'], ['id'])

    with op.batch_alter_table('habits', schema=None) as batch_op:
        batch_op.drop_column('level_id')

    with op.batch_alter_table('levels', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_levels_user_id'))
    op.drop_table('levels')


def downgrade() -> None:
    # Best effort: rebuild global levels from each habit's first level (alias + glow).
    op.create_table('levels',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('glow_color', sa.String(length=7), nullable=True),
    sa.Column('sort_order', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('levels', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_levels_user_id'), ['user_id'], unique=False)
    op.execute(sa.text(
        "INSERT INTO levels (user_id, name, glow_color, sort_order) "
        "SELECT DISTINCT h.user_id, hl.alias, hl.glow_color, 0 "
        "FROM habit_levels hl JOIN habits h ON h.id = hl.habit_id "
        "WHERE hl.position = 0 AND (hl.alias IS NOT NULL OR hl.glow_color IS NOT NULL)"
    ))
    op.execute(sa.text("UPDATE levels SET name = 'level' WHERE name IS NULL"))

    with op.batch_alter_table('habits', schema=None) as batch_op:
        batch_op.add_column(sa.Column('level_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key('fk_habits_level_id_levels', 'levels', ['level_id'], ['id'], ondelete='SET NULL')
    op.execute(sa.text(
        "UPDATE habits SET level_id = (SELECT l.id FROM levels l "
        "JOIN habit_levels hl ON hl.habit_id = habits.id AND hl.position = 0 "
        "WHERE l.user_id = habits.user_id "
        "AND COALESCE(l.name, '') = COALESCE(hl.alias, 'level') "
        "AND COALESCE(l.glow_color, '') = COALESCE(hl.glow_color, '') "
        "ORDER BY l.id LIMIT 1)"
    ))

    with op.batch_alter_table('entries', schema=None) as batch_op:
        batch_op.drop_constraint('fk_entries_level_id_habit_levels', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_entries_level_id'))
        batch_op.drop_column('level_id')

    op.drop_index(op.f('ix_habit_levels_habit_id'), table_name='habit_levels')
    op.drop_table('habit_levels')
