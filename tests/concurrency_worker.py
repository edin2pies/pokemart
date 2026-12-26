"""Run concurrency checks against a disposable file-backed SQLite database."""
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

os.environ['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + sys.argv[1].replace('\\', '/')
os.environ['SECRET_KEY'] = 'test-only'
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app import app, db
from models import User, Card, Order, Bid, utc_now

app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

with app.app_context():
    db.create_all()
    users = [User(username=name, email=name + '@example.com', password='unused')
             for name in ('seller', 'buyer1', 'buyer2')]
    db.session.add_all(users)
    db.session.flush()
    seller, buyer1, buyer2 = [user.id for user in users]
    card = Card(name='Pikachu', buy_out_cents=1234, stock=3, seller_id=seller,
                bidding_end_time=utc_now() + timedelta(days=1))
    db.session.add(card)
    db.session.commit()
    card_id = card.id


def race(path, payload, user_ids):
    barrier = Barrier(len(user_ids))

    def request(user_id):
        with app.test_client() as client:
            with client.session_transaction() as session:
                session['_user_id'] = str(user_id)
                session['_fresh'] = True
            barrier.wait(timeout=10)
            return client.post(path, data=payload).status_code

    with ThreadPoolExecutor(max_workers=len(user_ids)) as pool:
        assert list(pool.map(request, user_ids)) == [302] * len(user_ids)


race(f'/buy/{card_id}', {'quantity': '2'}, [buyer1, buyer2])
with app.app_context():
    assert db.session.get(Card, card_id).stock == 1
    assert Order.query.count() == 1
    assert Order.query.one().total_cents == 2468

race(f'/place_bid/{card_id}', {'bid_amount': '15.01'}, [buyer1, buyer2])
with app.app_context():
    card = db.session.get(Card, card_id)
    assert card.highest_bid_cents == 1501
    assert Bid.query.count() == 1
    winner = card.highest_bidder_id
    card.bidding_end_time = utc_now() - timedelta(seconds=1)
    db.session.commit()

race(f'/finalize_bid/{card_id}', {}, [winner, winner])
with app.app_context():
    assert db.session.get(Card, card_id).stock == 0
    assert Order.query.count() == 2
    assert sum(order.total_cents for order in Order.query.all()) == 3969
