"""Planted bugs for Kannada (v1.1 feature 3, D-123). LOCAL database only. Uses the runner of mutants_ratings: temporary copies of the code
and of dawat_test, never the project itself; the language tests must fail for each.

    .venv\\Scripts\\python backend\\tests\\mutants_kannada.py [workers] [part of a name ...]"""
import sys

import mutants_ratings as base

L, N, V, KN, TA, P = ("backend/app/lang/__init__.py", "backend/app/agent/notes.py", "backend/app/agent/prompts/system_v10.md", "backend/app/lang/kn.json",
                      "backend/app/lang/ta.json", "backend/app/agent/prompts/__init__.py")
base.TESTS = ["backend/tests/test_kannada.py", "backend/tests/test_lang.py", "backend/tests/test_languages_unchanged.py"]
base.MUTANTS = [
    # consent
    ("'go ahead' slang is a yes", KN, '"yes": ["ಹೌದು",', '"yes": ["maadbidi", "ಹೌದು",'),
    ("the same in Kannada script", KN, '"yes": ["ಹೌದು",', '"yes": ["ಮಾಡಿಬಿಡಿ", "ಹೌದು",'),
    ("'do it' alone is a yes", KN, '"yes": ["ಹೌದು",', '"yes": ["ಮಾಡಿ", "ಹೌದು",'),
    ("a new yes word close to a no", KN, '"yes": ["ಹೌದು",', '"yes": ["ಹಾಕಿ", "ಹೌದು",'),
    ("thanks is a yes", KN, '"yes": ["ಹೌದು",', '"yes": ["dhanyavadagalu", "ಹೌದು",'),
    ("'enough' is a yes", KN, '"yes": ["ಹೌದು",', '"yes": ["saaku", "ಹೌದು",'),
    ("'want' is a yes", KN, '"yes": ["ಹೌದು",', '"yes": ["beku", "ಹೌದು",'),
    ("kodi is a yes", KN, '"yes": ["ಹೌದು",', '"yes": ["order kodi", "ಹೌದು",'),
    ("aagali is a yes", KN, '"weak_yes": [', '"weak_yes": ["aagali", '),
    ("weak yes + thanks", KN, '"book maadi"],\n  "weak_yes": ["ಸರಿ", ', '"book maadi", "ಸರಿ"],\n  "weak_yes": ['),
    ("a no word lost", KN, '"beda", "beda ri", "bekilla"', '"bekilla"'),
    ("'don't' lost", KN, '"ಮಾಡಬೇಡಿ", "ಮಾಡಬೇಡ",', '"ಮಾಡಬೇಡ",'),
    ("'wait' lost", KN, '"iri", "swalpa iri"', '"swalpa iri"'),
    ("replace answers the order card", KN, '"yes": ["ಹೌದು",', '"yes": ["badalisi", "ಹೌದು",'),
    # clashes with the other languages
    ("a Telugu dish word as a marker", KN, '"markers": [', '"markers": ["kodi", '),
    ("a Telugu-shared word as a marker", KN, '"markers": [', '"markers": ["aagali", '),
    ("a Hinglish word as a marker", KN, '"markers": [', '"markers": ["jaasti", '),
    ("a Tamil word as a marker", KN, '"markers": [', '"markers": ["venum", '),
    ("a Dakhni word as a marker", KN, '"markers": [', '"markers": ["nange", '),
    ("kodi is thrown away before biryani", KN, '"kodi biryani": "chicken biryani", ', ''),
    ("kodi is always chicken", KN, '"kodi": "",', '"kodi": "chicken",'),
    # numbers, budgets, picks
    ("two is three", KN, '"eradu": "2"', '"eradu": "3"'),
    ("a pick is off by one", KN, '"eradaneyadu": 2', '"eradaneyadu": 3'),
    ("'under' lost", KN, '"olage": "or less", ', ''),
    ("Chicken65 in one word", KN, '"ಚಿಕನ್65": "chicken 65", ', ''),
    ("a wrong area", KN, '"ಮಾಧಾಪುರ": "madhapur"', '"ಮಾಧಾಪುರ": "kondapur"'),
    ("no place endings", KN, '"adalli", "yalli", ', ''),
    ("not vegetarian read as vegetarian", KN, '"maamsahari": "non_vegetarian"', '"maamsahari": "vegetarian"'),
    ("no spice read as very spicy", KN, '"khaara illade": 0, ', ''),
    # what code says, and the prompt
    ("a sentence missing", KN, '  "you said no": {"script": "ನೀವು ಬೇಡ ಅಂದ್ರಿ", "latin": "neevu beda andri"},\n', ''),
    ("a number lost in a sentence", KN, "1 rinda {n} varegu ondu number select maadi.", "ondu number select maadi."),
    ("reviewed without a review", KN, '"preview": true', '"preview": false'),
    ("the prompt grows", KN, '"never": "English letters", "example": "', '"never": "English letters", "example": "' + "ಮಾಧಾಪುರದಲ್ಲಿ ಬಿರಿಯಾನಿ ಇದೆ. " * 12),
    # the small shared changes, and proof that the comparison with the old behaviour works
    ("the joiner is kept", L, 'word = _JOINER.sub("", word)', "pass"),
    ("the joiner is dropped with Kannada off", L, " and any(p.joiners and p.has_script(word) for p in active()):", " and 'ಕ' <= word[0] <= 'ಹ':"),
    ("the joiner is dropped for everyone", L, "if _JOINER.search(word) and any(p.joiners and p.has_script(word) for p in active()):", "if True:"),
    ("Kannada note words lost", N, "|ಆ್ಯಪ್|ಆಪ್", ""),
    ("prompt v10 changed by one word", V, "Dawat AI", "Dawat"),
    ("a Tamil word changed", TA, '"yes": [', '"yes": ["podhum", '),
    ("another language added to the English reading", L, "if p.has_script(message):", "if p.has_script(message) or 'chahiye' in message:"),
]

if __name__ == "__main__":
    sys.exit(base.main())
