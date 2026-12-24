"""Restaurant search for the Home screen (v1.1 feature 8, D-118): results while the user types.

    find_restaurants(conn, q, area_id=None, limit=20)

Pure code on the in-memory reference copy (no LLM, no SQL of its own), so it shows exactly the restaurants, open branches and
available dishes the normal list shows. It differs from the chat's search_restaurants in one way that matters: a person is
looking at the list and picks from it, so a half-typed word or a doubtful spelling can simply be shown, where the agent asks.

What matches, best first:
  name     the full name; the start of the name; every typed word starts a word of the name; the distinctive words match
           ("hotel mehfil", "paradise biryani"); then a small typo of the name (the thresholds of D-023)
  cuisine  the restaurant's cuisine ("chin" → Chinese)
  dish     an available dish of its menu, through the dish aliases, Telugu and typo rules of D-024; a half-typed last word is
           completed ("bir" → biryani). "veg biryani" keeps its diet: it never matches a non-veg dish.
Order: a restaurant whose full name was typed (capitals, spaces and punctuation ignored; if some places with that name deliver
to the chosen area, only those); then names, then cuisines and dishes.
In each, the chosen area, then branches that deliver there, then the rest, nearest first. When the query is only food
("biryani", "tiffin center", "samosa"), places too far to deliver go last even if that is their name: the person wants the
food, and can't order it from there.
"""

from rapidfuzz import fuzz

from psycopg import Connection

from app import pricing
from app.text import compact, tokens
from app.tools.areas import area_json
from app.tools.browse import NOT_A_SHORTCUT, _area
from app.tools.categories import CATEGORY_ALIASES
from app.tools.dish_query import DishIndex, understand, with_rupees
from app.tools.reference import FOOD_WORDS, GENERIC_WORDS, Reference, get_reference, km
from app.tools.restaurants import FUZZY_MIN, WORD_FUZZY_MIN_LEN, _fold_query

MIN_CHARS, MAX_QUERY_LEN, MAX_RESULTS = 2, 60, 20
MAX_WORDS = 8                                   # more is not a search; also bounds the work of one request
FOOD_FUZZY_MIN_LEN = 6                          # "mandi" is a dish, not a typo of "Mandir"; "biriyani" may still find "Biryani"
COMPLETE_FROM, MAX_COMPLETIONS = 3, 6           # letters before a dish word is completed; how many completions are tried
SHOWN_DISHES = 2
# Spellings of one word, not typos: "biryani" must find "Raju Gari Biriyani" round the corner before a "Biryani" 7 km away.
SPELLINGS = {k: v for k, v in CATEGORY_ALIASES.items() if v in ("biryani", "kebab") and len(tokens(k)) == 1}
SPELLINGS[tokens("బిర్యానీ")[0]] = "biryani"
FULL, START, WORDS, CORE, TYPO = range(5)       # name tiers


def _usual(words: list[str]) -> list[str]:
    """The words in the spelling both sides are compared in ("biriyani" → biryani, "resturant" → restaurant)."""
    return [SPELLINGS.get(w, w) for w in _fold_query(words)[0]]


def _core(words: list[str]) -> list[str]:
    return [w for w in words if w not in GENERIC_WORDS and w not in FOOD_WORDS]


class _Names:
    """Each restaurant's name, prepared once per reference copy."""

    def __init__(self, ref: Reference):
        self.ref = ref
        self.rows = []
        self.full: dict[str, set[str]] = {}      # full name, no spaces → the restaurants called that
        self.food = {compact(c) for r in ref.restaurants.values() for c in r["cuisines"] or []} | set(ref.dish_index.exact)   # food, not a place
        for r in ref.restaurants.values():
            if ref.branches_by_restaurant.get(r["restaurant_id"]):
                words = tokens(r["name"])
                same = [SPELLINGS.get(w, w) for w in words]              # the name as written, and in the usual spelling
                self.rows.append((r, list(dict.fromkeys(words + same)), ("".join(words), "".join(same)), r["core_compact"]))
                forms = [words, same, *(_usual(tokens(n)) for n in (r["name"], r["name"].replace("&", " ")))]
                for ws in forms:
                    self.full.setdefault("".join(ws), set()).add(r["restaurant_id"])
                if not _core(forms[2]):                                  # "Grill", "Tiffin Center": also when typed "tiffincenter"
                    self.food.update("".join(ws) for ws in forms)
        self.cuisines = {c: tokens(c) for r in ref.restaurants.values() for c in (r["cuisines"] or []) if c not in NOT_A_SHORTCUT}


_names: _Names | None = None


def _prepared(ref: Reference) -> _Names:
    global _names
    if _names is None or _names.ref is not ref:
        _names = _Names(ref)
    return _names


def _starts(typed: list[str], words: list[str]) -> bool:
    return all(any(w.startswith(t) for w in words) for t in typed)


def _near(typed: str, word: str) -> float:
    """How well `typed` fits `word` or its beginning, so a typo is forgiven before the word is finished ("bawrc")."""
    n = len(typed)
    least = n - 1 if n >= 6 else n               # short: only a different ending or a letter left out ("bawr" is not "bar", "burgr" not "burr")
    if len(word) < least:
        return 0
    return max(fuzz.ratio(typed, word), *(fuzz.ratio(typed, word[:k]) for k in range(least, n + 2)))


def _name_tier(typed: list[str], core: list[str], whole: str, food_only: bool, name: list[str], wholes: tuple[str, str], core_c: str):
    """(tier, -closeness) or None."""
    if whole in wholes:
        return FULL, 0
    if any(n.startswith(whole) for n in wholes):
        return START, 0
    if _starts(typed, name):
        return WORDS, 0
    if len("".join(core)) >= 3 and _starts(core, name):       # "no chicken" is not a search for names in "no"
        return CORE, 0 if "".join(core) == core_c else 1
    if not core and not food_only:              # only words like "hotel": nothing distinctive to misspell
        return None
    want, min_len = (typed, FOOD_FUZZY_MIN_LEN) if food_only else (core, WORD_FUZZY_MIN_LEN)
    if len(joined := "".join(want)) < min_len:
        return None
    score = _near(joined, wholes[1] if food_only else core_c)
    if score < FUZZY_MIN and all(len(w) >= min_len for w in want):
        score = min(max((_near(w, n) for n in name), default=0) for w in want)
    return (TYPO, -score) if score >= FUZZY_MIN else None


def _completions(idx: DishIndex, last: str) -> list[str]:
    """Dish words the half-typed last word could become, the ones most dishes use first."""
    if len(last) < COMPLETE_FROM or last in idx.dish_vocab:
        return []
    found = [w for w in idx.dish_vocab if w.startswith(last)]
    return sorted(found, key=lambda w: (-idx.freq.get(w, 0), w))[:MAX_COMPLETIONS]


def _dishes(idx: DishIndex, words: list[str]) -> tuple[dict[str, int], bool, bool, bool]:
    """(dish_id → tier, some words fit no dish, a spelling was corrected, "vegetarian" alone was asked for)."""
    def read(ws):
        m = understand(" ".join(ws), idx, lambda _t: 0)
        if m.status == "confirm" and m.confirm:               # a doubtful typo: the list shows which dish matched, the person judges
            word, cand = m.confirm["word"], tokens(m.confirm["candidate"])
            again = understand(" ".join(x for w in ws for x in (cand if w == word or idx.singular(w) == word else [w])), idx, lambda _t: 0)
            again.understood.corrections[word] = " ".join(cand)
            return again
        return m

    tiers: dict[str, int] = {}
    partial = corrected = veg = False
    tries = [[*words[:-1], c] for c in _completions(idx, words[-1])] or [words]
    for ws in tries:                                          # "no chicken" and unclear veg wording come back with no dishes
        m = read(ws)
        u = m.understood
        if m.status == "any" and u.is_veg and len(tries) == 1:
            veg = True
        partial, corrected = partial or bool(u.unmatched_words), corrected or bool(u.corrections)
        for d, t in m.tiers.items():
            f = idx.dishes[d]
            if (u.is_veg is not None and f["is_veg"] != u.is_veg) or (u.min_spice is not None and f["spice_level"] < u.min_spice) \
                    or (u.max_spice is not None and f["spice_level"] > u.max_spice):
                continue
            tiers[d] = min(t, tiers.get(d, t))
    return tiers, partial, corrected, veg


def _cuisines(names: _Names, words: list[str]) -> set[str]:
    out = {c for c, ws in names.cuisines.items() if _starts(words, ws)}
    if not out and all(len(w) >= 5 for w in words):
        out = {c for c, ws in names.cuisines.items() if all(max(fuzz.ratio(w, x) for x in ws) >= FUZZY_MIN for w in words)}
    return out


def find_restaurants(conn: Connection, q: str, area_id: str | None = None, limit: int = MAX_RESULTS) -> dict:
    if not isinstance(q, str) or len(q) > MAX_QUERY_LEN:
        return {"status": "invalid_input", "message": f"Search with at most {MAX_QUERY_LEN} characters."}
    limit = max(1, min(int(limit), MAX_RESULTS))
    ref = get_reference(conn)
    area = None
    if area_id is not None:
        area, answer = _area(ref, area_id)
        if answer:
            return answer

    def done(results: list[dict], total: int) -> dict:
        return {"status": "ok" if results else "empty", "query": q.strip(), "area": area_json(area) if area else None,
                "total": total, "results": results, "max_delivery_km": pricing.MAX_DELIVERY_KM}

    words = _usual(tokens(q)[:MAX_WORDS])
    whole = "".join(words)
    if not MIN_CHARS <= len(whole) <= 2 * MAX_QUERY_LEN:      # only symbols, one letter, or one character that unfolds into many
        return done([], 0)
    names = _prepared(ref)
    core = _core(words)
    food_only = not core and any(w in FOOD_WORDS for w in words)

    # hits: restaurant_id → (group, tier, closeness, what matched, the matched dishes)
    hits: dict[str, tuple] = {}
    for r, name, wholes, core_c in names.rows:
        if tier := _name_tier(words, core, whole, food_only, name, wholes, core_c):
            hits[r["restaurant_id"]] = (1 if tier[0] == TYPO else 0, *tier, "name", [])
    plain_food = not core or whole in names.food
    called_that = set() if plain_food else names.full.get(whole, set())
    hits.update({rid: (0, FULL, 0, "name", []) for rid in called_that})
    sure = any(h[0] == 0 for h in hits.values())              # someone's name really starts like this

    if cuisines := _cuisines(names, words):
        for r, *_ in names.rows:
            if r["restaurant_id"] not in hits and (c := next((c for c in r["cuisines"] or [] if c in cuisines), None)):
                hits[r["restaurant_id"]] = (2, 0, 0, "cuisine", [c])
    tiers, partial, corrected, veg = _dishes(ref.dish_index, _usual(tokens(with_rupees(q))[:MAX_WORDS]))       # "₹150" stays a price
    if tiers and not (partial and hits) and not (corrected and sure):
        served: dict[str, list] = {}
        for d, t in tiers.items():
            for i in ref.items_by_dish.get(d, ()):
                if i["is_available"]:
                    served.setdefault(i["restaurant_id"], []).append((t, i["name"]))
        for rid, found in served.items():
            if rid not in hits and ref.branches_by_restaurant.get(rid):
                found.sort()
                hits[rid] = (2, 1 + found[0][0], 0, "dish", [n for _, n in found[:SHOWN_DISHES]])
    if veg:
        for r, *_ in names.rows:
            if r["veg_only"] and r["restaurant_id"] not in hits:
                hits[r["restaurant_id"]] = (2, 0, 0, "veg_only", [])

    def nearest(rid: str) -> tuple[dict, float | None, int]:
        """(branch to show, its distance, 0 in the chosen area / 1 delivers there / 2 too far)"""
        branches = ref.branches_by_restaurant[rid]
        if area is None:
            return branches[0], None, 0
        own = [b for b in branches if b["area_id"] == area["area_id"]]                  # a branch in the chosen area is "nearest"
        dist, _, branch = min((km(b["lat"], b["lon"], area["lat"], area["lon"]), b["branch_id"], b) for b in own or branches)
        return branch, dist, 0 if own else 1 if pricing.within_delivery_range(dist) else 2

    top = {rid for rid in called_that if nearest(rid)[2] < 2} or called_that            # too-far namesakes only when none delivers
    ranked = []
    for rid, (group, tier, close, on, matched) in hits.items():
        branch, dist, place = nearest(rid)
        r = ref.restaurants[rid]
        far_last = place == 2 and plain_food
        ranked.append(((rid not in top, far_last, group, place, tier, close, dist or 0, r["name"].lower(), rid), r, branch, dist, len(ref.branches_by_restaurant[rid]), on, matched))
    ranked.sort(key=lambda x: x[0])
    return done([{
        "restaurant_id": r["restaurant_id"], "name": r["name"], "cuisines": list(r["cuisines"] or []), "veg_only": r["veg_only"],
        "branch": {"branch_id": b["branch_id"], "label": b["label"], "area": ref.areas[b["area_id"]]["name"],
                   "distance_km": None if dist is None else round(dist, 1)},
        "more_branches": n - 1, "delivers": None if dist is None else pricing.within_delivery_range(dist),
        "matched_on": on, "matched": matched,
    } for _, r, b, dist, n, on, matched in ranked[:limit]], len(ranked))
