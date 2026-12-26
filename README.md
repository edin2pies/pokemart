# Pokemart

Pokemart is a Flask marketplace prototype for Pokémon cards. Users can register, list cards, search listings, place bids, and record buy-outs.

## Local setup

Use Python 3.12. On Windows PowerShell, run these commands from the project folder.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If the local virtual environment already exists, skip its creation. Calling its Python directly avoids PowerShell activation restrictions.

Create a `.env` file with a random secret. Generate one with the command below and put the result in `SECRET_KEY`.

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

The default database is a new SQLite file under `instance/pokemart-dev.sqlite`. You can override it with `SQLALCHEMY_DATABASE_URI` in `.env`. Existing database files are left untouched.

For a fresh database, initialize it and start the app.

```powershell
.\.venv\Scripts\python.exe -m flask --app app init-db
.\.venv\Scripts\python.exe -m flask --app app run
```

The initializer refuses to modify a nonempty database and runs the migrations from the initial schema. For an existing database, make a backup and review its revision before running `python -m flask --app app db upgrade`. Historical upgrades stop if they encounter cart data that would otherwise be removed. The cents migration rounds legacy amounts to the nearest cent and rejects invalid amounts.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests use an in-memory database. They cover purchases, ownership, input validation, auction deadlines, bid withdrawal, and CSRF protection.

## Current limitations

This is a prototype. Orders are recorded locally and no payment provider is integrated. Prices are stored as integer cents. Purchases, bids, and auction finalization use guarded database updates to prevent conflicting writes. Test the database engine and transaction behavior under production load before deployment.

The repository historically tracked database files and Python bytecode. These files are being removed from version control while local copies are preserved. Older Git commits still contain them. Review those copies for private information before deciding whether to rewrite Git history. Keep secrets in `.env` and configure a production WSGI server and secure cookies before deployment.
