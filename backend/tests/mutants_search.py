"""Planted bugs for the Home restaurant search (v1.1 feature 8, D-118). LOCAL database only. Uses the runner of mutants_ratings:
temporary copies of the code and of dawat_test, never the project itself; test_search.py must fail for each.

    .venv\\Scripts\\python backend\\tests\\mutants_search.py [workers] [part of a name ...]"""
import sys

import mutants_ratings as base

T, A = "backend/app/tools/search.py", "backend/app/api/search.py"
base.TESTS = "backend/tests/test_search.py"
base.MUTANTS = [
    ("closed-only restaurants listed", T, 'if ref.branches_by_restaurant.get(r["restaurant_id"]):', "if True:"),
    ("full name not first", T, "        return FULL, 0\n", "        return WORDS, 0\n"),
    ("another spelling is a typo (names)", T, "same = [SPELLINGS.get(w, w) for w in words] ", "same = words "),
    ("another spelling is a typo (query)", T, "    words = [SPELLINGS.get(w, w) for w in words]\n", ""),
    ("half-typed names not found", T, "return all(any(w.startswith(t) for w in words) for t in typed)", "return all(any(w == t for w in words) for t in typed)"),
    ("any one word is enough", T, "return all(any(w.startswith(t) for w in words) for t in typed)", "return any(any(w.startswith(t) for w in words) for t in typed)"),
    ("generic words must be in the name", T, 'if len("".join(core)) >= 3 and _starts(core, name):', "if False:"),
    ("'no chicken' finds Noodles", T, 'if len("".join(core)) >= 3 and _starts(core, name):', "if core and _starts(core, name):"),
    ("no typos", T, "return (TYPO, -score) if score >= FUZZY_MIN else None", "return None"),
    ("typos too loose", T, "return (TYPO, -score) if score >= FUZZY_MIN else None", "return (TYPO, -score) if score >= 70 else None"),
    ("short lookalikes match", T, "least = n - 1 if n >= 6 else n ", "least = n - 1 "),
    ("typo ranks with real names", T, "(1 if tier[0] == TYPO else 0, *tier", "(0, *tier"),
    ("half-typed dishes not found", T, "tries = [[*words[:-1], c] for c in _completions(idx, words[-1])] or [words]", "tries = [words]"),
    ("doubtful dish typos dropped", T, 'if m.status == "confirm" and m.confirm:', "if False:"),
    ("diet ignored", T, '(u.is_veg is not None and f["is_veg"] != u.is_veg) or ', ""),
    ("sold-out dishes count", T, 'if i["is_available"]:', "if True:"),
    ("guessed dish under a sure name", T, "if tiers and not (partial and hits) and not (corrected and sure):", "if tiers:"),
    ("dishes before names", T, 'hits[rid] = (2, 1 + found[0][0], 0, "dish"', 'hits[rid] = (-1, 1 + found[0][0], 0, "dish"'),
    ("cuisines not searched", T, "if cuisines := _cuisines(names, words):", "if cuisines := set():"),
    ("cuisine typos", T, "if not out and all(len(w) >= 5 for w in words):", "if False:"),
    ("Multi-cuisine searchable", T, " if c not in NOT_A_SHORTCUT}", "}"),
    ("veg_only for everyone", T, 'if r["veg_only"] and r["restaurant_id"] not in hits:', 'if r["restaurant_id"] not in hits:'),
    ("not the branch in the area", T, 'if own := [b for b in branches if b["area_id"] == area["area_id"]]:', "if own := []:"),
    ("area does not come first", T, "(far_last, group, place, tier, close, dist or 0,", "(far_last, group, 0, tier, close, 0,"),
    ("too far not last for food", T, "far_last = place == 2 and not core", "far_last = False"),
    ("too far last for names too", T, "far_last = place == 2 and not core", "far_last = place == 2"),
    ("delivery limit not told", T, '"delivers": None if dist is None else pricing.within_delivery_range(dist)', '"delivers": None if dist is None else True'),
    ("branch count off by one", T, '"more_branches": n - 1', '"more_branches": n'),
    ("total is the page", T, "ranked[:limit]], len(ranked))", "ranked[:limit]], len(ranked[:limit]))"),
    ("no cap on results", T, "limit = max(1, min(int(limit), MAX_RESULTS))", "limit = 100000"),
    ("no length limit in the tool", T, "len(q) > MAX_QUERY_LEN", "len(q) > 10**9"),
    ("symbols list everything", T, "if not MIN_CHARS <= len(whole) <= 2 * MAX_QUERY_LEN:", "if False:"),
    ("unfolding text not bounded", T, "if not MIN_CHARS <= len(whole) <= 2 * MAX_QUERY_LEN:", "if len(whole) < MIN_CHARS:"),
    ("Telugu brand names", T, "words, _ = _fold_query(tokens(q)[:MAX_WORDS])", "words = tokens(q)[:MAX_WORDS]"),
    ("no rate limit", A, ", dependencies=[Depends(search_limit)]", ""),
    ("no server-wide limit", A, "_all if len(_all) >= PER_SERVER else None", "None"),
    ("no limit per caller", A, "mine if len(mine) >= PER_CALLER else ", ""),
    ("limit never ends", A, "while _all and now - _all[0] >= WINDOW_S:", "while False:"),
    ("callers never forgotten", A, "if now - v[-1] >= WINDOW_S]:", "if False]:"),
    ("address kept", A, 'caller = hash(forwarded[:64] or (request.client.host if request.client else ""))', 'caller = forwarded[:64] or (request.client.host if request.client else "")'),
    ("no Retry-After", A, 'headers={"Retry-After": str(wait)}', "headers={}"),
    ("query length open in the route", A, "Query(min_length=search.MIN_CHARS, max_length=search.MAX_QUERY_LEN)", "Query(min_length=search.MIN_CHARS)"),
    ("one letter accepted", A, "Query(min_length=search.MIN_CHARS, max_length=search.MAX_QUERY_LEN)", "Query(max_length=search.MAX_QUERY_LEN)"),
]
if __name__ == "__main__":
    sys.exit(base.main())
