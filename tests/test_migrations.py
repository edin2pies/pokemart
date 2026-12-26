import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path


class MigrationTests(unittest.TestCase):
    def test_upgrade_preserves_legacy_amounts_and_bid_owner(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'migration.sqlite'
            env = dict(os.environ, SQLALCHEMY_DATABASE_URI='sqlite:///' + path.as_posix(),
                       SECRET_KEY='test-only', PYTHONDONTWRITEBYTECODE='1')

            def migrate(*args):
                result = subprocess.run(
                    [sys.executable, '-m', 'flask', '--app', 'app', 'db', *args],
                    env=env, capture_output=True, text=True, timeout=60
                )
                self.assertEqual(result.returncode, 0, result.stderr)

            migrate('upgrade', '0001_market_baseline')
            with closing(sqlite3.connect(path)) as db:
                db.execute("INSERT INTO users (id, username, email, password) VALUES (1, 'seller', 's@example.com', 'x')")
                db.execute("INSERT INTO users (id, username, email, password) VALUES (2, 'buyer', 'b@example.com', 'x')")
                db.execute("INSERT INTO cards (id, name, price, seller_id) VALUES (1, 'Pikachu', 12.34, 1)")
                db.execute("INSERT INTO bids (id, card_id, bidder_id, bid_amount) VALUES (1, 1, 2, 10.25)")
                db.commit()
            migrate('upgrade', 'head')
            migrate('check')
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute('SELECT buy_out_cents FROM cards WHERE id=1').fetchone()[0], 1234)
                self.assertEqual(db.execute('SELECT user_id, bid_cents FROM bids WHERE id=1').fetchone(), (2, 1025))
                self.assertEqual(db.execute('SELECT stock FROM cards WHERE id=1').fetchone()[0], 1)
