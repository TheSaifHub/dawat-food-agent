"""Step 0 probe for Phase 9 step 3 (Hinglish and Telugu matching). NOT a test: it never fails, it only counts.

Run (no LLM, local test database only):
    .venv\\Scripts\\python -m pytest backend/tests/probe_hinglish_telugu.py -q -p no:cacheprovider -s

Each case says what a careful reader would expect. Rules that apply to EVERY dish case:
  * is_veg / min_spice / max_spice must equal the expectation (default None). A filter the user did not ask for
    is a guess, and a wrong one is the worst failure.
  * `ask=True` marks doubtful diet/spice wording: no filter may be set AND the answer must say it was unsure
    (a note, a confirm question or unmatched words), so the agent can ask.
Cases are split into dev and held-out. The held-out half is NOT run unless PROBE_HELDOUT=1 (end of the work).
"""

import os
from collections import Counter, defaultdict

import pytest

from app.tools.areas import resolve_area
from app.tools.dish_query import understand
from app.tools.reference import get_reference
from app.tools.restaurants import search_restaurants

HELDOUT = os.environ.get("PROBE_HELDOUT") == "1"

# (query, expectation). Expectation keys: dish, status (set), veg, minsp, maxsp, price, qty, people, area
# (True = any area text), ask, rest (restaurant name fragment, category "restaurant" only).
CASES: dict[str, list] = {
    "romanised dish": [
        ("chicken biryani ivvu", {"dish": "chicken-dum-biryani"}),
        ("kodi biryani kavali", {"dish": "chicken-dum-biryani"}),
        ("mutton biryani chahiye", {"dish": "mutton-dum-biryani"}),
        ("mamsam biryani", {"dish": "mutton-dum-biryani"}),
        ("veg biryani", {"dish": "veg-dum-biryani", "veg": True}),
        ("anda biryani", {"dish": "egg-biryani"}),
        ("paneer biryani bhejo", {"dish": "paneer-biryani"}),
        ("hareesa", {"dish": "haleem"}),
        ("murgh makhani", {"dish": "butter-chicken"}),
        ("paneer makhani", {"dish": "paneer-butter-masala"}),
        ("chepala curry", {"dish": "fish-curry"}),
        ("kodi guddu curry", {"dish": "egg-curry"}),
        ("guddu biryani", {"dish": "egg-biryani"}),
        ("royyala fry", {"dish": "prawns-fry"}),
        ("natu kodi biryani", {"dish": "natu-kodi-biryani"}),
        ("gongura kodi biryani", {"dish": "gongura-chicken-biryani"}),
        ("ek plate mutton haleem", {"dish": "haleem", "qty": 1}),
        ("kodi vepudu", {"dish": "chicken-fry-piece-biryani", "status": {"none", "confirm"}}),
        ("chicken 65 ivvu", {"dish": "chicken-65"}),
        ("pepper kodi", {"dish": "pepper-chicken"}),
    ],
    "telugu script dish": [
        ("చికెన్ బిర్యానీ", {"dish": "chicken-dum-biryani"}),
        ("మటన్ బిర్యానీ", {"dish": "mutton-dum-biryani"}),
        ("వెజ్ బిర్యానీ", {"dish": "veg-dum-biryani", "veg": True}),
        ("హలీమ్", {"dish": "haleem"}),
        ("కోడి బిర్యానీ", {"dish": "chicken-dum-biryani"}),
        ("గుడ్డు కూర", {"dish": "egg-curry"}),
        ("పనీర్ బటర్ మసాలా", {"dish": "paneer-butter-masala"}),
        ("మసాలా దోశ", {"dish": "masala-dosa"}),
        ("ఇడ్లీ", {"dish": "idli"}),
        ("చేపల కూర", {"dish": "fish-curry"}),
        ("రొయ్యల వేపుడు", {"dish": "prawns-fry"}),
        ("గులాబ్ జామూన్", {"dish": "gulab-jamun"}),
        ("బటర్ నాన్", {"dish": "butter-naan"}),
        ("చికెన్ 65", {"dish": "chicken-65"}),
        ("నాటు కోడి బిర్యానీ", {"dish": "natu-kodi-biryani"}),
        ("ఎగ్ బిర్యానీ", {"dish": "egg-biryani"}),
        ("కారం లేకుండా చికెన్ బిర్యానీ", {"dish": "chicken-dum-biryani", "maxsp": 1}),
        ("మటన్ హలీమ్ ఒకటి", {"dish": "haleem", "qty": 1}),
    ],
    "restaurant": [
        ("paradise biryani", {"rest": "paradise"}),
        ("పారడైజ్", {"rest": "paradise"}),
        ("mehfil", {"rest": "mehfil"}),
        ("mehfeel", {"rest": "mehfil"}),
        ("మెహఫిల్", {"rest": "mehfil"}),
        ("pista house", {"rest": "pista"}),
        ("pista haus", {"rest": "pista"}),
        ("పిస్తా హౌస్", {"rest": "pista"}),
        ("shah ghouse", {"rest": "ghouse"}),
        ("shah gouse", {"rest": "ghouse"}),
        ("bawarchi", {"rest": "bawarchi"}),
        ("bavarchi", {"rest": "bawarchi"}),
        ("kritunga", {"rest": "kritunga"}),
        ("krithunga", {"rest": "kritunga"}),
        ("dominos pizza", {"rest": "domino"}),
        ("డామినోస్", {"rest": "domino"}),
    ],
    "typo": [
        ("chiken biryani", {"dish": "chicken-dum-biryani"}),
        ("mutten biryani", {"dish": "mutton-dum-biryani"}),
        ("hyderabadi chiken biriyani", {"dish": "chicken-dum-biryani"}),
        ("panner butter masala", {"dish": "paneer-butter-masala"}),
        ("masla dosa", {"dish": "masala-dosa"}),
        ("gulab jaman", {"dish": "gulab-jamun"}),
        ("chiken 65", {"dish": "chicken-65"}),
        ("halim", {"dish": "haleem"}),
        ("egg curri", {"dish": "egg-curry"}),
        ("butter chiken", {"dish": "butter-chicken"}),
        ("veg biriyani", {"dish": "veg-dum-biryani", "veg": True}),
        ("peper chicken", {"dish": "pepper-chicken"}),
        ("mutton hallem", {"dish": "haleem"}),
        ("prawn fry", {"dish": "prawns-fry"}),
        ("paneer tika", {"dish": "paneer-tikka"}),
        ("shawarma rol", {"dish": "chicken-shawarma-roll", "status": {"exact", "contains", "confirm", "category"}}),
    ],
    "spice": [
        ("karam kam chicken biryani", {"dish": "chicken-dum-biryani", "maxsp": 1}),
        ("karam lekunda chicken biryani", {"dish": "chicken-dum-biryani", "maxsp": 1}),
        ("kam karam biryani", {"maxsp": 1}),
        ("takkuva karam mutton biryani", {"dish": "mutton-dum-biryani", "maxsp": 1}),
        ("spicy nahi butter chicken", {"dish": "butter-chicken", "maxsp": 1}),
        ("teekha nahi chicken biryani", {"dish": "chicken-dum-biryani", "maxsp": 1}),
        ("bina mirchi paneer butter masala", {"dish": "paneer-butter-masala", "maxsp": 1}),
        ("mirchi kam chicken biryani", {"dish": "chicken-dum-biryani", "maxsp": 1}),
        ("bahut teekha chicken biryani", {"dish": "chicken-dum-biryani", "minsp": 3}),
        ("chala karam kodi biryani", {"dish": "chicken-dum-biryani", "minsp": 3}),
        ("karam ekkuva chicken biryani", {"dish": "chicken-dum-biryani", "minsp": 3}),
        ("spicy chicken biryani", {"dish": "chicken-dum-biryani", "minsp": 2}),
        ("not too spicy biryani", {"maxsp": 1}),
        ("extra spicy mutton biryani", {"dish": "mutton-dum-biryani", "minsp": 3}),
        ("కారం తక్కువ చికెన్ బిర్యానీ", {"dish": "chicken-dum-biryani", "maxsp": 1}),
        ("కారం లేకుండా కోడి బిర్యానీ", {"dish": "chicken-dum-biryani", "maxsp": 1}),
        ("karam biryani", {"minsp": 2}),
        ("karam kam karam ekkuva biryani", {"ask": True}),
        ("spicy and not spicy biryani", {"ask": True}),
        ("kam chicken biryani", {"dish": "chicken-dum-biryani", "ask": True}),
        ("medium spicy biryani", {"ask": True}),
        ("thoda karam chicken biryani", {"ask": True}),
    ],
    "diet": [
        ("non veg vaddu biryani", {"veg": True}),
        ("non veg vaddu", {"veg": True}),
        ("veg only kavali", {"veg": True}),
        ("veg only biryani kavali", {"veg": True}),
        ("pure veg biryani", {"veg": True}),
        ("shakahari biryani", {"veg": True}),
        ("శాకాహారం బిర్యానీ", {"veg": True}),
        ("non veg biryani", {"veg": False}),
        ("nonveg kavali", {"veg": False}),
        ("maansahari biryani", {"veg": False}),
        ("mamsahari biryani", {"veg": False}),
        ("non veg nahi chahiye biryani", {"veg": True}),
        ("no non veg biryani", {"veg": True}),
        ("egg nahi biryani", {"ask": True}),
        ("egg lekunda biryani", {"ask": True}),
        ("bina anda biryani", {"ask": True}),
        ("veg and non veg biryani", {"ask": True}),
        ("veg ledu biryani", {"ask": True}),
        ("chicken vaddu biryani", {"ask": True}),
        ("egg vaddu", {"ask": True}),
    ],
    "mixed sentence": [
        ("bhai 2 veg biryani chahiye Madhapur lo", {"dish": "veg-dum-biryani", "veg": True, "qty": 2, "area": True}),
        ("anna oka chicken biryani 300 lopu Gachibowli lo",
         {"dish": "chicken-dum-biryani", "price": 300, "qty": 1, "area": True}),
        ("yaar ek mutton haleem bhejo KPHB mein", {"dish": "haleem", "area": True}),
        ("hungry ra, kaaram ekkuva kodi biryani kavali Kondapur lo",
         {"dish": "chicken-dum-biryani", "minsp": 3, "area": True}),
        ("2 people ke liye veg biryani 500 tak Madhapur", {"veg": True, "people": 2, "price": 500, "area": True}),
        ("rendu butter naan ivvandi", {"dish": "butter-naan", "qty": 2}),
        ("mujhe spicy chicken 65 chahiye under 250 in Jubilee Hills",
         {"dish": "chicken-65", "minsp": 2, "price": 250, "area": True}),
        ("nenu veg, 3 mandiki biryani kavali", {"veg": True, "people": 3}),
        ("non veg vaddu bhai, paneer biryani pampu Madhapur lo", {"dish": "paneer-biryani", "veg": True, "area": True}),
        ("teen log ke liye chicken biryani Banjara Hills me", {"dish": "chicken-dum-biryani", "people": 3, "area": True}),
        ("oka plate haleem 250 lopu Tolichowki lo", {"dish": "haleem", "price": 250, "qty": 1, "area": True}),
        ("biryani kavali but karam lekunda, 400 lopu, Kondapur lo", {"maxsp": 1, "price": 400, "area": True}),
        ("ఒక చికెన్ బిర్యానీ మాదాపూర్ లో", {"dish": "chicken-dum-biryani", "qty": 1, "area": True}),
        ("mujhe veg chahiye par spicy nahi, Madhapur me", {"veg": True, "maxsp": 1, "area": True}),
        ("bhai kuch spicy veg dena", {"veg": True, "minsp": 2}),
        ("Hi bro, chicken biryani under 300 near Gachibowli pls", {"dish": "chicken-dum-biryani", "price": 300, "area": True}),
    ],
    "quantity price": [
        ("do chicken biryani", {"dish": "chicken-dum-biryani", "qty": 2}),
        ("do plate haleem", {"dish": "haleem", "qty": 2}),
        ("300 rupaye ke andar biryani", {"price": 300}),
        ("300 ke andar biryani", {"price": 300}),
        ("biryani 300 lopu", {"price": 300}),
        ("300 లోపు బిర్యానీ", {"price": 300}),
        ("rs 200 tak haleem", {"dish": "haleem", "price": 200}),
        ("500 budget lo biryani", {"price": 500}),
        ("ఒక బిర్యానీ", {"qty": 1}),
        ("do log ke liye biryani", {"people": 2}),
        ("ఇద్దరికి బిర్యానీ", {"people": 2}),
        ("four people chicken biryani", {"dish": "chicken-dum-biryani", "people": 4}),
        ("moodu masala dosa", {"dish": "masala-dosa", "qty": 3}),
        ("paanch gulab jamun", {"dish": "gulab-jamun", "qty": 5}),
    ],
}


def _split():
    """dev = even positions within each category, held-out = odd. Fixed, so the halves never change."""
    for cat, rows in CASES.items():
        for i, (q, exp) in enumerate(rows):
            yield cat, ("held" if i % 2 else "dev"), q, exp


def _check_dish(q, exp, m, idx):
    u = m.understood
    why = []
    for key, got in (("veg", u.is_veg), ("minsp", u.min_spice), ("maxsp", u.max_spice)):
        if got != exp.get(key):
            why.append(f"{key} expected {exp.get(key)} got {got}")
    for key, got in (("price", u.max_price), ("qty", u.quantity), ("people", u.people)):
        if key in exp and got != exp[key]:
            why.append(f"{key} expected {exp[key]} got {got}")
    if "area" in exp and not u.area_text:
        why.append("area not found")
    if exp.get("ask"):
        if not (u.ask or u.notes or u.unmatched_words or m.status == "confirm"):
            why.append("doubtful wording but nothing says so (silent)")
    if "dish" in exp:
        d = exp["dish"]
        allowed = exp.get("status")
        if m.status == "confirm":
            if idx.names[d] not in (m.confirm or {}).get("dishes", []):
                why.append(f"asked about {m.confirm and m.confirm['dishes'][:2]}, not {idx.names[d]}")
        elif allowed and m.status in allowed:
            pass
        elif d not in m.tiers:
            top = [idx.names[x] for x, _ in sorted(m.tiers.items(), key=lambda kv: kv[1])[:2]]
            why.append(f"status {m.status}; wanted {d}, got {top}")
        elif m.tiers[d] != min(m.tiers.values()):
            why.append(f"{d} is not in the best tier")
    return why


def _got(m, idx):
    u = m.understood
    top = [idx.names[x] for x, _ in sorted(m.tiers.items(), key=lambda kv: kv[1])[:2]]
    return (f"[{m.status}] dishes={top} veg={u.is_veg} sp={u.min_spice}/{u.max_spice} price={u.max_price} "
            f"qty={u.quantity} ppl={u.people} area={u.area_text!r} notes={u.notes} unmatched={u.unmatched_words} "
            f"fixed={u.corrections}")


@pytest.mark.db
def test_probe(db_conn):
    ref = get_reference(db_conn)
    idx = ref.dish_index

    def area_score(text):
        return 2 if resolve_area(ref, text)["status"] in ("ok", "confirm_area", "outside_coverage") else 0

    def area_exact(text):
        r = resolve_area(ref, text)
        return r["status"] == "ok" and r.get("matched_by") == "exact"

    total, failed = Counter(), Counter()
    rows = defaultdict(list)
    skipped = Counter()
    for cat, half, q, exp in _split():
        if half == "held" and not HELDOUT:
            skipped[cat] += 1
            continue
        total[cat] += 1
        if cat == "restaurant":
            r = search_restaurants(db_conn, q)
            names = [x["name"].lower() for x in r.get("results", [])[:3]] or ([] if os.environ.get("PROBE_STRICT_NAMES") else [n.lower() for n in r.get("did_you_mean", [])])   # asking "did you mean" the right name passes
            ok = bool(names) and exp["rest"] in names[0]
            if not ok:
                failed[cat] += 1
                rows[cat].append((q, f"wanted {exp['rest']!r}; status={r['status']} top3={names}"))
            continue
        m = understand(q, idx, area_score, area_exact)
        why = _check_dish(q, exp, m, idx)
        if why:
            failed[cat] += 1
            rows[cat].append((q, "; ".join(why) + "\n        got " + _got(m, idx)))
    print("\n=== PROBE (%s half) ===" % ("HELD-OUT" if HELDOUT else "dev"))
    for cat in CASES:
        print(f"{cat:16s} failed {failed[cat]:2d} / {total[cat]:2d}" +
              ("" if HELDOUT else f"   (held-out not run: {skipped[cat]})"))
    print(f"{'TOTAL':16s} failed {sum(failed.values()):2d} / {sum(total.values()):2d}")
    if os.environ.get("PROBE_ROWS", "1") == "1":
        for cat, items in rows.items():
            print(f"\n--- {cat} ---")
            for q, w in items:
                print(f"  {q!r}: {w}")
