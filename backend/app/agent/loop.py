"""One chat turn of Dawat AI (Phase 6c, D-034): model → tools → model … → a reply.

    run_turn(conn, history, user_message, user_id, system_prompt=..., prompt_version=...) → Turn

The loop:
  1. Send the system prompt, the conversation so far and the user's message to the model (app.agent.llm.chat:
     primary once, fallback once).
  2. If it asks for tools, run each one through app.agent.tools.run_tool, which checks the arguments and fills in
     identity, the user's own message and the chat source. Feed a compact copy of each result back. Repeat.
  3. When it answers in text, that's the reply.

Limits and failures (Saif, Session 14):
  · Two budgets per turn (D-103, pass 3): at most MAX_TOOL_CALLS (8) ACTIONS (anything that changes or decides something) and
    at most MAX_LOOKUPS (12) read-only LOOKUPS (LOOKUP_TOOLS). One budget of 8 let a four-restaurant request spend all its
    steps on 4 + 4 lookups before the first add. Calls the model asks for beyond either budget are not run; the user
    gets STEP_CAP_MESSAGE.
  · Both models failing → the busy message. If something was added to the cart this turn, it says so
    (BUSY_WITH_CART). If an order was placed this turn, the reply is built by code from the order itself, so the
    user is never left unsure whether they ordered.
  · A tool that crashes is rolled back on its own (nothing from it is saved), the model gets a short generic
    error, and the details go only to the server log.

Transactions: each tool call runs in `with conn.transaction()`. On an autocommit connection (the chat route, 6e)
that is a real transaction, committed as soon as the tool succeeds, so an added item is saved even if the model
fails a moment later, and no transaction is ever held open while waiting for the model. Inside an outer
transaction (the tests) it is a savepoint, so a failing tool still rolls back alone.

What the model is sent back is compact (compact_result): internal fields and nulls dropped, long lists capped, no
spaces. Every price, total, id and the `understood` / `message` fields are kept as they are. The token budget is
shared with the tool list (D-033).
"""

import json
import logging
import time
import uuid
from dataclasses import dataclass, field, replace
from typing import Callable

from psycopg import Connection

from app import lang
from app.lang import home
from app.agent import cards, ledger, llm, notes, offer, picks
from app.agent.names import correct_names
from app.agent.prompts import for_language
from app.tools import cart as cart_tools
from app.tools.reference import get_reference
from app.tools import wallet_pay
from app.tools.payments import ATTEMPT_TTL_MINUTES
from app.tools.preferences import saved_diet
from app.text import tokens
from app.agent.tools import ToolContext, only_unknown_options, run_tool, tool_schemas
from app.planner.plan import SHOW_PLANS_NOTE

log = logging.getLogger("dawat.agent")

MAX_TOOL_CALLS = 8                  # actions: tools that change the cart, ask for a yes, order, pay or save something
MAX_LOOKUPS = 12                    # read-only lookups: they change nothing, so they have their own, larger budget
MAX_FREE_RETRIES = 4                # calls refused only for an option that doesn't exist: this many a turn cost no step
LOOKUP_TOOLS = frozenset({"search_restaurants", "search_dishes", "get_menu", "plan_meal", "view_cart", "get_user_history",
                          "get_preferences", "track_order"})
STEP_CAP_MESSAGE = home.STEP_CAP
BUSY_WITH_CART = ("Dawat AI is busy right now. Anything already added is in your cart. "
                  "Please try again in a minute.")
CART_ADDING_TOOLS = ("add_to_cart", "add_plan_to_cart", "build_usual")
# D-103 (pass 3, intent-diet-boyfriend): a refusal that means "ask the user and wait" cannot change by repeating the same call in
# the same turn, so a repeat is answered here (no tool run, no classifier request) and the model gets no more tools this turn.
WAIT_FOR_USER = frozenset({"confirm_diet", "confirm_intent", "confirm_plan", "cart_not_empty", "not_shown", "no_clear_yes",
                           "wants_change", "diet_declined", "remove_not_asked", "delivery_not_asked", "confirm_preference",
                           "qty_limit", "too_many_restaurants", "over_budget_for_quantity", "add_not_asked"})
ALREADY_ASKED = ("You already tried exactly this in this turn and it was refused. Do not repeat it: tell the user what you "
                 "need from them and wait for their answer.")

DROP_KEYS = {"_attempts", "dish_id", "restaurant_id", "lat", "lon", "score", "match", "planner", "course"}
MAX_LIST, MAX_MENU_ITEMS = 15, 60
SUMMARY_TEXT = 200


@dataclass
class Turn:
    reply: str
    status: str                                     # ok | step_cap | busy
    messages: list[dict]                            # this turn's messages, to append to the conversation
    traces: list[dict] = field(default_factory=list)  # one per tool call (→ agent_traces in 6e)
    llm_calls: list[dict] = field(default_factory=list)  # every model call: model, attempts, seconds, usage
    corrections: list[list[str]] = field(default_factory=list)  # restaurant names fixed in the reply (D-041)
    card: dict | None = None                        # the confirmation card shown under the reply (D-046)
    plans: list[dict] | None = None                 # this turn's plan options, shown as cards in the web chat (D-058)
    payment: dict | None = None                     # {cart_id, quote_id, grand_total, wallet}: the app shows the Pay buttons (D-061, W4)
    ledger: dict | None = None                      # {entries, text}: what was / wasn't added, built by code (Session 32)
    language: object | None = None                  # app.lang.Spoken when the turn is in an extra language (D-119), else None
    notes_removed: int = 0                          # private notes the model wrote into its text, taken out before anyone saw them (D-122)
    choices: dict | None = None                     # the numbered list shown under the reply (v1.1, agent/picks.py); None = none


# ─── what goes back to the model, and into the trace ─────────────────────────────────────────────────────

def compact_result(value, key: str | None = None):
    """Drop internal fields and nulls; cap long lists (with a count of what's not shown). Values never change."""
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k in DROP_KEYS or v is None:
                continue
            if isinstance(v, list):
                cap = MAX_MENU_ITEMS if k == "items" else MAX_LIST
                if len(v) > cap:
                    out[f"{k}_not_shown"] = len(v) - cap
                    v = v[:cap]
            out[k] = compact_result(v, k)
        return out
    if isinstance(value, list):
        return [compact_result(v, key) for v in value]
    return value


def to_model(result: dict) -> str:
    return json.dumps(compact_result(result), ensure_ascii=False, separators=(",", ":"), default=str)


def summarise(result: dict) -> dict:
    """The trace's short result: top-level text and numbers as they are (message shortened), list sizes."""
    out = {}
    for k, v in result.items():
        if isinstance(v, str):
            out[k] = v if len(v) <= SUMMARY_TEXT else v[:SUMMARY_TEXT] + "…"
        elif isinstance(v, (int, float, bool)):
            out[k] = v
        elif isinstance(v, list):
            out[f"{k}_count"] = len(v)
    return out


def _arguments_for_trace(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw) if isinstance(raw, str) and raw.strip() else {}
    except json.JSONDecodeError:
        parsed = None
    return parsed if isinstance(parsed, dict) else {"_unparsed": str(raw)[:SUMMARY_TEXT]}


def _item_of(attempt: dict) -> tuple:
    return attempt["arguments"].get("item_id"), attempt["arguments"].get("branch_id")


def _tool_results(messages: list[dict]) -> list:
    out = []
    for m in messages:
        if m.get("role") == "tool":
            try:
                out.append(json.loads(m.get("content") or "{}"))
            except json.JSONDecodeError:
                continue
    return out


def latest_area(messages: list[dict]) -> str | None:
    """The area_id this conversation's tool results most recently resolved: a dish or restaurant search in an area,
    a plan's delivery area, or a delivery the cart was set to (D-042). Only tool results count."""
    found = None
    for r in _tool_results(messages):
        if not isinstance(r, dict) or r.get("status") not in ("ok", "over_budget", "no_match_with_filters",
                                                               "none_near_area", "needs_choice"):
            continue
        for key in ("area", "delivery"):
            v = r.get(key)
            if isinstance(v, dict) and isinstance(v.get("area_id"), str):
                found = v["area_id"]
    return found


REPLACE_REFUSED = ("cart_not_empty", "no_clear_yes", "confirm_intent", "wants_change")


def _quantities(view: dict) -> dict[tuple, dict]:
    """{(item_id, branch_id): {"qty", "label"}} of a view_cart result, items that can't be delivered now included."""
    out = {}
    for b in view.get("branches") or []:
        for it in b.get("items") or []:
            out[(it["item_id"], b["branch_id"])] = {"qty": it["qty"], "label": f"{it['name']} ({b['restaurant']})" if b.get("restaurant") else it["name"]}
    for it in view.get("unavailable") or []:
        out[(it["item_id"], it.get("branch_id"))] = {"qty": it["qty"], "label": it["name"]}
    return out


def _quantity_lines(before: dict, after: dict, say: Callable) -> list[str]:
    """D-126: one line for every dish that was in the cart before this message and is there now in another quantity. Both sides are the
    real cart, so the line is right whatever the model says or leaves out."""
    return [say(home.QTY_CHANGED, item=now["label"], now=now["qty"], was=before[key]["qty"])
            for key, now in after.items() if key in before and before[key]["qty"] != now["qty"]]


# ─── one tool call ───────────────────────────────────────────────────────────────────────────────────────

def _run_one(conn: Connection, call: dict, ctx: ToolContext) -> tuple[dict, str | None, int]:
    """(result, error for the trace, latency ms). Its own transaction: committed on success, rolled back on a crash."""
    started = time.perf_counter()
    try:
        with conn.transaction():
            result = run_tool(call["name"], call["arguments"], ctx)
        error = None
    except Exception as e:                                   # a bug or a database error inside the tool
        log.exception("tool %s failed", call["name"])
        result = {"status": "tool_error",
                  "message": "That step failed and nothing from it was saved. Tell the user something went wrong "
                             "with that step; don't guess its result."}
        error = type(e).__name__
    return result, error, round((time.perf_counter() - started) * 1000)


def _payment_pending_reply(payment: dict, who=None) -> str:
    """Built by code when the model fails after the user said yes (D-061): the order is NOT placed until they pay."""
    return lang.say(who, "Your order is not placed yet: total ₹{total}. Dawat AI is busy right now, so I can't "
                    "say more. Tap Pay to finish, or open your cart.", total=payment["grand_total"])


def _spoken(conn: Connection, history: list[dict], message: str):
    """The extra language this turn is in (app/lang), or None. Dish and area names say nothing about the language."""
    if not lang.active():
        return None
    ref = get_reference(conn)
    names = {w for a in ref.areas.values() for w in tokens(a["name"])}
    return lang.spoken(history, message, ref.dish_index.dish_vocab | names)


# ─── the turn ────────────────────────────────────────────────────────────────────────────────────────────

CANCELLED_MESSAGE = "Stopped. Nothing more was done."
CANCELLED_WITH_CART = "Stopped. What was already added is in your cart; nothing more was done."
NOT_RUN_CANCELLED = '{"status":"not_run","message":"Cancelled before this ran."}'
# The app shows every plan as a card, so the chat is told not to repeat the cards (prompt v7, D-089). The MCP server has no
# cards and keeps the planner's own sentence (SHOW_PLANS_NOTE).
CARD_PLANS_NOTE = ("The app shows these plans as cards under your reply, with every item, total and diet_note. "
                   "Say in ONE short line how the plans differ; never repeat their items, prices or diet_note, "
                   "and never change an item, a quantity or a price.")


def for_chat(name: str, result: dict) -> dict:
    """What the chat model is told about a tool result: plan_meal's 'show the plans' sentence becomes the card sentence."""
    msg = result.get("message")
    if name == "plan_meal" and result.get("status") == "ok" and isinstance(msg, str) and SHOW_PLANS_NOTE in msg:
        return {**result, "message": msg.replace(SHOW_PLANS_NOTE, CARD_PLANS_NOTE, 1)}
    return result


def run_turn(conn: Connection, history: list[dict], user_message: str, user_id: uuid.UUID | None, *,
             system_prompt: str, prompt_version: str, chat: Callable = llm.chat,
             on_step: Callable[[dict], None] | None = None,
             should_stop: Callable[[], bool] | None = None) -> Turn:
    """One user message → one reply. `history` is the conversation's earlier messages (no system message).
    `on_step(trace)` is called after each tool call, so the chat can show it live (the thinking panel, 6e).

    `should_stop()` (D-075: the client left) is looked at only BETWEEN steps: before each model call and before each
    tool call, never inside a tool (each tool is its own transaction and always finishes whole). When it says stop,
    the tools not yet run get a "not_run" answer (so the saved history never has a call without an answer), the turn
    ends with status "cancelled" and a code-built reply, and it shows NO card and NO plan options: a card nobody
    saw must never be something a later "yes" can act on. Whatever was committed before stays."""
    stopped = should_stop or (lambda: False)
    who = _spoken(conn, history, user_message)
    if who:
        system_prompt, prompt_version = for_language(system_prompt, prompt_version, who)
    resolved = picks.resolve(history, user_message, get_reference(conn).dish_index.name_numbers) if picks.enabled() else None       # v1.1: "2", "second one", "2 wala" against the previous reply's list
    if resolved and resolved["type"] == "refusal":        # answered by code: no model request, and the list stays open
        reply = picks.refusal_in(who, resolved) if who else resolved["reply"]
        final = {"role": "assistant", "content": reply}
        if resolved["choices"]:
            final[picks.CHOICES_KEY] = resolved["choices"]
        return Turn(reply=reply, status="ok", messages=[{"role": "user", "content": user_message}, final],
                    choices=resolved["choices"], language=who)
    had_items, cart_before = False, {}
    if user_id:
        # D-045: a confirmation lasts only for the turn of its yes. Any cart still confirmed when a new message
        # arrives is re-opened, so confirm_cart and place_order must both follow the SAME clear yes.
        # Phase 8 (D-061): a cart whose payment is open (a live, unpaid attempt for its confirmed quote) is left alone,
        # so a chat message sent while the Razorpay window is open can't undo the website's confirmation.
        with conn.transaction():
            for row in conn.execute(f"""select c.cart_id from public.carts c
                                       where c.user_id = %s and c.status = 'confirmed'
                                         and not exists (select 1 from public.payment_attempts p
                                                         where p.cart_id = c.cart_id and p.status = 'created'
                                                           and p.quote_id = c.confirmed_quote
                                                           and p.created_at > now() - interval '{ATTEMPT_TTL_MINUTES} minutes')""",
                                    (user_id,)).fetchall():
                cart_tools.reopen(conn, row["cart_id"])
        current = cart_tools.view_cart(conn, user_id)
        had_items = bool(current.get("branches") or current.get("unavailable"))
        cart_before = _quantities(current)
    ctx = ToolContext(conn=conn, user_id=user_id, user_message=user_message, card=cards.pending(history),
                      turn_diet=saved_diet(conn, user_id) if user_id else None, cart_had_items=had_items,
                      cart_start={k: v["qty"] for k, v in cart_before.items()} if user_id else None,
                      picked=(resolved["item"].get("item_id"), resolved["item"].get("branch_id")) if resolved else None,
                      offered=offer.offered(history, user_message))
    locked = False
    new = [{"role": "user", "content": user_message}]
    if resolved:                                          # a pick: the item is the list's own; the model only gets its ids
        new[0][picks.PICK_KEY] = {k: resolved[k] for k in ("n", "kind", "item", "list_id")}
    turn = Turn(reply="", status="ok", messages=new, language=who)
    tools = tool_schemas(ctx.offered)
    calls_made = actions_made = lookups_made = unknown_options = 0
    added_to_cart, payment = False, None
    results: list[tuple[str, dict]] = []                  # this turn's tool results, for its one card (D-046)
    add_attempts: list[dict] = []                         # every add_to_cart call and its status, for the ledger
    usual_turn = False                                    # build_usual ran: always show the ledger (skipped items need a reason)
    refused: dict[str, str] = {}                          # this turn: call (name + arguments) -> the wait-for-the-user status it got
    no_more_tools = False                                 # a repeated refused call was seen: the next model step must be a reply
    last_tool, cart_looks, stuck, told_to_confirm = None, 0, False, False      # D-126: the same cart check again and again

    def say(text: str, **values) -> str:                  # code's own sentences in the user's language (an extra language first)
        if who:
            return lang.say(who, text, **values)
        ref = get_reference(conn)
        known = ref.dish_index.dish_vocab | {w for a in ref.areas.values() for w in tokens(a["name"])}
        return home.say(home.style(history, user_message, known), text, **values)

    while True:
        if stopped():
            turn.status = "cancelled"
            turn.reply = lang.say(who, CANCELLED_WITH_CART if added_to_cart else CANCELLED_MESSAGE)
            break
        try:
            answer = chat([{"role": "system", "content": system_prompt}, *cards.for_model(history), *cards.for_model(new)],
                          None if no_more_tools else tools)
        except llm.LLMUnavailable as e:
            turn.llm_calls.append({"model": None, "attempts": e.attempts, "seconds": None, "usage": None})
            turn.status = "busy"
            turn.reply = (_payment_pending_reply(payment, who) if payment else
                          lang.say(who, BUSY_WITH_CART if added_to_cart else llm.BUSY_MESSAGE))
            break
        turn.llm_calls.append({"model": answer["model"], "attempts": answer["attempts"],
                               "seconds": answer["seconds"], "usage": answer["usage"]})
        calls = answer["message"]["tool_calls"]
        if not calls:
            said, turn.notes_removed = notes.strip_notes(answer["message"]["content"], user_message)
            said = home.without_code_lines(said)
            turn.reply, turn.corrections = correct_names(said, _tool_results(history + new),
                                                         [r["name"] for r in get_reference(conn).restaurants.values()])
            if turn.corrections:                              # logged like a step, so evals and the panel see it
                turn.traces.append({"step": calls_made + 1, "tool_name": "name_correction", "arguments": {},
                                    "result_summary": {"status": "ok", "corrections": turn.corrections}, "ok": True,
                                    "error": None, "latency_ms": 0, "provider": answer["model"].split("/", 1)[0],
                                    "model": answer["model"], "prompt_version": prompt_version})
            break
        raw = answer["raw_message"]                           # otherwise unchanged: Gemini needs its thought signatures
        if isinstance(raw.get("content"), str):               # text beside a tool call is saved too
            text, removed = notes.strip_notes(raw["content"], user_message)
            if removed:
                raw = {**raw, "content": text or None}
        new.append(raw)

        capped = False
        cancelled = False
        for call in calls:
            ctx = replace(ctx, chat_area_id=latest_area(history + new), cart_locked=locked)
            if cancelled or stopped():                        # between tools only; the one before this has finished
                cancelled = True
                new.append({"role": "tool", "tool_call_id": call["id"], "name": call["name"], "content": NOT_RUN_CANCELLED})
                continue
            # D-126: view_cart right after view_cart, or for the third time with nothing changed in between, can only answer the same
            stuck = call["name"] == "view_cart" and cart_looks > 0 and (last_tool == "view_cart" or cart_looks >= 2)
            is_lookup = call["name"] in LOOKUP_TOOLS
            if (lookups_made >= MAX_LOOKUPS) if is_lookup else (actions_made >= MAX_TOOL_CALLS):   # every tool call needs an answer in the history
                capped = True
                if call["name"] == "add_to_cart":
                    add_attempts.append({"arguments": _arguments_for_trace(call["arguments"]), "status": "not_run"})
                new.append({"role": "tool", "tool_call_id": call["id"], "name": call["name"],
                            "content": '{"status":"not_run","message":"Step limit reached for this turn."}'})
                continue
            calls_made += 1
            if unknown_options < MAX_FREE_RETRIES and only_unknown_options(call["name"], call["arguments"]):
                unknown_options += 1                           # D-122: refused for an option that doesn't exist: nothing ran, so no step is spent
            else:
                lookups_made, actions_made = lookups_made + is_lookup, actions_made + (not is_lookup)
            call_key = call["name"] + json.dumps(_arguments_for_trace(call["arguments"]), sort_keys=True, default=str)
            if call_key in refused:                            # D-103: the same refused call again: not run, not counted in the ledger
                no_more_tools = True
                result = {"status": "already_asked", "was": refused[call_key], "message": ALREADY_ASKED}
                turn.traces.append({"step": calls_made, "tool_name": call["name"],
                                    "arguments": _arguments_for_trace(call["arguments"]),
                                    "result_summary": summarise(result), "ok": True, "error": None, "latency_ms": 0,
                                    "provider": answer["model"].split("/", 1)[0], "model": answer["model"],
                                    "prompt_version": prompt_version})
                if on_step:
                    on_step(turn.traces[-1])
                new.append({"role": "tool", "tool_call_id": call["id"], "name": call["name"], "content": to_model(result)})
                continue
            result, error, ms = _run_one(conn, call, ctx)
            result = for_chat(call["name"], result)
            if error is None and result.get("status") in WAIT_FOR_USER:
                refused[call_key] = result["status"]
            ok = error is None and result.get("status") not in ("invalid_arguments", "unknown_tool", "tool_error")
            if call["name"] == "add_plan_to_cart" and result.get("status") in REPLACE_REFUSED:
                locked = True                                  # fix 4 (D-044): no cart changes for the rest of the turn
            if call["name"] == "add_to_cart":
                add_attempts.append({"arguments": _arguments_for_trace(call["arguments"]), "status": result.get("status")})
            if call["name"] == "build_usual" and isinstance(result.get("_attempts"), list):
                add_attempts += result["_attempts"]               # the usual's own adds, by the same normal add path
                usual_turn = True
            if ok and result.get("status") == "ok":
                added_to_cart |= call["name"] in CART_ADDING_TOOLS
            if ok and call["name"] == "place_order" and result.get("status") == "payment_required":
                payment = {"cart_id": result["cart_id"], "quote_id": result["quote_id"],
                           "grand_total": result["grand_total"],
                           # W4: the wallet numbers for the app's two Pay buttons, built by code. They are NOT in the tool result the
                           # model reads, so the model can neither quote nor change them; the user picks the method in the app.
                           "wallet": wallet_pay.wallet_options(ctx.conn, ctx.user_id, result["grand_total"])}
            turn.traces.append({"step": calls_made, "tool_name": call["name"],
                                "arguments": _arguments_for_trace(call["arguments"]),
                                "result_summary": summarise(result), "ok": ok, "error": error, "latency_ms": ms,
                                "provider": answer["model"].split("/", 1)[0], "model": answer["model"],
                                "prompt_version": prompt_version})
            if ok:
                results.append((call["name"], result))
            last_tool = call["name"]
            if ok and call["name"] == "view_cart":
                cart_looks += 1
            elif ok and not is_lookup and result.get("status") == "ok":
                cart_looks = 0                                 # something really changed: looking again is right
            if on_step:
                on_step(turn.traces[-1])
            new.append({"role": "tool", "tool_call_id": call["id"], "name": call["name"],
                        "content": to_model(result)})
        if cancelled:
            turn.status = "cancelled"
            turn.reply = lang.say(who, CANCELLED_WITH_CART if added_to_cart else CANCELLED_MESSAGE)
            break
        if capped:
            turn.status, turn.reply = "step_cap", say(STEP_CAP_MESSAGE)
            break
        if stuck:                                             # the loop ends here, by code. Nothing is confirmed or ordered: the user is asked
            if not told_to_confirm and not payment and offer.order_yes(history, user_message):
                told_to_confirm = True                        # they DID say yes to the card: one more try, without view_cart, so the model can act on it
                tools = [t for t in tools if t["function"]["name"] != "view_cart"]
                continue
            card = cards.from_results(results)
            if payment or card:
                turn.reply = say(notes.fallback(payment=payment, card=card))
                break
            if no_more_tools:
                turn.status, turn.reply = "step_cap", say(STEP_CAP_MESSAGE)
                break
            no_more_tools = True                              # no order to show (an empty cart, say): the model answers in words

    if turn.status == "ok" and stopped():                    # the client left while the model was finishing
        turn.status = "cancelled"
    model_text = bool(turn.reply.strip())
    fixed = {_item_of(a) for a in add_attempts if a["status"] == "ok"}      # a quantity put right in the same turn is not a failed add
    add_attempts = [a for a in add_attempts if a["status"] != "wrong_quantity" or _item_of(a) not in fixed]
    add_attempts = [a for a in add_attempts if a["status"] != "add_not_asked"]      # the user didn't ask for it, so its refusal is no news to them
    never_fixed = any(a["status"] == "wrong_quantity" for a in add_attempts)
    if user_id and add_attempts and turn.status in ("ok", "step_cap", "busy"):
        turn.ledger = ledger.build(conn, add_attempts, cart_tools.view_cart(conn, user_id), force=usual_turn or never_fixed, who=who)
        if turn.ledger:                                       # code's own words, appended after the model's reply
            turn.reply = turn.reply + "\n\n" + turn.ledger["text"] if turn.reply else turn.ledger["text"]
    if user_id and cart_before:
        if changed := _quantity_lines(cart_before, _quantities(cart_tools.view_cart(conn, user_id)), say):
            turn.reply = "\n\n".join(x for x in (turn.reply, "\n".join(changed)) if x)
    turn.payment = payment              # code-built from the tool result, so it shows even if the model failed after
    final = {"role": "assistant", "content": turn.reply}
    if turn.status == "ok":                                   # a busy or step-cap reply shows no card
        turn.card = cards.from_results(results)
        if turn.card is None and user_id and offer.agreed_but_not_plainly(history, user_message):
            turn.card = offer.kept_order_card(conn, user_id, history)    # D-103: the order card outlives a "seems to agree" reply
        if turn.card:
            final[cards.CARD_KEY] = turn.card
        planned = [r for name, r in results if name == "plan_meal" and r.get("status") == "ok"]
        turn.plans = cards.plan_options(planned[-1]) if planned else None
        if picks.enabled() and turn.card is None and turn.plans is None:      # a numbered list only on a plain "here are your options" reply
            turn.choices = picks.build(results)
            if turn.choices:
                final[picks.CHOICES_KEY] = turn.choices
    if not model_text and (turn.card or turn.choices or turn.plans or payment or not turn.reply):    # the reply was only a private note
        lead = lang.say(who, notes.fallback(payment=payment, card=turn.card, plans=turn.plans, choices=turn.choices))
        turn.reply = lead + "\n\n" + turn.reply if turn.reply else lead
        final["content"] = turn.reply
    new.append(final)
    return turn
