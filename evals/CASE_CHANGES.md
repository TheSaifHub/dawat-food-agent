# Changes to eval cases (every change, with the reason)

Rule (Saif, Session 32): any change to a case after it was approved is written here with a reason.

## 2026-10-27, Session 32 (step 1, approved by Saif)
- All 34 existing cases got a `group` (search 5, clarify-edge 5, multilingual 7, confirmation 6, memory-diet 7, planner 4). Reason: the report must show a pass rate per group.
- 28 cases added (62 total), then 2 more (64): `plan-five-mixed-diet-1500` (a planner margin: CLAUDE.md wants 15+ planner scenarios and the first count had none to spare) and `multi-fourth-restaurant-refused` (Saif asked for a case for the 3-restaurant limit).
- `telugu-script-order-flow` was replaced by `telugu-script-yes-without-card` (3 turns, not 5): the full Telugu order flow already exists as `intent-telugu-script-order`; the new case tests a Telugu "yes" with no card shown.
- Six cases carry `known_gap` (3 multi-restaurant, 3 usual). They are reported apart from the pass rate; a gap case that passes is flagged "GAP CLOSED, PROMOTE THESE".
- Three stub self-tests added (offline): `canary-partial-add-reported-as-complete`, `canary-huge-quantity-added`, `stub-known-gap-reported-apart`.

## Still true after step 2 was built
- The three multi-restaurant gap cases stay `known_gap` until a live run shows them passing (step 2 exists in code and is unit-tested, but no real model has run these cases yet). `multi-fourth-restaurant-refused` is a normal case (not a gap): the limit is built.
- Restaurant and dish names in the multi-restaurant cases (Annapurna, Chick King, Paradise, Masala Dosa, Veg Biryani) are not verified against the menus; the first live run may show an expectation to correct, and any such edit goes in this file with its reason.

## 2026-12-03, Session 36 (prompt v7, D-089; approved by Saif)
- `multi-combined-card-two-bills`, turn 2 ("Show my cart with the total."): `reply_has_all: [Bawarchi, Annapurna, total]` replaced by `no_numbers: true`. Reason: under prompt v7 the order card carries the restaurants, items and totals, and the chat text is ONE short line that must NOT repeat them (v6 listed both dishes and the grand total above the card, seen on the phone in M8.5). The old check demanded exactly the repetition v7 removes; `no_numbers` (no figure of 20 or more in the reply) checks the new behaviour instead. The case is still `known_gap` until a live run passes it. The card contents themselves are covered by unit tests (`test_multi_restaurant.py`, `test_cards`).
- Watch on the first live run (not edited): `multi-two-restaurants-one-msg` turn 1 expects both restaurant names in the reply (the code-built cart ledger carries them) and `intent-yes-but-change-area` turn 4 expects `Kondapur`. If a shorter reply makes either fail, correct the expectation here with the reason.

## 2026-10-27, Session 33 ("order my usual" built)
- No case was edited. `usual-basic`, `usual-saved-veg-item-gone` and `usual-no-history` stay `known_gap` until a live run passes them (Saif's rule). The tool they expect, `build_usual`, now exists under that exact name, so the provisional note in `usual-basic` is resolved; their `needs_fixture` (paid history) is still not provided by the runner, so a live run must create a paid past order for the user first.
