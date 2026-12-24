"""Builds the review sheet a native speaker fills in, from the language's own data files, so it always shows what the app really uses.

    .venv\\Scripts\\python docs\\review\\make_review_sheet.py ta      -> docs/review/TAMIL_REVIEW.csv (opens in Excel and Google Sheets)

Works for any language with backend/app/lang/<code>.json, mobile/src/lang/<code>.json and docs/review/<code>_proposed.json."""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def rows(code: str):
    read = lambda p: json.loads((ROOT / p).read_text(encoding="utf-8"))            # noqa: E731
    chat, app, held = read(f"backend/app/lang/{code}.json"), read(f"mobile/src/lang/{code}.json"), read(f"docs/review/{code}_proposed.json")
    c, s = chat["consent"], chat["search"]
    for w in c["yes"]:                                                               # one row per word: each needs its own answer
        yield "1. MOST IMPORTANT: words that place an order", "Would a person saying ONLY this clearly mean 'yes, go ahead'? Write NO if it could mean anything else.", [w]
    for w in c.get("ask_again", []):                                                 # held back: Dawat asks again until a speaker approves (D-124)
        yield "1. MOST IMPORTANT: words that place an order", "NOT counted as a yes today: Dawat asks again, because it is close to a 'no' or 'wait' word. Said ALONE, would it always clearly mean 'yes, go ahead'? YES or NO.", [w]
    for w in c["weak_yes"]:
        yield "1. MOST IMPORTANT: words that place an order", "A soft yes (like 'ok'). Can it answer 'Shall I place the order?'", [w]
    for w in [*c["no"], *c["hesitation"]]:
        yield "2. Words that stop an order", "Does this mean 'no', 'don't' or 'wait'?", [w]
    for w in [*c["thanks"], *c["ack"]]:
        yield "3. Words that must NOT order", "Thanks or 'I see', not a yes. Right?", [w]
    for en, t in chat["say"].items():
        yield "4. What Dawat AI says", en, [t["script"], t["latin"]]
    for en, t in app["text"].items():
        yield "5. App screens", en, [t]
    yield "5. App screens", "Example messages a person could send", app["prompts"]
    for en, t in held["lines"].items():
        yield "6. Honesty lines (drafts, not used yet)", en, [t]
    by_meaning: dict = {}
    for word, meaning in s["words"].items():
        if meaning and not meaning.isdigit():
            by_meaning.setdefault(meaning, []).append(word)
    core = {"kam": "less", "lekunda": "without", "vaddu": "don't want", "ledu": "not there", "ekkuva": "more", "chala": "very", "konchem": "a little"}
    for meaning, ws in by_meaning.items():
        yield "7. Food and request words", core.get(meaning, meaning), ws
    by_area: dict = {}
    for word, area in s["areas"].items():
        by_area.setdefault(area, []).append(word)
    for area, ws in by_area.items():
        yield "8. Hyderabad areas", area, ws


def main(code: str) -> Path:
    name = json.loads((ROOT / f"backend/app/lang/{code}.json").read_text(encoding="utf-8"))["name"]
    out = ROOT / "docs/review" / f"{name.upper()}_REVIEW.csv"
    with out.open("w", encoding="utf-8-sig", newline="") as f:                      # the BOM makes Excel show the script correctly
        w = csv.writer(f)
        w.writerow([f"Please check the {name} in this food-ordering app. Everyday spoken {name} is best. Type OK, or the better wording, in the last column. "
                    "Parts 1 to 3 matter most (about 10 minutes); the rest is welcome if you have time. Keep things like {n} and {rs} as they are: the app fills them in."])
        w.writerow(["No.", "Part", "English / question", f"{name} now", "OK, or better wording"])
        for i, (part, en, words) in enumerate(rows(code), 1):
            w.writerow([i, part, en, "  |  ".join(words), ""])
    return out


if __name__ == "__main__":
    print(main(sys.argv[1]))
