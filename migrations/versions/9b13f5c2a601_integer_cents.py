"""Store monetary amounts as integer cents.

Revision ID: 9b13f5c2a601
Revises: 3060c264335d
"""
from alembic import op
import sqlalchemy as sa

revision = '9b13f5c2a601'
down_revision = '3060c264335d'
branch_labels = None
depends_on = None

AMOUNTS = (
    ('cards', 'buy_out_price', 'buy_out_cents', False),
    ('cards', 'highest_bid', 'highest_bid_cents', True),
    ('orders', 'total_price', 'total_cents', False),
    ('bids', 'bid_amount', 'bid_cents', False),
)


def upgrade():
    connection = op.get_bind()
    for table, old, new, nullable in AMOUNTS:
        invalid = f'{old} < 0 OR {old} > 1000000000'
        if not nullable:
            invalid += f' OR {old} IS NULL'
        if connection.execute(sa.text(f'SELECT COUNT(*) FROM {table} WHERE {invalid}')).scalar():
            raise RuntimeError(f'Review invalid amounts in {table}.{old} before upgrading.')
    for table, old, new, nullable in AMOUNTS:
        op.add_column(table, sa.Column(new, sa.BigInteger, nullable=True))
        # Round legacy fractional cents to the nearest cent during conversion.
        connection.execute(sa.text(f'UPDATE {table} SET {new} = CAST(ROUND({old} * 100) AS BIGINT)'))
        with op.batch_alter_table(table) as batch:
            batch.alter_column(new, existing_type=sa.BigInteger(), nullable=nullable)
            batch.drop_column(old)


def downgrade():
    connection = op.get_bind()
    for table, old, new, nullable in AMOUNTS:
        op.add_column(table, sa.Column(old, sa.Float, nullable=True))
        connection.execute(sa.text(f'UPDATE {table} SET {old} = {new} / 100.0'))
        with op.batch_alter_table(table) as batch:
            batch.alter_column(old, existing_type=sa.Float(), nullable=nullable)
            batch.drop_column(new)
