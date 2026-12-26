from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from sqlalchemy.ext.hybrid import hybrid_property


def utc_now():
    """UTC in the naive format used by the existing database columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def dollars_to_cents(value):
    """Convert a dollar amount with at most two decimal places to integer cents."""
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0 or amount > Decimal('1000000000'):
            raise ValueError('Amount is outside the supported range.')
        cents = amount * 100
        if cents != cents.to_integral_value():
            raise ValueError('Amount must have at most two decimal places.')
        return int(cents)
    except (InvalidOperation, TypeError) as exc:
        raise ValueError('Invalid amount.') from exc


def cents_to_dollars(value):
    return None if value is None else Decimal(value) / 100

db = SQLAlchemy()

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False, index=True)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password = db.Column(db.String(256), nullable=False)
    date_joined = db.Column(db.DateTime, default=utc_now)
    
    cards = db.relationship('Card', backref='seller', lazy=True, foreign_keys='Card.seller_id')
    orders = db.relationship('Order', backref='buyer', lazy=True)
    bids = db.relationship('Bid', back_populates='bidder', lazy=True)

    def __repr__(self):
        return f"<User {self.username}>"

class Card(db.Model):
    __tablename__ = 'cards'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=True)
    buy_out_cents = db.Column(db.BigInteger, nullable=False)
    highest_bid_cents = db.Column(db.BigInteger, nullable=True)
    highest_bidder_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    bidding_end_time = db.Column(db.DateTime)
    image_url = db.Column(db.String(250), nullable=True)
    stock = db.Column(db.Integer, nullable=False, default=1)
    seller_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    orders = db.relationship('Order', backref='card', lazy=True)
    highest_bidder = db.relationship('User', foreign_keys=[highest_bidder_id], backref='highest_bidder_cards')

    @hybrid_property
    def buy_out_price(self):
        return cents_to_dollars(self.buy_out_cents)

    @buy_out_price.setter
    def buy_out_price(self, value):
        self.buy_out_cents = dollars_to_cents(value)

    @buy_out_price.expression
    def buy_out_price(cls):
        return cls.buy_out_cents / 100.0

    @hybrid_property
    def highest_bid(self):
        return cents_to_dollars(self.highest_bid_cents)

    @highest_bid.setter
    def highest_bid(self, value):
        self.highest_bid_cents = None if value is None else dollars_to_cents(value)

    @highest_bid.expression
    def highest_bid(cls):
        return cls.highest_bid_cents / 100.0

    def __repr__(self):
        return f"<Card {self.name}>"

class Order(db.Model):
    __tablename__ = 'orders'
    id = db.Column(db.Integer, primary_key=True)
    buyer_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    card_id = db.Column(db.Integer, db.ForeignKey('cards.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    total_cents = db.Column(db.BigInteger, nullable=False)
    order_date = db.Column(db.DateTime, default=utc_now)

    @property
    def total_price(self):
        return cents_to_dollars(self.total_cents)

    @total_price.setter
    def total_price(self, value):
        self.total_cents = dollars_to_cents(value)

    def __repr__(self):
        return f"<Order {self.id} by User {self.buyer_id}>"
    
class Bid(db.Model):
    __tablename__ = 'bids'
    id = db.Column(db.Integer, primary_key=True)
    card_id = db.Column(db.Integer, db.ForeignKey('cards.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    bid_cents = db.Column(db.BigInteger, nullable=False)
    bid_time = db.Column(db.DateTime, default=utc_now)

    card = db.relationship('Card', backref='bids')
    bidder = db.relationship('User', back_populates='bids')

    @hybrid_property
    def bid_amount(self):
        return cents_to_dollars(self.bid_cents)

    @bid_amount.setter
    def bid_amount(self, value):
        self.bid_cents = dollars_to_cents(value)

    @bid_amount.expression
    def bid_amount(cls):
        return cls.bid_cents / 100.0

    def __repr__(self):
        return f"<Bid {self.id} for Card {self.card_id} by User {self.user_id}>"
