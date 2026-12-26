"""Create the schema expected by the historical migrations.

Revision ID: 0001_market_baseline
"""
from alembic import op
import sqlalchemy as sa

revision = '0001_market_baseline'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'users',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('username', sa.String(150), nullable=False),
        sa.Column('email', sa.String(150), nullable=False),
        sa.Column('password', sa.String(256), nullable=False),
        sa.Column('date_joined', sa.DateTime),
    )
    op.create_table(
        'cards',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('name', sa.String(150), nullable=False),
        sa.Column('description', sa.Text),
        sa.Column('price', sa.Float, nullable=False),
        sa.Column('image_url', sa.String(250)),
        sa.Column('seller_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
    )
    op.create_table(
        'orders',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('buyer_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('card_id', sa.Integer, sa.ForeignKey('cards.id'), nullable=False),
        sa.Column('quantity', sa.Integer, nullable=False),
        sa.Column('total_price', sa.Float, nullable=False),
        sa.Column('order_date', sa.DateTime),
    )
    op.create_table(
        'bids',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('card_id', sa.Integer, sa.ForeignKey('cards.id'), nullable=False),
        sa.Column('bidder_id', sa.Integer, sa.ForeignKey('users.id', name='fk_bidder_id'), nullable=False),
        sa.Column('bid_amount', sa.Float, nullable=False),
        sa.Column('bid_time', sa.DateTime),
    )
    op.create_table(
        'cart_item',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id')),
        sa.Column('card_id', sa.Integer, sa.ForeignKey('cards.id')),
        sa.Column('quantity', sa.Integer, nullable=False),
    )


def downgrade():
    for table in ('cart_item', 'bids', 'orders', 'cards', 'users'):
        op.drop_table(table)
