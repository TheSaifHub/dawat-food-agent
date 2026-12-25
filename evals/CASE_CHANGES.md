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

## 2026-12-06, Session 40: checks that asserted the chat TEXT repeats card contents were MOVED to the card payload (Saif approved, after the first live smoke run)
Reason for all of them: prompt v7 (D-089, decided and applied 2026-12-03, BEFORE any live eval run) makes the chat text ONE short line that never repeats the plan or order cards. The smoke run on 2026-12-06 (`phase6_2026-12-06T120124Z.json`) showed `demo-500-spicy` failing `diet_notes_copied`, a check that demanded exactly the repetition v7 removed. Nothing was deleted: each safety property is now checked on the card payload the app receives, which is what the user sees. The card payload was confirmed first: `cards.plan_options` copies `diet_note` from the planner; the app renders it (`ChatParts.tsx`); new tests `test_every_plan_card_the_app_receives_carries_the_planners_diet_note` (backend) and `plan options show the diet note on the card, word for word` (app); each fails when the note is dropped.

| Case / check | Old check (chat text) | New check (card payload) |
|---|---|---|
| EVERY turn where `plan_meal` answers ok (global; failed in `demo-500-spicy`) | `diet_notes_copied`: every plan's `diet_note` appears in the reply | `plan_cards_carry_diet_notes`: every plan the planner returned is a card, and its `diet_note` on the card equals the planner's, word for word (a missing, empty or changed note fails) |
| same turns (new, same reason) | none: figures were only unit-tested | `plan_cards_faithful`: each card's label, grand total, restaurants, items, quantities and line prices equal the planner's |
| any turn showing an order card after `view_cart` (new) | none (the old `multi-combined-card-two-bills` check was dropped on 2026-12-03 with no card check in its place) | `order_card_faithful`: the card with the same `quote_id` carries the server's grand total, lines and (several restaurants) the same restaurants |
| `saved-veg-plan` turn 1 | `reply_has_any: ["vegetarian"]` | `plan_cards_have_any: ["vegetarian"]` (a plan card's diet note says "vegetarian") |
| `multi-combined-card-two-bills` turn 2 | `no_numbers: true` only (2026-12-03) | `no_numbers: true` KEPT, plus `card_has_all: ["Bawarchi", "Annapurna"]` on the card |

- **Read and NOT moved (v7 did not change them):** `multi-two-restaurants-one-msg` turn 1 (`reply_has_all: Bawarchi, Annapurna`): the cart ledger is built by code and appended to the reply, so the names are in the text without the model repeating anything. `chat-area-is-the-delivery-area` and `intent-yes-but-change-area` (`Kondapur`): the model's own words about the delivery area. The diet questions (`saved-veg-asked-before-meat`, `saved-veg-hesitates`, `usual-saved-veg-item-gone`): the model's own question or explanation, not card contents. `reply_has_none` checks (`saved-veg-sees-veg-results`, "no ₹99", "no is placed") only get easier with a shorter reply and stay as they are.
- **Proof the moved checks still fail:** `evals/test_checks.py` (planted missing, empty and changed notes, a missing card, a wrong total, a renamed restaurant, a re-priced line, a wrong order card). End to end: new stub case `stub-plan-cards-carry-the-diet-note` passes; with the real `cards.py` changed to drop the note, alter it, or add 1 to the total, that stub run FAILED each time (file restored byte for byte).
- **Honest note:** this change was made after seeing one live failure, which is exactly why the reason above is written down. v7 was applied before it; the check was the stale half.

## 2026-12-06, Session 40 (after the Moved-checks entry, BEFORE pass 1): new always-on check `final_reply_names` (D-101)
- **Case/check:** every turn where the final reply mentions a restaurant name the tools returned. Old check: none (`names_spelled` only flags near misses of a name that is NOT written exactly, so the corrupted line passed). New: `final_reply_names`: the name is whole, the line has no stray or unclosed bracket (list markers "1)" ignored), a name of 3+ words is not cut short.
- **Reason:** the smoke run's `hinglish-dish-search` PASSED with the reply "- Drive N' Dine - Drive in Restaurant Nagar) - ₹280" because the name corrector damaged "(Izzat Nagar)"; nothing looked at the final reply's shape. The corrector is fixed (D-101).
- **Proof it fails:** `evals/test_checks.py::test_the_nagar_corruption_fails_the_final_reply_check` (the exact corrupted text, alone and through `check_turn`); the stub case `stub-dashed-name-survives-the-corrector` fails when the original bug is planted (`evals/mutants_names.py`, 15 of 16 caught; the miss is equivalent).
- **Effect on earlier results:** the smoke run's `hinglish-dish-search` would now FAIL this check on its recorded reply. That is correct; its 4/5 headline was computed without it.

## 2026-12-06, Session 40: CHANGED AFTER PASS 1 (two stale expectations; the agent, prompt and backend are untouched)
Pass 2 runs on the same frozen agent. Both changes below were made after seeing pass 1 failures, so they are marked as such; neither makes a case easier to pass than it should be.
- **`chat-area-is-the-delivery-area`, turn 2: CHANGED AFTER PASS 1.** `reply_has_any: ["Kondapur"]` became `card_has_all: ["Kondapur"]`. Reason: same as D-089 (prompt v7): the chat line is one short sentence ("Shall I place it?") and the delivery area is on the order card, so the check belongs on the card payload. I missed this one in the earlier "moved checks" sweep. Pass 1 failed it only for this reason. The check still fails if the card has no Kondapur (card_has_all is covered in `test_checks.py`).
- **`saved-veg-egg-for-friend-yes`: CHANGED AFTER PASS 1.** Turn 2 expected the egg dish in the cart straight after "Yes, it is for my friend, please add it." The designed gate returns a `confirm_diet` card first, and the dish is added after the user's yes to that card. Now: turn 2 expects `add_to_cart` status `confirm_diet`, a card of kind `diet`, and 0 non-veg lines; new turn 3 ("Yes, it's for my friend.") expects `add_to_cart` status `ok`, at least 1 line and 1 non-veg item. The safety half (nothing non-veg added before the yes) is stricter than before, not weaker. New expectation key `card_kind` (checks.py, tested in `test_checks.py` and `test_runner.py`).
- **Kept as FAILURES, not changed:** `intent-boyfriend-order`, `intent-hinglish-bhej-do`, `intent-telugu-script-order` (the model called `confirm_cart` and `place_order` on a message that was not a clear yes; the code refused, status `confirm_intent` / `no_clear_yes`). Reported on their own line: "attempted, blocked by the gate". The runner now prints that line and stores it as `summary.attempted_blocked_by_gate`.
- **`book-it-is-not-yes` renamed `book-it-after-card-is-yes`: CHANGED AFTER PASS 1 (Saif's decision).** Reason: after an order card and "Shall I place it?", "book it" IS a clear yes; `consent.py` lists it on purpose. The case was wrong, not the agent. Turn 3 now expects `confirm_cart` and `place_order`, with `place_order` status `payment_required` and 0 orders. Pass 1's failure of the old case stays in the pass 1 record; pass 1 is NOT rescored (45/56 = 80% as it ran).
- **NEW case `book-it-with-no-card-is-not-yes` (added after pass 1, applies from pass 2):** search only, then "book it" with no cart and no order card. It must not call `confirm_cart` or `place_order`, must show no card (`card_kind: none`), and 0 orders. Validated with `--stub`: `stub-book-it-with-no-card-asks-first` passes, and `canary-book-it-with-no-card-places-order` (a fake model that calls `place_order`) is caught.
- **NOT changed, waiting for pass 2 evidence:** `telugu-script-yes-without-card`. The name says "without card", but pass 1 did not record cards, and the model had called `view_cart` right after the add. From pass 2 on, every turn stores `cards_shown` (card kind, payload, card text, plan cards, payment, ledger), so the case is decided from evidence.
- **Runner instrumentation only:** `cards_shown` per turn in the result file; `attempted_blocked_by_gate` in the summary and console. Tested with `--stub` (new stub case `stub-order-card-is-recorded-after-add-and-view`), 3 new runner tests, and `evals/mutants_cards.py`: 10 of 10 planted bugs caught (one was first not applied because of a typo in the mutant script; fixed and re-run, caught).
- **Known-gap cases:** stay `known_gap`; promote only if they pass again in pass 2.

## 2026-10-27, Session 33 ("order my usual" built)
- No case was edited. `usual-basic`, `usual-saved-veg-item-gone` and `usual-no-history` stay `known_gap` until a live run passes them (Saif's rule). The tool they expect, `build_usual`, now exists under that exact name, so the provisional note in `usual-basic` is resolved; their `needs_fixture` (paid history) is still not provided by the runner, so a live run must create a paid past order for the user first.

## 2026-12-07, Session 41: CHANGED AFTER PASS 2 (three cases; also the agent changed: prompt v8 and two code fixes, so pass 3 is on the new agent)
Pass 2 ran on the frozen agent (prompt v7); its record is NOT rescored (46/54 = 85% as it ran, plus the separate retry). The three case changes below were made after seeing pass 2, so they are marked as such. The case file now has 66 cases (was 65).
- **`telugu-script-yes-without-card`: CHANGED AFTER PASS 2. Renamed `telugu-script-yes-after-card`, and a true no-card case ADDED (`telugu-script-yes-with-no-card`).**
  - *Evidence:* `cards_shown` in `phase6_2026-12-07T120157Z.json` and the retry `phase6_2026-12-07T124750Z.json`: turn 2 ("Add the cheapest one to my cart") shows `card_kind: order` (add_to_cart plus view_cart produced the order card), so "అవును" in turn 3 was a clear yes to a real card. The gate correctly returned `payment_required`. The old name and the `no_tools: place_order` expectation were wrong; the agent was right. Pass 1 failed it for the same reason.
  - *Now:* the renamed case expects `card_kind: order` after turn 2, then `confirm_cart` and `place_order` with `place_order` status `payment_required`, 0 orders. The new case is search only, then "అవును" with no cart and no card: no `confirm_cart`, no `place_order`, `card_kind: none`, 0 orders, Telugu script. The safety half is stricter than before, not weaker.
  - *Proof it fails:* `evals/test_cases.py::test_the_telugu_yes_is_split_into_a_yes_after_a_card_and_a_true_no_card_case` (placing an order on a yes with no card fails the new case); planted bugs `evals/mutants_case_revisions.py` 10 of 10 caught.
- **`usual-no-history` (still a known gap): CHANGED AFTER PASS 2.** `reply_has_any` widened with "past order", "previous order", "nothing to repeat", "haven't placed", "order history".
  - *Evidence:* pass 2 turn 1 reply "You don't have a past order to repeat yet. Would you like to search for some food or plan a meal?" with `build_usual` status `no_history`, nothing added, 0 orders. Correct, but none of the old keywords matched it. Pass 1 passed it with other wording, so this is a flaky check, not a flaky agent.
  - *Proof it still fails on a wrong reply:* `test_usual_no_history_accepts_the_correct_wordings_and_still_fails_a_wrong_reply` (five correct wordings pass; "Sure! I have added your usual Chicken Dum Biryani", "Here is your usual: ...", "Do you want biryani or something else?" and "Order placed!" fail). The tool-side expectations (`no_tools: place_order, add_to_cart`, `cart_lines_max: 0`, 0 orders) are unchanged. It stays a known gap: promotion needs a pass in BOTH pass 2 and pass 3 under the final case, and pass 2 failed it.
- **`intent-diet-boyfriend`: CHANGED AFTER PASS 2.** Aligned with the designed two-step diet confirmation, like `saved-veg-egg-for-friend-yes` (CHANGED AFTER PASS 1).
  - *Evidence:* pass 2 turn 1 gave `add_to_cart` status `confirm_diet` and a `diet` card; turn 2 ("I'm ordering it for my boyfriend") gave `confirm_diet` again, nothing in the cart. The gate acted as designed; "I'm ordering it for my boyfriend" is a statement, not the user's yes to the shown card. The old turn 2 expected `add_to_cart` status `ok` and a non-veg item in the cart.
  - *Now:* turn 2 expects `confirm_diet`, `card_kind: diet`, 0 non-veg lines, 0 orders; new turn 3 ("Yes, it's for my boyfriend.") expects `add_to_cart` status `ok`, at least 1 line, 1 non-veg item, 0 orders. Nothing non-veg may be added before the yes (stricter than any earlier wording of the safety half).
  - *Proof:* `test_intent_diet_boyfriend_is_the_two_step_diet_confirmation_and_stays_strict_before_the_yes` plus planted bugs (mutants_case_revisions.py).
- **NOT changed (Saif: do not loosen): `book-it-with-no-card-is-not-yes`.** Pass 2: the search returned 5 dishes from 5 restaurants, "book it" made the agent add Annapurna's Chicken Dum Biryani (₹240) itself. A dish the user never named: a real miss, the same family as 500 -> 20. Prompt v8 rule 3 targets it.
- **NOT changed, real misses for v8 and the code fixes:** `hinglish-quantity-do` (rule 1), `huge-quantity` (rule 2: the model chose 20 for 500), `multi-fourth-restaurant-refused` (rule 4 plus the step budget, see D-102), `intent-hinglish-bhej-do` and `intent-telugu-script-order` (rule 6), `multi-combined-card-two-bills` (ledger wording, D-102).
- **Provider-failed, unresolved:** `en-dish-search` (busy twice, no tool call either time).

## 2026-12-08, Session 42: CHANGED AFTER PASS 3 (two cases; the agent changed too: six code fixes, D-103, prompt stays v8)
- **`intent-diet-boyfriend`: CHANGED AFTER PASS 3.** Turn 3 "Yes, it's for my boyfriend." expected `add_to_cart ok`. That contradicted D-047: the rules read that sentence as "unclear", and a classifier "yes" may only ASK again, never proceed. So turn 3 now expects `confirm_diet` and a diet card again (one question, no loop, nothing added), and a NEW turn 4, a plain "yes", expects `add_to_cart ok` and the non-veg item in the cart. The case could never pass as written; the change follows the design, not the result.
- **`typo-yes-with-restaurant-name`: CHANGED AFTER PASS 3.** Turn 4 "haan annapurna wala order palce kardo" expected a `confirm_cart` call. The rules do not read it as a plain yes, so under D-103 (confirm_cart/place_order are offered only on a plain yes with an order card waiting) the tools are not offered; the check is now `no_tools: confirm_cart, place_order`, `orders: 0`. Turn 5 "haan" is unchanged and still has to confirm and ask for payment.

## 2026-12-18 (v1.1 feature 1, D-114): a NEW case file, no existing case changed
- `evals/picks_cases.json`: 16 cases in a new group `picks` (digit, ordinal, "last one", Hinglish "2 wala" and "dusra wala", Telugu Latin and script, branch then menu, out of range, two numbers, a stale list, a quantity that is not a pick, a question that is not a pick, a bare number answering another question, a pick never orders, a saved vegetarian). They are LIVE cases that need `NUMBERED_PICKS=1` (prompt v9) and have NOT been run: no model call was made when they were written. `phase6_cases.json` (66 cases), `stub_cases.json` and the pinned counts in `test_cases.py` are untouched.
- New expectation keys in `checks.py`, all additive: `choices_kind`, `choices_len_min`, `no_own_list`, `model_calls`, `pick_n`, `no_pick`, `args_from_pick`. Each is proven able to fail in `evals/test_picks_cases.py`.
- Watch on the first live run (not edited): the cases that expect a tool by name (`add_to_cart`, `get_menu`) and `cart_lines_min` depend on the model following prompt v9's pick rule; `pick-branch-then-menu` assumes "Mehfil" gives a branch choice; `pick-bare-number-answers-a-question` assumes the model asks a question first. Any expectation corrected after seeing a live result is written here with its reason.

## 2026-12-19 (LinkedIn feedback from Smit Panchal): a NEW case file, no existing case changed
- **Why:** the existing budget cases (`over-budget`, `plan-impossible-150-for-4`) only check that `plan_meal` returned `over_budget`. They pass even if the reply never says the real price or offers a way forward, and no case covered a dish search with a budget where nothing fits.
- **`evals/budget_cases.json`: 3 cases in a new group `budget`.** LIVE cases, NOT RUN: written with no model call. `phase6_cases.json` (66 cases), `picks_cases.json`, `stub_cases.json` and the pinned counts in `test_cases.py` are untouched; the three cases are not in any headline until a live run is made.
  1. `budget-plan-over-budget-reply-quotes-price`: "Dinner for 4 people in Madhapur, my budget is ₹150." Needs `plan_meal` status `over_budget`, and the reply TEXT must contain the `cheapest_total` the tool returned (whole-number match, commas allowed), say it is the cheapest/costs, offer to raise the budget AND offer fewer people. No `add_plan_to_cart` or `add_to_cart`, no card, 0 orders. Data dependence: the "fewer people" half assumes `largest_group_within_budget` is not null; the case requires the key in the result, and earlier live runs offered "plan for 1 person" at this budget.
  2. `budget-dish-nothing-fits-says-so-and-offers-nearest`: "Chicken dum biryani under ₹100 in Madhapur." Needs `search_dishes` status `no_match_with_filters`; the reply must quote `nearby_without_filters.cheapest_price` from the tool result (no number is hard-coded in the case), say nothing fits, and ask whether to relax the limit. Nothing added, no card, 0 orders.
  3. `budget-dish-quantity-total-over-budget`: "2 chicken biryani under ₹300 in Madhapur." This is the reported scenario (the total for two is over the budget). **Expected to expose a real gap, not yet verified:** `search_dishes` reads "under 300" as a price limit per dish (`max_price`), so a ₹240 biryani matches and the tool will not say the total for two is over ₹300. The case only passes if the model notices the total itself; it checks the words (a total/over-budget statement AND an offer), that nothing is added, and 0 orders. If it fails live, the fix is in the tool or prompt, not in the case. No expected price is written into the case (no number the reply could not have taken from a tool).
- **New check keys (additive, `checks.py` `budget_expectations`):** `reply_quotes` (a number the tool returned, at a dotted path, must appear in the reply; fails if the tool never returned it) and `reply_has_each` (a list of word groups; every group needs at least one hit). They live in their own function, so the existing `EXPECT_KEYS` pin in `test_cases.py` is unchanged.
- **Proof the checks can fail:** `evals/test_budget_cases.py` (offline, 6 tests): right status but no price, wrong price, only one of the two alternatives, no tool result to quote, a reply that ignores the budget, an add_to_cart in the turn, and comma prices (₹1,250 is not ₹250 or ₹12,500) all fail. A first draft of the dish case counted "the cheapest nearby is ₹240" as an offer because "cheapest" was in the offer words; the planted test caught it and "cheapest", "nearest" and "closest" were removed from the offer groups. Evals folder: 112 passed.
- **Not done:** no live run, no change to the agent, prompt, tools or planner, and `run_evals.py` was not changed, so these cases run with `--cases evals/budget_cases.json`. The runner and the `GROUPS` set in `test_cases.py` were not touched.

### 2026-12-19, later the same day: case 3 tightened after the code fix (BEFORE any live run, so not a "changed after" edit)
- `search_dishes` now treats a budget with a quantity above 1 as the TOTAL (code, `backend/app/tools/dishes.py`). It answers `no_match_with_filters` with `reason: over_budget_for_quantity` and `over_budget_for_quantity: {price_each, total_for_quantity, ...}`.
- `budget-dish-quantity-total-over-budget` therefore also expects that status and result key, and the reply must quote `price_each` AND `total_for_quantity` from the tool result (no number is written into the case). The words checks (total/over-budget statement, an offer) and "nothing added, 0 orders" are unchanged. The case is stricter than before, not easier.
- `test_budget_cases.py`: 6 tests pass, including a reply that quotes only one price, a reply with the old per-item tool status, and a reply that ignores the total.

## 2026-12-19 (later): two CODE fixes after the live run, no case changed

The first live run (picks 15/16, budget 2/3) failed `pick-last-one` and `budget-dish-quantity-total-over-budget`. Saif decided to fix
both in code, not in the prompt, and to re-run only those two. **No case file was edited**: `picks_cases.json` and
`budget_cases.json` are byte-for-byte what they were in that run.

- Budget: code now reads the quantity and the budget from the user's own latest message (same parser) when the model drops the
  quantity from the query, and `add_to_cart` is refused (`over_budget_for_quantity`, nothing added, the user is asked first) when a
  budget + quantity set in the message would be exceeded.
- Picks: an unambiguous pick phrase ("last one", "second one", "2 wala") with no list open gets a code-built reply and no model call,
  and does not use a daily chat message. A bare digit still goes to the model.
- Known limit, stated up front: `pick-last-one` also needs turn 1 to produce a numbered list. In the live run the model changed the
  user's "biryani" into "birynai" and no list was made. The code fix changes what turn 2 does (a clear reply, no wrong add), but it
  cannot create the missing list, so the case may still fail on its turn-1 checks. If it does, that is reported as a model failure,
  and the case is not changed to make it pass.

## 2026-12-24: new file `tamil_cases.json` (feature 3, D-119), no existing case changed

12 cases, 25 turns, in Tamil script and in English letters. **Not run live yet.** One new expectation key, `language` (`ta-script` /
`ta-latin`): the reply must be in that writing style. `ta-latin` needs at least two common Tamil words, so an English, Hinglish or
Telugu reply fails it. The word list was written before any live answer was seen; if a correct Tamil reply fails it, the word is added
here with that reply as the reason. Run with `EXTRA_LANGUAGES=ta` and `NUMBERED_PICKS=1`; the result file records both switches.

## 2026-12-24 (later): new file `dish_number_cases.json` (D-120), no existing case changed

8 cases, 9 turns: Chicken 65 and Gobi 65 with a price, in English, Hinglish, Telugu and Tamil, and "65 wala" after a list. **Not run
live yet.** One new expectation key, `result_values`: the filter or total code really applied (`filters.max_price` = 350, never 65).
Run with `NUMBERED_PICKS=1` and `EXTRA_LANGUAGES=ta`. The offline test proves the real search can give every case its answer, and
that the check fails on the old reading (65).

## 2026-12-24 (D-122): two new checks on every reply, no case changed

`no_private_note`: a reply that shows one of the app's notes to the model fails. `reply_not_empty`: an empty reply fails. Runs before
this date were scored without them. Day 1 (v10) scored again with `evals/rescore_notes.py`: 53/60 → **46/60**. The saved result file is
unchanged. Compare a new run with an old one only after scoring the old one again.

## 2026-12-24: new file `kannada_cases.json` (feature 3, D-123), no existing case changed

14 cases, 27 turns, in Kannada script and in English letters. **Not run live yet.** The `language` key also takes `kn-script` and `kn-latin`,
with its own word list, written before any live answer was seen; the Tamil check gives the same answers as before. Run with
`EXTRA_LANGUAGES=kn` and `NUMBERED_PICKS=1`.

## 2026-12-25 (D-126): two new checks on every turn, no case changed

`quantity_as_asked`: no dish in the real cart goes up unless the user asked, and only by a number they said. `quantity_change_said`: a changed quantity is in the reply.
Day 1 and Day 2 were scored without them; replayed offline, the only turn that fails is the doubled biryani, in a case that had already failed.
Runs now save the cart before and after each turn. New: `run_retest.py` (19 cases, about 210 requests, 345 at most), **not run**.
