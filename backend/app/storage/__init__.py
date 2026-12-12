"""Server storage for signed-in shops (Supabase Postgres).

The engine stays pure: this package only loads a business's rows into the
existing `Book` model and writes what `ledger.commit()` produced, in one
transaction. Every query runs as the database role `cashflow_api` with the
signed-in user's JWT claims set, so row-level security applies to the API too.
"""
