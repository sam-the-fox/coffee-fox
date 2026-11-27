# coffee fox

yet another discord bot because i can't stop writing spaghetti

## running

1. `python3 -m venv .venv`
2. `source .venv/bin/activate` (or `activate.fish`)
3. `pip install -r requirements.txt`
4. fill out `.env`
5. `python main.py`

## developing

idk write good code i guess. no LLMs

use `scripts/gen-migration.sh "migration name"` to generate a new migration.
make sure to format the resulting file (including isort).  
if you disabled `MIGRATE_ONLINE`, use `scripts/migrate.sh` to migrate the database.

## license

GPL 3.0 only
