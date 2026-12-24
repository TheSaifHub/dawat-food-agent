"""Planted bugs for text Dawat did not write (D-121). LOCAL only; the project is never edited (mutants_ratings.py says how it works).

    .venv\\Scripts\\python backend\\tests\\mutants_hostile_text.py [workers] [part of a name ...]"""

import sys

import mutants_ratings as base

base.TESTS = ["backend/tests/test_hostile_text.py"]
T, CARDS, PICKS, LOOP, CONSENT, OFFER, CART, D, R, A, Q, MENU, ORD = (f"backend/app/{f}" for f in (
    "agent/tools.py", "agent/cards.py", "agent/picks.py", "agent/loop.py", "tools/consent.py", "agent/offer.py", "tools/cart.py", "tools/dishes.py",
    "tools/restaurants.py", "tools/areas.py", "tools/dish_query.py", "tools/menu.py", "tools/orders.py"))
base.MUTANTS = [
    # names and typed words back inside a message
    ("dish name in the budget answer", T, "{a['qty']} of `item` is", "{a['qty']} x {row['name']} is"),
    ("dish name in the diet question", T, "saved diet is {diet} and `item` is not", "saved diet is {diet} and {item['name']} is not"),
    ("dish name in the second diet question", T, "is this dish (`item`) \"", "is this {item['name']} \""),
    ("dish name in not available", CART, '"This dish is not available right now.', 'f"{item[\'name\']} is not available right now.'),
    ("cheapest dish named in the message", D, "The cheapest is `over_budget_for_quantity.cheapest`: ", "The cheapest is {item['name']}: "),
    ("restaurant names in did you mean", R, """(names := _did_you_mean(ref, core_c)):
        return {"status": "confirm_name", "query": query, "did_you_mean": names,
                "message": "Ask""", """(names := _did_you_mean(ref, core_c)):
        return {"status": "confirm_name", "query": query, "did_you_mean": names,
                "message": f"{names} Ask"""),
    ("unmatched words in the message", D, '"No dish matched the words in `understood.unmatched_words`: these', 'f"No dish matched the words {u.unmatched_words}: these'),
    ("the area text in the message", A, 'f"The area was read as {ref', 'f"Read \'{text}\' as {ref'),
    ("the excluded word in the question", Q, '"Dawat cannot leave out one ingredient: what', 'f"No \'{target}\'. Dawat cannot leave out one ingredient: what'),
    ("the category in the message", D, '_invalid("unknown category",', '_invalid(f"unknown category {category!r}",'),
    ("the tool name in the message", T, 'f"There is no tool by that name. ', 'f"There is no tool called {name!r}. '),
    ("the user's words in ask again", T, "Not confirmed yet: nothing was ordered. The user seems to agree (their words are in \"", "Not confirmed yet: \" + str(check['evidence']) + \" (in \""),
    ("the user's words in wants_change", T, "(their words are in `echo`). Make", "({check['evidence']}). Make"),
    # the app's notes
    ("a typed note passes as the app's", CARDS, '_NOTE_START.sub("(", m["content"])', 'm["content"]'),
    ("a typed note in capitals passes", CARDS, "re.IGNORECASE", "0"),
    ("a card name closes the note", CARDS, "{_inside(text(card))}", "{text(card)}"),
    ("a list name closes the note", PICKS, "cards._inside(text(choices))", "text(choices)"),
    ("a picked name closes the note", PICKS, "cards._inside(json.dumps(ids, ensure_ascii=False))", "json.dumps(ids, ensure_ascii=False)"),
    ("a new line inside a note", CARDS, 'return " ".join(note.replace("[", "(").replace("]", ")").split())', 'return note.replace("[", "(").replace("]", ")")'),
]

if __name__ == "__main__":
    sys.exit(base.main())
