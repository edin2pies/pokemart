from flask import Flask, render_template, redirect, url_for, flash, request
from models import db, User, Card, Order, utc_now
from forms import RegistrationForm, LoginForm, CardForm
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from flask_migrate import Migrate, upgrade
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import inspect
import click
from config import Config
from werkzeug.security import generate_password_hash, check_password_hash
import os
import sys

app = Flask(__name__)
app.config.from_object(Config)

# Initialize extensions
db.init_app(app)
csrf = CSRFProtect(app)
migrate = Migrate(app, db)
login_manager = LoginManager()
login_manager.login_view = 'login'
login_manager.init_app(app)

@app.context_processor
def template_globals():
    return {'now_utc': utc_now(), 'current_year': utc_now().year}

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

# Import routes after initializing extensions to avoid circular imports
if __name__ == '__main__':
    sys.modules.setdefault('app', sys.modules[__name__])
import routes

@app.cli.command('init-db')
def init_db():
    """Initialize an empty database at the current schema revision."""
    if inspect(db.engine).get_table_names():
        raise click.ClickException('Database is not empty. Back it up and review migrations first.')
    upgrade(revision='head')
    click.echo('Database initialized.')

if __name__ == '__main__':
    app.run()
