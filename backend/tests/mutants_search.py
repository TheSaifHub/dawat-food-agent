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
    ("another spelling is a typo (query)", T, "    words = _usual(tokens(q)[:MAX_WORDS])", "    words = _fold_query(tokens(q)[:MAX_WORDS])[0]"),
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
    ("not the branch in the area", T, 'own = [b for b in branches if b["area_id"] == area["area_id"]]', "own = [b for b in branches if b is min(branches, key=lambda x: km(x['lat'], x['lon'], area['lat'], area['lon'])) and b['area_id'] == area['area_id']]"),
    ("area does not come first", T, "far_last, group, place, tier, close, dist or 0,", "far_last, group, 0, tier, close, 0,"),
    ("too far not last for food", T, "far_last = place == 2 and plain_food", "far_last = False"),
    ("too far last for names too", T, "far_last = place == 2 and plain_food", "far_last = place == 2"),
    ("full name not on top", T, "(rid not in top, far_last,", "(False, far_last,"),
    ("every name match on top", T, "(rid not in top, far_last,", "(group != 0, far_last,"),
    ("food names on top too", T, "set() if plain_food else names.full", "names.full"),
    ("food typed without spaces is a name", T, "plain_food = not core or whole in names.food", "plain_food = not core"),
    ("only listed foods are food", T, "self.food.update(", "set().update("),
    ("a cuisine is not food", T, '{compact(c) for r in ref.restaurants.values() for c in r["cuisines"] or []} | ', ""),
    ("a dish is not food", T, " | set(ref.dish_index.exact) ", " "),
    ("& must be typed", T, 'for n in (r["name"], r["name"].replace("&", " "))', 'for n in (r["name"], r["name"])'),
    ("one place per name", T, "self.full.setdefault(\"\".join(ws), set()).add(r[\"restaurant_id\"])", "self.full[\"\".join(ws)] = {r[\"restaurant_id\"]}"),
    ("too-far namesakes stay on top", T, "top = {rid for rid in called_that if nearest(rid)[2] < 2} or called_that", "top = called_that"),
    ("too far never on top", T, "if nearest(rid)[2] < 2} or called_that", "if nearest(rid)[2] < 2}"),
    ("on top only in the chosen area itself", T, "if nearest(rid)[2] < 2}", "if nearest(rid)[2] < 1}"),
    ("same name: any order", T, "place, tier, close, dist or 0,", "0 if rid in called_that else place, tier, close, -(dist or 0) if rid in called_that else dist or 0,"),
    ("delivery limit not told", T, '"delivers": None if dist is None else pricing.within_delivery_range(dist)', '"delivers": None if dist is None else True'),
    ("branch count off by one", T, '"more_branches": n - 1', '"more_branches": n'),
    ("total is the page", T, "ranked[:limit]], len(ranked))", "ranked[:limit]], len(ranked[:limit]))"),
    ("no cap on results", T, "limit = max(1, min(int(limit), MAX_RESULTS))", "limit = 100000"),
    ("no length limit in the tool", T, "len(q) > MAX_QUERY_LEN", "len(q) > 10**9"),
    ("symbols list everything", T, "if not MIN_CHARS <= len(whole) <= 2 * MAX_QUERY_LEN:", "if False:"),
    ("unfolding text not bounded", T, "if not MIN_CHARS <= len(whole) <= 2 * MAX_QUERY_LEN:", "if len(whole) < MIN_CHARS:"),
    ("Telugu brand names", T, "words = _usual(tokens(q)[:MAX_WORDS])", "words = [SPELLINGS.get(w, w) for w in tokens(q)[:MAX_WORDS]]"),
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
