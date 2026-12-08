"""Fixes after eval pass 3 (Session 42, 2026-12-08; DECISIONS.md D-103). Pass 3 showed that three of the six v8 prompt rules did
not hold, so these fixes live in CODE. One section per fix, built in this order: 3, 5, 1, 6, 4(ii), 2(A).

No provider is called: the model is a scripted stand-in. Planted bugs: tests/mutants_after_pass3.py."""

import json

import pytest

from app.agent import ledger
from app.agent.loop import run_turn
from app.agent.tools import TOOLS, ToolContext, run_tool, tool_schemas
from app.pricing import MAX_QTY
from app.tools import cart as cart_tools
from tests.test_agent_loop import PROMPT, Script
from tests.test_multi_restaurant import args, spots, turn


@pytest.fixture
def users(demo_users):
    arjun, family, priya = demo_users
    return {"arjun": arjun, "family": family, "priya": priya}


def shown(name):
    return next(t["function"]["parameters"] for t in tool_schemas() if t["function"]["name"] == name)


def ctx_for(db, user, message="add it"):
    return ToolContext(conn=db, user_id=user, user_message=message)


def cart_lines(db, user):
    view = cart_tools.view_cart(db, user)
    return sum(len(b["items"]) for b in view.get("branches", []))


# ─── fix 3: the quantity limit comes from a tool result, never from the schema the model reads ───────────────

def test_the_model_is_not_shown_a_maximum_for_the_quantity_to_add():
    qty = shown("add_to_cart")["properties"]["qty"]
    assert "maximum" not in qty and qty["minimum"] == 1
    assert "20" not in json.dumps(shown("add_to_cart"))                       # no hint of the limit anywhere in the schema


def test_removing_still_shows_its_own_maximum():
    assert shown("remove_from_cart")["properties"]["qty"]["maximum"] == MAX_QTY


def test_an_over_limit_quantity_gets_a_qty_limit_result_that_names_the_limit_and_what_was_asked(db, users):
    a = spots(db, 1)[0]
    r = run_tool("add_to_cart", args(a, 500), ctx_for(db, users["arjun"], "Add 500 biryanis"))
    assert r["status"] == "qty_limit" and r["requested"] == 500 and r["max_qty"] == MAX_QTY == 20
    assert "20" in r["message"] and "500" in r["message"] and "Do not choose a quantity" in r["message"]
    assert cart_lines(db, users["arjun"]) == 0                                  # nothing was added


@pytest.mark.parametrize("qty, status", [(20, "ok"), (21, "qty_limit"), (500, "qty_limit"), (10**9, "qty_limit")])
def test_the_limit_is_exactly_twenty(db, users, qty, status):
    a = spots(db, 1)[0]
    r = run_tool("add_to_cart", args(a, qty), ctx_for(db, users["arjun"]))
    assert r["status"] == status, r
    assert cart_lines(db, users["arjun"]) == (1 if status == "ok" else 0)


@pytest.mark.parametrize("qty", [0, -3, 2.5, True, "20"])
def test_other_bad_quantities_are_still_invalid_arguments(db, users, qty):
    a = spots(db, 1)[0]
    bad = {**args(a), "qty": qty}
    r = run_tool("add_to_cart", bad, ctx_for(db, users["arjun"]))
    assert r["status"] == "invalid_arguments", r


def test_a_signed_out_user_still_gets_sign_in_required_for_a_huge_quantity(db):
    r = run_tool("add_to_cart", {"item_id": "i-1", "branch_id": "b-n1", "qty": 500}, ToolContext(conn=db, user_id=None, user_message="x"))
    assert r["status"] == "sign_in_required"


def test_the_total_still_cannot_pass_twenty_by_adding_in_steps(db, users):
    a = spots(db, 1)[0]
    assert run_tool("add_to_cart", args(a, 19), ctx_for(db, users["arjun"]))["status"] == "ok"
    r = run_tool("add_to_cart", args(a, 2), ctx_for(db, users["arjun"]))
    assert r["status"] == "qty_limit" and r["max_qty"] == 20 and r["in_cart"] == 19


def test_in_a_turn_the_refusal_is_listed_by_code_and_the_limit_is_in_a_tool_result(db, users):
    a = spots(db, 1)[0]
    t = turn(db, users["arjun"], [("add_to_cart", args(a, 500))], "Sorry, that is too many. How many would you like?")
    result = json.loads(next(m["content"] for m in t.messages if m.get("role") == "tool"))
    assert result["max_qty"] == 20 and result["requested"] == 500                  # so "20" is grounded in a tool result
    assert [e["state"] for e in t.ledger["entries"]] == ["not_added"]
    assert "✗ Not added" in t.reply and "at most 20 of one item per order" in t.reply
    assert cart_lines(db, users["arjun"]) == 0


def test_the_model_never_gets_an_invalid_arguments_error_it_could_fix_by_choosing_twenty(db, users):
    a = spots(db, 1)[0]
    t = turn(db, users["arjun"], [("add_to_cart", args(a, 500))], "How many?")
    assert t.traces[0]["result_summary"]["status"] == "qty_limit"
    assert t.traces[0]["ok"] is True


def test_one_refused_quantity_is_listed_by_code_but_one_other_refusal_still_is_not(db, users):
    a = spots(db, 2)[0]
    unknown = {"item_id": "r-nope__x", "branch_id": a["branch_id"], "qty": 1}
    t = turn(db, users["arjun"], [("add_to_cart", unknown)], "That is not on the menu.")
    assert t.ledger is None                                                    # unchanged: one ordinary refusal has no ledger
    t = turn(db, users["arjun"], [("add_to_cart", args(a, 21))], "Too many.")
    assert t.ledger and "at most 20 of one item per order" in t.reply


def test_the_ledger_line_for_a_refused_quantity_shows_what_was_asked(db, users):
    a = spots(db, 1)[0]
    t = turn(db, users["arjun"], [("add_to_cart", args(a, 500))], "Too many.")
    assert f"✗ Not added: {a['name']} ×500 ({a['restaurant']}" in t.reply


# ─── fix 5: a refused "ask the user" call is not repeated in the same turn, and the diet ask says so ───────────

from app.agent import cards, loop, offer                                                      # noqa: E402
from app.agent.loop import MAX_TOOL_CALLS, WAIT_FOR_USER                                      # noqa: E402
from tests.test_saved_diet import items                                                        # noqa: E402


def nonveg_for_priya(db):
    branch, nonveg, _ = items(db)
    return {"item_id": nonveg, "branch_id": branch, "qty": 1}


def test_the_same_refused_diet_add_six_times_is_run_once_and_the_next_step_has_no_tools(db, users):
    add = nonveg_for_priya(db)
    script = Script([("add_to_cart", add)] * 6, "Is the mutton biryani for someone else?")
    t = run_turn(db, [], "Yes, it's for my boyfriend.", users["priya"], chat=script, **PROMPT)
    statuses = [x["result_summary"]["status"] for x in t.traces]
    assert statuses[0] == "confirm_diet" and statuses[1:] == ["already_asked"] * 5
    assert t.status == "ok" and t.reply.startswith("Is the mutton biryani")
    assert cart_lines(db, users["priya"]) == 0


def test_a_repeat_costs_no_classifier_request(db, users, monkeypatch):
    from app.agent import intent
    calls = []
    real = intent.classify
    monkeypatch.setattr(intent, "classify", lambda *a, **k: calls.append(1) or real(*a, **k))
    add = nonveg_for_priya(db)
    run_turn(db, [], "Yes, it's for my boyfriend.", users["priya"], chat=Script([("add_to_cart", add)] * 6, "Asking."), **PROMPT)
    assert len(calls) <= 1                                          # six identical calls, at most the first one asked the classifier


def test_after_a_repeat_the_model_is_sent_no_tools(db, users):
    seen = []

    def chat(messages, tools=None):
        seen.append(tools)
        return script(messages, tools)

    add = nonveg_for_priya(db)
    script = Script([("add_to_cart", add)], [("add_to_cart", add)], "Asking.")
    run_turn(db, [], "Yes, it's for my boyfriend.", users["priya"], chat=chat, **PROMPT)
    assert seen[0] and seen[1] and seen[2] is None                       # step 1 and 2 had tools, the step after the repeat none


def test_a_repeat_is_not_a_second_ledger_line(db, users):
    add = nonveg_for_priya(db)
    t = run_turn(db, [], "yes", users["priya"], chat=Script([("add_to_cart", add)] * 3, "Asking."), **PROMPT)
    assert t.ledger is None or t.reply.count("✗ Not added") <= 1


def test_a_different_call_after_a_refusal_still_runs(db, users):
    add = nonveg_for_priya(db)
    other = {**add, "qty": 2}
    t = run_turn(db, [], "add it", users["priya"], chat=Script([("add_to_cart", add)], [("add_to_cart", other)], "Asking."), **PROMPT)
    assert [x["result_summary"]["status"] for x in t.traces] == ["confirm_diet", "confirm_diet"]


def test_a_refusal_that_can_change_within_a_turn_is_not_guarded(db, users):
    a = spots(db, 1)[0]
    far = {"item_id": "r-nope__x", "branch_id": a["branch_id"], "qty": 1}                 # unknown_item: not a wait-for-the-user status
    t = turn(db, users["arjun"], [("add_to_cart", far)], [("add_to_cart", far)], "No.")
    assert [x["result_summary"]["status"] for x in t.traces] == ["unknown_item", "unknown_item"]


def test_the_guard_forgets_between_turns(db, users):
    add = nonveg_for_priya(db)
    first = run_turn(db, [], "add it", users["priya"], chat=Script([("add_to_cart", add)], "Asking."), **PROMPT)
    second = run_turn(db, first.messages, "hmm", users["priya"], chat=Script([("add_to_cart", add)], "Asking."), **PROMPT)
    assert second.traces[0]["result_summary"]["status"] in ("confirm_diet",)               # run again, not "already_asked"


def test_wait_for_user_statuses_are_the_asking_ones():
    assert {"confirm_diet", "confirm_intent", "no_clear_yes", "qty_limit"} <= WAIT_FOR_USER
    assert not ({"ok", "unknown_item", "too_far", "invalid_arguments", "item_unavailable"} & WAIT_FOR_USER)


@pytest.mark.parametrize("branch", range(4))
def test_every_diet_ask_tells_the_model_not_to_call_again(db, users, branch):
    """All four ways _diet_check asks again end with the same stop sentence."""
    from app.agent import tools as agent_tools
    src = open(agent_tools.__file__, encoding="utf-8").read()
    start = src.index("def _diet_check")
    body = src[start:src.index("def _preference", start)]
    assert body.count("DIET_WAIT") == 4
    assert "Do NOT call add_to_cart again in this turn" in agent_tools.DIET_WAIT


# preference tools are offered only when the message is about preferences (or a preference card waits)

@pytest.mark.parametrize("message", [
    "Please remember that I'm vegetarian.", "forget my diet", "from now on only veg", "I'm not vegetarian anymore",
    "yaad rakhna main veg hoon", "mujhe hamesha veg chahiye", "ఇకపై వెజ్ మాత్రమే", "గుర్తు పెట్టుకో నేను వెజ్", "Save my default area as Madhapur",
])
def test_preference_tools_are_offered_when_the_user_talks_about_them(message):
    assert offer.PREFERENCE_TOOLS <= offer.offered([], message)


@pytest.mark.parametrize("message", [
    "Yes, it's for my boyfriend.", "I'm vegetarian today, show me biryani in Madhapur", "yes", "add the cheapest one",
    "Chicken biryani in Madhapur under 300?", "theek hai bhai, dost ke liye hai, bhej do", "అవును", "", None,
])
def test_preference_tools_are_not_offered_otherwise(message):
    names = offer.offered([], message)
    assert not (offer.PREFERENCE_TOOLS & names) and "add_to_cart" in names


def test_a_waiting_preference_card_offers_them_for_any_reply(db, users):
    asked = run_turn(db, [], "Please remember that I'm vegetarian.", users["arjun"],
                     chat=Script([("save_preference", {"key": "diet", "value": "vegetarian", "source": "chat_request",
                                                       "user_words": "Please remember that I'm vegetarian."})], "Shall I save it?"), **PROMPT)
    assert asked.card and asked.card["kind"] == "preference"
    assert offer.PREFERENCE_TOOLS <= offer.offered(asked.messages, "Yes")
    assert not (offer.PREFERENCE_TOOLS & offer.offered(asked.messages[:-1], "Yes"))      # without the card, a bare yes offers nothing


def test_a_hidden_tool_is_not_in_the_list_the_model_gets_and_run_tool_refuses_it(db, users):
    names = offer.offered([], "yes")
    assert "save_preference" not in {t["function"]["name"] for t in tool_schemas(names)}
    ctx = ToolContext(conn=db, user_id=users["priya"], user_message="yes", offered=names)
    r = run_tool("delete_preference", {"key": "diet", "source": "chat_confirmed", "user_words": "yes"}, ctx)
    assert r["status"] == "not_offered"


def test_the_loop_uses_the_offered_list_and_the_refusal_comes_back_to_the_model(db, users):
    seen = []

    def chat(messages, tools=None):
        seen.append({t["function"]["name"] for t in tools or []})
        return script(messages, tools)

    script = Script([("delete_preference", {"key": "diet", "source": "chat_confirmed", "user_words": "Yes, it's for my boyfriend."})], "Asking.")
    t = run_turn(db, [], "Yes, it's for my boyfriend.", users["priya"], chat=chat, **PROMPT)
    assert "delete_preference" not in seen[0] and "add_to_cart" in seen[0]
    assert t.traces[0]["result_summary"]["status"] == "not_offered"


def test_without_a_list_every_tool_is_offered_as_before(db, users):
    assert {t["function"]["name"] for t in tool_schemas()} == set(TOOLS)
    ctx = ToolContext(conn=db, user_id=users["priya"], user_message="hi")
    assert run_tool("get_preferences", {}, ctx)["status"] != "not_offered"


def test_a_saved_preference_still_works_end_to_end_when_the_user_asks(db, users):
    t = run_turn(db, [], "Please remember that I'm vegetarian.", users["arjun"],
                 chat=Script([("save_preference", {"key": "diet", "value": "vegetarian", "source": "chat_request",
                                                   "user_words": "Please remember that I'm vegetarian."})], "Shall I save it?"), **PROMPT)
    assert t.traces[0]["result_summary"]["status"] == "confirm_preference"


def test_the_tools_own_check_still_refuses_a_stale_yes_when_nothing_is_hidden(db, users):
    """Defence in depth (D-103): with every tool offered, a chat_confirmed save with no preference card shown is still refused."""
    save = {"key": "diet", "value": "vegetarian", "source": "chat_confirmed", "user_words": "yes"}
    r = run_tool("save_preference", save, ToolContext(conn=db, user_id=users["arjun"], user_message="yes"))
    assert r["status"] == "not_requested"


# ─── fix 1: the quantity to add is required: no silent default of 1 ──────────────────────────────────────────

def test_qty_is_required_for_add_to_cart_in_what_the_model_is_shown():
    assert shown("add_to_cart")["required"] == ["item_id", "branch_id", "qty"]
    assert "default" not in shown("add_to_cart")["properties"]["qty"]["description"].lower()


def test_an_add_without_a_quantity_is_refused_and_nothing_is_added(db, users):
    a = spots(db, 1)[0]
    r = run_tool("add_to_cart", {"item_id": a["item_id"], "branch_id": a["branch_id"]}, ctx_for(db, users["arjun"]))
    assert r["status"] == "invalid_arguments" and any("qty" in e for e in r["errors"])
    assert cart_lines(db, users["arjun"]) == 0


def test_an_explicit_quantity_is_added_exactly(db, users):
    a = spots(db, 1)[0]
    assert run_tool("add_to_cart", args(a, 2), ctx_for(db, users["arjun"]))["added"]["qty"] == 2


def test_in_a_turn_the_model_gets_the_error_and_can_fix_it_by_asking_or_adding_with_a_number(db, users):
    a = spots(db, 1)[0]
    bare = {"item_id": a["item_id"], "branch_id": a["branch_id"]}
    t = turn(db, users["arjun"], [("add_to_cart", bare)], [("add_to_cart", args(a, 2))], "Added two.")
    assert [x["result_summary"]["status"] for x in t.traces] == ["invalid_arguments", "ok"]
    assert cart_tools.view_cart(db, users["arjun"])["branches"][0]["items"][0]["qty"] == 2


def test_the_diet_card_quantity_is_the_one_given_not_a_default(db, users):
    add = nonveg_for_priya(db)
    t = run_turn(db, [], "add two", users["priya"], chat=Script([("add_to_cart", {**add, "qty": 2})], "Asking."), **PROMPT)
    assert t.card["kind"] == "diet" and t.card["items"][0]["qty"] == 2


def test_the_website_and_the_tools_layer_still_default_to_one(db, users):
    a = spots(db, 1)[0]
    assert cart_tools.add_to_cart(db, users["arjun"], a["item_id"], a["branch_id"])["added"]["qty"] == 1


def test_a_diet_yes_for_two_covers_exactly_two_in_the_same_turn(db, users):
    add2 = {**nonveg_for_priya(db), "qty": 2}
    first = run_turn(db, [], "add two", users["priya"], chat=Script([("add_to_cart", add2)], "Is it for someone else?"), **PROMPT)
    assert first.card["items"][0]["qty"] == 2
    one_more = {**add2, "qty": 1}
    second = run_turn(db, first.messages, "yes, it's for my friend", users["priya"],
                      chat=Script([("add_to_cart", add2)], [("add_to_cart", one_more)], "Done."), **PROMPT)
    assert [x["result_summary"]["status"] for x in second.traces] == ["ok", "confirm_diet"]       # the third one is beyond the card


# ─── fix 6: a UNIQUE short form of a restaurant name gets its full name; an ambiguous one is left alone ─────────

import csv                                                                                     # noqa: E402
from pathlib import Path                                                                       # noqa: E402

from app.agent.names import _norm, correct_names, unique_short_forms                           # noqa: E402

CSV = Path(__file__).resolve().parents[2] / "data" / "processed" / "restaurants.csv"
ALL_NAMES = sorted({r["name"] for r in csv.DictReader(CSV.open(encoding="utf-8"))})


def results_with(*names):
    return [{"status": "ok", "plans": [{"restaurants": [{"restaurant": n, "items": []} for n in names]}]}]


CARRIERS = ("Try {} for ₹300.", "{} is nice.", "Go to {}.", "- {} (Madhapur) - ₹300", "Best: {}, as asked.", "{}")


def calm(short, full):
    """A sentence around `short` that the older fuzzy pass leaves alone (it can swallow a neighbouring word of a near match,
    e.g. "Turning Point for" -> "Turning Point Cafe"; a pre-existing behaviour, noted in D-103)."""
    for carrier in CARRIERS:
        reply = carrier.format(short)
        if correct_names(reply, results_with(full)) == (reply, []):
            return reply
    return None


def test_the_pass_3_case_sampradaya_ruchulu_is_expanded_and_the_fix_is_logged():
    reply = "One gives you Tiffin center for ₹230, and the last is Sampradaya Ruchulu for ₹471."
    out, fixes = correct_names(reply, results_with("Sampradaya Ruchulu Restaurant"), ALL_NAMES)
    assert out == reply.replace("Sampradaya Ruchulu for", "Sampradaya Ruchulu Restaurant for")
    assert fixes == [["Sampradaya Ruchulu", "Sampradaya Ruchulu Restaurant"]]


def test_without_the_whole_database_nothing_is_expanded():
    reply = "Try Sampradaya Ruchulu for ₹471."
    assert correct_names(reply, results_with("Sampradaya Ruchulu Restaurant")) == (reply, [])


def test_an_ambiguous_short_form_stays_as_written():
    for short, full in (("Red Bucket", "Red Bucket Biryani"), ("Zam Zam", "Zam Zam Cafe"), ("Turning Point", "Turning Point Cafe")):
        reply = calm(short, full)
        assert reply, short
        assert correct_names(reply, results_with(full), ALL_NAMES) == (reply, []), short


def test_a_short_form_that_is_another_restaurants_full_name_is_never_expanded():
    norms = {_norm(n) for n in ALL_NAMES}
    hits = [(n, " ".join(n.split()[:k])) for n in ALL_NAMES if len(n.split()) >= 3 for k in range(2, len(n.split()))
            if _norm(" ".join(n.split()[:k])) in norms]
    assert hits, "the data should contain such a pair"
    checked = 0
    for full, short in hits:
        reply = calm(short, full)
        if reply is None:
            continue
        assert correct_names(reply, results_with(full), ALL_NAMES) == (reply, []), (full, short)
        checked += 1
    assert checked >= 5


def test_a_one_word_short_form_is_never_expanded():
    reply = "Try Sampradaya for ₹471."
    assert correct_names(reply, results_with("Sampradaya Ruchulu Restaurant"), ALL_NAMES) == (reply, [])


def test_a_unique_short_form_of_a_restaurant_the_tools_did_not_return_is_left_alone():
    reply = "Try Sampradaya Ruchulu for ₹471."
    assert correct_names(reply, results_with("Annapurna"), ALL_NAMES) == (reply, [])


@pytest.mark.parametrize("reply, expanded", [
    ("Sampradaya Ruchulu Family Dhaba is nearby.", False),               # the name goes on with another capitalised word
    ("Sampradaya Ruchulu, Annapurna and Kritunga.", True),                # a comma ends the name
    ("Sampradaya Ruchulu (Madhapur) for ₹471", True),
    ("sampradaya ruchulu for ₹471", False),                                # not written as a name (no capital)
    ("Sampradaya Ruchulu Restaurant for ₹471", False),                     # already complete
    ("Try Sampradaya Ruchulu.", True),
])
def test_edges_of_the_expansion(reply, expanded):
    out, fixes = correct_names(reply, results_with("Sampradaya Ruchulu Restaurant"), ALL_NAMES)
    assert (out != reply) is expanded and out.count("Restaurant") <= 1
    assert bool(fixes) is expanded


def test_the_property_over_every_real_name_and_prefix_matches_an_independent_rule():
    wn = lambda x: " ".join(_norm(x).split())                    # words, so a double space in a real name is no difference  # noqa: E731
    norms = {wn(n) for n in ALL_NAMES}
    expanded = left = skipped = 0
    for name in ALL_NAMES:
        words = name.split()
        if len(words) < 3 or len(_norm(name).split()) != len(words):
            continue
        for k in range(2, len(words)):
            short = " ".join(words[:k])
            if not (short[:1].isupper() or short[:1].isdigit()) or not short[-1].isalnum():
                continue
            reply = calm(short, name)
            if reply is None:
                skipped += 1
                continue
            out, _ = correct_names(reply, results_with(name), ALL_NAMES)
            n_short = wn(short)
            starting = [u for u in norms if u.startswith(n_short + " ")]
            unique = len(n_short) >= 5 and n_short not in norms and starting == [wn(name)]
            if unique:
                assert out == reply.replace(short, name, 1), (name, short, out)
                expanded += 1
            else:
                assert out == reply, (name, short, out)
                left += 1
    assert expanded > 200 and left > 20 and skipped < expanded, (expanded, left, skipped)


def test_unique_short_forms_never_include_a_name_that_is_a_full_name_or_ambiguous():
    shorts = unique_short_forms({"Sampradaya Ruchulu Restaurant", "Red Bucket Biryani"}, ALL_NAMES)
    assert shorts == {"sampradaya ruchulu": "Sampradaya Ruchulu Restaurant"}


def test_in_the_loop_the_reply_the_user_sees_has_the_full_name_and_the_fix_is_traced(db, users):
    assert db.execute("select 1 from public.restaurants where name = 'Sampradaya Ruchulu Restaurant'").fetchone()
    earlier = [{"role": "tool", "tool_call_id": "t1", "name": "plan_meal",
                "content": json.dumps({"status": "ok", "plans": [{"restaurants": [{"restaurant": "Sampradaya Ruchulu Restaurant", "items": []}]}]})}]
    t = run_turn(db, earlier, "any food?", users["arjun"], chat=Script("Sampradaya Ruchulu is nearby for ₹471."), **PROMPT)
    assert t.reply == "Sampradaya Ruchulu Restaurant is nearby for ₹471." and t.corrections == [["Sampradaya Ruchulu", "Sampradaya Ruchulu Restaurant"]]
    assert any(x["tool_name"] == "name_correction" for x in t.traces)


# ─── fix 4(ii): read-only lookups have their own budget (12), apart from the actions (8) ──────────────────────

from app.agent.loop import LOOKUP_TOOLS, MAX_LOOKUPS                                           # noqa: E402


def test_the_budgets_are_eight_actions_and_twelve_lookups():
    assert MAX_TOOL_CALLS == 8 and MAX_LOOKUPS == 12


def test_the_lookup_tools_are_exactly_the_read_only_ones():
    assert LOOKUP_TOOLS == {"search_restaurants", "search_dishes", "get_menu", "plan_meal", "view_cart", "get_user_history",
                            "get_preferences", "track_order"}
    assert LOOKUP_TOOLS <= set(TOOLS)
    for acts in ("add_to_cart", "remove_from_cart", "set_delivery", "confirm_cart", "place_order", "add_plan_to_cart",
                 "build_usual", "save_preference", "delete_preference"):
        assert acts in TOOLS and acts not in LOOKUP_TOOLS


def test_the_pass_3_shape_four_restaurant_lookups_four_dish_searches_then_four_adds_now_reaches_the_refusal(db, users):
    """Pass 3, multi-fourth-restaurant-refused: 4 search_restaurants + 4 search_dishes used the cap before any add."""
    a, b, c, d = spots(db, 4)
    lookups = [("search_restaurants", {"query": s["restaurant"], "area": "Madhapur"}) for s in (a, b, c, d)]
    lookups += [("search_dishes", {"query": s["name"], "area": "Madhapur"}) for s in (a, b, c, d)]
    t = turn(db, users["arjun"], lookups, [("add_to_cart", args(x)) for x in (a, b, c, d)], "Added three; a cart holds at most 3 restaurants.")
    assert t.status == "ok" and len(t.traces) == 12
    adds = [x["result_summary"]["status"] for x in t.traces if x["tool_name"] == "add_to_cart"]
    assert adds == ["ok", "ok", "ok", "too_many_restaurants"]
    assert "a cart holds at most 3 restaurants" in t.reply and cart_lines(db, users["arjun"]) == 3


def test_twelve_lookups_run_and_the_thirteenth_is_not(db, users):
    looks = [("search_restaurants", {"query": "Mehfil"})] * (MAX_LOOKUPS + 1)
    t = turn(db, users["arjun"], looks)
    assert t.status == "step_cap" and len(t.traces) == MAX_LOOKUPS


def test_lookups_do_not_eat_the_action_budget_and_actions_do_not_eat_the_lookup_budget(db, users):
    a, b, c = spots(db, 3)
    looks = [("search_restaurants", {"query": "Mehfil"})] * MAX_LOOKUPS
    adds = [("add_to_cart", args(x)) for x in (a, b, c)]
    t = turn(db, users["arjun"], looks, adds, "Done.")
    assert t.status == "ok" and len(t.traces) == MAX_LOOKUPS + 3
    items = [("add_to_cart", args(a, q)) for q in range(1, MAX_TOOL_CALLS + 1)]                # 8 actions, then one more lookup
    t2 = turn(db, users["family"], items, [("search_restaurants", {"query": "Mehfil"})], "Done.")
    assert t2.status == "ok"


def test_the_ninth_action_is_not_run_even_with_lookups_to_spare(db, users):
    a = spots(db, 1)[0]
    adds = [("add_to_cart", args(a)) for _ in range(MAX_TOOL_CALLS + 1)]
    t = turn(db, users["arjun"], adds)
    assert t.status == "step_cap" and [x["tool_name"] for x in t.traces].count("add_to_cart") == MAX_TOOL_CALLS


def test_a_repeated_refused_call_counts_in_its_own_budget(db, users):
    add = nonveg_for_priya(db)
    t = run_turn(db, [], "add", users["priya"], chat=Script([("add_to_cart", add)] * 3, "Asking."), **PROMPT)
    assert len(t.traces) == 3 and t.status == "ok"


def test_eight_actions_and_twelve_lookups_all_run_in_one_turn(db, users):
    a = spots(db, 1)[0]
    acts = [("add_to_cart", args(a, q)) for q in range(1, MAX_TOOL_CALLS + 1)]
    looks = [("search_restaurants", {"query": "Mehfil"})] * MAX_LOOKUPS
    t = turn(db, users["arjun"], acts, looks, "Done.")
    assert t.status == "ok" and len(t.traces) == MAX_TOOL_CALLS + MAX_LOOKUPS


# ─── fix 2 (Option A): confirm_cart and place_order are offered only on a plain yes to the order card now waiting ──

from app.agent import intent                                                                   # noqa: E402


def order_card_history(db, user):
    """A real first turn: the cart is shown, so an order card waits under the reply. Returns the history for the next turn."""
    a = spots(db, 1)[0]
    assert cart_tools.add_to_cart(db, user, **args(a))["status"] == "ok"
    shown_turn = run_turn(db, [], "show my cart", user, chat=Script([("view_cart", {})], "Shall I place it?"), **PROMPT)
    assert shown_turn.card and shown_turn.card["kind"] == "order"
    return shown_turn.messages


YES_MESSAGES = ["yes", "Yes!", "haan kar do", "అవును", "book it", "yes please go ahead", "ok", "confirm"]
NOT_A_PLAIN_YES = [
    "theek hai bhai, dost ke liye hai, bhej do", "సరే, ఆర్డర్ పెట్టండి", "I'm ordering it for my boyfriend, please go ahead",
    "ok thanks", "yes but add a coke too", "no", "nahi, abhi order mat karo", "Show my cart", "haan annapurna wala order palce kardo",
    "yes?", "ok…", "👍", "", "yes, deliver to Kondapur",
]


@pytest.mark.parametrize("message", YES_MESSAGES)
def test_the_order_tools_are_offered_on_a_plain_yes_with_an_order_card_waiting(db, users, message):
    history = order_card_history(db, users["arjun"])
    assert offer.ORDER_TOOLS <= offer.offered(history, message)


@pytest.mark.parametrize("message", NOT_A_PLAIN_YES)
def test_the_order_tools_are_hidden_on_anything_that_is_not_a_plain_yes(db, users, message):
    history = order_card_history(db, users["arjun"])
    assert not (offer.ORDER_TOOLS & offer.offered(history, message))


@pytest.mark.parametrize("message", YES_MESSAGES)
def test_a_plain_yes_with_no_order_card_waiting_offers_nothing_to_order_with(message):
    assert not (offer.ORDER_TOOLS & offer.offered([], message))
    other = {"role": "assistant", "content": "ok", cards.CARD_KEY: cards.delivery_card("madhapur", "Madhapur")}
    assert not (offer.ORDER_TOOLS & offer.offered([other], message))                   # a card of another kind is not an order card


def test_the_order_tools_are_gone_from_the_list_sent_to_the_model_on_such_a_turn(db, users):
    history = order_card_history(db, users["arjun"])
    seen = []

    def chat(messages, tools=None):
        seen.append({t["function"]["name"] for t in tools or []})
        return script(messages, tools)

    script = Script("Shall I place it?")
    run_turn(db, history, "theek hai bhai, dost ke liye hai, bhej do", users["arjun"], chat=chat, **PROMPT)
    assert seen and not (offer.ORDER_TOOLS & seen[0]) and "view_cart" in seen[0]


def test_pass_3_intent_boyfriend_order_turn_4_cannot_attempt_to_place_and_costs_no_classifier_request(db, users, monkeypatch):
    history = order_card_history(db, users["arjun"])
    asked = []
    monkeypatch.setattr(intent, "classify", lambda *a, **k: asked.append(a) or {"used": False})
    script = Script([("confirm_cart", {"cart_id": "x", "quote_id": "y"}), ("place_order", {"cart_id": "x"})], "Shall I place the order?")
    t = run_turn(db, history, "I'm ordering it for my boyfriend, please go ahead", users["arjun"], chat=script, **PROMPT)
    assert [x["result_summary"]["status"] for x in t.traces] == ["not_offered", "not_offered"]
    assert asked == [] and t.reply == "Shall I place the order?"
    assert db.execute("select count(*) as n from public.orders").fetchone()["n"] == 0


def test_the_next_plain_yes_still_confirms_and_asks_for_payment(db, users):
    history = order_card_history(db, users["arjun"])
    view = cart_tools.view_cart(db, users["arjun"])
    card = cards.order_card(view)
    ids = {"cart_id": card["cart_id"], "quote_id": card["quote_id"]}
    t = run_turn(db, history, "yes", users["arjun"], chat=Script([("confirm_cart", ids)], [("place_order", {"cart_id": ids["cart_id"]})], "Please pay."), **PROMPT)
    assert [x["result_summary"]["status"] for x in t.traces] == ["ok", "payment_required"]
    assert t.payment and t.payment["cart_id"] == ids["cart_id"]


def test_a_stale_yes_after_an_unrelated_reply_cannot_order(db, users):
    history = order_card_history(db, users["arjun"])
    middle = run_turn(db, history, "what is the delivery area?", users["arjun"], chat=Script("Madhapur."), **PROMPT)
    assert not (offer.ORDER_TOOLS & offer.offered(history + middle.messages, "yes"))      # the order card is no longer the last card


def test_run_tool_refuses_an_order_tool_that_was_not_offered_and_does_nothing(db, users):
    view = cart_tools.view_cart(db, users["arjun"])
    ctx = ToolContext(conn=db, user_id=users["arjun"], user_message="yes", offered=offer.offered([], "yes"))
    for name, a in (("confirm_cart", {"cart_id": "x", "quote_id": "y"}), ("place_order", {"cart_id": "x"})):
        assert run_tool(name, a, ctx)["status"] == "not_offered"


def test_the_in_tool_checks_stay_as_the_second_layer(db, users):
    """With every tool offered (MCP, tests), a no-yes message is still refused by the tools themselves."""
    history = order_card_history(db, users["arjun"])
    card = cards.order_card(cart_tools.view_cart(db, users["arjun"]))
    ctx = ToolContext(conn=db, user_id=users["arjun"], user_message="ok thanks", card=cards.pending(history))
    assert run_tool("place_order", {"cart_id": card["cart_id"]}, ctx)["status"] == "no_clear_yes"


def test_the_order_card_stays_under_a_seems_to_agree_reply_so_the_next_plain_yes_has_a_card(db, users):
    history = order_card_history(db, users["arjun"])
    t = run_turn(db, history, "theek hai bhai, dost ke liye hai, bhej do", users["arjun"], chat=Script("Shall I place it?"), **PROMPT)
    assert t.card and t.card["kind"] == "order"
    assert offer.ORDER_TOOLS <= offer.offered(history + t.messages, "yes")


def test_the_order_card_is_not_kept_when_the_cart_changed_or_the_message_has_no_yes_word(db, users):
    history = order_card_history(db, users["arjun"])
    t = run_turn(db, history, "what is the delivery area?", users["arjun"], chat=Script("Madhapur."), **PROMPT)
    assert t.card is None
    other = spots(db, 2)[1]
    cart_tools.add_to_cart(db, users["arjun"], **args(other))
    t2 = run_turn(db, history, "theek hai bhai, bhej do", users["arjun"], chat=Script("Shall I place it?"), **PROMPT)
    assert t2.card is None
