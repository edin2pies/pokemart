import os
import json
import unittest
from datetime import timedelta

# Tests must never touch the checked-in development database.
os.environ['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
os.environ['SECRET_KEY'] = 'test-only-secret'

from app import app, db
from models import User, Card, Order, Bid, utc_now


class MarketplaceTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        self.client = app.test_client()
        with app.app_context():
            db.create_all()
            seller = User(username='seller', email='seller@example.com', password='unused')
            buyer = User(username='buyer', email='buyer@example.com', password='unused')
            other = User(username='other', email='other@example.com', password='unused')
            db.session.add_all([seller, buyer, other])
            db.session.flush()
            card = Card(name='Pikachu', buy_out_price=12.50, stock=3,
                        seller_id=seller.id, bidding_end_time=utc_now() + timedelta(days=1))
            db.session.add(card)
            db.session.commit()
            self.seller, self.buyer, self.other, self.card = seller.id, buyer.id, other.id, card.id

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()
        app.config['WTF_CSRF_ENABLED'] = True

    def login(self, user_id):
        with self.client.session_transaction() as session:
            session['_user_id'] = str(user_id)
            session['_fresh'] = True

    def test_purchase_records_price_and_reduces_stock(self):
        self.login(self.buyer)
        self.client.post(f'/buy/{self.card}', data={'quantity': '2'})
        with app.app_context():
            self.assertEqual(db.session.get(Card, self.card).stock, 1)
            order = Order.query.one()
            self.assertEqual((order.quantity, order.total_price), (2, 25.0))

    def test_listing_accepts_one_cent_and_preserves_stock(self):
        self.login(self.seller)
        with open('pokemon_data.json', encoding='utf-8') as data:
            name = json.load(data)[0]['name']
        self.client.post('/add_card', data={
            'pokemon_name': name, 'description': 'Test card',
            'buy_out_price': '0.01', 'bidding_end_time': (utc_now() + timedelta(days=2)).strftime('%Y-%m-%d'),
            'image_url': 'https://example.com/card.png', 'stock': '4'
        })
        with app.app_context():
            listing = Card.query.filter_by(name=name).one()
            self.assertEqual((listing.buy_out_cents, listing.stock), (1, 4))

    def test_invalid_quantity_and_self_purchase_are_rejected(self):
        self.login(self.buyer)
        for quantity in ('bad', '0', '4'):
            self.client.post(f'/buy/{self.card}', data={'quantity': quantity})
        self.login(self.seller)
        self.client.post(f'/buy/{self.card}', data={'quantity': '1'})
        with app.app_context():
            self.assertEqual(Order.query.count(), 0)
            self.assertEqual(db.session.get(Card, self.card).stock, 3)

    def test_only_seller_can_change_listing(self):
        self.login(self.buyer)
        self.assertEqual(self.client.post(f'/update_price/{self.card}', data={'new_price': '2'}).status_code, 403)
        self.assertEqual(self.client.post(f'/remove_listing/{self.card}').status_code, 403)
        self.login(self.seller)
        self.client.post(f'/update_price/{self.card}', data={'new_price': '15'})
        with app.app_context():
            self.assertEqual(db.session.get(Card, self.card).buy_out_price, 15)

    def test_invalid_prices_and_bids_are_rejected(self):
        self.login(self.seller)
        for price in ('nan', 'inf', '-2', 'bad'):
            self.client.post(f'/update_price/{self.card}', data={'new_price': price})
        self.login(self.buyer)
        for amount in ('nan', 'inf', '-1', 'bad'):
            self.client.post(f'/place_bid/{self.card}', data={'bid_amount': amount})
        with app.app_context():
            self.assertEqual(db.session.get(Card, self.card).buy_out_price, 12.5)
            self.assertEqual(Bid.query.count(), 0)

    def test_withdrawal_restores_previous_highest_bid(self):
        self.login(self.buyer)
        self.client.post(f'/place_bid/{self.card}', data={'bid_amount': '10'})
        self.login(self.other)
        self.client.post(f'/place_bid/{self.card}', data={'bid_amount': '11'})
        self.client.post(f'/remove_bid/{self.card}')
        with app.app_context():
            card = db.session.get(Card, self.card)
            self.assertEqual((card.highest_bid, card.highest_bidder_id), (10, self.buyer))

    def test_auction_cannot_finish_early_or_accept_late_bids(self):
        self.login(self.buyer)
        self.client.post(f'/place_bid/{self.card}', data={'bid_amount': '10'})
        self.client.post(f'/finalize_bid/{self.card}')
        with app.app_context():
            self.assertEqual(Order.query.count(), 0)
            db.session.get(Card, self.card).bidding_end_time = utc_now() - timedelta(seconds=1)
            db.session.commit()
        self.login(self.other)
        self.client.post(f'/place_bid/{self.card}', data={'bid_amount': '20'})
        self.login(self.buyer)
        self.client.post(f'/finalize_bid/{self.card}')
        self.client.post(f'/finalize_bid/{self.card}')
        with app.app_context():
            self.assertEqual(Order.query.count(), 1)
            self.assertEqual(Order.query.one().total_price, 10)
            self.assertEqual(db.session.get(Card, self.card).stock, 2)

    def test_csrf_required_for_mutations(self):
        app.config['WTF_CSRF_ENABLED'] = True
        self.login(self.seller)
        self.assertEqual(self.client.post(f'/update_price/{self.card}', data={'new_price': '2'}).status_code, 400)
        self.assertEqual(self.client.post('/logout').status_code, 400)
        self.assertEqual(self.client.get('/logout').status_code, 405)
        self.assertEqual(self.client.get(f'/card/{self.card}').status_code, 200)


if __name__ == '__main__':
    unittest.main()
