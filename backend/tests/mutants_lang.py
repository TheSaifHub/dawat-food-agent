"""Planted bugs for the extra chat languages (v1.1 feature 3, D-119). LOCAL database only. Uses the runner of mutants_ratings:
temporary copies of the code and of dawat_test, never the project itself; test_lang.py must fail for each.

    .venv\\Scripts\\python backend\\tests\\mutants_lang.py [workers] [part of a name ...]"""
import sys

import mutants_ratings as base

L, C, TA = "backend/app/lang/__init__.py", "backend/app/tools/consent.py", "backend/app/lang/ta.json"
P, O, A, D, Q = (f"backend/app/{f}" for f in ("agent/picks.py", "agent/offer.py", "tools/areas.py", "tools/dishes.py", "tools/dish_query.py"))
R, G, LOOP, PR, CH, CFG = (f"backend/app/{f}" for f in ("tools/preferences.py", "agent/ledger.py", "agent/loop.py", "agent/prompts/__init__.py", "api/chat.py", "config.py"))
base.TESTS = "backend/tests/test_lang.py"
base.MUTANTS = [
    ("on by default", CFG, '(blank_to_none(os.getenv("EXTRA_LANGUAGES")) or "")', '(blank_to_none(os.getenv("EXTRA_LANGUAGES")) or "ta")'),
    ("always on", L, "if config.EXTRA_LANGUAGES else []", "if config.EXTRA_LANGUAGES else [load(c) for c in available()]"),
    ("a wrong code stops the server", L, " if c in available()] if config", "] if config"),
    # consent
    ("Tamil 'no' ignored", C, 'for p in k.consent["no"]}', "for p in ()}"),
    ("Tamil 'yes' ignored", C, 'for t in ("yes", *kinds) for p in k.consent[t]', 'for t in kinds for p in k.consent[t]'),
    ("thanks is a yes", C, 'for t in ("yes", *kinds) for p in k.consent[t]', 'for t in ("yes", "thanks", "ack", *kinds) for p in k.consent[t]'),
    ("replace words answer any question", C, "if table is also_yes]", "]"),
    ("unknown words beside a yes", C, 'elif out["yes_words"] and not out["other_words"]:', 'elif out["yes_words"]:'),
    ("yes wins over no", C, 'if out["no_words"]:', 'if out["no_words"] and not out["yes_words"]:'),
    ("weak yes + thanks is a yes", C, 'tuple(w.split()) in p.consent["weak_yes"] for p in lang.active())', "False for p in lang.active())"),
    ("a question is a yes", C, "doubtful = _question(message) or not _plain(message) or bool(TRAILING_OFF.search(message))", "doubtful = False"),
    ("Tamil words repaired as English typos", C, "if f in pack_words and w not in _KNOWN else", "if False else"),
    ("amma becomes aama", L, 'return _VOWELS.sub(r"\\1", _TRIPLES.sub(r"\\1\\1", word))', 'return re.sub(r"(.)\\1+", r"\\1", word)'),
    ("hesitation is not a no", L, 'self.consent["no"] |= self.consent["hesitation"]', "pass"),
    # which language
    ("English letters never Tamil", L, "if words & p.markers:", "if False:"),
    ("Tamil script not seen", L, "if p.has_script(message):", "if False:"),
    ("a Yes button drops the language", L, "said = [m.get", "said = [] and [m.get"),
    ("Tamil sticks after switching to English", L, "            return None                        # a real sentence", "            continue                        # a real sentence"),
    ("dish names switch to English", L, " or w in known_words for w", " for w"),
    ("code sentences stay English", L, 'text = who.pack.data["say"].get(text, {}).get(who.style, text)', "pass"),
    ("the wrong writing style", L, ".get(who.style, text)", '.get("script", text)'),
    # reading a request
    ("Tamil place endings", L, "stem = _strip(key[-1], p.place_endings,", "stem = _strip(key[-1], [],"),
    ("Tamil area names", A, "lang.area_name(text or \"\")", '(text or "")'),
    ("Tamil dish words", D, "    m = understand(query, idx, area_score, area_exact, packs=True)", "    m = understand(query, idx, area_score, area_exact)"),
    ("Tamil budgets in the guard", D, "        uu = understand(user_text.strip(), idx, area_score, area_exact, packs=True).understood", "        uu = understand(user_text.strip(), idx, area_score, area_exact).understood"),
    ("Tamil quantity and budget", D, "lang.to_core(query)", "query"),
    ("everyone's words translated", L, "    who = detect(text)\n    if who is None:\n        return text\n    p = who.pack", "    who = detect(text)\n    p = who.pack if who else active()[0]"),
    ("₹ lost", Q, "raw = tokens(lang.to_core(with_rupees(query), area_exact))", "raw = tokens(lang.to_core(query, area_exact))"),
    # picks, preferences
    ("Tamil numbers not picked", P, "    for p in lang.active():", "    for p in []:"),
    ("pick refusals in English", P, "return lang.say(who, ONLY_ONE if total == 1 else sentence, n=total)", "return lang.say(None, ONLY_ONE if total == 1 else sentence, n=total)"),
    ("Tamil 'remember this'", O, '*lang.words("preferences", "phrases")', ""),
    ("Tamil diet words", R, '{**DIET_SAID, **lang.table("preferences", "diet_said")}', "DIET_SAID"),
    ("Tamil spice words", R, '{**SPICE_SAID, **lang.table("preferences", "spice_said")}', "SPICE_SAID"),
    ("Tamil 'forget'", R, ' | lang.words("preferences", "forget")', ""),
    # the turn
    ("prompt not swapped", LOOP, "        system_prompt, prompt_version = for_language(system_prompt, prompt_version, who)", "        pass"),
    ("busy message in English", LOOP, "lang.say(who, BUSY_WITH_CART if added_to_cart else llm.BUSY_MESSAGE)", "lang.say(None, BUSY_WITH_CART if added_to_cart else llm.BUSY_MESSAGE)"),
    ("cart check in English", G, 'lines += [lang.say(who, "✓ Added', 'lines += [lang.say(None, "✓ Added'),
    ("language on every reply", CH, "            if turn.language:", "            if True:"),
    # the data
    ("'thanks' listed as a yes", TA, '"yes": [', '"yes": [\n   "nandri",'),
    ("Tamil 'do it' is a yes again", TA, '"yes": [', '"yes": ["pannunga", '),
    ("the same in Tamil script", TA, '"yes": [', '"yes": ["பண்ணிடுங்க", '),
    ("'do it' as a soft yes", TA, '"weak_yes": [', '"weak_yes": ["pannidu", '),
    ("a held-back word lost from the list", TA, '"ask_again": ["பண்ணு", ', '"ask_again": ['),
    ("a whole phrase no longer a yes", TA, '"ஆர்டர் பண்ணிடுங்க", ', ''),
    ("an English word as a marker", TA, '"markers": [', '"markers": [\n  "chicken",'),
    ("a shared Telugu word as a marker", TA, '"markers": [', '"markers": [\n  "kavali",'),
]

if __name__ == "__main__":
    sys.exit(base.main())
