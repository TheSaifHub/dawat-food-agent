"""The cart ledger (Saif, Session 32): after a turn that tried to put items into the cart, CODE says what was added and
what was not, so a multi-restaurant request can never be summarised wrongly (or partly) by the model.

Rules, each tested with planted bugs:
  · built from the turn's add_to_cart tool calls and results only; the model never writes or edits any of it;
  · every name, restaurant and price comes from the database, never from the model's text or arguments;
  · "added" is claimed only after the same item at the same branch is found in the user's own cart, in at least the
    quantity added (reconcile). An item that is not there is reported as not added, never as added;
  · every refused call is listed with a fixed plain reason (a table below), and an unknown status gets a generic one;
  · it is shown only when it helps: 2 or more add attempts in the turn, or any attempt while the cart holds 2+ restaurants.

It covers items the assistant TRIED to add. A dish nobody could find never reached add_to_cart, so the reply
(not the ledger) has to say so; the ledger does not pretend to know what the user meant to order.
"""

from app import lang
from app.pricing import MAX_CART_BRANCHES, MAX_DELIVERY_KM, MAX_QTY

LIMIT_REASONS = ("too far to deliver (our limit is {km} km)", "at most {qty} of one item per order",
                 "a cart holds at most {branches} restaurants")
STUCK = "in your cart but can't be delivered now ("
REASONS = {
    "confirm_diet": "needs your OK first (it isn't vegetarian and your saved diet says it should be)",
    "diet_declined": "you said no",
    "too_far": LIMIT_REASONS[0].format(km=MAX_DELIVERY_KM),
    "branch_unavailable": "that branch isn't taking orders right now",
    "item_unavailable": "not available right now",
    "not_on_this_menu": "not on that restaurant's menu",
    "unknown_item": "not found",
    "qty_limit": LIMIT_REASONS[1].format(qty=MAX_QTY),
    "over_budget_for_quantity": "over the budget you set; I asked you first",
    "too_many_restaurants": LIMIT_REASONS[2].format(branches=MAX_CART_BRANCHES),
    "cart_locked": "the cart can't change in this step",
    "sign_in_required": "you need to sign in first",
    "unknown_user": "you need to sign in again",
    "not_run": "not attempted: too many steps in one message",
    "diet_blocked": "not vegetarian, and your saved diet is vegetarian",
}
GENERIC = "couldn't be added"


def _name_of(conn, item_id, branch_id) -> dict:
    """Display facts from the database; None where the ids are not real (the model can send anything).
    The dish name comes from the database: through the item id, or, when the model built an id that does not exist
    (r-annapurna__masala-dosa), through the dish id inside it, so a refused line still names the dish that was
    attempted. The restaurant and branch come from the branch id alone, so they do not depend on the item."""
    facts = {"name": None, "restaurant": None, "branch_label": None}
    try:
        with conn.transaction():                                # a savepoint: a bad id can't poison the caller's transaction
            row = conn.execute("""select d.name from public.menu_items m join public.dishes d using (dish_id)
                                  where m.item_id = %s""", (item_id,)).fetchone()
            if row is None and "__" in item_id:
                row = conn.execute("select name from public.dishes where dish_id = %s", (item_id.split("__", 1)[1],)).fetchone()
            facts["name"] = row["name"] if row else None
            row = conn.execute("""select r.name as restaurant, b.label as branch_label from public.branches b
                                  join public.restaurants r on r.restaurant_id = b.restaurant_id
                                  where b.branch_id = %s""", (branch_id,)).fetchone()
            if row:
                facts["restaurant"], facts["branch_label"] = row["restaurant"], row["branch_label"]
    except Exception:                                           # a malformed id must not crash the ledger
        return {"name": None, "restaurant": None, "branch_label": None}
    return facts


def entries_from(conn, attempts: list[dict]) -> list[dict]:
    """attempts: [{"arguments": {...}, "status": str, "qty": int}] for add_to_cart calls, in order.
    Returns [{"state": "added" | "not_added", item_id, branch_id, qty, name, restaurant, branch_label, reason}]."""
    out = []
    for a in attempts:
        args = a.get("arguments") if isinstance(a.get("arguments"), dict) else {}
        item_id, branch_id = args.get("item_id"), args.get("branch_id")
        facts = _name_of(conn, item_id, branch_id) if isinstance(item_id, str) and isinstance(branch_id, str) else \
            {"name": None, "restaurant": None, "branch_label": None}
        qty = args.get("qty", 1)
        qty = qty if isinstance(qty, int) and not isinstance(qty, bool) and qty >= 1 else 1
        state = "added" if a.get("status") == "ok" else "not_added"
        out.append({"state": state, "item_id": item_id if isinstance(item_id, str) else None,
                    "branch_id": branch_id if isinstance(branch_id, str) else None, "qty": qty, **facts,
                    "reason": None if state == "added" else REASONS.get(a.get("status"), GENERIC)})
    return out


def reconcile(entries: list[dict], cart_view: dict) -> list[dict]:
    """Keep 'added' only for what the user's own cart really holds (billable lines) in at least the quantity added."""
    billable, stuck = {}, {}
    for b in (cart_view or {}).get("branches") or []:
        for it in b.get("items") or []:
            billable[(it["item_id"], b["branch_id"])] = billable.get((it["item_id"], b["branch_id"]), 0) + it["qty"]
    for it in (cart_view or {}).get("unavailable") or []:
        stuck[(it["item_id"], it.get("branch_id"))] = it.get("reason")
    claimed: dict = {}
    for e in entries:
        if e["state"] == "added":
            key = (e["item_id"], e["branch_id"])
            claimed[key] = claimed.get(key, 0) + e["qty"]
    out, running = [], {}
    for e in entries:
        if e["state"] != "added":
            out.append(e)
            continue
        key = (e["item_id"], e["branch_id"])
        running[key] = running.get(key, 0) + e["qty"]
        if key in billable and billable[key] >= running[key]:
            out.append(e)
        elif key in stuck:
            out.append({**e, "state": "not_added", "reason": f"{STUCK}{stuck[key]})"})
        else:
            out.append({**e, "state": "not_added", "reason": "couldn't be confirmed in your cart"})
    return out


def worthy(attempts: list[dict], cart_view: dict, force: bool = False) -> bool:
    if force and attempts:
        return True
    if any(a.get("status") == "qty_limit" for a in attempts):      # D-103: a refused quantity always gets code's own line
        return True
    branches = (cart_view or {}).get("branches") or []
    return len(attempts) >= 2 or (len(attempts) >= 1 and len(branches) >= 2)


def _label(e: dict, who=None) -> str:
    """The dish and, when the database knows it, where: never a made-up or placeholder restaurant."""
    where = ", ".join(x for x in (e.get("restaurant"), e.get("branch_label")) if x)
    return f"{e['name'] or lang.say(who, 'an item')} ×{e['qty']}" + (f" ({where})" if where else "")


def dedupe(entries: list[dict]) -> list[dict]:
    """A refusal is listed once: the same dish, place, quantity and reason twice (the model retried, or built two ids
    for one dish) is one line. 'Added' lines are never merged (two adds are two real adds)."""
    seen, out = set(), []
    for e in entries:
        if e["state"] != "added":
            key = (e["name"] or e["item_id"], e["restaurant"], e["branch_label"], e["qty"], e["reason"])
            if key in seen:
                continue
            seen.add(key)
        out.append(e)
    return out


def _reason(who, reason: str) -> str:
    """The fixed reason in the user's language. The limits come from the code, so they are put back in after the lookup."""
    if reason.startswith(STUCK):
        return lang.say(who, STUCK + "{why})", why=reason[len(STUCK):-1])
    limits = {"km": MAX_DELIVERY_KM, "qty": MAX_QTY, "branches": MAX_CART_BRANCHES}
    for template in LIMIT_REASONS:
        if reason == template.format(**limits):
            return lang.say(who, template, **limits)
    return lang.say(who, reason)


def text(entries: list[dict], cart_view: dict, who=None) -> str:
    """`who`: the language of the turn (app.lang.Spoken); None is English, exactly as before."""
    added = [e for e in entries if e["state"] == "added"]
    missed = [e for e in entries if e["state"] != "added"]
    lines = [lang.say(who, "Cart check (from your cart, not from the chat):")]
    lines += [lang.say(who, "✓ Added: {item}", item=_label(e, who)) for e in added]
    lines += [lang.say(who, "✗ Not added: {item} — {reason}", item=_label(e, who), reason=_reason(who, e["reason"])) for e in missed]
    n = len((cart_view or {}).get("branches") or [])
    if n:
        lines.append(lang.say(who, "Your cart now has items from {n} restaurants." if n != 1 else
                              "Your cart now has items from {n} restaurant.", n=n))
    return "\n".join(lines)


def build(conn, attempts: list[dict], cart_view: dict, force: bool = False, who=None) -> dict | None:
    """The ledger for a turn, or None when it isn't worth showing. {entries, text}"""
    if not attempts or not worthy(attempts, cart_view, force):
        return None
    entries = dedupe(reconcile(entries_from(conn, attempts), cart_view))
    return {"entries": entries, "text": text(entries, cart_view, who)}
