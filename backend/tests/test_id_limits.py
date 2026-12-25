"""Every item_id and branch_id in the database must pass every check that stands in front of the cart (D-125).

The chat's tool schema allowed 60 characters for an item_id, but 768 real ones are longer (up to 82), so those dishes could be
shown in chat and never added. The ids come from the database here, so new data with longer ids fails this test, not a user."""

import re

import pytest

from app.agent.tools import _VALIDATORS, TOOLS, ToolContext, run_tool
from app.main import app
from app.mcp_cart import ADD_TO_CART
from app.tools import cart, menu

SCHEMAS = {**{n: t.parameters for n, t in TOOLS.items()}, "mcp add_to_cart": ADD_TO_CART}
KEYS = ("item_id", "branch_id")
PATTERNS = {"item_id": cart.ITEM_ID, "branch_id": menu.BRANCH_ID}
LONGEST_SEEN = "r-collection-o-209-sivarampalli-galaxy-hotal-n6847914868__chicken-dum-biryani-full"      # 82, in the 2026-09-30 data
REPORTED = "r-shree-santhosh-family-dhaba-n7025820902__chicken-dum-biryani"                              # 62


@pytest.fixture
def ids(db) -> dict[str, list[str]]:
    out = {"item_id": [r["item_id"] for r in db.execute("select item_id from public.menu_items").fetchall()],
           "branch_id": [r["branch_id"] for r in db.execute("select branch_id from public.branches").fetchall()]}
    assert len(out["item_id"]) > 20_000 and len(out["branch_id"]) > 1_000          # the real data, not an empty table
    return out


def api_limits() -> list[tuple[str, str, int | None]]:
    """(where, key, longest allowed) for every item_id and branch_id the API takes: bodies, paths and queries."""
    spec, out = app.openapi(), []

    def longest(schema: dict) -> int | None:
        return next((s["maxLength"] for s in [schema, *schema.get("anyOf", [])] if "maxLength" in s), None)
    for name, model in spec["components"]["schemas"].items():
        out += [(name, k, longest(p)) for k, p in model.get("properties", {}).items() if k in KEYS]
    for path, methods in spec["paths"].items():
        for method, route in methods.items():
            out += [(f"{method} {path}", p["name"], longest(p["schema"])) for p in route.get("parameters", []) if p["name"] in KEYS]
    return out


@pytest.mark.parametrize("key", KEYS)
def test_every_id_in_the_database_passes_every_tool(ids, key):
    checked, refused = 0, {}
    for name, schema in SCHEMAS.items():
        if key not in schema["properties"]:
            continue
        checked += 1
        validator = _VALIDATORS["add_to_cart"].evolve(schema=schema["properties"][key])
        if bad := [i for i in ids[key] if not validator.is_valid(i)]:
            refused[name] = (len(bad), max(bad, key=len))
    assert checked >= 3
    assert not refused


@pytest.mark.parametrize("key", KEYS)
def test_every_id_in_the_database_passes_the_cart_and_the_api(ids, key):
    assert not [i for i in ids[key] if not PATTERNS[key].match(i)]
    limits, longest = [x for x in api_limits() if x[1] == key], max(map(len, ids[key]))
    assert {"AddItem", "Rate", "delete /cart/items/{item_id}"} <= {w for w, _, _ in limits} if key == "item_id" else len(limits) >= 3
    assert not [x for x in limits if x[2] is None or x[2] < longest]


def test_the_chat_and_the_api_allow_the_same_item_id_length():
    in_tools = {n: s["properties"]["item_id"]["maxLength"] for n, s in SCHEMAS.items() if "item_id" in s["properties"]}
    assert set(in_tools.values()) == {n for _, k, n in api_limits() if k == "item_id"} == {cart.MAX_ITEM_ID}


@pytest.mark.parametrize("item_id", [REPORTED, LONGEST_SEEN])
def test_a_dish_with_a_long_id_goes_in_and_out_of_the_cart_from_chat(db, demo_users, item_id):
    uid = demo_users[0]
    db.execute("delete from public.user_preferences where user_id = %s", (uid,))
    db.execute("update public.carts set status = 'abandoned' where user_id = %s and status in ('open', 'confirmed')", (uid,))
    row = db.execute("""select branch_id, a.name as area from public.branches b join public.areas a using (area_id)
                        join public.menu_items m using (restaurant_id) where m.item_id = %s and b.open_for_demo""", (item_id,)).fetchone()
    branch = row["branch_id"]
    cart.set_delivery(db, uid, area=row["area"])            # near enough to deliver: only the id is tested here
    ids = {"item_id": item_id, "branch_id": branch}
    added = run_tool("add_to_cart", {**ids, "qty": 1}, ToolContext(conn=db, user_id=uid, user_message="add one"))
    assert added["status"] == "ok", added
    assert cart.remove_from_cart(db, uid, item_id, branch_id=branch)["status"] == "ok"


@pytest.mark.parametrize("item_id", ["r-a__" + "x" * 200, "r-" + "x" * 81 + "__biryani", "r-a__b'; drop table carts", "", 7])
def test_a_made_up_or_endless_id_is_still_refused(db, demo_users, item_id):
    ctx = ToolContext(conn=db, user_id=demo_users[0], user_message="add one")
    assert run_tool("add_to_cart", {"item_id": item_id, "branch_id": "b-n1", "qty": 1}, ctx)["status"] in ("invalid_arguments", "invalid_input")


def test_the_model_is_not_told_the_limit():
    """So changing it costs no tokens and leaves the tool list of the approved Day 2 run as it was."""
    from app.agent.tools import tool_schemas
    assert not re.search("maxLength|minLength", str(tool_schemas()))
