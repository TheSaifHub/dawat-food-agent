"""Planted bugs for D-122 (private notes, area names, Pay, "do", unknown options). LOCAL only; works on copies (mutants_ratings.py).

    .venv\\Scripts\\python backend\\tests\\mutants_private_notes.py [workers] [part of a name ...]"""

import sys

import mutants_ratings as base

base.TESTS = ["backend/tests/test_private_notes.py"]
N, LOOP, STORE, CHAT, T, A, ORD, DO = (f"backend/app/{f}" for f in ("agent/notes.py", "agent/loop.py", "agent/store.py", "api/chat.py", "agent/tools.py",
                                                                   "tools/areas.py", "tools/orders.py", "tools/said_do.py"))
base.MUTANTS = [
    ("the reply is not cleaned", LOOP, 'notes.strip_notes(answer["message"]["content"], user_message)', '(answer["message"]["content"], 0)'),
    ("text beside a tool call is not cleaned", LOOP, 'raw = {**raw, "content": text or None}', "pass"),
    ("signatures lost when cleaning", LOOP, 'raw = {**raw, "content": text or None}', 'raw = {"role": "assistant", "tool_calls": raw.get("tool_calls"), "content": text or None}'),
    ("an only-note reply is empty", LOOP, 'if not model_text and (', 'if False and ('),
    ("the fallback is not saved", LOOP, '        final["content"] = turn.reply\n    new', '    new'),
    ("old chats not cleaned", STORE, "return clean_history(history)", "return history"),
    ("a note in the thinking panel", CHAT, "strip_notes(v)[0] if isinstance(v, str) else v", "v"),
    ("other wordings missed", N, "    if not square:\n", "    if True:\n"),
    ("cut-off note kept", N, "s.startswith(_norm(inside)) for s in _STARTS)", "False for s in _STARTS)"),
    ("cut-off note eats the next paragraph", N, "    return m.start() if m else len(text)", "    return len(text)"),
    ("every square bracket is a note", N, "    n = _norm(inside)\n    if not", "    n = _norm(inside)\n    if square:\n        return True\n    if not"),
    ("round brackets judged loosely", N, "    if not square:\n        return any(p.search(n) for p in _STRICT)", "    if not square:\n        return any(p.search(n) for p in _LOOSE) or 'gst' in n"),
    ("no-bracket note missed", N, "for pattern in (_PLAIN, _PLAIN_UNDER):", "for pattern in ():"),
    ("capitals missed", N, ").casefold().split())", ").split())"),
    ("hidden letters fool it", N, '_HIDDEN.sub("", unicodedata.normalize("NFKC", s))', 'unicodedata.normalize("NFKC", s)'),
    ("Indian scripts missed", N, "or bool(_APP_WORD.search(n[:60]) and _CARD_WORD.search(n[:160]))", ""),
    ("the user's own brackets removed", N, "_norm(inside) in said ", "False "),
    ("spaces in normal text changed", N, "    if not spans:\n        return text, 0", "    if not spans:\n        return ' '.join(text.split(' ')).strip(), 0"),
    ("user text cleaned in history", N, '            said = m["content"]\n', '            said = m["content"]\n            m = {**m, "content": strip_notes(said)[0]}\n'),
    ("an old only-note message is empty", N, 'None if m.get("tool_calls") else NOTHING_LEFT', 'None'),
    ("wrong fallback for a delivery card", N, 'ASK_ORDER if card.get("kind") == "order" else ASK_CARD', "ASK_ORDER"),
    ("pay fallback lost", N, "    if payment:\n        return ASK_PAY\n", ""),
    ("area not named", A, "does not deliver to {OUTSIDE_NAMES[q]} yet, naming it", "does not deliver there yet"),
    ("area named as typed", A, "deliver to {OUTSIDE_NAMES[q]} yet", "deliver to {text} yet"),
    ("not_offered silent about Pay", T, '"their order isn\'t shown yet, call view_cart." + NO_PAY', '"their order isn\'t shown yet, call view_cart."'),
    ("no_clear_yes silent about Pay", T, 'the items are still in the cart." + NO_PAY', 'the items are still in the cart."'),
    ("confirm_intent silent about Pay", T, '"this turn." + NO_PAY', '"this turn."'),
    ("not_shown silent about Pay", T, '"Call view_cart.") + NO_PAY', '"Call view_cart.")'),
    ("the shared refusal silent about Pay", ORD, "No Pay button is showing: don't \"\n", "Don't \"\n"),
    ("do + bhej do read as two after a yes", DO, 'BEFORE = {"mujhe"', 'BEFORE = {"haan", "wo", "mujhe"'),
    ("a second dish is ignored", DO, ' or any(p in ",;/&+" for p in parts)', ""),
    ("another number is ignored", DO, "NUMBERS & set(words) or ", ""),
    ("a sentence with no verb is two", DO, "if has_verb or (before is None", "if True or (before is None"),
    ("English do", DO, "if noun in dish_words and noun not in STEMS and", "if noun not in STEMS and"),
    ("the quantity is not checked", T, 'if a["qty"] != 2 and _said_two(ctx, a):', "if False:"),
    ("the quantity check hits any dish", T, 'return row is not None and said[1] in re.findall(r"\\w+", row["name"].lower())', "return True"),
    ("a corrected quantity shows as failed", LOOP, 'if a["status"] != "wrong_quantity" or _item_of(a) not in fixed]', "]"),
    ("a quantity never put right is hidden", LOOP, "force=usual_turn or never_fixed", "force=usual_turn"),
    ("a diet option dropped silently", T, '"restaurant_name", "branch"})', '"restaurant_name", "branch", "veg_only"})'),
    ("place options refused again", T, 'if name != "search_dishes" or not', 'if True or not'),
    ("place options dropped on adds", T, 'if name != "search_dishes" or not', 'if not'),
    ("no word about the dropped option", T, 'return {**result, "search_note": PLACE_NOTE} if dropped else result', "return result"),
    ("unknown options cost steps", LOOP, "if unknown_options < MAX_FREE_RETRIES and", "if False and"),
    ("free retries never end", LOOP, "if unknown_options < MAX_FREE_RETRIES and", "if"),
    ("any refusal is free", T, 'return bool(errors) and all(e.validator == "additionalProperties" for e in errors)', "return bool(errors)"),
]

if __name__ == "__main__":
    sys.exit(base.main())
