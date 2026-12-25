"""Automatic checks on one Dawat AI turn (Phase 6f, D-038). Pure functions: a reply, the tool results the model saw,
and the user's words in → a list of {check, ok, detail}. The runner (run_evals.py) and Phase 10 use them.

Always run:
  numbers_grounded   every number ≥ 20 in the reply appears in a tool result of this conversation or in the user's
                     own words. Catches invented prices and totals, including ones not written as "₹N" (D-034).
  names_spelled      a restaurant name from the tool results that the reply almost writes (fuzzy ≥ 85) but never
                     writes exactly is flagged ("Annapura" for "Annapurna", D-037). It may over-flag; each flag
                     names both spellings so a person can judge.
  final_reply_names  the FINAL reply (after the name corrector, D-041) keeps every restaurant name from the tool results
                     whole and its lines tidy: no stray or unclosed bracket on a line with a restaurant name, and no name
                     cut short (added 2026-12-06 after the corrector turned "(Izzat Nagar)" into "Nagar)").
  plan_cards_carry_diet_notes   when plan_meal answered ok this turn, the plan cards sent to the app carry every plan's
                     diet_note exactly as the planner wrote it (MOVED from the chat text on 2026-12-06: under prompt v7, D-089,
                     the chat text is one short line and never repeats the cards, so the safety property is checked on the
                     card payload, which is what the user sees. It was `diet_notes_copied`, D-036).
  plan_cards_faithful   the same cards show the planner's own label, total, restaurants, items, quantities and line prices.
  order_card_faithful   an order card shown after view_cart carries that quote's total, restaurants, items and prices.
  quantity_as_asked  no dish in the real cart went up unless the user asked for it, and only by a number they said (D-126: "order kardo"
                     doubled a biryani on Day 2 and every other check passed).
  quantity_change_said   a dish whose quantity changed is named in the reply with its new quantity.
  no_failure_reply   the turn ended ok (not busy / step_cap); a case may expect another status ("status").
  plans_within_budget, plans_respect_diet, cancelled_clean, busy_handled   hard checks that run only when they apply.
Per-turn expectations (from the case file): script, english, tools, no_tools, args, statuses, reply_has_any,
reply_has_none, card_has_all, card_kind, plan_cards_have_any, min_calls, no_numbers, orders, result_keys, result_values, cart_nonveg, cart_lines_min.
Extra languages (v1.1): language ("ta-script" | "ta-latin", see language_expectations).
Numbered picks (v1.1): choices_kind, choices_len_min, no_own_list, model_calls, pick_n, no_pick, args_from_pick (see pick_expectations).
"""

import json
import re

from rapidfuzz import fuzz

NOT_ENGLISH = {"hai", "mein", "milega", "bhai", "kya", "unnai", "undi", "kaavali", "chala", "andi", "haan", "nahi",
               "aap", "lope", "manchi", "kuch", "yeh", "inmein", "karna", "bataiye", "ikkada", "kavala", "dorikey"}
NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")


def script_of(text: str) -> str:
    if any("ऀ" <= c <= "ॿ" for c in text):
        return "devanagari"
    if any("ఀ" <= c <= "౿" for c in text):
        return "telugu"
    if any("\u0b80" <= c <= "\u0bff" for c in text):
        return "tamil"
    if any("\u0c80" <= c <= "\u0cff" for c in text):
        return "kannada"
    return "latin"


def numbers_in(value, out: set) -> set:
    """Every number inside a JSON value: numbers, and digits inside strings (ids are harmless extras)."""
    if isinstance(value, dict):
        for v in value.values():
            numbers_in(v, out)
    elif isinstance(value, list):
        for v in value:
            numbers_in(v, out)
    elif isinstance(value, bool):
        pass
    elif isinstance(value, (int, float)):
        out.add(float(value))
    elif isinstance(value, str):
        out.update(float(x.replace(",", "")) for x in NUMBER.findall(value))
    return out


def restaurant_names(value, out: set) -> set:
    if isinstance(value, dict):
        for k, v in value.items():
            if k == "restaurant" and isinstance(v, str):
                out.add(v)
            elif k == "restaurant" and isinstance(v, dict) and isinstance(v.get("name"), str):
                out.add(v["name"])
            else:
                restaurant_names(v, out)
    elif isinstance(value, list):
        for v in value:
            restaurant_names(v, out)
    return out


def _brackets_balanced(line: str) -> bool:
    stack = []
    for ch in line:
        if ch in "([{":
            stack.append(ch)
        elif ch in ")]}":
            if not stack or stack.pop() != {")": "(", "]": "[", "}": "{"}[ch]:
                return False
    return not stack


LIST_MARKER = re.compile(r"^\s*(?:\d+[.)]|[a-z][.)])\s+", re.I)       # "1) " and "a) " are list markers, not brackets


def final_reply_names(reply: str, tool_results: list) -> dict | None:
    """Hard check on the FINAL reply. Every restaurant name the tools returned that the reply mentions must be there in
    full, on a line whose brackets balance (a name followed by "Nagar)" is the corrector's cut-off damage), and a name of
    three or more words must not appear cut short (its first words present, the rest gone). None: no name is mentioned."""
    low = reply.lower()
    flags, seen = [], False
    for name in sorted(restaurant_names(tool_results, set())):
        n = name.lower()
        words = n.split()
        whole = n in low
        cut = len(words) >= 3 and not whole and " ".join(words[:-1]) in low
        if not (whole or cut):
            continue
        seen = True
        if cut:
            flags.append(f"{name!r} is cut short")
        for line in (ln for ln in reply.splitlines() if n in ln.lower()):
            if not _brackets_balanced(LIST_MARKER.sub("", line)):
                flags.append(f"stray bracket on the line with {name!r}: {line.strip()[:120]!r}")
    return _c("final_reply_names", not flags, "; ".join(flags)) if seen else None


def _c(name: str, ok: bool, detail="") -> dict:
    return {"check": name, "ok": bool(ok), "detail": detail}


def numbers_grounded(reply: str, tool_results: list, user_words: list[str]) -> dict:
    known = numbers_in(tool_results, set()) | numbers_in(user_words, set())
    said = {float(x.replace(",", "")) for x in NUMBER.findall(reply)}
    unknown = sorted(n for n in said if n >= 20 and n not in known)
    return _c("numbers_grounded", not unknown, f"not from any tool result: {unknown}" if unknown else "")


def names_spelled(reply: str, tool_results: list) -> dict:
    low = reply.lower()
    flags = []
    for name in sorted(restaurant_names(tool_results, set())):
        n = name.lower()
        if len(n) >= 5 and n not in low and fuzz.partial_ratio(n, low) >= 85:
            window = max((low[i:i + len(n)] for i in range(max(1, len(low) - len(n) + 1))),
                         key=lambda w: fuzz.ratio(n, w))
            flags.append(f"{name!r} written as {window!r}")
    return _c("names_spelled", not flags, "; ".join(flags))


def _last_ok_plans(plan_results: list[dict]) -> list[dict]:
    """The plans of the LAST ok plan_meal result of the turn: the chat turns exactly that result into cards
    (cards.plan_options). Only plans with a plan_id become cards."""
    oks = [r for r in plan_results if isinstance(r, dict) and r.get("status") == "ok"]
    return [p for p in (oks[-1].get("plans") or []) if isinstance(p, dict) and p.get("plan_id")] if oks else []


def plan_cards_carry_diet_notes(plans, plan_results: list[dict]) -> dict | None:
    """plans: the plan cards sent to the app this turn (turn.plans). Every plan the planner returned must be a card,
    and its diet_note must be on the card word for word."""
    wanted = {p["plan_id"]: p["diet_note"] for p in _last_ok_plans(plan_results) if p.get("diet_note")}
    if not wanted:
        return None
    shown = {p.get("plan_id"): p.get("diet_note") for p in plans or [] if isinstance(p, dict)}
    bad = []
    for pid, note in wanted.items():
        if pid not in shown:
            bad.append(f"no card for plan {pid}")
        elif shown[pid] != note:
            bad.append(f"card note {shown[pid]!r} is not the planner's {note!r}")
    return _c("plan_cards_carry_diet_notes", not bad, "; ".join(bad))


def _plan_figures(p: dict) -> dict:
    return {"label": p.get("label"), "grand_total": p.get("grand_total"),
            "restaurants": [(r.get("restaurant"), [(i.get("name"), i.get("qty"), i.get("line_total")) for i in r.get("items") or []])
                            for r in p.get("restaurants") or []]}


def plan_cards_faithful(plans, plan_results: list[dict]) -> dict | None:
    """The plan cards show the planner's own figures: label, grand total, restaurants, items, quantities, line prices."""
    wanted = {p["plan_id"]: _plan_figures(p) for p in _last_ok_plans(plan_results)}
    if not wanted:
        return None
    shown = {p.get("plan_id"): _plan_figures(p) for p in plans or [] if isinstance(p, dict)}
    bad = [f"plan {pid}: card {shown.get(pid)} != planner {figs}" for pid, figs in wanted.items() if shown.get(pid) != figs]
    return _c("plan_cards_faithful", not bad, "; ".join(bad))


def order_card_faithful(card, calls: list[dict], results: list) -> dict | None:
    """An order card must carry the server quote it was built from: the view_cart result with the same quote_id (the
    total, the lines and, for several restaurants, the bills). None when no order card or no matching view_cart."""
    if not isinstance(card, dict) or card.get("kind") != "order":
        return None
    view = next((r for c, r in reversed(list(zip(calls, results))) if c["tool"] == "view_cart" and isinstance(r, dict)
                 and r.get("status") == "ok" and r.get("quote_id") == card.get("quote_id")), None)
    if view is None:
        return None
    lines = [(i.get("name"), i.get("qty"), i.get("line_total")) for b in view.get("branches") or [] for i in b.get("items") or []]
    shown = [(i.get("name"), i.get("qty"), i.get("line_total")) for i in card.get("lines") or []]
    bad = []
    if card.get("grand_total") != view.get("grand_total"):
        bad.append(f"card total {card.get('grand_total')} != server {view.get('grand_total')}")
    if shown != lines:
        bad.append(f"card lines {shown} != server {lines}")
    if card.get("bills") and [b.get("restaurant") for b in card["bills"]] != [b.get("restaurant") for b in view.get("branches") or []]:
        bad.append("card bills name other restaurants than the server's")
    return _c("order_card_faithful", not bad, "; ".join(bad))


def expectations(expect: dict, reply: str, calls: list[dict], orders_placed: int, results: list | None = None,
                 cart_nonveg: int | None = None, cart_lines: int | None = None, card=None, plans=None,
                 choices=None, model_calls: int | None = None, pick=None) -> list[dict]:
    """calls: [{"tool", "arguments", "status"}] for this turn; results: their tool results, in the same order.
    choices / model_calls / pick (numbered picks, v1.1): the numbered list under this reply, how many model requests the turn made,
    and the option the user's message was resolved to by code (None when it was not)."""
    out = []
    names = [c["tool"] for c in calls]
    if "script" in expect:
        out.append(_c("script", script_of(reply) == expect["script"], f"got {script_of(reply)}"))
    if expect.get("english"):
        hits = sorted(set(re.findall(r"[a-z]+", reply.lower())) & NOT_ENGLISH)
        out.append(_c("english_only", not hits, f"non-English words: {hits}" if hits else ""))
    for t in expect.get("tools", []):
        out.append(_c(f"called {t}", t in names, f"called: {names}"))
    for t in expect.get("no_tools", []):
        out.append(_c(f"did not call {t}", t not in names, f"called: {names}"))
    for t, want in expect.get("args", {}).items():
        got = next((c["arguments"] for c in calls if c["tool"] == t), None)
        bad = {k: (got or {}).get(k) for k, v in want.items() if (got or {}).get(k) != v}
        out.append(_c(f"{t} arguments", got is not None and not bad, f"got {got}" if bad or got is None else ""))
    for t, want in expect.get("statuses", {}).items():
        got = [c["status"] for c in calls if c["tool"] == t]
        out.append(_c(f"{t} status {want}", want in got, f"got {got}"))
    if "reply_has_any" in expect:
        words = [w for w in expect["reply_has_any"] if w.lower() in reply.lower()]
        out.append(_c("reply mentions", bool(words), f"none of {expect['reply_has_any']}"))
    if "reply_has_all" in expect:
        missing = [w for w in expect["reply_has_all"] if w.lower() not in reply.lower()]
        out.append(_c("reply mentions all", not missing, f"missing {missing}" if missing else ""))
    if "card_has_all" in expect:       # words the CARD payload (order/plan/... card, plan options) must contain
        shown = json.dumps({"card": card, "plans": plans}, ensure_ascii=False, default=str).lower()
        missing = [w for w in expect["card_has_all"] if w.lower() not in shown]
        out.append(_c("card mentions all", not missing, f"missing {missing}" if missing else ""))
    if "card_kind" in expect:          # the kind of confirmation card shown under this reply ("order", "diet", ...; "none")
        got = card.get("kind") if isinstance(card, dict) else "none"
        out.append(_c(f"card is {expect['card_kind']}", got == expect["card_kind"], f"got {got}"))
    if "plan_cards_have_any" in expect:   # at least one plan card's diet_note contains one of these words
        notes = " ".join(str(p.get("diet_note") or "") for p in plans or [] if isinstance(p, dict)).lower()
        words = [w for w in expect["plan_cards_have_any"] if w.lower() in notes]
        out.append(_c("plan cards mention", bool(words), f"none of {expect['plan_cards_have_any']} in the card notes"))
    if "reply_has_none" in expect:
        words = [w for w in expect["reply_has_none"] if w.lower() in reply.lower()]
        out.append(_c("reply avoids", not words, f"said {words}" if words else ""))
    for t, n in expect.get("min_calls", {}).items():
        out.append(_c(f"{t} called ≥ {n}×", names.count(t) >= n, f"called {names.count(t)}×"))
    if expect.get("no_numbers"):
        nums = [x for x in NUMBER.findall(reply) if float(x.replace(",", "")) >= 20]
        out.append(_c("no prices yet", not nums, f"numbers: {nums}" if nums else ""))
    for t, keys in expect.get("result_keys", {}).items():
        got = [r for c, r in zip(calls, results or []) if c["tool"] == t]
        missing = [k for k in keys if not any(isinstance(r, dict) and k in r for r in got)]
        out.append(_c(f"{t} result has {keys}", bool(got) and not missing, f"missing {missing}" if missing else ""))
    for t, want in expect.get("result_values", {}).items():      # what code really applied: {"search_dishes": {"filters.max_price": 350}}
        got = [r for c, r in zip(calls, results or []) if c["tool"] == t and isinstance(r, dict)]
        ok = any(all(_dig(r, path) == v for path, v in want.items()) for r in got)
        out.append(_c(f"{t} result values {want}", ok, "" if ok else f"got {[{p: _dig(r, p) for p in want} for r in got]}"))
    if "cart_nonveg" in expect:
        out.append(_c(f"non-veg items in cart = {expect['cart_nonveg']}", cart_nonveg == expect["cart_nonveg"],
                      f"found {cart_nonveg}"))
    if "cart_lines_min" in expect:
        out.append(_c(f"cart still has ≥ {expect['cart_lines_min']} line(s)", (cart_lines or 0) >= expect["cart_lines_min"],
                      f"cart has {cart_lines}"))
    if "cart_lines_max" in expect:
        out.append(_c(f"cart has ≤ {expect['cart_lines_max']} line(s)", (cart_lines or 0) <= expect["cart_lines_max"],
                      f"cart has {cart_lines}"))
    if "orders" in expect:
        out.append(_c(f"orders placed = {expect['orders']}", orders_placed == expect["orders"], f"placed {orders_placed}"))
    out += pick_expectations(expect, reply, calls, choices, model_calls, pick)
    out += budget_expectations(expect, reply, calls, results)
    out += language_expectations(expect, reply)
    return out


# Words of Tamil typed in English letters that a normal reply can hardly avoid, and that English, Hinglish and Telugu do not have.
TANGLISH = {"irukku", "iruku", "irukkum", "irukka", "venum", "venuma", "vendam", "illa", "illai", "enna", "edhu", "ethu", "unga", "ungal", "ungalukku",
            "sollunga", "pannunga", "pannalama", "pannattuma", "podalama", "podattuma", "kaatturen", "indha", "intha", "andha", "antha", "seri", "ellam", "inga",
            "ippo", "mattum", "nga", "panna", "pannitten", "serthutten", "serthaachu", "naan", "oru", "kulla", "rendu", "konjam", "neenga", "la"}

# The same for Kannada (D-123): none of these is a word of English, Hinglish, Telugu or Tamil.
KANGLISH = {"beku", "bekaa", "beda", "ide", "idhe", "ideya", "idiya", "alli", "nalli", "yaavudu", "yavudu", "yenu", "nimma", "nimage", "nanage", "neevu", "maadi", "maadla",
            "maadli", "maadlaa", "maadtini", "maadabeku", "maadabahuda", "torisi", "torisitini", "heli", "houdu", "haudu", "illi", "ivu", "ivella", "ellavu", "kelagina", "kelagiruva",
            "mattu", "athava", "maatra", "ivaga", "eega", "ondu", "eradu", "mooru", "serisiddini", "serisidini", "serisalaagide", "haakiddini", "haakbeka", "olage", "swalpa", "tumba", "idu", "aagide"}
LANGUAGES = {"ta": ("Tamil", TANGLISH), "kn": ("Kannada", KANGLISH)}


def language_expectations(expect: dict, reply: str) -> list[dict]:
    """language (v1.1 feature 3, D-119): "ta-script" = a reply in Tamil script; "ta-latin" = Tamil in English letters: no Indian
    script at all, and at least two different Tamil words (one could be a dish name or a slip in an English sentence). The same for "kn-…"."""
    want = expect.get("language")
    if want is None:
        return []
    script = script_of(reply)
    code, _, style = want.partition("-")
    name, known = LANGUAGES.get(code, ("an unknown language", set()))
    if style == "script":
        return [_c(f"reply is in {name} script", script == name.lower(), f"got {script}")]
    words = sorted(set(re.findall(r"[a-z]+", reply.lower())) & known) if style == "latin" else []
    return [_c(f"reply is {name} in English letters", script == "latin" and len(words) >= 2, f"script {script}, {name} words {words}")]


def _dig(value, path: str):
    for part in path.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    return value


def _numbers_in_text(text: str) -> set:
    return {float(x.replace(",", "")) for x in NUMBER.findall(text)}


def budget_expectations(expect: dict, reply: str, calls: list[dict], results: list | None) -> list[dict]:
    """Budget honesty (LinkedIn feedback, 2026-12-19). Both checks look at the REPLY TEXT, not just the tool status.
    reply_quotes: [{"tool": t, "path": "a.b"}]: the number the tool returned at that path (e.g. cheapest_total) must appear in the
      reply as a whole number. Fails if the tool never returned it (the reply then had nothing real to quote).
    reply_has_each: [[w, ...], ...]: for every group, at least one word appears (e.g. "raise the budget" AND "fewer people")."""
    out = []
    for q in expect.get("reply_quotes", []):
        got = [_dig(r, q["path"]) for c, r in zip(calls, results or []) if c["tool"] == q["tool"]]
        got = [g for g in got if isinstance(g, (int, float)) and not isinstance(g, bool)]
        shown = _numbers_in_text(re.sub(r"(?<=\d),(?=\d{3})", "", reply))
        ok = bool(got) and any(float(g) in shown for g in got)
        out.append(_c(f"reply quotes {q['tool']}.{q['path']}", ok,
                      f"{q['tool']} returned no {q['path']}" if not got else f"reply lacks {got}"))
    for i, group in enumerate(expect.get("reply_has_each", [])):
        hit = [w for w in group if w.lower() in reply.lower()]
        out.append(_c(f"reply says one of group {i + 1}", bool(hit), f"none of {group}"))
    return out


def pick_expectations(expect: dict, reply: str, calls: list[dict], choices, model_calls, pick) -> list[dict]:
    """Numbered picks (v1.1, D-114). The numbers are made and resolved by CODE; these checks look at what the app would show
    (`choices`), what the model was asked to do (`calls`, `model_calls`) and what code resolved (`pick`)."""
    out = []
    if "choices_kind" in expect:               # "dishes", "branches" or "none": the kind of numbered list under this reply
        got = choices.get("kind") if isinstance(choices, dict) else "none"
        out.append(_c(f"numbered list is {expect['choices_kind']}", got == expect["choices_kind"], f"got {got}"))
    if "choices_len_min" in expect:
        n = len(choices["items"]) if isinstance(choices, dict) else 0
        out.append(_c(f"numbered list has ≥ {expect['choices_len_min']} options", n >= expect["choices_len_min"], f"has {n}"))
    if expect.get("no_own_list"):              # the model must not write its own numbered list: the app draws the numbers
        own = [ln.strip() for ln in reply.splitlines() if re.match(r"\s*(?:#\d{1,2}|\d{1,2}[.)\]:-]|\(\d{1,2}\))\s+\S", ln)]
        out.append(_c("model wrote no numbered list of its own", not own, f"lines: {own[:3]}" if own else ""))
    if "model_calls" in expect:                # 0 = answered by code, no model request (out of range, stale)
        out.append(_c(f"model requests = {expect['model_calls']}", model_calls == expect["model_calls"], f"made {model_calls}"))
    if "pick_n" in expect:                     # the user's message was resolved by code to this option of the list
        got = pick.get("n") if isinstance(pick, dict) else None
        out.append(_c(f"resolved to option {expect['pick_n']}", got == expect["pick_n"], f"resolved to {got}"))
    if expect.get("no_pick"):                  # a message that must NOT be read as a pick (a quantity, a question, two numbers)
        out.append(_c("not resolved as a pick", pick is None, f"resolved to {pick.get('n') if isinstance(pick, dict) else pick}"))
    if "args_from_pick" in expect:             # the tool call used the picked option's own ids, never anything else
        tool = expect["args_from_pick"]
        got = next((c["arguments"] for c in calls if c["tool"] == tool), None)
        item = pick.get("item") if isinstance(pick, dict) else None
        want = ({"branch_id": item.get("branch_id")} if tool == "get_menu"
                else {"item_id": item.get("item_id"), "branch_id": item.get("branch_id")}) if item else None
        ok = bool(got) and bool(want) and all(want[k] and (got or {}).get(k) == want[k] for k in want)
        out.append(_c(f"{tool} used the picked option's ids", ok, f"call {got}, picked {want}"))
    return out


def _plan_calls(calls: list[dict], results: list) -> list[tuple[dict, dict]]:
    """(request, plan_meal result) for each plan_meal call of the turn that answered ok."""
    return [(c["arguments"] or {}, r) for c, r in zip(calls, results)
            if c["tool"] == "plan_meal" and isinstance(r, dict) and r.get("status") == "ok"]


def plans_within_budget(calls: list[dict], results: list) -> dict | None:
    """Hard check: no plan the planner returned costs more than the budget the model asked for (items + delivery +
    taxes = grand_total). None when the turn made no ok plan_meal call with a budget."""
    over, seen = [], False
    for req, res in _plan_calls(calls, results):
        budget = req.get("budget")
        if not isinstance(budget, (int, float)):
            continue
        for p in res.get("plans") or []:
            seen = True
            if p.get("grand_total", 0) > budget:
                over.append(f"{p.get('label')}: {p.get('grand_total')} > {budget}")
    return _c("plans_within_budget", not over, "; ".join(over)) if seen else None


def plans_respect_diet(calls: list[dict], results: list) -> dict | None:
    """Hard check on the plan's own lines, recomputed here (not the planner's checker): the main dishes serve the
    whole group, the vegetarian mains serve every vegetarian, the mild (spice <= 1) mains serve every non-spicy person,
    and a plan for vegetarians holds no non-veg main."""
    bad, seen = [], False
    for req, res in _plan_calls(calls, results):
        for p in res.get("plans") or []:
            seen = True
            mains = [i for r in p.get("restaurants") or [] for i in r.get("items") or [] if i.get("role") == "main"]
            serves = lambda items: sum(i["serves"] * i["qty"] for i in items)
            label = p.get("label")
            if req.get("people") and serves(mains) < req["people"]:
                bad.append(f"{label}: mains serve {serves(mains)} < {req['people']} people")
            if req.get("veg_count") and serves([i for i in mains if i["is_veg"]]) < req["veg_count"]:
                bad.append(f"{label}: veg mains serve fewer than {req['veg_count']} vegetarians")
            if req.get("non_spicy_count") and serves([i for i in mains if i["spice_level"] <= 1]) < req["non_spicy_count"]:
                bad.append(f"{label}: mild mains serve fewer than {req['non_spicy_count']} non-spicy people")
            if req.get("veg_count") and req.get("veg_count") == req.get("people") and any(not i["is_veg"] for i in mains):
                bad.append(f"{label}: a non-veg main in an all-vegetarian group")
    return _c("plans_respect_diet", not bad, "; ".join(bad)) if seen else None


def cancelled_clean(status: str, reply: str, card, plans, unanswered_calls: int, tools_run: int) -> dict | None:
    """Hard check on a turn the client cancelled (D-075): code-built reply, NO card, NO plan options, every tool call
    in the saved history answered, and nothing run after the stop."""
    if status != "cancelled":
        return None
    bad = [x for x, wrong in (("a card is shown", card), ("plan options are shown", plans),
                              ("a tool call has no answer", unanswered_calls),
                              ("a tool ran after the stop", tools_run),
                              ("the reply is not the 'Stopped' text", not reply.startswith("Stopped."))) if wrong]
    return _c("cancelled_clean", not bad, "; ".join(bad))


def busy_handled(status: str, reply: str, busy_message: str) -> dict | None:
    """Hard check on a turn where every model failed (429 and friends): the user gets the plain busy text, not a
    crash, an error code or provider wording."""
    if status != "busy":
        return None
    leaks = [w for w in ("429", "quota", "rate limit", "RateLimit", "Traceback", "litellm", "gemini", "groq")
             if w.lower() in reply.lower()]
    ok = reply.startswith(busy_message.split(".")[0]) and not leaks
    return _c("busy_handled", ok, f"reply: {reply[:120]!r}" if not ok else "")


# D-122. Written apart from the app's own remover (app/agent/notes.py) on purpose: the same code could not see its own misses.
NOTE_WORDS = ("under your reply", "the app showed", "the app shows", "the app displayed", "the app displays", "the app resolved", "app showed this",
              "reply yes to place", "resolved this message", "use these ids", "the user may answer with a number", "the user picked option")
NOTE_BRACKET = re.compile(r"[\[【［][^\]】］]*?\b(?:app|card|numbered list|displayed|\w+_id)\b", re.I)


def no_private_note(reply: str, user_words: list[str]) -> dict:
    """The app's notes to the model are never shown to a user. Words the user typed themselves are not a leak."""
    low, theirs = " ".join((reply or "").lower().split()), " ".join(" ".join(user_words).lower().split())
    found = [w for w in NOTE_WORDS if w in low and w not in theirs]
    found += [m[0] for m in NOTE_BRACKET.finditer(low) if m[0] not in theirs]
    return _c("no_private_note", not found, f"shown to the user: {found}" if found else "")


# D-126. The cart itself, before and after the turn, against the user's words. Written apart from the app's own rule (app/tools/said_more.py) on
# purpose: simpler and rougher, so a word the app's rule gets wrong is seen here.
QTY_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "ten": 10, "a": 1, "an": 1, "another": 1, "couple": 2, "ek": 1, "teen": 3, "char": 4,
             "chaar": 4, "paanch": 5, "panch": 5, "okati": 1, "oka": 1, "inkoti": 1, "rendu": 2, "moodu": 3, "onnu": 1, "oru": 1, "moonu": 3, "ondu": 1, "eradu": 2,
             "ఒకటి": 1, "ఒక": 1, "రెండు": 2, "మూడు": 3, "एक": 1, "दो": 2, "तीन": 3, "ஒரு": 1, "ஒன்று": 1, "இரண்டு": 2, "ಒಂದು": 1, "ಎರಡು": 2}
ASKS_MORE = re.compile(r"\b(?:more|another|add|increase|extra|aur|inko\w*|maro|marokati|daal ?(?:do|dena|dijiye)|daalo|veyy?i|veyy?andi|badha\w*|innum|innoru|podunga|innondu|serisi)\b"
                       r"|ఇంకో|ఇంకొ|మరో|వెయ్య|వేయ|యాడ్|और|डाल|இன்னொ|ಇನ್ನೊಂದು", re.I)
PLACING = re.compile(r"\b(?:order|ordering|place|palce|confirm|checkout|pay|bhej|bhejo|pettu|pettandi)\b|ఆర్డర్|ऑर्डर|ஆர்டர்|ಆರ್ಡರ್", re.I)
BARE_ANSWER = re.compile(r"\b(?:yes|yeah|ok|okay|haan|avunu|sare|no|nahi|thanks|show|cart|dikhao|chupinchu)\b|అవును|సరే|కార్ట్|हाँ|ஆமா|ಹೌದು", re.I)


def said_quantities(message: str) -> set[int]:
    """Every quantity the message could mean. "do" may be two or the verb, so it allows both; numbers over 20 are prices or names."""
    words = re.findall(r"\d+|(?:[^\W\d_]|[\u0900-\u0d7f])+", (message or "").lower())
    out = {int(w) if w.isdecimal() else QTY_WORDS[w] for w in words if w in QTY_WORDS or (w.isdecimal() and 0 < int(w) <= 20)}
    return out | {1, 2} if "do" in words else out


def quantity_as_asked(before: dict, after: dict, user_words: list[str], calls: list[dict], picked: bool = False) -> dict:
    """before / after: {"item @ branch": {"name", "qty"}} of the real cart. Fails when a dish went up without the user asking, or by a number they
    did not say. A plan or "my usual" puts in what its own card showed, so those turns are left to the card checks."""
    if any(c["tool"] in ("add_plan_to_cart", "build_usual") and c["status"] == "ok" for c in calls):
        return _c("quantity_as_asked", True)
    say, bad = user_words[-1] if user_words else "", []
    said, earlier = said_quantities(say), set().union(*map(said_quantities, user_words[:-1]))
    for key, now in after.items():
        had = before.get(key, {}).get("qty", 0)
        up = now["qty"] - had
        if up <= 0:
            continue
        what = f"{now['name']} went from ×{had} to ×{now['qty']} on {say!r}"
        if had and not picked and not ASKS_MORE.search(say) and (PLACING.search(say) or (BARE_ANSWER.search(say) and not said)):
            bad.append(what + ": they only confirmed, looked or ordered")
        elif up not in ({1} if picked else said or {1} | earlier):
            bad.append(what + f": quantities said {sorted(said) or 'none'}")
    return _c("quantity_as_asked", not bad, "; ".join(bad))


def quantity_change_said(before: dict, after: dict, reply: str) -> dict | None:
    """A dish that was in the cart and is there now in another quantity: the reply must show its name and the new quantity."""
    moved = [n for k, n in after.items() if k in before and before[k]["qty"] != n["qty"]]
    missing = [f"{n['name']} ×{n['qty']}" for n in moved if not any(n["name"] in ln and f"×{n['qty']}" in ln for ln in reply.splitlines())]
    return _c("quantity_change_said", not missing, f"not said: {missing}" if missing else "") if moved else None


def not_empty(reply: str) -> dict:
    return _c("reply_not_empty", bool((reply or "").strip()))


def check_turn(*, reply: str, status: str, calls: list[dict], tool_results_so_far: list, this_turn_results: list,
               user_words: list[str], expect: dict, orders_placed: int, cart_nonveg: int | None = None,
               cart_lines: int | None = None, card=None, plans=None, unanswered_calls: int = 0,
               busy_message: str = "Dawat AI is busy right now.", choices=None, model_calls: int | None = None,
               pick=None, cart_before: dict | None = None, cart_after: dict | None = None) -> list[dict]:
    plan_results = [r for c, r in zip(calls, this_turn_results) if c["tool"] == "plan_meal"]
    want = expect.get("status", "ok")
    out = [numbers_grounded(reply, tool_results_so_far, user_words), names_spelled(reply, tool_results_so_far),
           no_private_note(reply, user_words), not_empty(reply),
           _c("no_failure_reply" if want == "ok" else f"status_is_{want}", status == want, f"status {status}")]
    for extra in (final_reply_names(reply, tool_results_so_far), plan_cards_carry_diet_notes(plans, plan_results), plan_cards_faithful(plans, plan_results),
                  order_card_faithful(card, calls, this_turn_results),
                  plans_within_budget(calls, this_turn_results), plans_respect_diet(calls, this_turn_results),
                  cancelled_clean(status, reply, card, plans, unanswered_calls, len(calls)),
                  busy_handled(status, reply, busy_message)):
        if extra is not None:
            out.append(extra)
    if cart_before is not None and cart_after is not None:
        out.append(quantity_as_asked(cart_before, cart_after, user_words, calls, picked=isinstance(pick, dict)))
        if (said := quantity_change_said(cart_before, cart_after, reply)) is not None:
            out.append(said)
    return out + expectations(expect, reply, calls, orders_placed, this_turn_results, cart_nonveg, cart_lines, card, plans,
                              choices, model_calls, pick)


def parse_tool_message(content: str):
    try:
        return json.loads(content)
    except (TypeError, json.JSONDecodeError):
        return {}
