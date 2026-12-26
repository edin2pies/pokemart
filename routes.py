from flask import render_template, redirect, url_for, flash, request, current_app, jsonify
from app import app, db
from models import User, Card, Order, Bid, utc_now, dollars_to_cents
from forms import RegistrationForm, LoginForm, CardForm
from flask_login import login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import json
import re
from sqlalchemy import update, delete, or_
from sqlalchemy.exc import IntegrityError


def positive_cents(value):
    """Parse a positive dollar amount into integer cents."""
    try:
        cents = dollars_to_cents(value)
    except ValueError:
        return None
    return cents if cents > 0 else None


def update_card(conditions, **values):
    """Apply a guarded update in one database statement."""
    result = db.session.execute(
        update(Card).where(*conditions).values(**values)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1

@app.route('/api/pokemon', methods=['GET'])
def get_pokemon():
    # Load Pokemon data from JSON file
    with open('pokemon_data.json') as f:
        pokemon_data = json.load(f)
    return jsonify(pokemon_data)

@app.route('/')
def index():
    # Get the filter parameters from the request
    name_filter = request.args.get('name')
    price_range = request.args.get('price_range')

    # Start with the base query
    query = Card.query

    # Apply filters based on user input
    if name_filter:
        query = query.filter(Card.name.ilike(f'%{name_filter}%'))  # Filter by name

    ranges = {'0-5': (0, 5), '5-10': (5, 10), '10-20': (10, 20), '20-50': (20, 50)}
    if price_range:
        if price_range == '50+':
            query = query.filter(Card.buy_out_cents > 5000)
        elif price_range in ranges:
            min_price, max_price = ranges[price_range]
            query = query.filter(Card.buy_out_cents >= min_price * 100, Card.buy_out_cents <= max_price * 100)

    sort = request.args.get('sort', 'newest')
    ordering = {
        'newest': Card.id.desc(),
        'price-low': Card.buy_out_cents.asc(),
        'price-high': Card.buy_out_cents.desc(),
    }
    if sort not in ordering:
        sort = 'newest'
    query = query.order_by(ordering[sort], Card.id.desc())

    # Paginate the results
    page = max(1, request.args.get('page', 1, type=int))
    cards = query.paginate(page=page, per_page=12)

    return render_template('index.html', cards=cards, sort=sort)


@app.route('/register', methods=['GET', 'POST'])
def register():
    form = RegistrationForm()
    if form.validate_on_submit():
        hashed_pw = generate_password_hash(form.password.data, method='pbkdf2:sha256')
        user = User(username=form.username.data, email=form.email.data, password=hashed_pw)
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash('That username or email is already registered.', 'danger')
            return render_template('register.html', form=form)
        flash('Account created successfully! Please log in.', 'success')
        return redirect(url_for('login'))
    else:
        print(form.errors)
    return render_template('register.html', form=form)

@app.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and check_password_hash(user.password, form.password.data):
            login_user(user)
            flash('Logged in successfully!', 'success')
            return redirect(url_for('index'))
        else:
            flash('Login unsuccessful. Please check email and password.', 'danger')
    return render_template('login.html', form=form)

@app.route('/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

@app.route('/add_card', methods=['GET', 'POST'])
@login_required
def add_card():
    form = CardForm()
    
    with open('pokemon_data.json') as f:
        pokemon_data = json.load(f)

    form.pokemon_name.choices = [('', 'Choose a Pokémon')] + [(pokemon['name'], pokemon['name']) for pokemon in pokemon_data]

    if form.validate_on_submit():
        price_cents = positive_cents(form.buy_out_price.data)
        if price_cents is None or form.bidding_end_time.data <= utc_now():
            flash('Enter a positive price and a future auction end date.', 'danger')
            return render_template('add_card.html', form=form, pokemon_data=pokemon_data)
        # Use the form data to create a new card
        card = Card(
            name=form.pokemon_name.data,  # Get selected Pokémon name
            description=form.description.data,
            buy_out_cents=price_cents,
            bidding_end_time=form.bidding_end_time.data,
            image_url=form.image_url.data or 'https://img.pokemondb.net/artwork/' + re.sub(
                r'[^a-z0-9-]+', '-', form.pokemon_name.data.lower()).strip('-') + '.jpg',
            stock=form.stock.data,
            seller_id=current_user.id
        )
        db.session.add(card)
        db.session.commit()
        flash('Card listed successfully!', 'success')
        return redirect(url_for('index'))

    return render_template('add_card.html', form=form, pokemon_data=pokemon_data)

@app.route('/buy/<int:card_id>', methods=['POST'])
@login_required
def buy_card(card_id):
    card = Card.query.get_or_404(card_id)
    try:
        quantity = int(request.form.get('quantity', 1))
    except (TypeError, ValueError):
        quantity = 0
    if card.seller_id == current_user.id or card.highest_bidder_id is not None:
        flash('This listing is not available for buy-out.', 'danger')
        return redirect(url_for('card_detail', card_id=card_id))
    if quantity < 1 or quantity > card.stock:
        flash('Invalid quantity.', 'danger')
        return redirect(url_for('card_detail', card_id=card_id))
    price_cents = card.buy_out_cents
    if price_cents * quantity > 100_000_000_000:
        flash('Order total exceeds the supported limit.', 'danger')
        return redirect(url_for('card_detail', card_id=card_id))
    if not update_card(
        [Card.id == card_id, Card.stock >= quantity, Card.seller_id != current_user.id,
         Card.highest_bidder_id.is_(None), Card.buy_out_cents == price_cents],
        stock=Card.stock - quantity
    ):
        db.session.rollback()
        flash('The listing changed. Please try again.', 'danger')
        return redirect(url_for('card_detail', card_id=card_id))
    new_order = Order(
        buyer_id=current_user.id,
        card_id=card.id,
        quantity=quantity,
        total_cents=price_cents * quantity
    )
    db.session.add(new_order)
    db.session.commit()
    flash('Purchase successful!', 'success')
    return redirect(url_for('index'))

@app.route('/view_active_bids')
@login_required
def view_active_bids():
    # Query for the active bids for the current user
    active_bids = Card.query.filter(Card.highest_bidder_id == current_user.id).all()
    return render_template('active_bids.html', active_bids=active_bids)

@app.route('/finalize_bid/<int:card_id>', methods=['POST'])
@login_required
def finalize_bid(card_id):
    card = Card.query.get_or_404(card_id)

    # Ensure the current user is the highest bidder
    if card.highest_bidder_id != current_user.id or card.highest_bid is None:
        flash('You are not the highest bidder.', 'danger')
        return redirect(url_for('card_detail', card_id=card_id))

    if not card.bidding_end_time or utc_now() < card.bidding_end_time or card.stock < 1:
        flash('This auction cannot be finalized yet.', 'danger')
        return redirect(url_for('card_detail', card_id=card_id))

    bid_cents = card.highest_bid_cents
    if not update_card(
        [Card.id == card_id, Card.highest_bidder_id == current_user.id,
         Card.highest_bid_cents == bid_cents, Card.stock >= 1, Card.bidding_end_time <= utc_now()],
        stock=Card.stock - 1, highest_bid_cents=None, highest_bidder_id=None
    ):
        db.session.rollback()
        flash('The auction changed. Please try again.', 'danger')
        return redirect(url_for('card_detail', card_id=card_id))
    db.session.add(Order(buyer_id=current_user.id, card_id=card_id, quantity=1, total_cents=bid_cents))
    db.session.commit()
    flash('Bid finalized successfully!', 'success')
    return redirect(url_for('index'))

@app.route('/remove_bid/<int:card_id>', methods=['POST'])
@login_required
def remove_bid(card_id):
    # Get the card and ensure the user is the highest bidder
    card = Card.query.get_or_404(card_id)
    if not card.bidding_end_time or utc_now() >= card.bidding_end_time:
        flash('Bids cannot be withdrawn after the auction closes.', 'danger')
        return redirect(url_for('view_active_bids'))

    # Find the bid associated with the current user
    bid = Bid.query.filter_by(card_id=card.id, user_id=current_user.id,
                              bid_cents=card.highest_bid_cents).order_by(Bid.id.desc()).first()

    if bid:
        # Ensure that the current user is the highest bidder
        if card.highest_bidder_id == current_user.id:
            # Delete the bid from the bids table
            previous = Bid.query.filter(Bid.card_id == card_id, Bid.id != bid.id).order_by(
                Bid.bid_cents.desc(), Bid.id.desc()).first()
            if not update_card(
                [Card.id == card_id, Card.highest_bidder_id == current_user.id,
                 Card.highest_bid_cents == bid.bid_cents, Card.bidding_end_time > utc_now()],
                highest_bidder_id=previous.user_id if previous else None,
                highest_bid_cents=previous.bid_cents if previous else None
            ):
                db.session.rollback()
                flash('The auction changed. Please try again.', 'danger')
                return redirect(url_for('view_active_bids'))
            db.session.delete(bid)
            db.session.commit()  # Commit the changes
            flash('Your bid has been removed.', 'success')
        else:
            flash('You cannot remove this bid.', 'danger')
    else:
        flash('You do not have an active bid on this card.', 'danger')

    return redirect(url_for('view_active_bids'))


@app.route('/my_listings', methods=['GET', 'POST'])
@login_required
def my_listings():
    cards = Card.query.filter_by(seller_id=current_user.id).all()  # Get the cards for the logged-in user
    return render_template('my_listings.html', cards=cards)

@app.route('/remove_listing/<int:card_id>', methods=['POST'])
@login_required
def remove_listing(card_id):
    listing = Card.query.get_or_404(card_id)
    if listing.seller_id != current_user.id:
        return '', 403
    result = db.session.execute(delete(Card).where(
        Card.id == card_id, Card.seller_id == current_user.id,
        ~Card.bids.any(), ~Card.orders.any()
    ).execution_options(synchronize_session=False))
    if result.rowcount != 1:
        db.session.rollback()
        flash('Listings with bid or order history cannot be removed.', 'danger')
    else:
        db.session.commit()
        flash('Listing removed successfully!', 'success')
    return redirect(url_for('my_listings'))


@app.route('/update_price/<int:card_id>', methods=['POST'])
@login_required
def update_price(card_id):
    card = Card.query.get_or_404(card_id)
    if card.seller_id != current_user.id:
        return '', 403
    new_price = positive_cents(request.form.get('new_price'))
    if new_price is None:
        flash('Invalid price.', 'danger')
    elif update_card([Card.id == card_id, Card.seller_id == current_user.id,
                      Card.highest_bidder_id.is_(None)], buy_out_cents=new_price):
        db.session.commit()
        flash('Price updated successfully!', 'success')
    else:
        db.session.rollback()
        flash('The listing changed or has an active bid.', 'danger')
    return redirect(url_for('my_listings'))


@app.route('/card/<int:card_id>')
def card_detail(card_id):
    card = Card.query.get_or_404(card_id)
    return render_template('card_detail.html', card=card)

@app.route('/place_bid/<int:card_id>', methods=['POST'])
@login_required
def place_bid(card_id):
    card = Card.query.get_or_404(card_id)
    bid_amount = positive_cents(request.form.get('bid_amount'))
    if (card.seller_id == current_user.id or card.stock < 1 or not card.bidding_end_time
            or utc_now() >= card.bidding_end_time or bid_amount is None):
        flash('This bid is invalid or the auction is closed.', 'danger')
        return redirect(url_for('card_detail', card_id=card.id))

    # Check if the bid_amount is greater than the current highest bid
    if update_card(
        [Card.id == card_id, Card.seller_id != current_user.id, Card.stock > 0,
         Card.bidding_end_time > utc_now(),
         or_(Card.highest_bid_cents.is_(None), Card.highest_bid_cents < bid_amount)],
        highest_bid_cents=bid_amount, highest_bidder_id=current_user.id
    ):
        new_bid = Bid(card_id=card_id, user_id=current_user.id, bid_cents=bid_amount)
        db.session.add(new_bid)

        db.session.commit()
        flash('Your bid has been placed successfully!', 'success')
    else:
        db.session.rollback()
        flash('Your bid must be higher than the current highest bid.', 'danger')

    return redirect(url_for('card_detail', card_id=card.id))
