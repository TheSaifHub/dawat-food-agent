"""Planted bugs for dish ratings (v1.1 feature 2B, D-117). LOCAL database only.

    .venv\\Scripts\\python backend\\tests\\mutants_ratings.py [workers] [part of a name ...]

Unlike the older runners this one never edits the project: each worker has its own temporary copy of the code (no .env in it)
and its own copy of dawat_test (dawat_mutant_N), so several run at once. Each planted bug changes one line, in the code or in
migration 0020, and test_ratings.py must fail. The copies are removed at the end."""

import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.localdb import require_test_dsn  # noqa: E402

T, API, CART, CAT, ACC, CFG = (f"backend/app/{f}" for f in ("tools/ratings.py", "api/ratings.py", "api/cart.py", "api/catalog.py", "tools/account.py", "config.py"))
SQL = "backend/db/migrations/0020_dish_ratings.sql"
MUTANTS = [
    # the tool
    ("tool: 0 stars allowed", T, "not 1 <= stars <= 5", "not 0 <= stars <= 5"),
    ("tool: 6 stars allowed", T, "not 1 <= stars <= 5", "not 1 <= stars <= 6"),
    ("tool: True counts as 1 star", T, "isinstance(stars, bool) or not", "not"),
    ("tool: any user's order", T, "where o.order_id = %s and o.user_id = %s for update of o\"\"\", (oid, user_id))", "where o.order_id = %s for update of o\"\"\", (oid,))"),
    ("tool: the order is not locked", T, " for update of o\"\"\"", "\"\"\""),
    ("tool: the delivery clock is not advanced", T, "    tracking.advance(conn, user_id, oid) ", "    # "),
    ("tool: demo accounts pass", T, "    if o[\"demo\"]:", "    if False:"),
    ("tool: any order status passes", T, "o[\"status\"] != \"delivered\" or ", ""),
    ("tool: sample orders pass", T, " or o[\"is_sample\"]:", ":"),
    ("tool: a repeat uses up the edit", T, "if row is not None and row[\"stars\"] == stars:", "if not edit and row is not None and row[\"stars\"] == stars:"),
    ("tool: a second first rating acts as the edit", T, "    if not edit and row is not None:\n", "    edit = edit or row is not None\n    if False:\n"),
    ("tool: a locked rating is not refused", T, "    if edit and not row[\"can_edit\"]:", "    if False:"),
    ("tool: the window is 48 hours", T, "EDIT_HOURS = 24", "EDIT_HOURS = 48"),
    ("tool: can_edit ignores the edit count", T, "stars, edits = 0 and clock_timestamp()", "stars, clock_timestamp()"),
    ("tool: works with the switch off", T, "    if not config.DISH_RATINGS:\n        return False\n", ""),
    ("tool: a missing table is not noticed", T, "    return _table_seen\n", "    return True\n"),
    ("order page: everyone's stars", T, "where order_id = %s and user_id = %s) r", "where %s is not null and user_id <> %s) r"),
    ("order page: offered before delivery", T, "order[\"order_status\"] != \"delivered\" or ", ""),
    ("order page: offered to demo accounts", T, "    if conn.execute(\"select 1 from public.users where user_id = %s and (is_demo", "    if False and conn.execute(\"select 1 from public.users where user_id = %s and (is_demo"),
    ("menu: demo accounts count", T, " and not u.is_demo and u.demo_persona is null\n              order", "\n              order"),
    ("menu: a persona account counts", T, " and not u.is_demo and u.demo_persona is null\n              order", " and not u.is_demo\n              order"),
    ("menu: two decimals", T, "round(avg(latest.stars), 1)", "round(avg(latest.stars), 2)"),
    ("menu: the average is cut, not rounded", T, "round(avg(latest.stars), 1)", "trunc(avg(latest.stars), 1)"),
    ("menu: scored per restaurant, not per dish", T, "              where r.dish_id = any(%s)", "              where o.branch_id = '\" + menu['branch']['branch_id'] + \"' and r.dish_id = any(%s)"),
    ("menu: every rating counts (the old rule)", T, "distinct on (r.dish_id, r.user_id) r.dish_id", "r.dish_id"),
    ("menu: a person's first order counts", T, "o.created_at desc, o.order_no desc", "o.created_at, o.order_no"),
    ("menu: the last one TYPED counts", T, "o.created_at desc, o.order_no desc", "r.created_at desc"),
    ("menu: the last one TOUCHED counts", T, "o.created_at desc, o.order_no desc", "coalesce(r.edited_at, r.created_at) desc, o.created_at desc, o.order_no desc"),
    ("menu: the best stars count", T, "o.created_at desc, o.order_no desc", "r.stars desc"),
    ("menu: the lowest stars count", T, "o.created_at desc, o.order_no desc", "r.stars"),
    ("menu: a tie is left to chance", T, "o.created_at desc, o.order_no desc", "o.created_at desc, r.stars desc"),
    ("menu: count is ratings, not people", T, "count(*) as count\n", "(select count(*) from public.dish_ratings x where x.dish_id = latest.dish_id) as count\n"),
    ("menu: one person per dish", T, "distinct on (r.dish_id, r.user_id) r.dish_id, r.stars", "distinct on (r.dish_id) r.dish_id, r.stars"),
    ("menu: an unrated dish gets 5 stars", T, "{\"average\": None, \"count\": 0}", "{\"average\": 5.0, \"count\": 0}"),
    # the routes and the switch
    ("route: there with the switch off", API, "    if not config.DISH_RATINGS:", "    if False:"),
    ("route: the first rating may edit", API, "body.stars, edit=False)", "body.stars, edit=True)"),
    ("route: the change is a first rating", API, "body.stars, edit=True)", "body.stars, edit=False)"),
    ("route: 4.0 and \"4\" accepted", API, ", strict=True)", ")"),
    ("route: the order page has no ratings", CART, "respond(add_to_order(conn, user.user_id, track_order(conn, user.user_id, order_id)))", "respond(track_order(conn, user.user_id, order_id))"),
    ("route: the menu has no ratings", CAT, "respond(add_to_menu(conn, get_menu(conn, branch_id, category=category, is_veg=is_veg, max_spice=max_spice, max_price=max_price)))", "respond(get_menu(conn, branch_id, category=category, is_veg=is_veg, max_spice=max_spice, max_price=max_price))"),
    ("switch: on by default", CFG, "(blank_to_none(os.getenv(\"DISH_RATINGS\")) or \"0\")", "(blank_to_none(os.getenv(\"DISH_RATINGS\")) or \"1\")"),
    # deleting an account
    ("delete: needs the table", ACC, " if t not in absent}", "}"),
    ("delete: the leftover list forgets ratings", ACC, "    \"dish_ratings\": \"select count(*) as n from public.dish_ratings where user_id = %s\",\n", ""),
    # the database's own guard
    ("db: another user's order", SQL, "if not found or o.user_id <> new.user_id then", "if not found then"),
    ("db: demo accounts", SQL, "  if o.demo then", "  if false then"),
    ("db: a persona account", SQL, "(u.is_demo or u.demo_persona is not null) as demo", "u.is_demo as demo"),
    ("db: any order status", SQL, "o.status <> 'delivered' or ", ""),
    ("db: sample orders", SQL, " or o.is_sample then", " then"),
    ("db: a dish that was not ordered", SQL, "where i.order_id = new.order_id and m.dish_id = new.dish_id)", "where i.order_id = new.order_id)"),
    ("db: stars 0 to 6", SQL, "check (stars between 1 and 5)", "check (stars between 0 and 6)"),
    ("db: two ratings of one dish on one order", SQL, "  check ((edits = 1) = (edited_at is not null)),\n  unique (order_id, dish_id)", "  check ((edits = 1) = (edited_at is not null))"),
    ("db: the insert picks its own time", SQL, "  new.created_at := now();\n", ""),
    ("db: the insert picks its edit count", SQL, "  new.edits := 0;  ", "  -- "),
    ("db: a second edit", SQL, "    if old.edits <> 0 then", "    if false then"),
    ("db: an edit after 24 hours", SQL, "interval '24 hours' then", "interval '240 hours' then"),
    ("db: the edit is not counted", SQL, "    new.edits := 1;\n    new.edited_at := clock_timestamp();\n", ""),
    ("db: the start time can be moved", SQL, "    if (new.rating_id, new.user_id, new.order_id, new.dish_id, new.created_at)\n       is distinct from (old.rating_id, old.user_id, old.order_id, old.dish_id, old.created_at) then", "    if (new.rating_id, new.user_id, new.order_id, new.dish_id)\n       is distinct from (old.rating_id, old.user_id, old.order_id, old.dish_id) then"),
    ("db: a rating can be deleted to rate again", SQL, "    raise exception 'rating refused: a rating goes only with its account' using errcode = 'check_violation';", "    return old;"),
    ("db: anyone's delete allowance works", SQL, "current_setting('dawat.deleting_account', true) = old.user_id::text", "coalesce(current_setting('dawat.deleting_account', true), '') <> ''"),
    ("db: open to the browser roles", SQL, "revoke all on public.dish_ratings from anon, authenticated;", "grant select on public.dish_ratings to anon, authenticated;"),
    ("db: no row level security", SQL, "alter table public.dish_ratings enable row level security;", ""),
]
TESTS = "backend/tests/test_ratings.py"          # another runner may reuse main() with its own MUTANTS and TESTS (mutants_search)
DROP = "drop table if exists public.dish_ratings cascade; drop function if exists public.dish_ratings_guard() cascade;"


def read(p):
    return p.read_bytes().decode("utf-8").replace("\r\n", "\n")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    n = int(args.pop(0)) if args and args[0].isdigit() else 3
    chosen = [m for m in MUTANTS if not args or any(a in m[0] for a in args)]
    bad = [m[0] for m in chosen if read(ROOT / m[1]).count(m[2]) != 1]
    if bad:
        sys.exit(f"patterns not found exactly once: {bad}")
    dsn = require_test_dsn()
    admin = psycopg.connect(make_conninfo(dsn, dbname="postgres"), autocommit=True)
    tmp = Path(tempfile.mkdtemp(prefix="dawat_mutants_"))
    names, free = [], Queue()
    skip = shutil.ignore_patterns(".env*", "__pycache__", ".venv", "*.log", "node_modules")
    for i in range(n):
        name, home = f"dawat_mutant_{i}", tmp / str(i)
        admin.execute(sql.SQL("create database {} template {}").format(sql.Identifier(name), sql.Identifier(conninfo_to_dict(dsn)["dbname"])))
        names.append(name)
        admin.execute(sql.SQL("alter database {} set timezone to 'UTC'").format(sql.Identifier(name)))
        admin.execute(sql.SQL('alter database {} set search_path to "$user", public, extensions').format(sql.Identifier(name)))
        for d in ("backend", "data_pipeline", "evals", "data/reference"):
            shutil.copytree(ROOT / d, home / d, ignore=skip)
        free.put((home, make_conninfo(dsn, dbname=name)))

    def tests(home, db):
        env = {**os.environ, "TEST_DATABASE_URL": db, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
        r = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "--tb=line", "-p", "no:cacheprovider", *([TESTS] if isinstance(TESTS, str) else TESTS)],
                           cwd=home, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        lines = r.stdout.strip().splitlines()
        return r.returncode, next((x[:150] for x in lines if x.startswith(("FAILED", "ERROR"))), lines[-1] if lines else r.stderr[-300:])

    def one(m):
        name, rel, old, new = m
        home, db = free.get()
        try:
            p, good = home / rel, read(home / rel)
            p.write_text(good.replace(old, new), encoding="utf-8")
            try:
                if rel == SQL:
                    with psycopg.connect(db) as c:
                        c.execute(DROP + good.replace(old, new))
                code, why = tests(home, db)
            finally:
                p.write_text(good, encoding="utf-8")
                with psycopg.connect(db) as c:                       # a clean table for the next one, whatever this one left
                    c.execute(DROP + read(home / SQL))
                    c.execute("""delete from public.orders where user_id in (select user_id from public.users where display_name = 'Rating Race');
                                 delete from public.carts where user_id in (select user_id from public.users where display_name = 'Rating Race');
                                 delete from public.users where display_name = 'Rating Race'""")
        finally:
            free.put((home, db))
        # exit 1 = a test failed (caught); anything else (a collection error, a crash) is not a catch
        print(f"{'caught' if code == 1 else 'MISSED' if code == 0 else 'BROKEN'} {name}   [{why}]", flush=True)
        return name if code != 1 else None

    try:
        home, db = free.get()
        code, why = tests(home, db)
        free.put((home, db))
        print("baseline:", why, flush=True)
        if code:
            sys.exit("the baseline fails; nothing was tried")
        with ThreadPoolExecutor(n) as pool:
            missed = [x for x in pool.map(one, chosen) if x]
        print(f"\n{len(chosen) - len(missed)} of {len(chosen)} caught; not caught: {missed or 'none'}")
        return 1 if missed else 0
    finally:
        for name in names:
            admin.execute(sql.SQL("drop database if exists {} with (force)").format(sql.Identifier(name)))
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
