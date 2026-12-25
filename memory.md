# Dawat — Session Log

Read this in full at the start of every session (on `start`).

---

## Session 1 — Phase 0 (Setup), complete
- **Start:** 2026-09-29 ~18:55 IST (approximate, taken from the first file activity)
- **End:** 2026-09-29 21:34 IST

### What was done
1. **Repo skeleton:** `backend/`, `frontend/`, `data_pipeline/`, `data/{raw,reference,processed}/`, `evals/`, `docs/`, `results/eda/`. Root `.gitignore` (secrets, Python, Node, test output, OS files), placeholder `README.md` (demo banner and OSM credit), `DECISIONS.md`. A local `.git` folder was created by `git init` *before* the no-git rule. It is untouched and left for Saif.
2. **Backend:** Python **3.11.9** venv at the root, `.venv/`, shared by backend, pipeline and evals.
   - `backend/requirements.txt` has exact pins (FastAPI 0.141.1, Uvicorn 0.54.0, …). `requirements-dev.txt` adds pytest 9.1.1 and httpx2 2.13.1.
   - `app/main.py` and `app/api/health.py` provide `GET /health`. `app/config.py` reads `ALLOWED_ORIGINS`: comma-separated, `*` refused at startup, blank means `http://localhost:3000`.
   - **14 tests pass** (`backend/tests/`).
   - Run: `cd backend` then `..\.venv\Scripts\python -m uvicorn app.main:app --reload`
3. **Frontend:** Next.js **16.3.7**, React 19.2.8, Tailwind 4, TypeScript, App Router, `src/` folder, scaffolded with `--disable-git`.
   - Exact npm pins plus `.npmrc` `save-exact=true`.
   - Brand tokens (plum, gold, ivory, night) and fonts (Cormorant Garamond, DM Sans). Demo banner and OSM attribution in the layout.
   - `BackendStatus` component calls `/health` from the browser.
   - `frontend/.gitignore` fixed so `.env.example` isn't ignored.
   - **Saif verified in his browser:** green dot, banner and fonts all showing.
   - Next 16 ships `frontend/AGENTS.md` telling agents to read `node_modules/next/dist/docs/` before writing Next code. Keep following it.
4. **`.env.example` files:**
   - Backend has 10 variables, tagged `[SECRET]` or `[CONFIG]`.
   - Frontend has 4 `NEXT_PUBLIC_*` variables, all `[PUBLIC]`, with a loud "never put a secret in NEXT_PUBLIC_" warning.
   - Blank values now fall back to defaults. Copying an example file unchanged used to crash the backend; that's fixed and tested.
5. **Guard hooks:** `.claude/hooks/guard.py` and `.claude/settings.json`.
   - Blocks git/gh, writes to `data/raw/`, secrets in files or commands, and reading or writing real `.env` files. It also adds a start-of-session reminder, and fails closed if it crashes.
   - 72 tests in `.claude/hooks/test_guard.py`. Each block was demonstrated live.
   - Run tests: `.venv\Scripts\python -m pytest .claude/hooks -q -p no:cacheprovider`

### Decided
- D-001 Python 3.11 · D-002 CORS allow-list from env, never `*` · D-003 guard hooks (see `DECISIONS.md`).
- **No git operations at all.** This is in the CLAUDE.md Session Control section. Saif does git and GitHub manually after the project is complete.
- **Supabase key names:** used the new names (`SUPABASE_SECRET_KEY`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`). Check them against Saif's dashboard in Phase 3.
- **MCP servers and sub-agents approved in principle.** Set each one up only at its phase and remind Saif then:
  - Phases 1–2: `data-auditor` sub-agent
  - Phase 3: Supabase MCP (read-only) and Context7
  - Phases 5, 6 and 10: `rule-breaker`
  - Phase 7: Playwright MCP and `ui-checker`
- **Phase 1 uses scripts, not notebooks.** When showing profiling results, **explain the output in plain words.**

### Open / next session
- **Start Phase 1 with module 1a only (approved): the boundary check.** It's one small Overpass query listing every area named "Hyderabad" (country, admin level). Nothing gets saved to `data/raw/`. Show the list and let **Saif choose the boundary** (Hyderabad district, GHMC, or both).
  - Risk 1: Hyderabad in Pakistan (Sindh) could leak in.
  - Risk 2: the district boundary may exclude Gachibowli, Madhapur, Kondapur and HITEC City.
  - The CLAUDE.md query must not be changed without his decision.
- Then modules 1b–5 as proposed: `fetch_osm.py` (write-once, then mark read-only), `profile_osm.py`, chain counting, charts in `results/eda/`, and `docs/data_insights.md` with the `data-auditor`.
- Pipeline dependencies go in a separate pinned `data_pipeline/requirements.txt`.
- Load the `dataviz` skill before writing any chart code.

### Pending for Saif
- Nothing needed for Phases 1–2.
- Accounts are listed in order of need: Supabase (before Phase 3; Mumbai region), Google AI Studio and Groq (Phase 6), Razorpay test mode (Phase 8), GitHub, Vercel and Render (Phase 10).
- Never paste keys into chat. Put them straight into the `.env` files.

---

## Session 2 — Phase 1: module 1a done, module 1b blocked by the Overpass server
- **Start:** 2026-09-29 ~21:40 IST (approximate; the first Overpass status check was 21:44 IST)
- **End:** 2026-09-29 22:08 IST

### What was done
1. **Module 1a, boundary check: done and approved by Saif.**
   - The CLAUDE.md name filter matched 2 Indian areas: relation 7255986 (Hyderabad District, admin_level 5) and relation 7868535 (Hyderabad, admin_level 8). Hyderabad, Sindh did **not** match.
   - Saif checked 7868535 on openstreetmap.org: it covers HITEC City, Gachibowli, Madhapur and Kondapur, and contains the district.
   - **Confirmed in code** with one request (`data_pipeline/check_boundaries.py`, exit 0): the 4 landmarks and Charminar are inside; the Pakistan control is outside; Secunderabad station is inside (info only). Bounding box: lat 17.292–17.561, lon 78.239–78.622.
   - **DECISIONS.md D-005:** use relation 7868535 only, selected by ID (`area(3607868535)`). The district is dropped as redundant. Caveat: not verified to equal the legal GHMC boundary exactly, so docs call it "OSM relation 7868535".
   - **CLAUDE.md query updated** to `area(3607868535)->.a;`, with notes: never match by name; check `/api/status` first; one request; never retry in a loop.
2. **Module 1b, `data_pipeline/fetch_osm.py`: written, NOT yet successful.**
   - Standard library only. It refuses to run if a snapshot exists (write-once), checks `/api/status` for a free slot, then sends **one** request.
   - It rejects responses with an Overpass `remark` (partial data) or zero elements.
   - It saves the raw bytes unchanged as `data/raw/overpass_hyderabad_<UTC date>.json`, plus `.meta.json` (query, endpoint, fetch time, OSM data timestamp, element count, bytes, sha256), using temp-file-then-rename. Both files are marked read-only (`os.chmod` S_IREAD).
   - It prints how long the request took, to tell an overloaded server from a slow query.
   - **The one attempt got HTTP 504** from overpass-api.de, even though the status page showed 2 free slots. Nothing was saved; `data/raw/` still holds only `.gitkeep`.

### Decided
- D-005 (boundary = relation 7868535, by ID).
- The public Overpass servers were unreliable all evening (504, 429, read timeouts, and the fallback `overpass.private.coffee` timed out). Rule: status check, one request, no loops.

### Open / next session
- **Retry module 1b in the MORNING** (quieter server): `.venv\Scripts\python data_pipeline\fetch_osm.py`, one attempt.
  - **If it fails, try option 3 ONCE:** a single request to a different public instance (`overpass.kumi.systems`). This needs a small change to `fetch_osm.py`: make the endpoint configurable or add a flag, and record the endpoint actually used in `.meta.json`.
- **After a successful fetch, show Saif:** total element count; counts by amenity (restaurant, fast_food, cafe); file size; **5 random sample entries with their tags** (use a fixed seed). Confirm the file is read-only (`attrib`). Explain everything in plain words. **Stop before module 2.**
- Then: module 2 (`profile_osm.py`, with pandas and friends in a pinned `data_pipeline/requirements.txt`), modules 3–5, and the `data-auditor` sub-agent at module 5. Load the `dataviz` skill before any chart.

- **Small follow-up (low priority):** the guard hook gave a false positive on a shell append to `learning.md`, because the heredoc text mentioned the raw folder plus words like "rename". Consider having the shell check ignore quoted or heredoc text, or only match raw paths that are arguments of the mutating command. Add a test for this case. Session-end logs were written with the Edit tool instead.

### Pending for Saif
- Nothing. (Accounts are only needed from Phase 3; see Session 1.)

---

## Session 3 — guard fix done; module 1b still waiting on Overpass
- **Start:** 2026-09-29 22:10 IST (verified with the clock at `start`)
- **End:** 2026-09-29 ~22:30 IST (approximate; the shell was unavailable at `end`, so the clock couldn't be read)

### What was done
1. **Guard false positive fixed** (the Session 2 follow-up is resolved). Changes are in `.claude/hooks/guard.py`:
   - A new `code_view()` removes pure-data text before the git/raw/env rules run: heredoc bodies fed to `cat`/`tee`, and quoted `echo`/`printf` arguments.
   - What stays covered: the redirect target (`cat > data/raw/x <<EOF` is still blocked), heredocs piped onward (`| bash`) or fed to interpreters (`python -`, `bash <<`), a quoted redirect target (`echo {} > "data/raw/a.json"`), and real commands chained after `echo`.
   - The **secret scan still covers the whole command**, prose included.
   - Echo-segment scanning treats quoted strings as whole units. The first run of the new tests caught a `;` inside quotes breaking it; now fixed.
   - **86 guard tests pass** (72 old and 14 new). A live check confirmed that the exact false-positive shape (a cat heredoc to a notes file mentioning the raw folder and "rename") now goes through.
2. **Fetch attempt on `overpass.kumi.systems`: not sent.**
   - Its `/api/status` connected in 0.2 s, then timed out after 30 s with 0 bytes, so no data request was sent (the status-check-first rule).
   - DNS showed `overpass.kumi.systems` is an **alias of `overpass.private.coffee`** (193.219.97.30), the same server as the 1a fallback that timed out.
   - **DECISIONS.md D-006:** treat them as one server, never as independent fallbacks; check DNS before relying on any other public instance.
   - `fetch_osm.py` is unchanged; it targets `overpass-api.de` only.
   - `data/raw/` still holds only `.gitkeep`.

### Decided
- D-006 (kumi = private.coffee, not independent).
- Saif: **no more Overpass requests tonight.**

### Open / next session
- **Morning: retry module 1b ONCE on the main server** (`overpass-api.de`): `.venv\Scripts\python data_pipeline\fetch_osm.py`. It checks the status page first.
- **If it succeeds, show Saif:** total element count; counts by amenity (restaurant, fast_food, cafe); counts by element type; file size; **5 random sample entries with their tags** (fixed seed); confirm both files are read-only. Explain in plain words. **Stop before module 2.**
- **If it fails:** stop and propose alternatives. Check any candidate instance's DNS first (D-006); truly independent public Overpass servers are scarce. Don't try an alternative without Saif's OK.
- After that: modules 2–5 as planned (pinned `data_pipeline/requirements.txt`, the `dataviz` skill before charts, the `data-auditor` at module 5).

### Pending for Saif
- Nothing.

---

## Session 4 — Phase 1 COMPLETE (modules 1b–5)
- **Start:** 2026-09-30 09:45 IST (verified with the clock at `start`)
- **End:** 2026-09-30 12:47 IST

### What was done
1. **Module 1b, restaurant fetch: succeeded on the first request** (main server, 6 s response).
   - Saved `data/raw/overpass_hyderabad_2026-09-30.json` (1,553 elements, 392,012 bytes, OSM data as of 2026-09-30T04:20:45Z) plus `.meta.json`. Both read-only, and the sha256 was verified.
   - Found **15 `internet_cafe`** elements, caught by the unanchored regex.
2. **D-007 (Saif):** keep the snapshot as is; remove the internet cafés in Phase 2 with the count logged; the query is now the exact match `^(restaurant|fast_food|cafe)$` in both CLAUDE.md and `fetch_osm.py`. No re-fetch.
3. **Module 2, `data_pipeline/profile_osm.py` → `results/eda/stats.json`.**
   - `data_pipeline/requirements.txt`: 14 exact pins (pandas 3.0.6, numpy 2.4.6, matplotlib 3.11.2, seaborn 0.13.2, plus dependencies, including `packaging` 26.3, which was already installed for pytest).
   - Key numbers (1,538 food places):
     - name 89.5%, cuisine 37.8%, any address 18.7%, **addr:suburb 0%**, any area tag 2.0% (district or state level only)
     - postcodes: 54 raw values → 51 without spaces → 50 valid PINs
     - `addr:city` has 23 values, a few of them locality names
4. **Module 3, `data_pipeline/detect_chains.py` → `results/eda/chains.json` and `chain_review.csv`.** Counting only.
   - **113 chains** (a core name at 2+ places) covering **446 places** (32.4% of named).
   - Top: Domino's 34, Cafe Coffee Day 26, KFC 23, Paradise 15, Subway 15, McDonald's 14, Kritunga 11, Pizza Hut 11, Bawarchi 9, Mehfil 9. Pista House 4, Shah Ghouse 1.
   - 120 ambiguous and 42 spelling-variant rows for Saif's Phase 2 review.
   - **39 same-name pairs within 50 m** (26 pin+pin, 12 pin+outline, 1 outline+outline; median 13.3 m) across 31 chains. Unconfirmed duplicates.
5. **Module 4, `data_pipeline/fetch_boundary.py` and `plot_eda.py` → 5 PNGs in `results/eda/`.**
   - The boundary outline was fetched in 1 request (`data/raw/osm_relation_7868535_2026-09-30.json`, read-only).
   - The palette was validated with the dataviz script (PASS; worst colour-blind ΔE 9.2; café aqua at 2.74:1 contrast, so types are always labelled in text). The result is recorded in the `plot_eda.py` docstring.
   - All charts were viewed; I fixed the legend covering points and the lowercase chain labels.
6. **Module 5: `docs/data_insights.md` written and audited.**
   - Created `.claude/agents/data-auditor.md` (read-only; traces every number to JSON and recomputes independently from raw). The new agent type loads **next session**; this time a general-purpose agent ran with that file's instructions.
   - **Audit 1:** all 46 numbers correct but FAIL on 8 overclaims (PIN count, "international chains clean", "local chains no brand tags", the double-mapping stated as fact, Telangana as a district, `addr:city` locality names missed, the finding-5 heading, the colour check not recorded). All fixed; the new numbers were added to `stats.json` first.
   - **Audit 2: PASS.** The doc records both audits.
7. **`docs/phase2_backlog.md` created.** It holds Saif's localities idea (fetch `place=suburb/neighbourhood` in relation 7868535 with 1 request; not done), the removals (15 internet cafés, 161 unnamed), the dedupe rule for the 39 pairs, the chain review, generic "chains" to reject, "regional" cuisine, and postcode/city signals.

### Decided
- D-007 (exact amenity match; internet cafés removed in cleaning).
- Scripts recompute from raw, each verifying the snapshot's sha256 first. Every number in a doc must come from a saved JSON field (or be cited to its record).

### Open / next session
- **Phase 2 (Cleaning & Enrichment)** starts from `docs/phase2_backlog.md`. First decisions for Saif:
  1. Approve the localities fetch (one Overpass request, status check first, read-only snapshot, review before use).
  2. The dedupe rule for close pairs.
  3. Chain review of `results/eda/chain_review.csv`.
- **Remind Saif:** `data-auditor` is now a named agent type; use it before showing any doc with numbers (cleaning logs, Phase 2 DECISIONS entries).
- `chain_review.csv` couldn't be rewritten at the last run (PermissionError, probably open in Excel). Its contents are unchanged (the auditor confirmed 120 + 42 rows). Re-run `detect_chains.py` once it's closed.

### Pending for Saif
- Close `results/eda/chain_review.csv` in Excel before the next pipeline run.
- Start reviewing `chain_review.csv` whenever convenient (needed for Phase 2).

---

## Session 5 — Phase 2 modules 2a–2c (batches 1–4). Reconstructed; this session was never closed with `end`
- **Start:** 2026-09-30 ~12:50 IST (approximate: after Session 4 ended at 12:47)
- **End:** 2026-09-30 ~15:11 IST (approximate: last file activity; the session was cleared without `end`)
- *This entry was written at the end of Session 6 from DECISIONS.md D-008 to D-011 and file timestamps, not from notes taken live.*

### What was done
- **2a areas:**
  - One localities fetch → `data/raw/osm_places_7868535_2026-09-30.json`, and a missing-area check.
  - `build_localities.py` → `data/reference/localities.csv`: 170 areas (D-008, D-009). Saif verified the hand-added coordinates on Google Maps.
- **2b removals:** `clean.py` took 1,553 places to 1,348: −15 internet cafés, −161 unnamed, −18 auto-merges (≤15 m), −11 reviewed merges (D-010, `dedupe_review.csv`).
- **2c chain mapping:**
  - `make_chain_review.py` → `chain_mapping.csv`. Batches 1–4 were decided by Saif (D-011): when unsure → separate; brand only for a known chain or a distinctive name at 3+ places.
  - Rows 71 and 81 were left pending. `manual_dedupe.csv` got M1–M4.

---

## Session 6 — Phase 2 COMPLETE (batches 5–8, post-2c dedupe, areas, cuisine, output, audit)
- **Start:** 2026-09-30 ~16:35 IST (approximate; the first file edit was at 16:51)
- **End:** 2026-09-30 17:16 IST (clock read at `end`)

### What was done
- **Saif changed the pace:** the goal is showcasing Dawat AI, and the data is good enough. His instruction:
  - Finish Phase 2 quickly.
  - Stop only for decisions that change what users see.
  - Record everything as reviewed by Saif.
- **Chain mapping closed (D-011):**
  - Rows 71, 81, 104 and 107 → separate.
  - Batch 5 as suggested (+Barbeque Nation, +Palamuru Grill).
  - Batch 6: 40 two-place names, separate by default.
  - Batch 7: 14 brand-tagged chains accepted ("Mc Domino's" stays separate).
  - Batch 8: generic names rejected.
  - Result: 194 rows (72 brand, 122 separate) → 33 brands. One OSM tag conflict: a "KFC"-named place with Domino's tags is treated as KFC.
- **New `data_pipeline/enrich.py`** (reads `places_clean.csv` plus the reference files; never raw):
  1. **Brands.**
  2. **Post-2c dedupe (D-012):** 3 auto same-brand merges; M1, M2 and M4 merged, M3 kept both, M5 (Study Sip ×3) merged. 1,348 → 1,340.
  3. **Areas (D-013):** an address tag if it names an area within 3 km (30 branches), else the nearest area (1,310). Median distance 581.5 m.
  4. **Cuisine (D-014):** a 28-cuisine vocabulary, filled from tags, then name keywords, then an amenity default. Multi-cuisine is primary for 394 of 1,112 restaurants. **36 restaurants are veg-only.**
  5. **Output (D-015):** `data/processed/restaurants.csv` (1,112 restaurants: 33 chains with 261 branches, 1,079 standalone) and `branches.csv` (1,340). Stable OSM-based ids, numbered branch labels, 129 names re-cased, no phone numbers or emails.
- **Post-checks:** they fail on undecided or contradictory input. Broken on purpose 4 ways; all 4 were caught.
- **Reproducibility:** input and output sha256 hashes are recorded in `results/cleaning/enrich_log.json`. A full rerun from raw reproduced them.
- **Data audit** (general-purpose agent following `.claude/agents/data-auditor.md`): FAIL on minor points, all of them fixed:
  - 2 veg-only misses: "Raghavedndra Vegitarian" (a typo) and "Hotel Kamat". The keyword regex was widened, taking veg-only from 34 to 36.
  - The "6 × Hot Chips" example count (really 5 plus one "Hot chips").
  - "437 restaurants" should read "437 branches".
  - Missing M5 distances and the evidence against the M5 merge.
  - Unlogged claims about the break tests and reruns.
  - Missing limitations. DECISIONS.md was reworded to cover all of these.
- **Docs:**
  - `docs/phase2_backlog.md` is marked resolved.
  - `docs/backlog.md` gained Phase 3 notes (veg-only menus, the Multi-cuisine template, verifying Minerva) and Phase 4 notes (43/46 shared names need case-insensitive, area-labelled search; numbered labels).

### Decided
- By Saif: D-011 closed, plus the D-012 pairs (he accepted suggestions in advance). By Claude under Saif's delegation: D-013, D-014, D-015.
- Veg-only errs towards veg (a wrong "veg-only" narrows a menu; a wrong "non-veg" would misrepresent a real restaurant).

### Open / next session
- **Phase 3 (Synthetic Menus & Database).** It first needs Saif's **Supabase account** (free tier, Mumbai region). Then the keys go into `backend/.env` (never in chat). Check the Supabase key names against the dashboard (Session 1 note).
- Set up the **Supabase MCP (read-only) and Context7** at Phase 3, as approved in Session 1. Remind Saif.
- `validate_menus.py` must fail if a veg-only restaurant has a non-veg item. Multi-cuisine restaurants need a sensible generic menu. Chains share one menu.
- Optional for Saif: verify that Minerva Coffee Shop is vegetarian, and look over the veg-only list in `enrich_log.json` → `5_veg_only`.
- memory.md only gets written on `end`. If a session is cleared without it, the next session has to reconstruct (as happened with Session 5).

### Pending for Saif
- Create the Supabase account (free, Mumbai region) before Phase 3 starts. Don't paste keys into chat.
- Optional: skim the four user-visible choices in D-014/D-015 (veg-only rule, Multi-cuisine default, name re-casing, numbered branch labels) and veto any of them.

---

## Session 7 — Phase 3 COMPLETE (menus, validation, schema, seed, guard tests)
- **Start:** 2026-09-30 17:18 IST (clock read at `start`)
- **End:** 2026-09-30 21:04 IST (clock read at `end`)

### What was done
- **memory.md check:** Sessions 1–6 all have entries. Nothing was missing.
- **enrich.py fixes (D-014 addendum):**
  - The `udup[iy]` keyword makes "Udupy Ahar" veg-only; 37 veg-only in total.
  - Chain cuisines now ignore branches whose cuisine is only an amenity default. Paradise → Biryani;Indian, KFC → Fried Chicken;Fast Food.
- **3a, templates (D-016 Saif-approved: written by Claude, no Gemini call; D-017 design):**
  - `data/reference/dish_catalogue.csv`: 319 dishes (190 veg) and 1,815 aliases (372 Telugu script). Every dish has a Telugu-script alias.
  - `menu_templates.json`: 28 cuisines and 26 name hints. `food_lexicon.csv`: 202 terms (kodi, mamsam, kaaram, karam lekunda, rendu…).
  - `check_menu_templates.py` PASSES, and was broken 10 ways, all caught. Rules: egg = non-veg, the veg flag is cross-checked against the name, an alias belongs to one dish, Latin/Telugu script only.
- **Sample menus shown to Saif** (Siva Sai Biryani Point, Sri Raghavendra Udipi Veg, Paradise). He said they feel realistic.
- **3b, generation (D-018 pricing rules approved by Saif; D-019):**
  - `generate_menus.py` (seed 2026) → `data/processed/menus.json`: 1,112 menus, 23,780 items. Byte-identical on rerun.
  - Chicken Dum Biryani median: budget ₹250 < standard restaurant ₹310 < chain ₹350 < premium ₹390.
- **3c, validation:** `validate_menus.py` is independent of the generator.
  - PASSES. Broken 14 ways, all caught.
  - Its first runs caught real data problems:
    - plural name hints (Arya Tiffins had no tiffin dishes);
    - the bucket priced at 2.6× the 2-piece portion;
    - 4 Irani cafés with no veg main;
    - Chutneys with no dosas.
- **3d, database (D-020, Saif approved backend-only access and the confirmation-gate trigger):**
  - Keys walkthrough; Saif filled both `.env` files himself.
  - `check_connection.py` prints no secrets. It caught a Direct-connection string (IPv6-only); after the switch to the Session pooler, everything passed.
  - Migrations 0001–0004. `migrate.py` has plan, `--test` (rollback) and `--apply` modes.
  - `--test` caught a constraint-trigger name clash; renamed, then applied.
  - `verify_schema.py`: 19/19 tables, all with RLS, 0 browser grants, 10 triggers.
  - psycopg 3.3.6 pinned, plus `tzdata` for Windows only.
- **MCP:**
  - `.mcp.json` holds the Supabase MCP (project-scoped, read-only, database+docs, OAuth) and Context7 (no key).
  - Supabase MCP write tools are denied in `.claude/settings.json`.
- **3e, seed (D-021):**
  - `data_pipeline/load_db.py` (validates first, upserts only, never deletes) loaded everything.
  - 3 fictional demo users on example.com with no passwords, each with preferences and an address.
  - Idempotent on rerun.
  - `backend/db/test_triggers.py`: 17/17 (13 breaks refused, 4 controls ok), all rolled back. The first run exposed a harness bug (SET CONSTRAINTS persisting across savepoints), now fixed.

### Decided
- By Saif: D-016, D-018, the D-020 access model and trigger, and the dishes/dish_aliases design.
- By Claude under delegation: D-017, D-019, D-021.

### Open / next session
- **Phase 4 (Tools layer & Backend API).**
  - Tools: `search_restaurants`, `get_menu`, `search_dishes` (use dish_aliases + pg_trgm + food_lexicon), cart tools, `confirm_cart`/`place_order` (the DB trigger is the second layer), history, preferences, `track_order`.
  - Totals are server-side, in whole rupees, with taxes rounded to the rupee.
  - The backend connects as the table owner (no RLS), so **every query must be scoped to the user id from the verified Supabase JWT** (JWKS at `<SUPABASE_URL>/auth/v1/.well-known/jwks.json`). Test that.
  - Search must compare names case-insensitively and disambiguate the 43/46 shared standalone names by area; the out-of-coverage area reply (docs/backlog.md).
  - Unit tests per tool.
- The area-alias table and demo-login approach (Phase 7, Saif decides).

### Pending for Saif
- Restart Claude Code in D:\DAWAT, approve the **supabase** and **context7** project MCP servers, then `/mcp` → supabase → Authenticate (browser OAuth).
- Optional: verify Minerva Coffee Shop is vegetarian; skim the veg-only list (`results/cleaning/enrich_log.json` → `5_veg_only`).

---

## Session 8 — Phase 4 modules 4a and 4b COMPLETE (+ Minerva fix, permissions)
- **Start:** 2026-09-30 21:10 IST (clock read at `start`)
- **End:** 2026-09-30 22:49 IST (clock read at `end`)

### What was done
1. **Supabase MCP authenticated** by Saif (`/mcp`). It's read-only and was used for all schema and data checks this session.
2. **Minerva Coffee Shop (D-014 addendum 2, Saif):**
   - It was already veg-only; Saif verified it as pure vegetarian.
   - Its cuisine was "Cafe" (from the word "Coffee"), which gave it a café menu. Saif chose **South Indian + Cafe**, through a new logged `BRAND_CUISINES` override in `enrich.py`.
   - A diff proved only Minerva changed: 1 row in `restaurants.csv`, `branches.csv` identical, 1 menu in `menus.json` (22 → 26 veg items).
   - **17 stale menu rows deleted** (Saif approved) with a one-off script that refused unless the stale set was exactly those 17. Then `load_db.py`: SEED OK, 23,784 menu items.
3. **4a: sign-in and database (D-022).**
   - `app/auth.py`: the user id comes ONLY from a verified Supabase token.
     - ES256, checked against the project's public JWKS keys, so there's no shared secret.
     - Checks issuer, audience, `exp`/`iat`/`sub`, `role=authenticated`; anonymous sign-ins are refused for now.
     - Key re-fetches are throttled to 1 per minute; a bad token gets 401 with a generic message; unreachable keys get 503.
   - `app/db.py`: psycopg pool (1–4, lazy, no prepared statements).
   - `app/tools/users.py` `ensure_user`: creates the profile only if the account exists in `auth.users`; never renames.
   - `GET /me`.
   - Tests use a throwaway ES256 key. The `db` fixture = one transaction, always rolled back, plus a row-count leftovers check (one query).
   - **7/7 planted security bugs caught.** Honest note: with HS256 allowed, PyJWT itself blocked the confusion attack, but with a 500 (TypeError).
   - Pins: PyJWT 2.15.1, cryptography 50.0.2, cffi 2.1.1, pycparser 3.0, psycopg-pool 3.3.3.
4. **Permissions (Saif's request, confirmed by him because it arrived as pasted text):**
   - `.claude/settings.json` has **31 allow** rules (read-only commands, pytest, pinned pip installs, 12 pipeline scripts, `backend/dev_server.py`) and **42 ask** rules (`migrate.py --apply`, `load_db.py`, `db_write_*`, SQL DELETE/TRUNCATE/DROP, all file deletes). The 20 deny rules and the hooks are unchanged.
   - Tested: pytest ran with no prompt, and `migrate.py --apply` prompted (Saif confirmed).
   - New `backend/dev_server.py start|status|stop` stops only the PID it started (`.dev_server.pid` gitignored).
   - **Convention:** any one-off script that writes to the database is named `db_write_*.py`, so it always asks.
5. **4b: areas, restaurant search, menus (D-023).**
   - `app/text.py`: the normaliser, identical to the pipeline's; tested on 2,000+ aliases.
   - `app/tools/reference.py`: in-memory cache of areas, restaurants and branches, refreshed hourly.
   - `areas.py` `resolve_area`, in order:
     - city words → `needs_area`
     - Manikonda/Bowenpally → `outside_coverage`
     - exact match → `ok`
     - rapidfuzz 88+ with a 10-point lead → `ok` with a note
     - 80–87 with the lead → `confirm_area` ("Did you mean…?")
     - anything else → `unknown_area` + suggestions
     - The probe found that the first rule (80+) would have mapped **Shamirpet → Shaikpet** and **Serilingampally → Lingampally**, hence the split.
   - `restaurants.py` `search_restaurants`:
     - compares distinctive words (generic and food words stripped), compact (no spaces or apostrophes);
     - tiers: exact / contains / fuzzy / fuzzy_word;
     - `needs_choice` + `choices` (chain branches and shared names like 6 × Hot Chips); `selected_branch_id`;
     - area filter at 3 km; `not_near_area`; food-only queries → `dish_query`;
     - an unresolved area stops the search.
   - `menu.py` `get_menu`: category (with spelling and plural aliases), veg, spice and price filters (inclusive); every bad filter is refused; items come from the database.
   - **194 backend tests pass (about 19 s)**; 15/15 planted bugs caught after 4 test gaps were fixed.
   - RapidFuzz 3.14.6 pinned.

### Decided
- **By Saif:** Minerva cuisine + deletion, the user-id-from-token rule, the rollback test strategy, the permissions, and the **typo behaviour**: mild typos ask "Did you mean Madhapur?"; close typos resolve with a short note. 4a and 4b approved.
- **By Claude under delegation:** D-022 details and D-023 details.

### Open / next session
- **4c `search_dishes`:**
  - dish aliases (Hinglish, Telugu script), `food_lexicon.csv` (kodi, mamsam, kaaram…), rapidfuzz/pg_trgm;
  - across branches in or near an area; reuse `resolve_area` and the area-stops-search rule;
  - veg/spice/price filters; it answers `search_restaurants`' `dish_query` status (e.g. "biryani in Madhapur").
  - Probe real scores before choosing thresholds (as in 4b), and plant bugs afterwards.
- Then **4d** (cart and totals). **Show Saif the fee and tax options with example totals before building.**
- Then 4e (confirm/place/track; cross-user tests: a user can't read or change another user's cart or orders), 4f (history/preferences), 4g (API routes).
- Run tests: `.venv\Scripts\python -m pytest -q -p no:cacheprovider backend/tests` (no prompt).

### Pending for Saif
- Nothing required. Optional: skim D-022/D-023 in DECISIONS.md.
- Remember at the end of the project: `backend/.dev_server.pid` and `.log` are gitignored; don't commit `.env` files.

---

## Session 9 — Phase 4 modules 4c and 4d COMPLETE (dish search, cart, fees, 8 km range)
- **Start:** 2026-10-01 20:09 IST (clock read at `start`)
- **End:** 2026-10-01 23:04 IST (clock read at `end`)

### What was done
1. **4c `search_dishes` (D-024, approved by Saif).**
   - **Probe first.** Whole-query fuzzy matching was rejected:
     - "keema samosa" → the veg Samosa;
     - "karam kam" → Ghee Karam Idli;
     - word by word, "karam kam" / "karam lekunda" read as SPICY.
     - Chat words score like typos (andar→anda = egg 89, panir→pani 89).
   - **`app/tools/dish_query.py`** (pure parser), in this order:
     - whole-name match first;
     - price and area;
     - chat words removed;
     - name again, then group size and quantity;
     - diet/spice phrases with negations;
     - per-word typos (88+ auto, 80–87 or a tie → `confirm_dish`; a veg/egg tie → veg);
     - every word in one dish's name or alias (lexicon-translated);
     - category words only via category or name;
     - diet words → the `is_veg` filter, never name words.
   - **`app/tools/dishes.py`:**
     - area required (`needs_area`, no prices);
     - filters only get stricter;
     - ≤ 3 km, ≤ 2 per restaurant, 10 results;
     - honest empty answers: `no_match_with_filters`, `none_near_area`, `no_dish_match`, `unmatched_words`.
   - **Migration 0005 `food_terms`** (203 terms; panir→paneer added) and `load_db.py` update. Category lists moved to `app/tools/categories.py`.
   - **273 tests.** All 1,815 aliases and 319 names find their own dish; a 40-query SQL cross-check. **Planted bugs 18/18** after fixing two real bugs the planted-bug test exposed ("2 pc chicken please", "chicken biryani 2 persons").
   - **Saif approved all 5 user-visible choices:** dish typos like area typos; no area → ask first; "pork biryani" flagged rather than "no match"; 10 results / 2 per restaurant / 3 km; "something veg" = mains only.
2. **Permissions (Saif):** `load_db.py` and `db_write_` ask rules narrowed to `*python* *load_db.py*` and `*python* *db_write_*` (Bash and PowerShell). Grep/cat on those files no longer prompts (verified). A python run of a `db_write_` script still prompts (verified; Saif rejected the no-op run). The load_db run prompt was not re-tested, at Saif's request (same pattern).
3. **4d fees (D-025, Saif chose Option B of three, priced on real carts):**
   - ₹25 delivery up to 2 km, plus ₹10 per extra km started; free when a restaurant's items are ≥ ₹499; one fee per restaurant.
   - 5% GST on food, 18% on delivery; whole rupees.
   - GST is rounded per restaurant (each restaurant becomes one order), so the two-restaurant example is ₹617, not ₹616. Saif: fine.
4. **4d build:**
   - `app/pricing.py` (pure, integer maths, distance in whole metres).
   - **Migration 0006:** `carts.delivery_area_id` + `address_id`, and the `carts_delivery_guard` trigger (the address must be the user's and in that area; a confirmed cart's delivery point can't change).
   - **`app/tools/cart.py`:**
     - one active cart per user, found by user id only;
     - prices live; unavailable / closed / too-far items flagged and not billed;
     - any change to a confirmed cart reopens it (`confirmation_cleared`);
     - default delivery point: default address → `default_area` preference → `needs_delivery_area`.
   - `migrate.py --test` table count fixed (it counted views). Hypothesis 6.168.3 + sortedcontainers 2.4.0 pinned in `requirements-dev.txt`.
5. **8 km delivery range (Saif, chosen over 5 km and no cap).** Without it, the median branch-to-area distance of 11 km meant about ₹115 in delivery, and the longest (42.6 km) ₹435.
   - `add_to_cart` refuses beyond 8 km (`too_far`).
   - Items that end up too far after a delivery change are flagged in `unavailable` with `reason: too_far`, like unavailable items.
6. **Tests: backend suite 561 passing** (194 → 561 this session). 4d planted bugs: 18/18 plus 3/3 for the range. The first 4d miss was "distance from the area centre instead of the address", because demo addresses sit on their area centres.

### Decided
- **By Saif:** D-024's 5 user-visible choices; Option B fees; ₹617 rounding; the 8 km cap; narrowed permission rules.
- **By Claude under delegation:** the parser design and thresholds (D-024), per-restaurant rounding, the delivery-point model, the confirmed-cart reopen rule, the reason labels.

### Open / next session
- **4e:**
  - `confirm_cart` only after an explicit "yes"; it must refuse when `can_confirm` is false or `needs_delivery_area`.
  - Store the confirmed total. `place_order` recomputes and refuses if anything changed.
  - One order per branch sharing a `checkout_id`; `order_items` snapshot; `track_order`.
  - Cross-user tests on orders. The DB trigger is the second layer.
- Then 4f (history/preferences), 4g (API routes).
- Phase 6 notes are in `docs/backlog.md` (act on `typo_corrections`, `unmatched_words`, `quantity`, `people`, `confirm_*`). Also: search results should say whether a "nearest elsewhere" place is within 8 km.
- **Phase 5 reminder:** set up the `rule-breaker` sub-agent (approved in Session 1); remind Saif.
- Run tests: `.venv\Scripts\python -m pytest -q -p no:cacheprovider backend/tests` (~100 s).

### Pending for Saif
- Nothing required. Optional: skim D-024 / D-025 in DECISIONS.md.


## Session 10 — Phase 4 COMPLETE (4e gate + orders, 4f history + preferences, 4g API routes); rule-breaker set up
- **Start:** 2026-10-02 14:30 IST (clock read at `start`)
- **End:** 2026-10-02 17:37 IST (clock read at `end`)

### What was done
1. **4e: the confirmation gate, orders and tracking (D-026; Saif approved the plan and "a price that changed after the yes → ask again").**
   - `view_cart` gives a `quote_id`: a sha256 fingerprint of every line and price, the fees, the GST, the delivery point and the total.
   - `confirm_cart(cart_id, quote_id)` confirms exactly that quote (`stale_quote` if the cart changed; `cannot_confirm` if it can't be confirmed).
   - `place_order` recomputes the fingerprint. If anything changed → `quote_changed`, the cart reopens and nothing is ordered. Otherwise one order per restaurant under one `checkout_id`, with an item snapshot and the delivery point. Placing twice is harmless.
   - `track_order` gives the status timeline and says there's no ETA.
   - **Migration 0007:** `confirmed_total` / `confirmed_quote` plus the `carts_confirmation_recorded` check; `orders.delivery_area_id/lat/lon`.
   - 27 tests. Planted bugs 13/13: the first run missed "fingerprint ignores prices / delivery point", which became the same-total price-swap and 50 m address tests.
2. **4f: preferences and history (D-027).**
   - **Saif's rule:** a preference is saved only when the user explicitly asks, confirms an offer, or uses the settings screen; never inferred. View and delete are included, and users can't touch each other's.
   - `app/tools/preferences.py` (`get_preferences`, `save_preference`, `delete_preference`): every write has a `source` (chat_request / chat_confirmed / settings). A chat write must quote the user's words, and they must appear as whole words in `user_message`, the latest message, which the Phase 6 runtime fills in, not the LLM. Values are normalised; areas go through `resolve_area`, and only a clear match is saved.
   - **Honest limit (logged):** the quote check proves whose words they are, not intent ("I'm vegetarian, show me biryani"). That becomes a Phase 10 eval case.
   - A source-scan test checks only `preferences.py` writes `user_preferences`. A whole-flow test checks nothing else saves one.
   - **Migration 0008** (non-destructive): `user_preferences.source` NOT NULL with no default (12 demo rows → `seed`); language limited to en / hinglish / te. `load_db.py` writes `source='seed'`; the `test_triggers.py` case was updated (17/17).
   - `app/tools/history.py` `get_user_history`: checkouts newest first, at the prices paid. "Order my usual" is left to Phase 9 (user-visible).
   - 78 tests. Planted bugs 17/17.
3. **4g: website routes (D-027).**
   - **Files:** `app/api/deps.py` (Conn, CurrentUser, `respond` status→HTTP map), `catalog.py` (public browsing), `cart.py` (cart, confirm, orders, history, track), `preferences.py` (`/me/preferences`). `me.py` was refactored to use the shared dependency.
   - **Request bodies** use `extra="forbid"` plus strict qty and values, so a price, user id or source can't be sent.
   - **Commit before the response:** FastAPI 0.141 runs dependency cleanup *after* sending unless `Depends(get_conn, scope="function")` is used. A test makes the commit fail and expects a 500.
   - 63 tests. The private-route list is taken from OpenAPI. Planted bugs 14/14. A smoke run with the real pool works.
4. **Backend suite: 729 passing** (588 at 4e end → 729). Schema: 20 tables, 11 triggers, SCHEMA OK; migrations 0007 and 0008 applied.
5. **`rule-breaker` sub-agent created** at `.claude/agents/rule-breaker.md` (Saif asked, at the Phase 5 start).
   - Tools: Read, Grep, Glob, Bash. It must never write files, and the database is read-only with forced rollback.
   - It attacks the four rules Saif named: over budget, non-veg for a vegetarian, spicy for a non-spicy person, not enough food. It judges with its own SQL and fee maths, never the planner's checkers.
   - It returns BROKEN/HELD, the breaks with repro scripts, an attack log and weak spots.
   - **It loads at the next session start.** It hasn't been run yet, because the planner doesn't exist.

### Decided
- **By Saif:** 4e as proposed plus "ask again on price change"; the preference rule (explicit only, view/delete, cross-user isolation); Phase 4 approved; the rule-breaker scope.
- **By Claude under delegation (D-026/D-027):**
  - the fingerprint contents;
  - sources plus the quote check;
  - the normalisations;
  - public browsing routes;
  - the status→HTTP map (409 returned, not raised);
  - function-scoped connections.

### Open / next session
- **Phase 5 plan proposed, not built.** Saif must approve the plan and its user-visible choices first:
  - overlap when unclear;
  - what a "meal" contains;
  - budget-use target;
  - the 3 scenario types;
  - the impossible-request answer;
  - search radius;
  - the 2-restaurant maximum.
- **Proposed modules:**
  - 5a `MealRequest` schema;
  - 5b candidate pool;
  - 5c combo builder plus an independent `check_plan`;
  - 5d scoring and diversity;
  - 5e impossible requests;
  - 5f `plan_meal` tool plus a `POST /plans` route plus plan → cart consistency;
  - 5g Hypothesis property tests plus planted bugs plus a rule-breaker run.
- Phase 6 / 7 / 10 notes in `docs/backlog.md`: preference runtime rules and eval cases; website route flow.
- Run tests: `.venv\Scripts\python -m pytest -q -p no:cacheprovider backend/tests` (~3 min now).

### Pending for Saif
- Answer the Phase 5 decisions above, then say go.
- Optional: skim D-026 / D-027.

---

## Session 11 — Phase 5 (Meal Planner) built and attacked. Reconstructed; this session was never closed with `end`
- **Start:** 2026-10-02 ~17:40 IST (approximate: Session 10 ended 17:37; the first planner file is from 17:46)
- **End:** 2026-10-02 ~19:50 IST (approximate: the last write to DECISIONS.md)
- *This entry was written in Session 12 (2026-10-03) from DECISIONS.md D-028/D-029 and file timestamps, not from notes taken live. learning.md and interview-prep.md got no Session 11 entry; Session 12's entries cover the planner.*

### What was done
- **Saif approved all 7 user-visible planner rules "as recommended" (D-028):**
  1. Unclear overlap: don't ask; the plan works whoever the non-spicy people are.
  2. What a meal is: the mains serve the whole group, and a full meal needs bread/rice/side. Biryani, mandi and meals are complete on their own.
  3. The budget covers the whole bill; 75–100% use is preferred, never padded.
  4. Three plans: Best match / Best value / Variety, genuinely different.
  5. Impossible request: say why, and give the real cheapest price or the largest group the budget covers.
  6. Search 3 km first, then 5 km.
  7. At most 2 restaurants.
- **Built (D-029):**
  - `app/planner/` modules:
    - `request.py` (strict `MealRequest`, `needs_info`);
    - `candidates.py`;
    - `rules.py` (the independent checker, Hall's condition for every overlap);
    - `build.py` (portion mixes, 4 fill styles, trim, meal completion with paired sides, two-restaurant plans);
    - `score.py`;
    - `plan.py`.
  - `app/tools/planner.py`: `plan_meal`; `add_plan_to_cart` re-plans by `plan_id` and never trusts items from the caller.
  - `app/api/plans.py`: `POST /plans` (public, optional token) and `POST /cart/plan`.
- **Proof:**
  - 113 new tests, 842 in the backend suite.
  - Synthetic Hypothesis tests: greedy and Hall agree on 3,000 cases; the builder was tested on 1,000 random menus.
  - Real-data oracle with its own SQL, fee/GST maths and brute-force matching; a 120-request property test.
  - 36 of 36 effective planted bugs caught.
- **Rule-breaker run (first use of the sub-agent):**
  - It found no hard-rule break.
  - It did find 2 honesty breaks: the over-budget price was quoted too high (₹903 vs ₹882), and so was the smaller-group price.
  - Fixed with an X − 1 re-search loop and side costs in the value knapsack.
  - Weak spots fixed: live open-branch check; a curry's bread must come from the same restaurant; per-line price check.
  - Re-attack: HELD.
- **3 weak spots flagged to Saif:**
  - "best value" meant the cheapest within 3 km only;
  - snack plans made of snack sides;
  - burger/sandwich dinners.
  - Per Saif in Session 12, he decided these in Session 11 just before it ended, but they were never built.

### Open at the end (picked up in Session 12)
- Build the weak-spot decisions; Phase 6 (keys were already in `backend/.env`, added Oct 2 17:49).

---

## Session 12 — planner follow-ups, the yes check (D-030), LLM models (D-031). Reconstructed; this session was never closed with `end`
- **Start:** 2026-10-03 ~09:00 IST (approximate: the first planner file change was at 09:02)
- **End:** 2026-10-03 ~11:10 IST (approximate: last file activity at 11:09)
- *Written at the end of Session 13 from DECISIONS.md (the D-029 Session 12 addendum, D-030, D-031), docs/backlog.md and file timestamps, not from notes taken live.*

### What was done
- **Planner weak spots (Saif: fix the causes, not an exact optimiser):**
  - "Best value" is the cheapest checked plan from every search.
  - Value plans take the cheapest matching side, and the shortlist estimate runs the real meal completion.
  - Free-delivery variants (≥ ₹499).
  - Over-budget is worded "the cheapest I found".
  - Speed went from 29 s to about 0.5–5 s with a per-group build cache.
  - Suite: 1,084 passing.
- **D-030 (Saif): `confirm_cart` from chat needs a clear yes in the user's latest message, checked in code.**
  - `app/tools/consent.py` gives yes / no / unclear for English, Hinglish, Telugu and Hindi.
  - `source` (chat / website) has no default.
  - 170 tests; 8 of 8 planted bugs caught.
- **D-031 (Saif):** Gemini 3.5 Flash-Lite primary, Groq gpt-oss-120b fallback. Measured with 4 tiny calls; Gemini 3.8 Flash returned a 503.
- **Rule-breaker run 2 was stopped early** (usage limit). The yes check held against about 380 messages; the planner sweeps never ran.

### Open at the end (picked up in Session 13)
- "yeah yeah" / "ok thanks" / "Ha!"; replacing the cart needed the yes check; Phase 6a.

---

## Session 13 — yes-check rules settled, replace-cart gate, Phase 6a (LLM client) and 6b (agent tools) COMPLETE
- **Start:** 2026-10-03 16:12 IST (clock read at `start`)
- **End:** 2026-10-04 21:32 IST (clock read at `end`; the session ran across two days)

### What was done
1. **Reconstructed where things stood:** Session 12 had no memory entry, and learning.md / interview-prep.md stopped at Session 10. Both gaps are filled at this `end`.
2. **Yes-check rules (D-030 addendum, Saif).** The final rules:
   - "yeah yeah" = yes; "ha" / "Ha!" = yes; "ha ha" = unclear.
   - A thank-you word makes a message unclear only when every yes in it is weak. `WEAK_YES` is the "ok / fine" family, including "theek hai" and "sare" (Saif approved).
   - So "ok thanks" is unclear, while "yes thanks" and "haan thanks" are yes.
   - The first version (thanks always unclear, lone "ha" unclear) was revised by Saif. His revision arrived as pasted text, so I confirmed it with him first.
   - 220 consent tests; planted bugs 11/11, then 6/6.
3. **Replacing the cart needs a clear yes (Saif).**
   - `add_plan_to_cart(..., *, source, user_message)`; the check runs only when replace=true would remove items. `POST /cart/plan` passes `website`.
   - The replace-only yes phrases (`REPLACE_YES`: "replace it", "replace kar do") count only for that question.
   - 13 database tests, plus route tests.
4. **6a, the LLM client (D-032):**
   - **Pinned:** LiteLLM 1.103.1 plus 41 dependencies, nothing upgraded, `pip check` clean.
   - **`app/agent/llm.py` `chat()`:** the primary model ONCE, then the fallback ONCE, then `LLMUnavailable` → "Dawat AI is busy right now. Please try again in a minute."
   - **Settings:** `max_retries=0`, 20 s timeout, 1,024 max output tokens; no cost-map download on import; no message logging.
   - **Secrets:** errors are scrubbed of keys.
   - **Tests:** 26, against a fake local provider server that counts HTTP requests.
   - **Planted bugs:** 9/10. The miss ("retries left on") is honest: this LiteLLM doesn't retry these providers anyway, so the explicit 0 is insurance.
   - **Live:** 3 requests. Gemini's tool call and its follow-up (raw_message round trip) worked, and so did Groq.
5. **6b, the agent tools (D-033):**
   - `app/agent/tools.py`: 16 tools, `ToolContext(conn, user_id, user_message)` and `run_tool()`.
   - Identity, the user's message and the chat source come from the runtime, never the model. Closed schemas: extra arguments are refused. Strict types; null means not given; 2.0 becomes 2. Signed-out users get `sign_in_required` on the cart, order and preference tools.
   - The schemas sent to the model were slimmed from about 3,760 to about 2,780 tokens (a test caps it at 3,000).
   - 79 tests, including a full plan → cart → "ok thanks" refused → "haan, order kar do" → order → track flow through `run_tool`. Planted bugs 12/12.
   - **Live:** both providers accepted all 16 schemas and called `plan_meal` correctly for the ₹500 demo request.
6. **Backend suite: 1,254 passing** (18.5 min).

### Decided
- **By Saif:**
  - the yes-rule revisions ("ha" yes, thanks only weakens a weak yes);
  - "theek hai" / "sare" as weak yeses;
  - the replace-cart gate;
  - the rule-breaker will run once at the end of Phase 6, narrowly scoped (planner + agent);
  - 6b approved.
- **By Claude under delegation:** `REPLACE_YES`, D-032 and D-033 (all details).

### Open / next session
- **Phase 6c, the agent loop:**
  - `run_tool` doesn't commit, so the loop owns transactions: commit after each successful write tool, and rollback plus a generic error on an exception (e.g. `PlanCartMismatch`).
  - A tool-call step cap per turn.
  - Malformed arguments go back to the model as a correction.
  - Keep tool results compact (the token budget).
  - Send `raw_message` back unchanged; test a Gemini → Groq switch mid-conversation.
  - Log every call to `agent_traces` (attempts are already scrubbed).
- Then 6d (the system prompt, from docs/backlog.md's Phase 6 rules), 6e (conversations, messages, streaming endpoint), 6f (scripted conversations; revisit Flash-Lite for Hinglish/Telugu).
- **At the end of Phase 6:** one rule-breaker run, planner + agent only.
- Run tests: `.venv\Scripts\python -m pytest -q -p no:cacheprovider backend/tests` (~18 min now). The planner tests dominate, so run single files while iterating.

### Pending for Saif
- Check the per-model requests/day for Gemini 3.5 Flash-Lite in your Google AI Studio dashboard (needed by Phase 10 eval runs).

---

## Session 14 — Phase 6c (agent loop) COMPLETE; testing made proportionate
- **Start:** 2026-10-04 21:40 IST (clock read at `start`)
- **End:** 2026-10-04 22:27 IST (clock read at `end`)

### What was done
1. **Saif's working rules (saved to auto-memory as `proportionate-testing`):**
   - **Full rigour** (planted bugs, independent checks) only on money, consent, identity and security. Lighter tests elsewhere.
   - **Full test suite only at the end of each phase.** During a module, run the related test files only.
2. **6c, the agent loop (D-034):** `app/agent/loop.py` `run_turn(conn, history, user_message, user_id, system_prompt=, prompt_version=)` returns a `Turn`: reply, status ok/step_cap/busy, messages, traces, llm_calls.
   - **Saif approved:**
     - **The step cap:** 8 tool calls per turn, then "That took more steps than I can manage in one go. Could you say it again, a bit more simply?"
     - **Busy after something was added to the cart:** "Dawat AI is busy right now. Anything already added is in your cart. Please try again in a minute."
     - **Busy after an order was placed:** the reply is built by code from the order: "Your order is placed: total ₹X. Dawat AI is busy right now, so I can't say more. You can track it from your orders."
   - **Transactions:** each tool runs in `with conn.transaction()`. On an autocommit connection that commits per tool; in tests it's a savepoint. A crash rolls back only that tool, the model gets a generic `tool_error`, and the details go to the log.
   - **Compact results:** internal fields and nulls are dropped, lists are capped at 15 (menus at 60) with a `_not_shown` count, and no value ever changes.
   - Traces match the `agent_traces` columns; 6e will write them.
3. **A bug found live and fixed:** Groq refused Gemini's tool-call message ("property 'images' is unsupported"). `llm.for_provider` now trims assistant messages for non-Gemini providers, and Gemini still gets them whole. The live switch now works in both directions.
4. **Tests:** `test_agent_loop.py` has 20 tests (strict on the yes check, identity and the order total). Planted bugs 9/9. `test_llm.py` +1 (27). Live: 4 turns, and every ₹ in the replies came from tool results.
5. **Full suite:** started, but **killed by Claude Code for low system memory** (not a test failure). The last full run was 1,254 passed, before 6c. Since then, only the loop, its tests and `llm.for_provider` changed (47 related tests pass).

### Decided
- **By Saif:** the step cap and its message, the busy-with-cart message, the order-placed message, proportionate testing, and the full suite only at phase end. 6c approved.
- **By Claude under delegation:** D-034 details (compaction, traces, per-tool transactions, `for_provider`).

### Open / next session
- **First: rerun the full backend suite** (Saif's instruction): `.venv\Scripts\python -m pytest -q -p no:cacheprovider backend/tests` (about 18 min; close other heavy apps first).
- **Then 6d, the system prompt** (`backend/app/agent/prompts/`, versioned). It comes from docs/backlog.md's Phase 6 rules, plus the language/script fix seen live:
  - Gemini answered English questions in Telugu or Hinglish;
  - Groq slipped into Devanagari.
- **Then:**
  - 6e: conversations, messages and traces persisted; a streaming chat endpoint; an autocommit connection for `run_turn`; whether signed-out chat is allowed (a user-visible decision, tied to the Phase 7 demo login).
  - 6f: scripted conversations plus a stricter price-grounding check (numbers next to dishes, not just "₹N").
  - Then the end-of-Phase-6 rule-breaker run (planner + agent).

### Pending for Saif
- Gemini 3.5 Flash-Lite requests/day from your AI Studio dashboard (for Phase 10).

---

## Session 15 — Phase 6d, 6e and 6f COMPLETE; Saif tested the chat himself and found 4 issues (to fix first next session)
- **Start:** 2026-10-04 22:32 IST (clock read at `start`)
- **End:** 2026-10-05 10:24 IST (clock read at `end`; there was a long gap overnight while Saif tested)

### What was done
1. **Full suite rerun (Saif's instruction):** 1,275 passed (17.5 min). Everything up to 6c is verified.
2. **6d, the system prompt (D-035):** `app/agent/prompts/system_v1.md` plus a loader with versions; the version goes in every trace.
   - Rule 1 = mirror the user's language AND script (Saif's top rule). Rule 2 = every fact comes from a tool.
   - The rest: how to help (branch, then menu; budget/group → `plan_meal`); ordering (summary → yes → confirm → place); preferences; style (Saif approved: warm and brief, short lists, no tables, ₹N).
   - Live 7 turns: all four languages/scripts mirrored, every number grounded.
   - **Finding:** every Groq free chat model is capped at 8,000 tokens a minute (read from response headers), so Groq alone can't finish a turn that uses a tool.
3. **D-036 (Saif):**
   - **Fallback chain:** Flash-Lite → Gemini 3.8 Flash (reasoning_effort low) → Groq; `LLM_FALLBACK_2_MODEL` added.
   - **A stated spice preference is a hard rule** for everyone who can eat spicy food. Ranges approved by Saif: spicy 2–3, medium exactly 2 (nothing at 3), mild 0–1 for everyone.
     - The checker (Hall's `can_eat`) and builder (greedy) both apply it, and the agreement test covers it.
     - The ₹500 demo is now spicy in all 3 plans: Best value ₹230 Ghee Karam Idli; Best match ₹419; Variety ₹471.
   - **Diet notes always shown:** they now state the preference, and the model copies them word for word.
4. **6e, chat endpoint (D-037; Saif: sign-in required, live steps then the reply, 30 messages an hour):**
   - Migration **0009 applied** (`messages.payload jsonb` + index; additive only).
   - `app/agent/store.py`: conversations scoped by user; 40-message history replay; messages + traces saved per turn; the hourly count.
   - `POST /chat` = a server-sent event stream (start / step / reply / done / error) on its own autocommit connection, run in a worker thread.
   - 14 tests, planted bugs 7/7.
   - **Live in-process Hinglish order, rolled back:** search → add the ₹240 one → cart ₹240 + ₹25 + ₹17 = ₹282 → "haan, order kar do" placed one order of ₹282.
5. **Terminal chat for Saif:** `backend/chat_cli.py`. Run from `D:\DAWAT` with `.venv\Scripts\python backend\chat_cli.py --user priya|arjun|family`. Live steps; everything is rolled back on quit.
6. **6f, eval kit (D-038):** `evals/checks.py` (numbers grounded, names spelled, diet notes copied, language/script, tool expectations, orders) and `test_checks.py` (7 tests; each check is proven to fail). Also `phase6_cases.json` (20 conversations / 31 turns), `run_evals.py` (rolled back, paced, `--only`, `--repeat`, saved results) and `failure_cases.md`.
   - **Results:**
     - v1: 15/16 cases, with 2 real failures. F-1 an English question answered in Hinglish. F-2 `confirm_cart` called on "ok thanks"; the code gate refused it.
     - **Prompt v2 (CURRENT; v1 frozen):** two lines fix them. v2 is 31/32 case runs, 324/325 checks.
     - **F-3 open:** Flash-Lite misspells "Annapurna" as "Annapura" (2 of about 8 mentions).
   - The near-perfect score was treated as a warning: replies were read by hand; 4 harder cases and 3× repeats were added.

### Decided
- **By Saif:** prompt tone/format; the fallback chain; spice as a rule plus its ranges; diet notes always shown; sign-in-only chat; live steps; 30 messages an hour; the terminal chat; 6d/6e approved.
- **Session 16 orders (Saif's pasted message, confirmed by him before acting):** fix the 4 issues below and build **option 3 for names**, then the Phase 6 close-out.
- **By Claude under delegation:** D-035–D-038 details (prompt versioning, chat store and streaming design, eval checks and prompt v2).

### Open / next session (in this order)
1. **Saved diet in planning and ordering (brought forward from Phase 9, Saif).** Priya (saved diet = vegetarian) got Mutton Biryani added and later ordered Butter Chicken with no check.
   - `plan_meal` must count the user as vegetarian from their saved diet.
   - When a vegetarian user asks for a non-veg dish, Dawat AI asks once ("You've saved vegetarian, is this for someone else?") before adding it. Decide how that's enforced in code, not just the prompt (e.g. `add_to_cart` answers `confirm_diet` for a non-veg item when diet = vegetarian, unless the user's latest message confirms).
   - Add 6f eval cases.
2. **Consent typos (Saif):** "haan saudi arebian rest wala order palce kardo." was refused as no clear yes. A "haan" plus an order phrase with typos ("palce", "kardo") must be a clear yes.
   - Add it and similar typo cases to the consent tests. Keep "no always wins" and the strict-by-default stance; this is consent code, so full rigour (planted bugs).
3. **An honest reply after "no" (Saif):** after he said "no" to placing the order, the reply said "Order cancel kardiya hai" while the item was still in the cart. It must say the order wasn't placed and the cart still has the items.
   - Fix in the prompt (v3) and/or the `no_clear_yes` message.
   - Add an eval case.
4. **Option 3 for misspelled names (Saif):** code corrects near-miss restaurant names in the reply against that turn's tool results before it's shown. Use a fuzzy match to the exact tool spelling; never touch numbers. Log each correction in the trace.
5. **Phase 7 note (recorded in docs/backlog.md):** short order numbers like #DW1042, never the full UUID.
6. **Then the Phase 6 close-out:** the full backend suite (about 18 min), then the rule-breaker run (planner + agent, narrow scope), then Phase 6 approval.

### Pending for Saif
- Gemini per-model requests/day from AI Studio (for Phase 10 eval sizing).

---

## Session 16 — Phase 6 fixes and close-out: saved diet, typos, honest "no", names, the LLM intent check, four rule-breaker runs, confirmation cards (D-039 to D-046). Phase 6 NOT yet approved.
- **Start:** 2026-10-05 10:25 IST
- **End:** 2026-10-05 ~23:57 IST (approximate; corrected by Saif in Session 17)

### What was done
1. **Session 15's four issues, built as modules 1–4:**
   - **D-039, saved diet:** plans count a saved vegetarian (eggetarian counts as vegetarian); a chat add of non-veg asks "You've saved vegetarian, is this for someone else?"; only a clear yes adds it (Saif).
   - **D-040, consent typos:** "palce", "kardo" and other common misspellings are repaired from an explicit list.
   - **Prompt v3:** an honest reply after a "no": the order was NOT placed and the items are still in the cart.
   - **D-041, names:** near-miss restaurant names are corrected in the reply against the turn's tool results, with a trace.
2. **D-042:** the chat's delivery area follows the area the user named, and a saved vegetarian sees veg dishes by default.
3. **D-043 (Saif approved the design):** an LLM intent check (`app/agent/intent.py`) at the order, replace and diet moments.
   - The model quotes the user's words, and code checks the quote.
   - For order and replace it can only add one natural question, never a yes.
   - For the diet question, a verified yes adds directly (Saif's decision 4).
4. **Close-out:** full suite 1,578 passed. Then four rule-breaker runs plus a verification run, each found breaks, and each was fixed with every break as a test plus planted bugs:
   - **Run 1 → D-044:** 8 breaks (retractions read as yes, a confirmation carried over turns, an unshown quote, the replace bypass, a same-turn diet change). Fixed with word lists; 10/10 planted bugs caught.
   - **Run 2 → D-045 (Saif approved five redesigns):** 8 new breaks showed that word lists hide changes.
     - Only unambiguous yeses; Saif's typo message now gets one question.
     - A confirmation lasts one turn.
     - Removals and replacements need asking.
     - The diet question is per item.
     - Preferences take two steps.
     - Prompt v4; 20/20 planted bugs caught; full suite 1,644 passed, 1 failed (an unmapped status, fixed).
   - **Run 3 → D-046:** 8 breaks, all with a model that lies in its own reply.
     - **Saif chose option A: confirmation cards.** Code shows each question (order, plan, diet, preference; then remove and delivery too), and a yes acts only on the card under the previous reply.
     - **Saif also chose:** a plan with meat for a saved vegetarian shows the plan card first.
     - **All the fixes:** NO words are heard in questions; acknowledgements ("ok cool") and a trailing "…" are not a yes; a preference value must be in the user's words; forgetting needs a forget word; busy replies show no card.
     - Prompt v5 (4,199/4,200 tokens). 22/22 planted bugs caught.
   - **Run 4 (focused on cards):** every card-gated action held. 5 breaks were where free-text checks still decided an action:
     - removal by words;
     - a remove card used 3×;
     - delivery moved on "don't deliver to Kondapur";
     - the diet classifier reached on questions and hesitation;
     - meat added in the turn that saved "vegetarian".

     Fixed: removals and delivery moves from chat always show a card, each card item is used once with its branch enforced, and the stricter of the start-of-turn and live diet applies. Weak spots also fixed: stale order card, plan card delivery, malformed cards ignored, and one chat turn at a time per user via an advisory lock. 13/13 planted bugs caught, after adding a two-branch test for the one miss.
   - **Verification run:** all structural fixes held. 2 breaks from word checks:
     - "ok. . ." read as yes (now `TRAILING_OFF`: any ellipsis, a trailing comma or dash);
     - hesitation sounds in other scripts ("umm ok", "हम्म ठीक है", "హ్మ్ సరే"), now hesitation.

     2/2 planted bugs caught.
5. **Also changed:**
   - **New files:** `app/agent/cards.py`; the chat stream's `reply` event carries `card` and `card_text`; `chat_cli.py` prints the card.
   - **Eval cases updated:** the typo yes gets one question, then "haan" orders; a preference request gets the card, then "Yes" saves.
   - **Backlog:** a Phase 8 note on website checkout vs the chat's re-opening.
   - **DECISIONS correction:** the turn lock needs the Session pooler.
6. **Tests:**
   - 1,752 collected;
   - break files: 85 + 69 + 73;
   - the last related runs all passed.
   - **The full suite was NOT run on the final code** (Saif stopped it at session end).

### Decided (Saif)
- **D-039:**
  - ask once, then per item (D-045);
  - eggetarian counts as vegetarian;
  - only a clear yes adds meat;
  - "hmm", "kya?" and "wait" ask again.
- **D-043 design and its decisions 1–4:** the diet question proceeds on a verified LLM yes.
- The D-044 fixes, the five D-045 redesigns, option A cards plus the plan diet question plus all fixes (D-046).
- **Acceptance rule:** "if the only remaining breaks are ones where dawat asks again rather than acting without a yes, we approve phase 6 and move to phase 7."

### Open / next session (in this order)
1. **Rerun the FULL suite first** (about 30 min, 1,752 tests) before approving Phase 6 (Saif's instruction). The final code has never had a full run.
2. **Saif decides on decision 4 (D-043) with the verification results.** At the diet card, a clean message that isn't a plain yes reaches the classifier; if it wrongly says yes, the meat item is added, and the order card shows it before any order.
   - Option (a): keep it.
   - Option (b), Claude's recommendation: the diet card asks once more, like order and replace. Then every action needs a plain yes, and the acceptance rule is met cleanly.
3. **If both are clear, Phase 6 is approved and Phase 7 starts.** Phase 7 notes in the backlog:
   - a demo login;
   - SSE handling, now including the card;
   - card buttons;
   - short order numbers.
4. **Logged but not done:**
   - `chat_cli.py` runs without the turn lock (a dev tool);
   - the transaction pooler would need a different lock;
   - card text doesn't name the branch;
   - re-run the live 6f evals with prompt v5 (cards change replies).

### Pending for Saif
- Gemini per-model requests/day from AI Studio (for Phase 10 eval sizing).

---

## Session 17 — Phase 6 APPROVED (D-047, full suite green); Phase 7 decisions (D-048 to D-050); 7a built (D-051), ui-checker run pending
- **Start:** 2026-10-06 10:05 IST (clock read at `start`)
- **End:** 2026-10-06 10:57 IST (clock read at `end`)

### What was done
1. **D-047, the diet card (Saif chose option b):** `intent.decide` now gives `ask_confirm` for "rules unclear + classifier yes" at every moment, order, replace and diet. A classifier yes at the diet card only asks once more (the user's words echoed, the card shown again); a plain yes then adds the item.
   - **Tests updated:** the decision table; the safety property now covers diet too (600+ messages × 3 moments); the boyfriend wiring test (ask, then "yes" adds); the fourth-run test flipped.
   - Planted bugs 3/3; 155 related tests pass.
2. **Full suite on the final Phase 6 code: 1,752 passed, 0 failed** (19 min 56 s; 1 third-party Pydantic warning). **Phase 6 APPROVED by Saif.**
3. **Session 16 end time corrected** to ~23:57 IST (Saif).
4. **Phase 7 decisions (Saif; his pasted message was confirmed as his before acting):**
   - **D-048:**
     - per-visitor demo accounts: "Try as Priya / Arjun" → anonymous sign-in → `POST /demo/start` seeds preferences, an address and 2–3 sample orders built through the real tools;
     - a D-022 addendum to accept anonymous tokens (in 7b);
     - a global daily chat cap (`chat_daily_usage`, migration 0010, atomic count, IST day, `CHAT_DAILY_CAP` 150 until the Gemini number arrives);
     - demo-account cleanup deferred to Phase 10 (needs approval).
   - **D-049:** no delivery-time filter (distance / fee instead); "chains near you" plus cuisine shortcuts instead of top picks; email signup kept, the demo login is the main way in.
5. **D-050, tooling:**
   - `.mcp.json` → `playwright` (`@playwright/mcp@0.0.83`, `cmd /c npx`, `--isolated --headless --browser chrome --output-dir .playwright-mcp`, gitignored). Smoke-tested with the exact command: it loaded the page and measured DM Sans for body text and Cormorant Garamond for the h1.
   - `.claude/agents/ui-checker.md` created (read-only; its own WCAG maths).
6. **7a, frontend foundations (D-051):**
   - shadcn/ui 4.21.2 (Base UI). The Geist font it swapped in was reverted; `shadcn` moved to devDependencies; `cn` kept (shadcn's own package).
   - Brand theme in `globals.css` (light only; veg/nonveg/plum-deep tokens; input borders ≥ 3:1; plum focus ring, gold in the header).
   - `frontend/scripts/check_contrast.mjs`: 24/24 pairs pass AA.
   - `src/lib/api.ts`: a result object and never throws; `onSlow` 4 s for "Waking up Dawat AI…"; 70 s timeout.
   - `src/lib/config.ts` (Supabase public values) and `src/lib/supabase.ts` (a browser-only client, `accessToken()`).
   - `components/brand/DawatLogo.tsx`, `components/layout/SiteChrome.tsx` (skip link, demo banner, header, footer with the OSM credit); `layout.tsx`, `page.tsx` and `BackendStatus` moved to the API client.
   - **Checks:** `tsc`, ESLint and `next build` OK. The page serves the banner, credit, skip link and main landmark; CORS OK. Runtime `npm audit`: 0; 9 dev-tool findings left (the suggested fixes are old-major downgrades).

### Decided
- **By Saif:** D-047 (option b), Phase 6 approval, D-048 (goal plus proposal), D-049 (as recommended), starting 7a plus Playwright.
- **By Claude under delegation:** D-050 flags, D-051 (all details).

### Open / next session
1. **First: run the `ui-checker`** on http://localhost:3000 (1280 and 360 px). Fix anything it finds before 7b.
   - Start the servers first: `.venv\Scripts\python backend\dev_server.py start`, and `npm run dev` in `frontend/`. The frontend dev server stopped with this session; the backend dev server may still be running, so check with `dev_server.py status`.
2. **Then 7b, sign-in:**
   - login/signup pages and the "Try as Priya / Arjun" buttons;
   - the D-022 anonymous addendum;
   - `POST /demo/start` (sample orders through the real tools, then backdated);
   - migration 0010 `chat_daily_usage` plus the cap in `POST /chat`;
   - `GET /me` showing the name.
   - **Needs Saif's anonymous sign-ins toggle ON first.**
3. Then 7c–7h as planned. 7c needs a new public "restaurants in an area" route.
4. **Logged but not done (from Session 16):** re-run the live 6f evals on prompt v5; card text doesn't name the branch; `chat_cli.py` has no turn lock.

### Pending for Saif
- **Restart Claude Code** in D:\DAWAT and **approve the `playwright` project MCP server.** (The `ui-checker` agent type already shows as available.)
- **Supabase → Authentication → Sign In / Providers → "Allow anonymous sign-ins" ON**, before 7b.
- Gemini 3.5 Flash-Lite requests/day from AI Studio (it sets `CHAT_DAILY_CAP` and the Phase 10 eval sizing).

---

## Session 18 — Local test database (D-052) and the in-memory menu cache (D-053); 0010 applied to Supabase
- **Start:** 2026-10-06 11:10 IST (clock read at `start`)
- **End:** 2026-10-06 12:07 IST (clock read at `end`)

### What was done
1. **Saif's new rule (D-052):** no tests, rule-breaker runs or evals against Supabase; a local database only. Saved to auto-memory (`local-db-for-testing`) and to CLAUDE.md's Engineering discipline.
   - **Saif chose** plain PostgreSQL 17 (Supabase runs 17.11) and option (a): browser checks of the dev site may use Supabase, kept light.
   - **Saif installed** PG 17 (service `postgresql-x64-17`) and added `TEST_DATABASE_URL` himself.
   - An old `C:\Program Files\PostgreSQL\18\data` folder (Feb 2026, no program files) was left untouched.
2. **Built:**
   - `app/localdb.py`: `is_local` requires all hosts to be local; `test_dsn`; `require_test_dsn`; `use_test_database`.
   - `tests/conftest.py` points `DATABASE_URL` at the local database before the app is imported (blank if unset, so database tests skip). `DAWAT_TEST_RUN=1`, under which `db.get_pool()` refuses a remote database.
   - `run_evals.py`, `chat_cli.py` and `test_triggers.py` are local only.
   - `migrate.py --local`; `--test` only with `--local`.
   - `load_db.py --local` (demo users go straight into `auth.users`, uuid5 ids).
   - `backend/db/local_bootstrap.sql` (anon / authenticated / service_role, the extensions schema, `auth.users`, `auth.uid()`).
   - `backend/db/local_setup.py`: creates `dawat_test` with ICU en-US collation (like Supabase), UTC, the search_path; bootstrap, migrate, seed.
   - The live JWKS test is deselected (`addopts = -m "not live"`); the rule-breaker instructions were updated; `.env.example` has a `TEST_DATABASE_URL` slot.
   - `tests/test_localdb.py`: 26 tests; planted bugs 3/3.
3. **The local database is ready:**
   - 0001–0010 applied, 21 tables, all with RLS. The seed counts equal Supabase's (23,784 menu items, 3 demo users). 0001–0009 checksums are identical to Supabase's ledger.
   - `test_triggers.py` 17/17.
   - **The refusal shown:** a Supabase-shaped host (made up) stopped pytest, the evals and a rehearsal before any connection.
4. **D-053, the in-memory reference cache (Saif's request):**
   - `reference.py` now also holds every menu item (about 1.5 MB on the wire) and is warmed at startup in a background thread.
   - **Migration 0010** `reference_version`: statement-level triggers on the 8 reference tables stamp a random uuid. The backend reads it at most every `REFERENCE_CHECK_S` (60 s; 0 in tests) and reloads only on change; a daily safety reload; before 0010, the old hourly reload.
   - **Switched to the cache:** `get_menu`, `search_dishes`, the planner's candidates.
   - **Kept live:** cart, quotes, orders, the planner checker `rules.load_facts`, the open-branch check.
   - `tests/test_reference_cache.py`: 8 tests (incl. "the copy equals the DB row for row in order" and "cart prices are live while the copy is frozen"); planted bugs 3/3.
5. **Full suite, once, locally: 1,783 passed, 2 failed** (15 min).
   - **Both were test bugs:** `limit 1` with no ORDER BY picked Egg Biryani for vegetarian Priya. Fixed with `veg_item()`; that file passes 20/20. The full suite was not rerun.
6. **0010 applied to Supabase (Saif approved):**
   - **Apply output:** 21 tables, none without RLS.
   - **Read-only check:** 1 version row, 8 triggers, RLS on; counts unchanged.
   - **Dev backend check:** a menu is served from memory in 4–5 ms.
7. **Saif stopped one command** because it contained the word "truncate" (it only appended to DECISIONS.md). He said: explain any such command first, and never run TRUNCATE against Supabase. The 0010 triggers fire *on* a table being emptied; they never empty one.
8. **Dev server:** Saif's own `uvicorn --reload` (PID 3236, started 10:56) exited on its own during the check; I only sent it requests. My `dev_server.py` instance is running (PID 6880). A start attempt that failed to bind was stopped with `dev_server.py stop`.

### Decided
- **By Saif:** the local-only rule; PG 17; browser checks (a) kept light; the cache goal; applying 0010 to Supabase.
- **By Claude under delegation:** the D-052 enforcement design; the D-053 design (version stamp, what stays live); 0011 is now the chat daily cap.

### Open / next session
1. **Restart Claude Code** (the Playwright MCP isn't loaded yet), then run the `ui-checker` on 7a (1280 and 360 px) and fix what it finds.
2. **Then 7b:**
   - sign-in pages and the "Try as Priya / Arjun" buttons (anonymous sign-ins are ON per Saif);
   - the D-022 anonymous addendum;
   - `POST /demo/start`;
   - **migration 0011** `chat_daily_usage` plus the cap;
   - `GET /me`.
   - **Test locally first:** `migrate.py --local --test`, then `--local --apply`, then the tests, then Supabase `--apply` with Saif's OK.
3. Phase 10: measure real egress on the live app (D-053 numbers are estimates).
4. Still logged (Session 16): re-run the 6f evals on prompt v5 (now on the local DB); card text doesn't name the branch; `chat_cli` has no turn lock.

### Pending for Saif
- Restart Claude Code and approve the `playwright` MCP server.
- The Gemini 3.5 Flash-Lite requests/day number (sets `CHAT_DAILY_CAP`).
- The dev backend on port 8000 is my `dev_server.py` instance. Stop it with `.venv\Scripts\python backend\dev_server.py stop` if you want to run your own.

---

## Session 19 — Phase 7a checked, guard ask-rules moved into the hook (D-054), 7b–7f built (D-055 to D-058); 0011–0013 applied to Supabase. Reconstructed; this session was never closed with `end`
- **Start:** 2026-10-06 ~12:15 IST (approximate: the first file change after Session 18, `.claude/settings.local.json`, likely the Playwright MCP approval after the restart)
- **End:** 2026-10-07 ~00:18 IST (approximate: the last activity was order #DW1028 on Supabase; the last file write was DECISIONS.md at 00:15)
- *Written at the start of Session 20 (2026-10-07) from DECISIONS.md D-054 to D-058, file timestamps, both migration ledgers and read-only Supabase queries, not from notes taken live. learning.md and interview-prep.md got no Session 19 entry; fill both at the next `end`.*

### What was done
1. **ui-checker on 7a:** failures fixed (inline status dot, a 28 px OSM link target, `main` tabIndex −1, a gold skip-link ring), re-check PASS (recorded in D-055).
2. **D-054, guard hook (Saif: "only fire when a command actually runs against a database"):**
   - The 24 database ask rules were removed from `.claude/settings.json`. `guard.py` now asks itself, on a "database view" of the command with note text removed (Add-Content/Set-Content/Out-File/Tee-Object text, here-strings, search-command arguments).
   - It asks for: `migrate … --apply` without `--local`, `load_db`, `db_write_*`, and SQL DELETE FROM / TRUNCATE / DROP TABLE|SCHEMA|DATABASE. Deny still wins. The 18 file-delete ask rules stay.
   - 122 guard tests; planted bugs 7/7; fails closed. Live: a note mentioning TRUNCATE passed with no prompt; a Python print of "TRUNCATE" prompted.
3. **7b, sign-in and demo accounts (D-055):**
   - Anonymous tokens accepted (D-022 addendum; only JSON `true`); `GET /me` carries `is_anonymous` and `demo_persona`.
   - **Migration 0011** `chat_daily_usage`: atomic daily slot, IST day, cap from `CHAT_DAILY_CAP` (blank → 150), HTTP 429 `daily_limit`.
   - **Migration 0012:** `users.demo_persona`, `orders.is_sample`.
   - `POST /demo/start {persona}`: anonymous accounts only, once per account, seeds the name, preferences, an address and 3 sample orders through the real tools (then backdated).
   - Frontend: `session.tsx`, `demo.ts` (`tryAs`), `/login` (persona cards first, then email), `AccountNav`.
   - Tests: 22 demo + 10 daily-cap (an 8-connection race on the local DB). Planted bugs 6/6 and 9/9.
4. **7c, browsing by area (D-056; Claude under delegation, 7 user-visible choices listed for veto):**
   - `app/tools/browse.py`; public `GET /areas/{id}/home` and `GET /areas/{id}/restaurants`. Only restaurants with an open branch within 8 km; one card per restaurant; distance, fee, price for one, mild-friendly; filters in the URL.
   - Frontend `/` (`HomeBrowse`) and `/restaurants` (`RestaurantListing`), area memory in `lib/area.ts`. 24 tests (no planted bugs: public read-only).
5. **7d/7e, restaurant page, cart, checkout, order numbers (D-057; Saif approved all five user-visible choices):**
   - `/restaurant/<branch_id>`: `GET /branches/{id}?area=`, a Leaflet 1.9.4 map, the menu by category, a Veg-only toggle, spice words.
   - **Migration 0013** `orders.order_no` (identity from 1001), shown as `DW1042`; `track_order` accepts DW/#DW/plain numbers, scoped to the user. 18 tests, planted bugs 3/3.
   - `GET /me/addresses`; `CartProvider` (the one site-wide cart); `/cart` with a bill per restaurant; "Place order · ₹X" confirms exactly the quote shown, then places it.
   - ui-checker runs on 7c, 7d and the signed-in cart; all failures fixed (the last five fixes passed tsc/ESLint only).
6. **Migrations on Supabase (Saif approved):** 0011 + 0012 applied 2026-10-06 16:07 IST; 0013 at 23:28 IST. **Verified this session (Session 20):** both the Supabase and local ledgers hold 0001–0013 with hashes equal to the files.
7. **Saif's checkout test:** order **#DW1026** (₹277) placed from the website at 23:50 IST.
8. **7f, the Dawat AI chat widget (D-058), built 23:53–00:15. Saif hadn't recorded it as done:**
   - `ChatWidget.tsx`, `ChatParts.tsx`, `AskDawatAI.tsx`, `lib/chat.ts` (fetch-based SSE reader), `lib/chat-context.tsx`; the launcher on every page; a home "Just ask Dawat AI" section.
   - Cart sync: `CartProvider.refresh()` after every successful cart-changing step and after the turn.
   - A thinking panel of live steps, folded into "How Dawat AI got this · N steps".
   - Confirmation cards drawn from the backend's `card`; **new backend field `plans`** on the `reply` event (`cards.plan_options()`), rendered as selectable plan cards. `test_chat_api.py` +4, with 1 planted bug caught.
   - The conversation is kept in sessionStorage, keyed by user. Dev preview at `/dev/chat-preview` (404 in production), with real plans from the local DB (`backend/chat_preview_fixture.py`).
   - ui-checker: two runs, fixes applied (non-modal on wide screens, modal below 640 px, focus/Escape, one live region, a two-tone launcher ring, the plum skip-link ring).
   - **Seen in Supabase:** order **#DW1027** (₹303, 00:05 IST) was placed through the chat on the web channel (Priya demo account, prompt v5: plan_meal ×2 → search_dishes → add_to_cart → view_cart → confirm_cart → place_order). **#DW1028** (₹268, 00:18 IST) has no conversation, so it came from website checkout. Who ran these isn't recorded.
9. **Supabase state (read-only, Session 20):** 12 users (8 visitor demo accounts), 28 orders (24 sample), 1 conversation.

### Decided
- **By Saif:** D-054's goal; the D-057 five choices; the 0011/0012/0013 applies.
- **By Claude under delegation:** D-055, D-056, D-057 and D-058 details. The D-056 (7) and D-058 (7) user-visible choices are listed for Saif to veto; no veto is recorded.

### Open at the end (picked up in Session 20)
- D-058 status: "Saif's signed-in browser test pending"; the D-058 veto list.
- No full backend suite this session (Phase 7 isn't finished; related files only).
- Still logged: re-run the 6f evals on prompt v5 (local DB); card text doesn't name the branch; `chat_cli` has no turn lock; the Gemini requests/day number.

---

## Session 20 — Session 19 reconstructed; 7f accepted; local dev mode with a dev login (D-059); 7g built (D-060). Full suite stopped for low memory
- **Start:** 2026-10-07 12:34 IST (clock read at `start`)
- **End:** 2026-10-11 10:07 IST (clock read at `end`; there was a long idle gap after the last work on 2026-10-07)

### What was done
1. **Session 19 reconstructed** (Saif's request, nothing rebuilt), from DECISIONS.md D-054–D-058, file timestamps, both migration ledgers and read-only Supabase queries.
   - Found that Session 19 had also built **7f** (D-058), not only up to 7e.
   - #DW1027 was placed through the chat; #DW1028 came from website checkout.
   - Both ledgers hold 0001–0013 with hashes equal to the files.
2. **Saif tested 7f in his browser ("the chat works")** and accepted D-058's and D-056's choices.
3. **Saif: avoid Supabase in daily work** (egress warning).
   - I compared a local dev-login mode against the Supabase CLI stack and recommended A: the machine had 3.2/15.7 GB RAM free, and the CLI's local auth signs ES256 only with configured keys.
   - **Saif approved option A with all five locks**, plus "re-check Supabase sign-in once before deploy", which is now on the backlog's new Phase 10 deploy checklist.
4. **L1–L3, local dev mode (D-059):**
   - **`dawat_dev`:** built by `local_setup.py --dev` from `localdb.dev_dsn()`, with identical seed counts.
   - **Backend:** `app/devauth.py` (an ES256 key in gitignored `backend/.dev_login/`, issuer `dawat-dev-login`, the same `TokenVerifier`) and `app/api/devauth.py` (`/dev/auth/anonymous`, `/users`, `/seed-user`).
   - **Launcher:** `dev_server.py start` is LOCAL by default; `--supabase` is explicit.
   - **Frontend:** `lib/auth.ts` (one sign-in layer), `lib/devauth.ts`, `components/auth/DevSignIn.tsx`, `scripts/dev-local.mjs` (`npm run dev:local`), `next.config.ts` phase guard, `scripts/check_no_dev_auth.mjs` (part of `npm run build`), and a banner line in local mode.
   - **Locks proven:**
     - backend: 41 tests in `test_devauth.py` (including real subprocess start-up refusals), planted bugs 9/9;
     - frontend: a build with the flag, a plain `next dev` with it and a Vercel build were all refused; the scan caught both mutations that really leak; one mutation (a same-module const) didn't leak, because the bundler folds it.
   - **Live:** "Try as Priya" worked with **zero requests leaving localhost**.
   - Also updated: the `.env.example` notes (no slot for either flag), the ui-checker agent (local data only), CLAUDE.md Engineering discipline, and the `local-db-for-testing` memory.
5. **7g (D-060):**
   - **Pages:** `/orders`, `/orders/[orderNo]`, `/profile` (preferences save straight away with source settings; addresses read-only; Sign out).
   - **Links:** `#DW` links in chat replies and in the cart's placed panel.
   - **Backend:** `track_order` also returns `branch_id` and `is_sample` (test updated).
   - **Header:** Cart, Orders, name→Profile, Sign out on wider screens. **Phones: Cart and Profile only** (it overflowed with the cart count), listed for Saif's veto.
   - Bug found and fixed: a shared `inline-flex` class beat `hidden`.
   - **ui-checker:** FAIL on 1 item (the default-area form lost focus because AreaPicker's select is disabled while loading; fixed with `focusWhenReady`, re-checked live). 5 advisories taken.
   - **Production build:** 10 routes; `check:no-dev-auth OK` on 289 files.
6. **Tests:** related files pass (155 for sign-in/demo/local DB/chat, 97 for order numbers + agent tools). **The full backend suite was started but stopped by Claude Code for low system memory at about 63%, with no failures up to then. Not rerun, per the instruction.**

### Decided
- **By Saif:** 7f/D-058 and D-056 accepted; avoid Supabase daily; option A + the five locks; the Phase 10 sign-in re-check; the 7g plan and its 7 choices; "only stop if something affects what users see".
- **By Claude under delegation:** D-059 details (separate dawat_dev, the env-file refusal, inline build-time conditions, source maps excluded from the scan), D-060 details, and the phone header adjustment (for veto).

### Open / next session
1. **Saif's answers:** veto or keep the phone header (Cart + Profile); his 7g browser test; whether #DW1027 was him or the ui-checker (his note read "[me / the ui-checker]").
2. **Phase 7 close-out:**
   - rerun the FULL backend suite with nothing else running (stop the dev servers first, close heavy apps);
   - a ui-checker sweep of every page (local mode);
   - Saif's Phase 7 sign-off.
3. **Then Phase 8** (Razorpay test mode, simulated status progression, rider map). The backlog's D-045 note: a website confirmation must survive a chat message during payment.
4. **Still logged:** re-run the 6f evals on prompt v5 (local DB); card text doesn't name the branch; `chat_cli` has no turn lock; Gemini requests/day.

### Pending for Saif
- A `next dev` process I started is still listening on port 3000 (PID 25548). Its shell was stopped, and the process outlived it. Stop it with `Stop-Process -Id 25548`, or tell me to next session. The backend dev server is no longer running.
- Answer the three items under "Open" 1.
- The Gemini 3.5 Flash-Lite requests/day number (sets `CHAT_DAILY_CAP`).


## Session 21 — Phase 8 (payments, tracking) and the simulated gateway
**Start:** 2026-10-11 (after Session 20). **End:** 2026-10-11 22:50 IST.

### Done
- **Work split in force:** Gemini owns `frontend/`; `frontend_old/` is read-only; Claude owns backend, DB, tests and deployment. Supabase is blocked until 30 Oct, so everything is local. Skipped on Saif's instruction: the phone-header decision, the 7g browser test, the ui-checker sweep and Phase 7 sign-off. #DW1027 is logged as unknown. The Gemini requests/day number is still pending.
- **Docs written:** `docs/API_CONTRACT.md` and `docs/FRONTEND_RULES.md` (for Gemini). The leftover process on port 3000 was already gone.
- **Phase 8 (D-061), local only:** payment-first ordering. `payment_attempts` (migration 0014, applied to `dawat_test` and `dawat_dev` only), `/payments/start` and `/payments/verify`, HMAC signature check, the quote re-check with a simulated refund (`needs_refund`), simulated progress (about 6 minutes) and the rider position on `GET /orders/{id}`. `POST /orders` and the chat `place_order` create nothing, and the chat reply carries a `payment` field. Prompt v6. Planted bugs: 33 of 34 caught, and the one miss (M08) is an equivalent mutant.
- **Token cap raised to 4,250 and logged** (D-061).
- **D-062:** Razorpay test keys need PAN onboarding, which Saif declined. Payments now run through a local simulated gateway by default (`PAYMENT_GATEWAY=simulated`). New `POST /payments/simulate`, `pay_TEST_…` ids, same HMAC check with a local secret. Failure gives 402, no order, and the cart stays confirmed. Only fixed test cards and UPI ids are accepted, and CVV and expiry are never accepted. The Razorpay path stays behind `PAYMENT_GATEWAY=razorpay`. 41 new tests; 6 of 6 planted bugs caught. `API_CONTRACT.md` has the exact flow and the test values for Gemini.
- **Final full suite: 2,079 passed, 0 failed** (about 11 min, local DB).

### Decided
- By Saif: payment is required for every order; a changed quote after payment means no order plus a simulated refund; progress takes about 6 minutes with no ETA; no webhooks; token cap 4,250; simulated gateway instead of Razorpay.

### Open / next session
1. Gemini builds the checkout sheet from `API_CONTRACT.md` §Payments; then wire and test it end to end.
2. Apply migration 0014 to Supabase after 30 Oct, with Saif's approval.
3. Re-run the 6f live evals on prompt v6 (five eval turns were updated; not run).
4. Never called live: the real Razorpay path. Refunds are only recorded.
5. Still logged: card text doesn't name the branch; `chat_cli` has no turn lock and doesn't print `payment`; the Gemini requests/day number (sets `CHAT_DAILY_CAP`).

### Pending for Saif
- Phase 8 and Phase 7 sign-offs once the Gemini frontend is wired.
- Optionally set `PAYMENT_SIM_SECRET` in `backend/.env` (any long random string).


## Session 22 — Gemini-design login fixed (D-063); Google-only sign-in and "Confirm your name" (D-064)
- **Start:** 2026-10-12 (clock not read at `start`; roughly 17:00 IST, approximate)
- **End:** 2026-10-12 21:24 IST (clock read at `end`)

### What was done
1. **Both tasks arrived as pasted text; I confirmed each with Saif ("yes") before acting.** For both, Saif temporarily allowed editing `frontend/` (Gemini out of quota until about 15 Oct). Never `frontend_old/`, never Supabase, local DBs only.
2. **Task 1 (D-063): "Try as Priya" failed in `frontend/`.** The lib and login code were already ported; what was missing was the switch. `NEXT_PUBLIC_DAWAT_DEV_LOGIN=1` is set only by `npm run dev:local`, which `frontend/` lacked. Without it, sign-in went to Supabase anonymous sign-in and failed. Ported `scripts/dev-local.mjs`, `scripts/check_no_dev_auth.mjs`, the `next.config.ts` flag guard and the package scripts. `lib/servercart.ts` feeds the header's real cart count and area list; the header's name comes from `GET /me`. The flag must not go in `.env.local`; I never opened any `.env` file.
3. **Task 2 (D-064): Google is the only sign-in.**
   - **Backend (full rigour):**
     - Migration **0015** `users.name_confirmed`, applied to `dawat_test` and `dawat_dev` only.
     - Anonymous tokens are a 401. `POST /demo/start` and `api/demo.py` are removed; `tools/demo.py` stays as a library for `test_order_numbers`.
     - `GET /me` now returns `{user_id, display_name, is_demo, name_confirmed, account_name}`.
     - New `POST /me/name`: null/omitted keeps the name from the verified token; a string is validated (trimmed, 1–60 chars, no control or invisible characters, no `<`, `>` or HTML entities; the ZWJ/ZWNJ joiners are allowed).
     - Dev login: `POST /dev/auth/google` signs in a fake "Local Tester"; the five D-059 locks are unchanged.
     - New `test_google_auth.py`, plus updates to 5 other test files. **21/21 planted bugs caught** (one harness no-op fixed first).
     - **Full backend suite: 2,152 passed, 0 failed** (15 min 47 s).
   - **Frontend:**
     - `/login` has one "Continue with Google" button (production: `signInWithOAuth` back to `/login`; local mode: the fake user).
     - New `/confirm-name` page and an `AuthGate` in the layout. Header: real name, Sign out added, persona switcher removed.
     - Deleted `lib/demo.ts` and `DevSignIn.tsx`.
     - `tsc` clean and `npm run build` OK (dev-login scan: 326 files). Lint still shows 7 old errors in Gemini's files.
   - **Docs:** `docs/GOOGLE_AUTH_SETUP.md` (new) and `docs/API_CONTRACT.md` (§3 and the dev routes).

### Decided
- By Saif: Google only; fake Google user in local mode; name confirm screen with the name taken from the token; backend never requires the flag; migration 0015 locally only; the Google Cloud, Supabase dashboard and Supabase apply steps are his.
- By Claude under delegation (listed in D-064 for veto): the validation rules, "keep = token name", the `new_user` dev option and its dev-only link, the Sign out placement, "Sign in" labels, `tools/demo.py` kept as a library, anonymous tokens refused in code.

### Open / next session
1. **Saif's browser test** of the flow (backend `dev_server.py start`, frontend `npm run dev:local`) and his veto/keep on the small visible changes.
2. After 30 Oct (Saif, in order, per `docs/GOOGLE_AUTH_SETUP.md`): approve applying **0014 and 0015** to Supabase, then the Google Cloud client, the Supabase Google provider, redirect URLs, anonymous sign-ins and Email off, then one light sign-in check.
3. Gemini (about 15 Oct): the real pages. The cart, menu add buttons, orders, restaurants, home, profile and chat panel still run on mock data; `activePersona` still feeds profile, chat panel and restaurants. The checkout sheet is still to build from `API_CONTRACT.md` Payments.
4. Still logged: re-run the 6f live evals on prompt v6 (local DB); card text doesn't name the branch; `chat_cli` has no turn lock and doesn't print `payment`; the Gemini requests/day number (`CHAT_DAILY_CAP`). Phase 10: clean up old anonymous visitor accounts (needs approval); `tools/demo.py` and the unused `demo_persona`/`is_sample` columns could be retired.
5. Phase 7 and 8 sign-offs once Gemini's frontend is wired.

### Pending for Saif
- Test the flow above; reply with anything to veto.
- The Gemini requests/day number. Optionally `PAYMENT_SIM_SECRET` in `backend/.env`.


## Session 23 - Phase 9 started: the MCP server (D-065, D-066, D-067)
- **Start:** 2026-10-14 12:24 IST (taken from the session's first message timestamp; the clock was not read at `start`)
- **End:** 2026-10-14 22:53 IST (clock read at `end`)

### What was done
1. **Saif's Phase 9 order:** (1) the MCP server, (2) multi-restaurant orders in one conversation, (3) "order my usual" and saved-preference use, (4) a Hinglish and Telugu test set. Plan approved as recommended. Only item 1 was worked on this session; M0-M2 of it are done.
2. **M0 (D-065):** pinned `mcp==2.3.0` and its dependencies in `backend/requirements.txt` (mcp-types, opentelemetry-api, python-multipart, sse-starlette, pywin32 on Windows only); `pip check` clean. Design is additive-only: the MCP caller is a model, not the user, so it can never give the "yes". If Claude Desktop cannot do elicitation (unconfirmed), the MCP confirms nothing and hands off to the website.
3. **M1 (D-066):** `backend/app/mcp_server.py` (stdio server, token from env `DAWAT_MCP_TOKEN` verified on EVERY call, `user_message=None`, no card, closed schemas, identical generic sign-in reply for any token failure) and `backend/mcp_run.py` (local launcher: `--as priya|arjun|family`, local dawat_dev DB, 12 h dev token, no Supabase path). Real stdio run verified. Identity planted bugs: 11/11 caught after adding a test that captures the ToolContext.
4. **M2 (D-067):** `backend/app/mcp_cart.py`, two additive tools `add_to_cart` and `add_plan_to_cart` (10 tools exposed in total). Limits (Saif asked for them): max 10 of one item, max 30 items per cart; confirmed cart never touched; non-veg refused for a saved vegetarian/eggetarian; plans only into an empty cart, no `replace` argument; replies carry no cart_id, quote_id or confirm card. Cart row locked during checks. Tests: 56 passing (`test_mcp_cart.py` 26 + `test_mcp_server.py` 30). Planted bugs: 14 single, 12 caught, 2 equivalent (other locks still refuse); combined mutants checked.
5. **Not run:** the full backend suite (no existing code changed; last full run was Session 22, 2,152 passed). No git, no Supabase.

### Decided
- By Saif: additive-only list as written; limits per item/cart over MCP; token lifetime for the deployed app deferred to Phase 10; file name `app/mcp_server.py`; local only until 30 Oct.
- By Claude (logged in D-065..D-067): per-call token verification, tool descriptions rewritten for MCP, limits' exact numbers (10 / 30), refusal codes.

### Open / next session
1. **M3 (ordering hand-off), proposed, awaiting Saif's "go":** an order-ready cart summary, a "continue on the website" link (needs `DAWAT_SITE_URL`, local default `http://localhost:3000` - Saif to confirm), a one-call-at-a-time lock per user, and a log of every MCP call.
2. **M4/M5:** consent/identity tests for M3 and a real client run; `docs/MCP_SETUP.md` (Claude Desktop config: command `.venv\Scripts\python`, args `backend\mcp_run.py --as priya`) and Saif's own test.
3. Then Phase 9 items 2 (multi-restaurant orders), 3 ("order my usual", needs confirmation), 4 (Hinglish/Telugu test set).
4. Still logged: re-run 6f live evals on prompt v6 (local DB); card text doesn't name the branch; `chat_cli` has no turn lock and doesn't print `payment`; Gemini requests/day number (`CHAT_DAILY_CAP`); apply migrations 0014/0015 to Supabase after 30 Oct with Saif's approval; Phase 10 cleanup of old anonymous accounts; MCP real Google sign-in/token lifetime in Phase 10.
5. Tooling note (CLAUDE.md claude-code-setup): the new MCP server is itself worth a mention when it is ready for Claude Desktop; a hook/sub-agent suggestion pass is still due.

### Pending for Saif
- Reply "go" for M3 and confirm the `DAWAT_SITE_URL` name/default.
- Browser-test the Google login flow (Session 22) and report vetoes.
- Phase 7 and 8 sign-offs once Gemini's frontend is wired; the Gemini requests/day number; optionally `PAYMENT_SIM_SECRET`.


---

## Session 24 — Pivot to a native mobile app (D-068), design v2, `.claude/` guard update, device setup doc, mobile M0 built (D-069)
- **Start:** 2026-10-15 (clock not read at `start`; the session opened on 15 Oct)
- **End:** 2026-10-15 12:15 IST (clock read at `end`)

### What was done
1. **Resumed:** memory.md for Sessions 1-23 was complete. M3 of the Phase 9 MCP work stays on hold.
2. **Pivot (Saif's pasted instruction, confirmed "yes" before acting):** Dawat is now a **native iOS/Android app** (Expo React Native, TypeScript, Expo Router) in `mobile/`. Backend, DB, tools, planner, agent and tests unchanged. `frontend/` and `frontend_old/` are legacy read-only web reference; Claude owns `mobile/`.
   - **Docs:** CLAUDE.md (overview, brand, Phases 7-10, stack, file map, out-of-scope, secrets rule, claude-code-setup), `docs/MOBILE_RULES.md` (new), API_CONTRACT section 6 (mobile client), GOOGLE_AUTH_SETUP Part B (native sign-in, for Saif after 30 Oct), README rewritten, DECISIONS D-068 plus addenda, NEEDS_BACKEND mobile table (Wallet, Payment methods, bell, hearts, Cancelled, "Online", ETAs/ratings, photos, avatar), `docs/MOBILE_PLAN.md` (stack comparison, modules M0-M8, networking, distribution costs, OSM tile policy), `docs/MOBILE_DEVICE_SETUP.md`.
3. **Design v2** (`docs/design/mobile_flow_v2.png`) replaced the first palette. Legend: coral `#FF5844`, sky `#A6D3F2`, butter `#F7D78C`, sage `#AFC3A8`, surface `#DBDBE5`; sampled: page `#E8F6FD`, navy `#21364B`, ink `#050D1A`, muted `#325574`, coral tint `#FBE8EA`. **White on coral is 3.12:1 (fails)**, so primary CTAs are navy with white text; coral is icons/badges with dark text/active states only (it is under 3:1 on page 2.83 and surface 2.27); muted text fails on sage (4.17). The small white pills became navy pills. **Saif decided the tracking card is navy** (not the dark green in the image); deepGreen removed.
4. **Saif's answers:** physical Android phone over USB with Expo Go, **no Wi-Fi/LAN and no 0.0.0.0 binding** (`adb reverse`); lowercase "dawat" wordmark with "Food, your way" (arch may return as the app icon); placeholder/illustration food images; Leaflet-in-WebView map if OSM tile policy allows (checked: allowed for interactive use with attribution and a distinct User-Agent; Referer risk in a WebView, spike in M5, else static placeholder map); Android APK plus demo video only, no paid stores.
5. **`.claude/` updates (diff shown and approved first):**
   - `settings.json`: allow `npm test|run test|lint|typecheck`, `npx tsc --noEmit`, `npx jest`, `npx expo-doctor`, `adb devices|version`; ask for `npm install|ci`, `npx expo install|start|run`, `create-expo-app`, `eas`, `adb reverse`.
   - `guard.py`: new secret pattern blocking `EXPO_PUBLIC_`/`NEXT_PUBLIC_` variable **names** containing SECRET, SERVICE_ROLE, PRIVATE, PASSWORD, DATABASE, GEMINI, GROQ, LLM, PAYMENT_SIM. 47 new tests (names, secret-looking values, allowed public names, a planted-bug test, mobile `.env` paths): **169 guard tests pass**. Live proofs: a secret-looking `EXPO_PUBLIC_` write was denied, the name rule denied a short value, a `mobile/.env` read was denied (by the permission deny rule). Known gap: a long random value under an innocent public name is not blocked.
6. **adb is not at `C:\platform-tools`** (checked): Saif installs it (steps in the device doc).
7. **Mobile M0 (D-069), Saif approved the installs:** Expo **SDK 57** (npm `latest` 57.0.29; SDK 58 only on `next`). Saif's Expo Go version was never given ("[fill in]"). Scaffolded by hand from the official template tarball (not `create-expo-app`, which may run git). All dependencies pinned exactly, lockfile kept. `expo-doctor` 21/21 after moving Jest to 29.7.0 (SDK 57 expects it); `expo install --check` clean; `tsc` clean; **Jest 101 passed** (contrast table recomputed row by row); an Android bundle export compiles. Planted bugs caught (21, 1 and 15 failing tests, then restored). RNTL 14 needs `test-renderer` (docs checked); 1.2.0 chosen because 1.3.0 needs React 19.3. Non-Expo packages published within 14 days were stepped down. `npm audit`: 65 findings from 5 advisories in build-time tooling; `--force` not run (it would downgrade expo to 44). One install script (`fsevents`, macOS only).

### Decided
- By Saif: the pivot, the tracking card navy, plan and docs approved, device and logo and images and map and distribution answers, the `.claude/` diff, each npm install.
- By Claude under delegation: font choice (Plus Jakarta Sans, Outfit, Noto Sans Telugu), navy pills, test stack versions, component design, placeholder app id `com.dawat.app`.

### Open / next session
1. **Saif:** install adb at `C:\platform-tools`; tell me the Expo Go version (SDK must match, 57 assumed); enable USB debugging; then the first run per `docs/MOBILE_DEVICE_SETUP.md` (verify `expo start --localhost` and the manual `exp://localhost:8081` URL). Confirm or change the placeholder app id.
2. **Next module M1 (needs Saif's go):** Welcome screen, local dev login (`/dev/auth/google`) gated by an inline build-time condition plus a release-build scan, secure-store token, `/me`, Confirm-your-name, sign out. Full rigour on identity.
3. **Then** M2 home and browse, M3 restaurant and cart, M4 chat (SSE spike first), M5 payment and tracking (map tile spike), M6 orders and profile, M7 polish and accessibility, M8 builds.
4. Phase 9 MCP M3 (on hold); Supabase work only after 30 Oct (migrations 0014/0015 and Google setup, Parts A and B); the Gemini requests/day number; 6f evals on prompt v6 still not re-run; card text doesn't name the branch; `chat_cli` has no turn lock.
5. Not yet verified: SSE streaming with `expo/fetch`, OSM tiles inside a WebView, fonts and look on a real phone, iOS (not testable on Windows).
6. A tooling suggestion pass is due when the app grows (a `mobile-checker` agent to replace the web `ui-checker`, Maestro later).

### Pending for Saif
- adb, Expo Go version, USB debugging, app id decision, and a first on-phone look at the Home design preview (report what you see).
- Optional: `PAYMENT_SIM_SECRET`; the earlier Google login browser test is superseded by the native flow.


---

## Session 25 — Oppo set up as the test phone, M0 signed off, M1 (sign-in, token, name confirm, dev-login lock) built (D-070)
- **Start:** 2026-10-15 (clock not read at `start`; later in the day than Session 24, which ended 12:15 IST)
- **End:** 2026-10-15 19:29 IST (clock read at `end`)

### What was done
1. **Device:** Oppo K10 5G (serial `N7QW9XWGAIWCQKIZ`) is the main test phone, Samsung A56 parked. Read from the phone by adb: Android 14, Expo Go 57.0.9 = SDK 57 (no change). `docs/MOBILE_DEVICE_SETUP.md` rewritten with the device table, `adb -s <serial>` commands, ColorOS battery/auto-launch notes and a known-issues section.
2. **Metro fix:** "Failed to download remote update" was Metro listening only on IPv6 `[::1]`; `adb reverse` reaches IPv4 `127.0.0.1`. Fixed with Node `--dns-result-order=ipv4first` (now inside `npm run dev:local`). Verified on the phone.
3. **M0 sign-off fixes (Saif's 5):** active tab is a raised sky circle with a navy icon (a `View` with `borderRadius` rendered as a hard square in the tab bar on the Oppo, cause not found; now an Ionicons `ellipse` glyph); Android status bar butter with dark icons (RN `StatusBar`; expo-status-bar has no backgroundColor); `Screen` bottom padding; the "ready" text is a real `/health` check (renamed "Backend connected"); the gear is Expo Go's dev overlay. Tests 102.
4. **M1 (D-070), Saif approved plan + `expo-secure-store` 57.0.4 (published 2026-09-11, pinned exactly):** `lib/api.ts`, `tokenStore.ts`, `session.tsx` (only a real 401 signs out; network/timeout/5xx keep the sign-in; late answers can't undo a sign-out), Welcome, Confirm your name, Profile with Avatar and Sign out, `Stack.Protected` routing in `_layout.tsx`, `DevLoginPanel` (Local sign-in + New fake user) behind one inline `__DEV__ && EXPO_PUBLIC_DAWAT_DEV_LOGIN === '1'` condition, `npm run dev:local`, `npm run check:release` (production bundle scan; shown to fail when `__DEV__` is removed). Tests 144 passing; 12/12 planted identity bugs caught; no `console.*` or AsyncStorage anywhere in `src/` (test scans source).
5. **Docs:** `docs/MOBILE_PLAN.md` section 8 (native Google sign-in needs a development build, not Expo Go; Phase 10 plan, items marked to verify), D-070 in DECISIONS.md.
6. **On the Oppo (by adb taps):** Welcome, New fake user, Confirm name, Home, Profile avatar (round) all verified by screenshot. Relaunch kept the sign-in twice; **one earlier relaunch returned to Welcome and was not reproduced** (logged in the device doc).
7. **Slip:** I put a `git diff` in a command; the guard blocked it, nothing ran.

### Decided
- By Saif: M0 signed off; M1 as proposed plus the 6 extras (only-401 sign-out, no token logging, rename, fake-user link, Google plan note, round-view record).
- By Claude under delegation: gate placement in `_layout`, no client-side expiry, test harness design.

### Open / next session
1. **M2 (home and browse)** needs Saif's go. Then M3 restaurant and cart, M4 chat (SSE spike first), M5 payment/tracking (map tile spike), M6 orders/profile, M7 polish, M8 builds.
2. Ask Saif whether the relaunch-to-Welcome happened again. Tab-bar rounded-view cause still unknown.
3. Unchanged: Phase 9 MCP M3 on hold; Supabase work and Google setup only after 30 Oct; 6f evals not re-run on prompt v6; card text doesn't name the branch; `chat_cli` no turn lock; tooling pass (a `mobile-checker` agent, Maestro) still due.
4. Stopped at end: backend dev server and Metro. Restart with `.venv\Scripts\python backend\dev_server.py start`, `adb -s N7QW9XWGAIWCQKIZ reverse` for 8000 and 8081, then `npm run dev:local` in `mobile/`.

### Pending for Saif
- Set the Oppo battery option for Expo Go to Unrestricted (not confirmed done); optionally create `mobile/.env` from `.env.example`.
- Say "go" for M2.


---

## Session 26 — Mobile M2 to M5: home/browse, menu/cart, Dawat AI chat, backend turn cancellation, test payment and tracking (D-071 to D-076)
- **Start:** 2026-10-16 (clock not read at `start`)
- **End:** 2026-10-16 about 19:30 IST (phone clock showed 7:22 pm at the last check; clock not read at `end`)

### What was done
1. **M2 home/browse (D-071)** accepted; 401-notice regression tests added (Welcome shows "Please sign in again."; the dev signing key persists in `backend/.dev_login/es256.pem`).
2. **M3 menu/cart/review (D-072)** accepted. **D-073:** the first dish in an empty cart sets the delivery area to the browsed area before adding (a real bug found on the phone: the add was refused "too far"); the cart shows "Delivering to <area>" with a mismatch notice; an all-"too far" cart is no longer shown as empty; a dev-only "Seed user with address" button on Welcome.
3. **M4 chat (D-074):** SSE streaming (`expo/fetch`), `ChatProvider`, thinking panel, consent cards whose buttons send exactly "Yes"/"No", selectable plan options, cart refresh after cart steps; 34 tests, 17 of 19 planted bugs caught (2 equivalent).
4. **Backend cancellation (D-075, Saif asked):** `run_turn(..., should_stop=...)` is checked only between steps; unrun tools get "not run" answers; a cancelled turn shows no card or plan; the endpoint polls for a gone client and always closes its stream. 17 tests, 10 of 11 planted bugs caught (1 equivalent). **Full backend suite: 2,225 passed, 0 failed (8m52s).**
5. **M5 payment and tracking (D-076):** `lib/payments.ts`, `payment.tsx` (fixed test cards/UPI only, no amount sent, verify only after a successful simulate), `lib/orders.ts`, order screen with timeline, bill, rider and a Leaflet/OSM map in `react-native-webview` 13.16.1 (exact pin). 47 tests, 13 of 13 planted bugs caught. App suite 281 passed, tsc clean.
6. **On the Oppo:** OSM tile spike (tiles load with the default and the Dawat user agent, 4 ok / 0 err each; Referer and attribution confirmed; spike screen deleted); payment sheet (decline path, then paid, order DW1025, ₹93); tracking advanced Placed to On the way with a Rider marker, no ETA; diet card as Priya (cart unchanged, "No" greys the card); a real turn stopped at a step boundary (`add_to_cart` answered "Cancelled before this ran", conversation did not grow).
7. **Bug found and fixed (mine):** the seed button matched names starting with "Priya" but the seed name is "Demo Priya (vegetarian)", so it signed in as Arjun; two of four real chat turns were wasted. Now matches "Priya" anywhere.

### Decided
- By Saif: M2 and M3 vetoes (keep "Typical main ₹N", "Under 0.1 km", area in storage, "Confirmed", on-device menu Veg only, "Delivery (free) ₹0"); cancellation to be built in the backend; MCP step M3 stays on hold; eslint (dev-only, pinned exactly, flag if under 14 days old) is added before M7.
- By Claude under delegation: Stop stays labelled "Stop" with an honest notice; map falls back to a plain map; payment copy and structure.

### Open / next session
1. **Remove-confirmation card not seen on the phone** (real-turn budget used up).
2. **Before any deployed build, Saif decides** the real `MAP_BASE_URL` and a contact address in the User-Agent (`lib/osm.ts`; placeholders now).
3. M6 (orders list/profile), M7 polish (overlapping Restaurant/Rider/You labels, "Pay now" plus "Place order" both shown on a confirmed cart, eslint, accessibility), M8 builds.
4. Expo patch updates waiting (expo 57.0.30, expo-router 57.0.28), not applied. Gemini requests/day number still pending (sets `CHAT_DAILY_CAP`). 6f evals not re-run on prompt v6. Residual cancellation limits: an in-flight model call (~20 s) finishes first; a stopped turn still uses a daily slot. Supabase work (migrations 0014/0015, Google setup) only after 30 Oct. Phase 10: clean up old anonymous accounts, measure egress.
5. Stopped at end: Metro exited (code 127) just before `end`; the backend may still be running. Restart with `.venv\Scripts\python backend\dev_server.py start`, `adb -s N7QW9XWGAIWCQKIZ reverse` for 8000 and 8081, then `npm run dev:local` in `mobile/`.

### Pending for Saif
- Decide the map contact address (above); say "go" for M6.

## Session 27 — A56 as test phone, M6 (orders and profile), M7 (polish, accessibility, eslint), M8 preparation (D-077 to D-079)
- **Start:** 2026-10-17 (clock not read at `start`)
- **End:** 2026-10-17 about 13:00 IST (adb process start times read at 12:55; clock not read at `end`)

### What was done
1. **Devices:** Samsung A56 (RZGL90DPYHZ, Android 16, Expo Go 57.0.9) used as the main test phone; no-chat smoke test passed; the active tab circle is round there ("not proven, Oppo-only likely", per Saif, no comparison needed). The Oppo (N7QW9XWGAIWCQKIZ) was used last for the narrow-width check.
2. **M6 (D-077):** Orders list (newest first, #DW numbers, server status and total, tap opens tracking, empty state) and Profile (name, Google note, four saved preferences with Edit and Forget, read-only addresses, Sign out). New `lib/account.ts` and `lib/userload.ts` (a per-user keyed loader: a late answer for another user is dropped). 20 planted bugs, 18 caught, 2 equivalent mutants; one real gap found and closed. Saif's veto applied: the line under a saved preference is plain "Saved".
3. **M7 (D-078):**
   - **Flake:** the Welcome-gate failure was jest's 5 s per-test limit on a cold transform cache (reproduced with `jest --clearCache`); `testTimeout: 20000` fixes it. My first guess (raise `waitFor` to 4 s) is recorded as "hardening based on a guess".
   - **ESLint:** `eslint` 9.39.5 and `eslint-config-expo` 57.0.2 pinned exactly; whole-project lint had 22 errors (not 10); now 0 errors and 0 warnings. The list of every disable comment and its reason was given to Saif.
   - **Map labels:** pure `placeLabels` (first free side of top, bottom, right, left), copied into the Leaflet page and kept equal by a 300-case test.
   - **Cart and payment:** a confirmed cart shows only "Pay now", an unconfirmed one only "Place order". 8 planted bugs in the payment and cart gates, all caught after two new tests; a further gap (the review screen's fresh read on open was untested) found and closed.
   - **Accessibility:** `a11y.test.ts` scans all source (roles, 44 pt targets, labels on icon buttons and inputs, no text-scaling lock except tab labels at cap 1.0, Modals close on Android back, Back falls back). The first version scanned zero files and passed; a count check now guards it.
   - **Narrow check:** A56 at 320 dp and 1.3x text; Oppo at its largest Display and Font size (set by hand, because ColorOS refuses adb changes). Fixed text touching borders (chips, pills, badge), titles running to the edge, and tab labels. A test order DW1026 (Rs128, simulated) was created on the Oppo to see real payment and tracking and is **left in the local data on Saif's instruction**.
4. **M8 preparation (D-079), nothing built or installed:** icon, adaptive and themed icons and splash from the lowercase "dawat" wordmark on navy (`scripts/make-assets.py`); splash plugin; `eas.json` with an `apk` release profile and a separate `development` profile; `version` 0.1.0 and `versionCode` 1 with auto-increment; `docs/MOBILE_BUILD.md` with Saif's exact steps; `buildconfig.test.ts`. eas-cli to be run as `npx eas-cli@24.9.0` (15 days old; 25.1.1 is one day old, official publisher).
5. **Mistakes of mine, all caught:** a Python write hit an encoding error on the rupee sign and emptied `__tests__/cart.test.tsx` (recovered exactly from the jest cache source map, then edited with the Edit tool); a stray `git -v` was blocked by the guard hook (no git ran); several Python text replaces silently did not apply, so the Edit tool was used.
6. **Shutdown:** Metro and the backend stopped; adb forwards removed; adb server stopped; nothing listens on 8000 or 8081. The two `node.exe` left are the Playwright MCP helper.

### Numbers (all run)
App suite 337 passed (from 281). `tsc` clean. `eslint` 0 errors, 0 warnings.

### Decided
- By Saif: M6 accepted with the "Saved" veto; M7 accepted; package `com.dawat.app` kept; icon and splash from the wordmark on navy; EAS cloud build; eas-cli 24.9.0; Expo patch updates left alone until the APK works; DW1026 stays; `MAP_BASE_URL` kept as a placeholder until deploy; contact address `[fill in]`.
- By Claude under delegation: the label placement rule, tab labels fixed at normal size, `testTimeout` 20000, ESLint overrides for tests only.

### Open / next session
1. **Suggested first:** Phase 9 step 3 (Hinglish and Telugu fuzzy matching and alias table, re-run the 6f evals on prompt v6) and the Phase 10 evals runner; in parallel Saif runs `eas login` and `eas init` (see `docs/MOBILE_BUILD.md`).
2. The M8 build run waits for Saif; the development build also needs `expo-dev-client` (not installed). A release APK cannot use the local backend (cleartext http is blocked); it needs the deployed https backend.
3. After 30 Oct: Supabase migrations 0014 and 0015, Google setup (Part B), SHA-1 registration, Render deploy, native Google sign-in test, MCP M3 (still on hold), final evals.
4. Phase 10: README with Mermaid diagram, failure cases, demo-video script, final interview prep.
5. If a test fails again at random, capture its output first.

### Pending for Saif
- Restore the Oppo's Display size and Font size by hand (originals: 720x1612, density 320, font 1.0).
- A real contact address for the map User-Agent; the Gemini requests-per-day number; `eas login` and `eas init`; the Edit and Forget taps on the A56 (M6), not yet done on a phone.

## Session 28 — Project move check, Phase 9 step 3: Hinglish and Telugu understanding (D-080)
- **Start:** 2026-10-20 (clock not read at `start`)
- **End:** 2026-10-20 (clock not read at `end`)

### Done
- **Post-move check** (project moved from `D:\DAWAT` to `D:\dawat-food-agent`): `.venv` rebuilt from the three pinned requirements files only (Python 3.11.9, no upgrades, `pip check` clean); 3 doc paths fixed in `docs/MOBILE_BUILD.md`; guard tests 169 passed; baseline 2,225 passed before any change. `D:\DAWAT` still exists as the old folder. `npm ci` NOT run (Saif's order).
- **Step 0 probe** (`backend/tests/probe_hinglish_telugu.py`, 142 cases, 8 categories, dev half = even positions, held-out half = odd, no LLM): dev half 13/71 failing before the fixes, 0/71 after (tuned on it).
- **Fixes, in Saif's order:** (1) diet negation (vaddu/ledu/nahi; "no non veg" = veg; doubtful or egg wording sets no filter and returns the NEW status `clarify`); (2) spice (a negator belongs to one phrase; "medium/thoda" ask); (3) oka, Telugu people words, rupaye/rupayalu, "liye", a bare big number asks; (4) markerless exact-only area, Latin restaurant spellings.
- **Held-out run** found 10/142 failures, including a real inversion ("veg chahiye par spicy nahi, Madhapur me" gave spicy: the area rule swallowed "nahi"). Fixed that and: mirchi kam/ekkuva pairs, English number words, closing okati/ఒకటి, "500 budget lo", near-miss restaurant names ("mehfeel") and every Telugu-script chain name now return `confirm_name` ("Did you mean…?", no menu). Held-out is now spent. Re-measured on it: 4/142 failing counting a right "did you mean" as a pass, 9/142 not counting it.
- **"kodi guddu" alias** added to `food_lexicon.csv` (egg); egg dishes still non-veg (tested). Test DB re-seeded with `load_db.py --local`.
- **Proof:** a regression test per failing row; Hypothesis properties (a veg-leaning sentence is never `is_veg=False`; a "not spicy" sentence never makes a spicy filter), 250 examples each; 36 planted bugs, all caught except one equivalent mutant; a mutant exposed a real bug (the price regex had no boundary: "300 rupayxyz" read as Rs300). Full backend suite **2,336 passed** (2,225 + 111).
- **Files:** `backend/app/tools/dish_query.py`, `dishes.py`, `restaurants.py`; `backend/app/api/deps.py` (`clarify`, `confirm_name` = 200); `backend/tests/test_hinglish_telugu.py` (110 tests), `probe_hinglish_telugu.py`; `data/reference/food_lexicon.csv`; DECISIONS.md D-080 plus addendum.

### Decided
- By Saif: egg wording asks ("no egg dishes, or fully vegetarian?"); a doubtful diet/spice/number asks and never guesses; fix the held-out failures, then Saif writes a fresh ~70-case held-out set himself and gives it only for the final run (Claude must not write it); no prompt v7 until the Gemini requests-per-day number is known; Telugu chain names only offer "Did you mean…?" until a Telugu reader verifies them.
- By Claude under delegation: number/people/mirchi words kept as code constants, not DB rows (to avoid DB writes); `dish_catalogue.csv` converted from CRLF to LF to restore its recorded hash.

### Found
- `dish_catalogue.csv` had CRLF line endings, so `load_db.py` refused to run ("menus.json is stale"). Converted back to LF (exact original hash verified). Other `data/reference/` files should be hash-checked the same way.

### Open / next session
1. Saif's fresh held-out set for the final measurement run; then decide on prompt v7 (needs his Gemini requests-per-day number, a small batch of real turns, and a token-headroom check). The 6f evals on prompt v6 are still not re-run (34 cases, about 76 turns).
2. Reconcile `EXTRA_NUMBERS`, `TRAILING_NUMBERS`, `PEOPLE_WORDS`, `EXTRA_SPICE` with `food_lexicon.csv` and the DB before any Supabase seed. `dawat_dev` is not re-seeded ("kodi guddu" is unknown there).
3. A Telugu reader should verify `TELUGU_BRANDS` in `restaurants.py`.
4. Known misses left: "kodi vepudu" (expectation looks wrong), "bavarchi" and "krithunga" (real restaurants with those spellings).
5. `npm ci` in `mobile/` when Saif says (then list packages with install scripts); M8 build; MCP M3 (on hold); Supabase/Google after 30 Oct; Phase 10.

### Pending for Saif
- Fresh held-out set; Gemini requests-per-day number; Telugu check of `TELUGU_BRANDS`; whether to re-seed `dawat_dev`; `npm ci` go-ahead; `eas login`/`eas init`; map contact address; Oppo Display/Font restore; A56 Edit/Forget taps.

## Session 29 — Phase 10 evals plan (plan only, no code written)
- **Start:** 2026-10-21 (clock not read at `start`)
- **End:** 2026-10-21 22:05 IST (clock read at `end`)

### Done
- **Read-only checks, no files changed:**
  - Egg aliases: `kodi guddu`, `kodi guddulu`, `కోడి గుడ్డు` are in `food_lexicon.csv` as egg; plain `kodi` is still chicken; tests at `test_hinglish_telugu.py:289` (last run Session 28, not re-run now).
  - Line endings: most `data/` CSVs and `menu_templates.json` are CRLF; `dish_catalogue.csv` is LF (my Session 28 conversion). Could NOT determine whether `core.autocrlf` rewrites them (`~/.gitconfig` read blocked; no git allowed). The pipeline's pandas output is probably CRLF natively.
  - `load_db.py`: validates first, upserts in one transaction, never deletes (only reports orphans), has only `--local` (the TEST database, no `dawat_dev` switch). A `dawat_dev` re-seed would add `kodi guddu` rows, rewrite changed rows, and reset demo users' names and seed preferences; it would touch no orders or carts.
- **Evals plan given (steps A-G):** audit/count first (existing set: 34 cases, 76 turns, `phase6_cases.json`, runner `run_evals.py`, checks `checks.py`, 13 saved results, `failure_cases.md` F-1..F-7, B-1); grow to 50+ cases with 15+ planner; hard checks (consent, budget, veg, grounded rupees, cancelled turns, 429) each proven by breaking it on purpose; stub/replay mode via the injectable `loop.run_turn(chat=...)` (zero quota, default); live mode with request counter, a daily budget set by Saif, a hard stop and per-turn answering model; small batches sized from measured requests per turn; extended failure-case list.
- **Deploy prep listed (nothing written):** `render.yaml`, pinned Python version, env-var checklist (names only), prod-safety check, `docs/DEPLOY_CHECKLIST.md` in the post-30-Oct order.
- A Bash command was denied by the auto-mode classifier; I did not work around it.

### Open / next session
1. Saif's three answers: write a `.gitattributes` diff (`data/** -text`, shown first)? add a `dawat_dev` re-seed switch or skip? go for plan step A (free audit and count), then new cases and stub mode?
2. No real chat turns until Saif gives the Gemini requests/day number.
3. Unchanged: fresh held-out Hinglish/Telugu set (Saif writes it); prompt v7 decision; `TELUGU_BRANDS` check; `npm ci`; `eas login`/`eas init`; M8 build; MCP M3 on hold; Supabase and Google setup after 30 Oct (0014/0015 with approval); map contact address; Oppo Display/Font restore; A56 Edit/Forget taps.
4. Note: the shell's working directory drifted to `evals/` mid-session; use absolute paths.

### Pending for Saif
- Answer the three questions above; the Gemini requests/day number.

## Session 30 — Phase 10 evals: step A audit, hash check, step 1 (stub mode, request budget, new hard checks); an accidental live run
- **Start:** 2026-10-22 (clock not read at `start`; first work about 18:50 IST)
- **End:** 2026-10-23 01:06 IST (clock read at `end`)

### Done
- **Step A (no model calls):** 34 cases / 76 turns tagged by group (multilingual 7, memory-diet 7, confirmation 6, search 5, clarify-edge 5, planner 4). Measured **2.2 LLM requests per turn** (350 requests / 161 turns, 13 result files; failed attempts and intent checks not counted there). Targets: 16+ more cases, planner needs +11, multi-restaurant 0, "usual" 0, saved-veg egg 0.
- **Data check:** all four `data/raw` files match the sha256 and byte count in their `.meta.json`. Nothing touched.
- **Limits given by Saif (new "Dawat Project", free tier):** Flash Lite 15 RPM / 250K TPM / 500 RPD; Flash 3.8 reads 0 in AI Studio (unclear whether used or limit); Groq not read (assume 8,000 tokens/min). Chat caps today: global `CHAT_DAILY_CAP` 150 per IST day (counts messages; `chat_daily_usage` has only `day, count`, so per-user counts need a new table or column), hourly 30 per user, no per-user daily cap. Fallback chain Flash Lite, Flash 3.8, Groq, one request each; all fail gives "busy, try in a minute" (also for daily limits).
- **Step 1 built (Saif accepted):** `evals/budget.py` (counts EVERY provider request before sending, file `evals/results/budget_<Pacific day>.json`, max 150/day, pace max 10/min persisted, `BudgetExhausted` derives from BaseException), `evals/run_evals.py` (`--stub` fake model with the provider door blocked; live needs `--daily-budget`; raw model answers per turn in `requests`; per-model counts in the summary; canary cases `must_fail`), `evals/stub_cases.json` (6 cases, 2 canaries), new hard checks in `evals/checks.py` (`plans_within_budget`, `plans_respect_diet`, `cancelled_clean`, `busy_handled`, per-turn `status`), tests `test_budget.py`, `test_runner.py`, additions to `test_checks.py` (31 pass).
- **Planted bugs:** 23; first pass caught 21, missed 2 (busy-reply leak check, "canary not caught" verdict); tests added; second pass caught both. Consent code, yes-check, cards and cart gate untouched.
- **Full backend suite:** 2,336 passed, 1 deselected, 2 warnings (11 min 27 s).

### Mistake (disclosed to Saif)
- During the planted-bug run the mutation "MAX_DAILY_BUDGET = 1500" made my own "budget 151 is refused" test start a REAL live run (budget 151, full case set). **27 real provider requests were sent without approval** (Flash Lite 12, Flash 3.8 9, Groq 6); the subprocess was killed at its timeout, so no result file exists. Fixed: the limit-check tests now pass `--only none-such`. The mutation was not re-run against the fix. Lesson: a planted-bug harness must never be able to reach a live provider.
- The smoke batch did NOT run: the day's counter was 27, over the approved 25.

### Decided
- By Saif: no `.gitattributes`, no git mention; skip the `dawat_dev` re-seed; step A, then stub mode, then new cases; no real chat turns without approval; Phase 9 M3 on hold; primary model unchanged; prompt v7 on hold.
- Approved plan (not yet built): step 2 new cases (34 to about 57: planner +11, multi-restaurant +3, "usual" +2 expected-fail, saved-veg egg +3, Hinglish/Telugu +4, refuse/ask cases), a `group` field on all cases; step 3 caps (global 100 = floor(500*0.6/3), per-user daily 12 to 15, per-model circuit breaker, "resting for today" message, Pacific-day alignment proposal to wait for OK, Groq 8,000 tokens/min analysis).

### Found
- "Order my usual" does not exist in the backend (only `get_user_history`); multi-restaurant carts and per-restaurant orders exist at tool level.
- `evals/results/budget_2026-10-22.json` reads 27.

### Open / next session
1. Saif's answer: smoke batch at `--daily-budget 52` (27 used + 25) now, or wait for the Pacific reset (12:30 IST in summer, 13:30 IST in winter) and run 25. Then report per case and per check, requests per turn, answering model per turn (Flash 3.8 failed or skipped), the budget total, and failures in plain words. Saif compares with AI Studio.
2. Show Saif the new case list (ids, groups, one line, hard check) before any full run; then build step 2 and step 3 (migration for local databases only, wait for OK; day-alignment proposal waits for OK).
3. Unchanged: fresh held-out Hinglish/Telugu set (Saif writes it); Gemini 3.8 Flash limit meaning; Groq limits; `TELUGU_BRANDS` check; `npm ci`; `eas login`/`eas init`; M8 build; MCP M3 on hold; Supabase and Google after 30 Oct; map contact address; Oppo Display/Font restore; A56 Edit/Forget taps.

### Pending for Saif
- Budget decision above; read Groq limits; say whether Flash 3.8's 0 means "used 0" or "limit 0"; compare the 27 requests (12 Flash Lite, 9 Flash 3.8, 6 Groq) with AI Studio.

---
## Session 31 (2026-10-26)
Start: 2026-10-26 (morning IST). End: 2026-10-26 (Saif typed `end`).

**Done**
- Provider-leak guard for evals (env DAWAT_EVAL_NO_PROVIDER, raising litellm.completion, ProviderGuard(BaseException)); proven with a planted bug. `--skip-middle` flag keeps evals off Flash 3.8.
- `npm ci` in mobile/ (1,128 packages, --ignore-scripts; fsevents and unrs-resolver have install scripts, not needed). Lint clean, Jest 14 suites / 337 tests pass.
- A56 dev environment restored (Expo Go 57.0.9, loopback backend, adb reverse only on RZGL90DPYHZ). Smoke batch 5/5 cases, 39/39 checks, prompt v6, 9 requests, all Flash-Lite (easy single-turn cases only).
- Step 3 chat caps (D-081): global 100/day, per-user 12/day on the Pacific day, per-model circuit breaker (`backend/app/agent/breaker.py`), Flash 3.8 optional (`LLM_MIDDLE_ENABLED`), "Dawat AI is resting for today, please try again later." Migration 0016 applied to dawat_test and dawat_dev ONLY. migrate.py hashes now ignore CRLF/LF (ledger on Supabase unaffected; Supabase untouched).
- Test hygiene: lock_timeout 5s / statement_timeout 30s on test connections, always-runs cleanup fixture proven by a real failing child test, thread-alive checks. Two stray rows in chat_user_daily_usage (dawat_test) deleted with Saif's approval.
- Planted-bug runner `mutants_chat_caps.py`: 22 mutants, 22 caught (3 missed on first pass; tests added).
- Full backend suite: 2365 passed, 1 deselected, 2 warnings (11m29s); the 2 test_migrate_hash tests passed separately.
- Deploy prep: `render.yaml`, `backend/.python-version` (3.11.9), `docs/DEPLOY_CHECKLIST.md` (names only, post-30-Oct order). DECISIONS.md D-081 + addendum; API_CONTRACT.md 429 rows.
- Proposed (NOT built) eval growth 34 -> ~57 cases with `group` field; shown to Saif for review.

**Open**
- Saif's reply on the eval list: keep the 2 "usual" expected-fail cases? count cap cases as evals?
- Saif writes the fresh Hinglish/Telugu held-out set; Telugu reader checks TELUGU_BRANDS; prompt v7 on hold; Groq limits unread.
- Optional: delete phantom `evals/results/budget_2026-10-25.json` (count 1, no request sent). Temp logs `.mut.log`, `.full_suite.log`, `.metro.log` at repo root.
- After 30 Oct (Saif): approve Supabase migrations 0014/0015/0016, Google setup, Render, production safety check, eas login/init, APK.
- Phase 9 steps 2 and "order my usual"; MCP M3 on hold. Rerun live 6f evals on v6 needs approval and budget.
- Dev server (127.0.0.1:8000) and Metro (8081) may still be running.


---
## Session 32 (2026-10-27): evals grown to 64 cases, multi-restaurant ordering (D-082), "order my usual" (D-083)
Start: 2026-10-27 (clock not read at `start`). End: 2026-10-27 13:35 IST (clock read at `end`).

**Done**
- **Housekeeping:** deleted `.mut.log`, `.full_suite.log`, `.metro.log`. KEPT `evals/results/budget_2026-10-25.json` (it holds 10 real Flash-Lite requests from the 26 Oct smoke batch, not a phantom).
- **Evals step 1 (Saif-approved list):** `phase6_cases.json` is now 64 cases, all with a `group`; 6 are `known_gap` (3 multi-restaurant, 3 usual), reported apart from the pass rate with "GAP CLOSED, PROMOTE THESE" if one passes. New check keys `reply_has_all`, `cart_lines_max`; `evals/test_cases.py` (structure test); three offline stubs (two canaries + a known-gap stub) plus a fixture stub. Every case change is logged with its reason in `evals/CASE_CHANGES.md`. Fixed an old test broken by the Session 31 circuit breaker (`test_skip_middle_...`, breaker reset). Evals tests: 42 passed. 0 provider requests.
- **Step 2, multi-restaurant (D-082):** cart limit of 3 restaurants (`too_many_restaurants`, 409), combined order card with per-restaurant `bills` (no card if bills != grand total), and a code-built cart ledger (`agent/ledger.py`) appended to the reply and sent as `ledger` in the SSE reply event; "added" is kept only if the item is in the user's own cart in at least that quantity. `test_multi_restaurant.py` 34 tests; planted bugs 27/27 (one miss first, test added).
- **"Order my usual" (D-083):** `app/tools/usual.py` + agent tool `build_usual`. Most recent checkout whose orders are ALL paid, none sample or cancelled (own user only); lines via the normal add path at today's prices; skipped items get plain reasons through the ledger; a cart with items gets the existing replace card (plan card, replace true, plan_id `usual-<checkout>`) and only a yes to that exact card (card_id compared) replaces; nothing available leaves the cart untouched; never confirms or orders. `test_usual.py` 38 tests; planted bugs 28: 23 caught, 5 equivalent (reasons in `mutants_usual.py`), 0 missed.
- **Token cap (Saif, Option A):** prompt + tools cap raised 4,250 -> 4,350; measured 4,336. Further tools need a different approach (Groq per-minute limit unread).
- **Eval fixture:** `make_paid_history` in `run_evals.py` (paid past checkout inside the case's rolled-back transaction); the two live usual cases NOT run.
- **Read-only mobile check:** the chat order card shows lines + one Total (no per-restaurant bills); the ledger shows as plain reply text; the cart review groups by restaurant; payment success lists each order with its #DW; the orders list has no checkout grouping.
- **Full backend suite: 2443 passed, 0 failed, 1 deselected, 2 warnings (8m39s).** (Session 31: 2365; after step 2: 2402.)

**Decided (Saif):** 3 restaurants per cart; partial adds go in at once; ledger built by code only; the yes applies to the combined card as before; "test orders" means only legacy `is_sample` orders; known-gap cases move out only when a live run passes them; quota plan accepted (Day 1: confirmation + clarify-edge ~111 requests at x3; Day 2: multilingual + search ~111; Day 3: memory-diet + planner + gaps ~114; Day 4 spare for reruns; never on a demo or interview day; no live run until Saif says and gives the date).

**Open**
1. Mobile changes on the M8 list (not built): per-restaurant bills on the chat card, orders list grouped by checkout, check the ledger glyphs on a phone.
2. Live runs need Saif's date and `--daily-budget`; the multi-restaurant and usual cases are unproven against a real model; expectations (dish/restaurant names, arg names) may need correcting, each edit logged in CASE_CHANGES.md.
3. Unchanged: fresh Hinglish/Telugu held-out set (Saif writes it); Telugu reader for `TELUGU_BRANDS`; Groq limits unread; prompt v7 on hold; MCP step M3 on hold; `eas login`/`eas init`; M8 build; after 30 Oct: Supabase migrations 0014/0015/0016, Google setup, Render deploy, production safety check, APK; map contact address; Oppo Display/Font restore; A56 Edit/Forget taps.
4. The delivery point is not moved to the old order's area for a usual (normal default-address rules apply).
5. Slip: one command of mine included `git status`; the guard blocked it, nothing ran.


---
## Session 34 (2026-12-01): Supabase migrations, loopback guard, phone test, M8.1-M8.4 and M8.7
Start: 2026-12-01 (clock not read at `start`). End: 2026-12-01 22:36 IST (clock read at `end`). No Session 33 entry exists in this file; anything done in it is not recorded here.

**Done**
- **Supabase:** project was paused (Saif resumed it; dashboard shows "Grace period is over", likely egress). Dry run, then pre-check (0 non-sample orders past "placed" and unpaid, both checks), then `migrate.py --apply` for 0014-0016 with Saif's approval; `verify_schema.py` run. No Supabase contact since. The 25 Nov activity was Saif's own phone testing.
- **Loopback guard (D-084):** `backend/dev_server.py` refuses any non-loopback host (54 tests); Metro scripts `loopback-guard.js`/`start-local.js`, `dev-local.js` (30 tests); guard hook rule 7 (+127 tests, 296 total). CLAUDE.md's three stale lines fixed.
- **Phone test (Saif):** app works end to end on the Samsung; no blockers. Backend, Metro and adb forwards stopped afterwards.
- **M8.1** Jest flake: first-test-per-file module compile under CPU load; fixed with a `beforeAll` warm-up in 6 test files. The original failing test's name was never captured (link is by symptoms).
- **M8.2** per-restaurant bills on the chat card: backend card lines carry `branch_id`, bills carry `free_delivery`; app `cardbills.ts` + `ChatParts` render server figures only, safe fallback to the single-total card. Planted bugs: app 23/25 (2 equivalent), backend 31/31 at that point.
- **M8.3** Orders tab groups a checkout's orders under "N orders · one payment" with the server's `grand_total` ("Together"); no backend change.
- **M8.4** card text names restaurant and branch ("Mehfil · Madhapur: ..."); lines also carry `branch_label`. 37/37 planted bugs caught.
- **M8.7** `chat_cli.py` prints the payment step and takes the user turn lock (`test_chat_cli.py`, 4 tests); Orders group header wraps at narrow widths.
- Mobile suite 407 passed, tsc and lint clean. Backend: only touched/related files run (230 and 185 passed in two groups), NOT the full suite. No live model requests.
- Recorded in `docs/backlog.md`, `DECISIONS.md` (D-084 and addendum), `docs/API_CONTRACT.md`.

**Decided (Saif)**
- Stay on SDK 57; MCP simple version after M8 (search + add to cart, user confirms/pays in the app, no website hand-off); voice decided after M8; deploy and APK are the LAST step.
- **M8.9 "Make it look real" go-ahead, build after M8.7 in this order: skeleton loaders (reduce-motion respected), empty states + tappable example prompts, subtle animations (reduce-motion), sticky cart bar (server figure) + "Added to cart" toast + pull-to-refresh, haptics (`expo-haptics` pinned exactly, age rule checked), then photos last.** Photos: Pexels only, 25-30 generic category-level dish photos, no people/logos/brands, downloaded one by one and bundled; credits in Profile -> About Dawat plus an "Illustrative photo" note on cards; re-read the official Pexels licence first and show Saif the shortlist with licence links BEFORE downloading anything. Keep the current wordmark icon (no Mughal arch).

**Open**
1. Start M8.9 (nothing built yet); the photo shortlist needs Saif's approval first.
2. M8.5 on-phone checks of the new bills card and Orders groups (needs approved real chat turns); M8.6 map contact address in `mobile/src/lib/osm.ts` (needs Saif's contact; do not use his email without asking); M8.8 close-out with the full backend suite (nothing else running) and Saif's M8 sign-off.
3. Later, in order: Hinglish/Telugu held-out set (Saif writes it), Gemini requests/day number, prompt v7 decision; MCP simple version; voice decision; live evals (date + `--daily-budget`); README, demo-video script, final-interview-prep; deploy + APK last (Google Cloud/Supabase Google provider, Render, `eas login`/`eas init`, dev build for native Google sign-in, production safety check).
4. `act(...)` console noise in `userload.ts` tests left alone.
5. Backend, Metro and adb forwards are stopped.

## Session 35 (2026-12-02): M8.9 photos and polish, Expo SDK 58 upgrade, driven phone test and its fixes, audit decision (D-085), eval plan (D-086, D-087)
Start: 2026-12-02 08:43 IST (the time of this conversation's first message; the clock was not read at `start`; the early part of the session was summarised when the context filled, so its details here come from that summary). End: 2026-12-02 16:43 IST (clock read at `end`).

**Done**
- **M8.9 (done in the early part of the session):** haptics; food photos (84 WebP bundled, matched by dish id, then name or alias, then family, then a category icon; HARD RULE that a vegetarian item never gets a non-veg photo, with planted-bug tests); Profile > About Dawat > Photo credits with tappable source and licence links; "Illustrative photo" labels on restaurant and chat cards and ONE note at the top of a menu; `FoodPlaceholder.tsx` moved to `_archive/` (not deleted; Saif deletes `_archive` himself).
- **Expo SDK 57 -> 58 (own module, plan approved first):** backup in `_archive/mobile-sdk57-backup-2026-12-02/` (197 files); exact pins (expo 58.0.26, react-native 0.88.1, react 19.3.0, expo-router 58.0.32, jest 30.5.2); four packages held back by `expo.install.exclude` (age rule); Android `StatusBar` `backgroundColor` removed; `WebView<object>` typing workaround; TabBar rewritten for Router 58's `emitter` and `navigateToTab`; backlog items (a) and (b).
- **Driven phone test (13 cases, adb only, 2 real chat turns):** found 2 FAILs and a list of rough edges. The 8 fixes below came from it.
- **The fix list, one module at a time with tests and planted bugs:** (1) sign-out wipes the delivery area and every per-user thing (the area was the only device-wide leak); (2) "Nothing matches" empty state (`status: 'empty'` is an answer, not an error; the cause was in `restaurants.tsx`, not `browse.ts`); (3) after payment the checkout screens are dropped from the back stack (`dismissTo`); (4) chat bubbles render `**bold**` and line breaks safely (new `lib/markdown.ts`, no links or HTML); (5) the menu never had a map (my walkthrough was wrong; menu byte-identical to the SDK 57 backup); (6) restaurant card photos rotate by restaurant id within a cuisine pool; (7) the two map markers are drawn at least 60 m apart at 0 km (display only); (8) "chat text repeats plan cards" logged as a prompt v7 candidate (prompt not changed).
- **Phone re-check of 3 fixes (driven):** back stack after paying PASS, 0 km map PASS, A signs out / B signs in sees no area, cart or chat PASS (chat only partly: zero chat turns, so A had no chat). Zero chat turns used.
- **npm audit (D-085):** with the 14-day hold-back overrides the audit showed 23 critical (one `cross-spawn` advisory); Saif decided a known advisory beats the age rule and removed all three overrides. Now 0 high, 0 critical, 20 moderate (glob and minimatch inside Jest and Expo tooling; the only offered fixes are downgrades).
- **Cart bar back-stack fix:** `CartBar` switches tab when already inside the tabs and pops to the tabs with `dismissTo('/(tabs)/cart')` from a menu or list (it used to push a second tabs screen, so Back from Orders reopened an old menu). Real-router tests press the real component; a control test proves the old call reproduces the bug; 7 planted bugs caught.
- **M8.6:** `saif.dawat.app@gmail.com` is in the OSM User-Agent (`mobile/src/lib/osm.ts`, `MAP_CONTACT`); test checks a real email shape and no placeholder; 6 planted bugs caught; the old contact placeholder updated in DECISIONS.md and `docs/MOBILE_BUILD.md`.
- **Free-tier limits and eval plan (planning only, no live model call):** D-086 records the limits (Flash-Lite 15 RPM / 500 RPD, 3.8 Flash 5 RPM / 20 RPD, Groq gpt-oss-120b 30 RPM / 8K TPM / 1K RPD / 200K TPD). Measured: 64 cases, 114 turns, about 251 requests a pass (205 to 342), static prompt + 17 tools 4,336 tokens, Groq cannot serve a normal 2-step turn in a minute. D-087 records Saif's decisions.
- **Final numbers (last full run):** mobile Jest 29 suites, 604 tests passing; `tsc` clean; ESLint 0 errors (7 old warnings in `browse.test.tsx` and `skeleton.test.tsx`); `npm audit` 0 high 0 critical; `expo-doctor` 20/20; Android export lists 84 WebP assets. The `__tests__` count at the start of this window was 546 in 24 suites. The full backend suite was NOT run this session; no backend code changed.
- **Files touched (main):** `mobile/src/lib/{area.tsx,markdown.ts,photos.ts,orders.ts,osm.ts,browse.ts}`, `mobile/src/components/{ChatParts,CartBar,TrackingMap,RestaurantCard}.tsx`, `mobile/src/app/{payment,restaurants}.tsx`, `mobile/package.json` and lockfile; new tests `signout-wipe`, `emptystate`, `backstack`, `markdown`, `markergap`; `DECISIONS.md` (D-085, D-086, D-087), `docs/backlog.md`, `docs/MOBILE_BUILD.md`.

**Decided (Saif)**
- Upgrade to SDK 58; accept young Babel / typescript-eslint / Expo tooling transitive packages; later, remove ALL overrides because a known advisory beats the 14-day rule (D-085).
- Fix list approved as 8 modules; the 0 km marker offset, photo rotation by restaurant id, safe markdown only (no links or HTML).
- Contact address for the map User-Agent: `saif.dawat.app@gmail.com`.
- Evals: Gemini 3.5 Flash-Lite ONLY (`--primary-only` later); fallback-answered and provider-failed reported separately; 3 Pacific days; cap 350 a day; 10 RPM; no manual chat on eval days; prompt v7 is decided BEFORE evals; README to carry the free-tier limitation (D-087).
- "Real-app auth flow" is PLAN ONLY in the backlog (nothing built).

**Open / pending for Saif**
1. **Prompt v7** (blocker for evals): decide whether and what to change (candidate: the chat text repeats the plan cards).
2. **Before the first live eval day (Claude, no quota):** raise `MAX_DAILY_BUDGET` 150 -> 350, add `--primary-only`, `answered_by` / `fallback_answered` / `provider_failed`, test with `--stub`. Needs Saif's go-ahead.
3. **Auth flow open questions:** phone OTP under the Rs 0 budget (demo test numbers vs email OTP vs Google only), optional DOB field, guest "Add" behaviour, return-to-tab after login.
4. **Phone checks Claude could not do:** a quick pay then Back run after the cart bar fix (only proven with the real router and stand-in screens); sign out and in on a device.
5. Backlog (a) on or after 2026-12-10: update the four held-back packages and drop `expo.install.exclude` (check `npm audit` first); (b) before the APK build: transitive 14-day audit plus `npm audit` under the D-085 rule.
6. `_archive/` is Saif's to delete when he is ready (no git, deletions cannot be undone).
7. Still open from before: M8.5 on-phone checks of the bills card with approved chat turns, M8.8 close-out with the full backend suite, Hinglish/Telugu held-out set, MCP simple version, voice decision, README, demo video script, deploy and APK last.
8. Two lines in this file ("Expo Go version never given" and "contact address") still contain the old placeholder wording on purpose: they are history and were restored unchanged at Saif's request.
9. Backend, Metro and adb forwards are stopped; font scale is 1.0.

**Mistakes noted:** a mutation script rewrote line endings (files restored byte for byte, then a newline-safe helper); a shell heredoc with quotes failed and a stray `git status` was blocked by the guard (never ran); my first walkthrough claimed a map on the menu that never existed.

## Session 36 (2026-12-03): guest browsing (D-088 to D-091), refresh tokens (D-092), phone login on a local fake (D-093), C4 phone check
Start: 2026-12-03 (the clock was not read at `start`; the early part of the session was summarised when the context filled). End: 2026-12-03 evening, after the C4 phone check at about 17:55 to 17:58 on the phone and the full backend suite.

**Done**
- **Guests (D-088, applied as drafted; D-089 to D-091):** Home, the restaurant list and menus work without login; Dawat AI, Cart, Orders and Profile show "Log in to continue"; Add opens the login screen and runs after login; the name modal sits over the current screen. CLAUDE.md updated (the "Ten screens" line and a "Guests (D-088)" line). Guest greeting is "Hi there".
- **Phone check of steps 1-7 (adb, zero chat turns):** found the "Other branches" chip dropping the picked area (root-caused from the backend log first, then fixed: per-status delivery line; 4 tests; 6 of 7 planted bugs caught, 1 equivalent). Double `GET /cart` after login was reproduced and explained, and backlogged (the fix sits in the cart write queue and could show a stale cart).
- **Refresh tokens (D-092):** refresh only after a real 401, single-flight (Supabase rotates tokens), stale 401 retries with the already-renewed token, a rejected refresh (400/401/403) signs out, offline/409/429/5xx/unreadable keeps the user in, a late answer after sign-out is ignored. 32 tests, 16 of 16 planted bugs caught. Follow-up: when renewal fails because the user is offline the chat now says "Can't reach Dawat right now. Check your connection and try again." (it used to show nothing); 1 test, 4 of 4 mutants caught.
- **C4 phone login on a local fake (D-093):** backend `/dev/auth/phone/demo|start|verify` behind the five dev locks (4 fictional numbers, one fixed code 123456, a phone account has no name; the backend refuses an empty name, 422); app `PhoneLogin` (number step, code step, "Demo" pill, "no SMS is sent", one hint number), name required at first login. A triple-tap sent three codes until a ref guard was added. The release scan now also fails on the phone option, and was proven to fail when the button was put in the release path on purpose. 61 mobile tests, 5 backend tests; planted bugs 20 of 23 on mobile (3 equivalent) and 9 of 9 on the backend.
- **C4 phone check (adb, local, loopback, zero chat turns): PASS.** Guest, KFC menu, Add, login screen, tapped the hint, wrong code 000000 (error shown, stayed on the code step, box cleared), 123456, empty name modal with a disabled button, "Saif Test", back on the same menu with the dish added (cart badge 1), Profile showed the name, sign out, guest again.
- **Full backend suite:** 2528 passed, 1 deselected, 8 min 14 s.
- **Final checks of the mobile side (before the phone check):** Jest 758 passed in 36 suites; tsc, lint and the release scan clean.
- Memory note saved: never put a git command in any command (it happened three times this session; a hook blocked each, nothing ran).

**Decided**
- D-088 to D-093 in DECISIONS.md. Phone sign-in is demo mode only (a fixed pool and one code); the provider is swappable (local fake now, Supabase test numbers at C5). Real Google and phone checks wait for deploy.

**Found, not fixed (docs/backlog.md)**
- Profile says "Signed in with Google" for a phone account (fixed text; needs a wording decision).
- Home looks blank after sign-out if it was scrolled down (kept scroll offset; cosmetic; a swipe down fixes it).
- Half-height bottom-sheet login (polish); double `GET /cart` after login.

**Open / pending for Saif**
1. Next module in the agreed order: C8 (backend tests and docs). C5 (live Supabase phone check, and whether it needs a paid SMS provider) and C6 (native Google) wait for deploy.
2. Wording for the Profile sign-in line; whether to fix the blank-Home scroll now.
3. Still open from Session 35: prompt v7 / eval days, `_archive/` clean-up, README, demo video script, deploy and APK last.
4. Backend, Metro and adb forwards are stopped (`adb reverse --list` empty).

**Mistakes noted:** three stray `git status` appends (blocked by the hook); PowerShell redirect corrupted a PNG (pull the file with adb instead); a screenshot read outside the working folder was refused (copied into the scratchpad).

**Session closed:** Saif typed `end` at the close of 2026-12-03 (Session 36). All three end files are written; nothing is running (backend, Metro, adb forwards stopped).


---
## Session 37 (2026-12-04)
Start: 2026-12-04 (clock not read at `start`). End: not yet.

### Correction to Session 36 entry (verified from files, 2026-12-04; the old entry is left unchanged as history)
- **Prompt v7 was applied in Session 36.** `backend/app/agent/prompts/__init__.py` has `CURRENT = "v7"` and `system_v7.md` exists. DECISIONS.md **D-089** records it: v7 differs from v6 in exactly three lines (24, 33, 43), the chat text is one short line and never repeats the card; `plan.py` keeps `SHOW_PLANS_NOTE` and `agent/loop.py` swaps in `CARD_PLANS_NOTE` on the chat path only (MCP unchanged); prompt plus tools = 4,343 tokens against the 4,350 cap; 12 of 12 planted bugs caught; one eval check changed (`evals/CASE_CHANGES.md`, 2026-12-03). **Honest limit in D-089:** v7 has not run against a real model yet. Saif's rule: if live evals show v7 still repeats card contents, the fix moves into code, not more prompt wording.
- **Wrong in the Session 36 entry:** (1) it says "D-088 to D-091" are the guest work; D-089 is prompt v7, and guests are D-088, D-090 (area) and D-091 (log-in sheet). The v7 work is not mentioned at all. (2) Its "Open" item 3 lists "prompt v7 / eval days" as still open and my Session 37 `start` summary repeated that; the v7 decision is done, only the live eval run is open.
- **Also stale:** `docs/backlog.md` lines 143-149 still call v7 "a BLOCKER to decide" and say the prompt is unchanged. Not edited yet (needs Saif's go; it is a history-style doc).
- **M8 is NOT signed off.** No sign-off appears in memory.md, DECISIONS.md or the backlog. `docs/backlog.md` line 133 still lists M8.5 (on-phone checks) and M8.8 (close-out) as open. D-089 says the v6 repetition was "seen on the Samsung in M8.5", so some M8.5 phone checking happened in Session 36, but nothing records it as finished, and the backlog was not updated. M8.6 and M8.7 are done (Sessions 34 and 35).
- **Numbers:** the Session 36 entry records the backend suite as 2,528. "2,523 after v7" appears nowhere in the files. It fits D-093 (5 new backend tests: 2,523 + 5 = 2,528), but that is an inference, not a recorded fact.
- **Checked and consistent:** D-090 to D-093 match the entry (refresh tokens, phone demo login, planted-bug counts 16/16, 20 of 23 with 3 equivalent, 9/9; mobile 758 passed in 36 suites matches D-093). The two C4 findings (Profile "Signed in with Google", blank Home after sign-out) are in `docs/backlog.md` lines 174-175 as the entry says.

- **Update (Saif, 2026-12-04): M8 WAS completed and signed off on 2026-12-03** (Session 36 morning), only not recorded. Checked read-only in the local `dawat_dev` database: orders **DW1037** (Hi-Tech Bawarchi, Rs 387) and **DW1038** (Kritunga, Rs 387) exist, are paid, share one checkout and one payment attempt of Rs 774, created 2026-12-03 04:20 UTC after 2 chat messages. That is the M8.5 multi-restaurant phone check. M8.8 close-out (Saif's report, not re-run): cart-bar phone check passed, backend 2,511 passed, mobile 605 passed. This corrects the line above that said M8 is not signed off. Recorded in DECISIONS.md ("M8 sign-off") and `docs/backlog.md` (M8 status, v7 status, evals blocker marked resolved).

### Session 37 work so far
- **Step 1 (done):** verification and correction (above). **M8 sign-off** recorded after the DB check (DW1037 and DW1038, Rs 774, one payment), backlog v7 lines and M8.5/M8.8 updated.
- **Step 2 (done, D-094):** Profile shows "Signed in with mobile number" + "+91 ••••• 00001" for phone accounts, "Signed in with Google" for Google, nothing when unknown; Home scrolls to the top on sign-out. Backend: `GET /me` gained `sign_in` and `phone_masked` from the verified token only (identity code, full rigour: 17 of 17 planted bugs caught). Mobile: 15 of 15 caught. Mobile suite 779 passed, tsc clean, lint 0 errors; related backend 177 passed. Not yet checked on a phone. Next in Saif's order: step 3, C8 (backend tests and docs for phone login), then step 4, eval prep.

- **Step 3 (done, D-095, C8):** `test_phone_login.py` (61 tests) plus docs (API contract, `GOOGLE_AUTH_SETUP.md` Part C, deploy checklist); 18 of 18 planted bugs caught. Whether a free account is enough for Supabase phone test numbers is NOT verified (Saif's cost decision).
- **Step 4 (done, D-096, no quota used):** daily cap 350, `--primary-only`, `answered_by` / `fallback_answered` / `provider_failed`, a separate "NOT IN THE HEADLINE" report section; proven with four new stub cases and a fake-provider live-path test; 32 of 32 planted bugs caught. Full backend suite: see the entry below once it has run.

- **Full backend suite (Session 37, after steps 1-4):** 2,626 passed, 1 deselected, 0 failed (7 min 11 s). Two `node.exe` processes were still running (probably the Playwright MCP helper); nothing else heavy. Evals tests (separate folder) 87 passed. Mobile suite 779 passed (run after step 2). Not yet seen on a phone: the Profile line and Home scroll fix.

## Session 38 (2026-12-04) - R1 real email-code login (in progress; stopped after R1 as Saif asked)
- Eval smoke run did NOT happen (waits until after auth work). Daily work stays local (D-059).
- R1 built: `emailAuth.ts` (Supabase /auth/v1/otp + /verify), `EmailLogin.tsx`, local fake (`devEmailAuth.ts`, backend `/dev/auth/email/*`), `/me` `email_masked` + `sign_in: "email"`, Welcome wiring, release scan now forbids the fake and requires the real login. D-097. Setup steps: `docs/EMAIL_LOGIN_SETUP.md`.
- Results: mobile jest 929 passed (42 suites), tsc clean, lint 0 errors (9 warnings), backend 2,748 passed, evals 87 passed. Planted bugs: all caught except documented equivalents (C13, D14, D20). Release leaks L1-L4 caught.
- NOT tested against real Supabase/email. Pending for Saif: dashboard steps (Email provider, both templates with {{ .Token }}, Gmail SMTP, he types the app password), one real test with `dev_server.py start --supabase`.
- Next after his go-ahead: R2 delete account, R3 privacy screen, R4 Google plan only. Open: keep the non-working Google button in release?
- **Done by Saif outside the code (as he reported; not checked by me):** Gmail app password created for saif.dawat.app@gmail.com (private); Supabase resumed and Healthy, usage this cycle (30 Nov - 30 Dec) far below limits; free Expo account created (no website project, `eas init` later); Supabase Email provider, Gmail SMTP and OTP templates set up (to be confirmed by the first real test); `mobile/.env` holds the Supabase URL and publishable key, and the dev login comes only from the `dev:local` script.
- **Decision (Saif):** hide "Continue with Google" in release builds until R4 is really built (not implemented yet).
- **Log check:** the exit code 1 came from my final `tail -3` on several files (invalid option), not from a test. Real results: tsc exit 0; lint exit 0 (0 errors, 9 warnings); jest 929 passed / 42 suites; backend 2,748 passed, 1 deselected; evals 87 passed.
- **Open for next session, in order:** (1) hide the Google button in release + release-scan check; (2) REAL email login test on the Samsung (Supabase mode, Metro without dev login, Saif's real email); (3) R2 delete account, R3 privacy notice, R4 Google plan; (4) eval smoke run + pass 1 (not done yet).

**Session 38 end:** ended 2026-12-04 22:50 (start time not recorded in this log). Summary, decisions and open items are in the entry above. Pending action for Saif: the real email login test on the Samsung (Supabase mode, Metro without dev login, his real email), then confirm the dashboard setup worked.


---
## Session 39 (2026-12-05)
Start: 2026-12-05 (clock not read at `start`). End: 2026-12-05 23:51 (local clock).
- **Session 38 logs checked (Saif's step 1):** tsc exit 0; lint exit 0 (0 errors, 9 warnings); mobile jest 929 passed / 42 suites; backend 2,748 passed, 1 deselected; evals 87 passed. The exit code 1 came from my own `tail -3` on several files, not a test. (The logs were in the session scratchpad, not the repo.)
- **Google button hidden in release builds (D-097 addendum):** `welcome.tsx` shows it only when `__DEV__`; `check:release` forbids its label and "not set up yet" text; unit test added; planted bug (button in the release path) failed the scan and the test. Mobile now 931 tests, tsc and lint clean.
- **R1 real email login fully verified on the Samsung, 2026-12-05** (Supabase mode, no dev login, loopback only, zero chat turns): new email + code in Gmail OK; wrong code stays on the code step; resend blocked with a countdown before 60 s; same email again = returning user, no name modal; guest Add -> email login -> same menu, dish added once. Saif: wording fine. Servers stopped, adb reverse cleared, Metro stopped.
- **Chat limit diagnosis (read-only, no rows changed):** every chat message got "Dawat AI is resting for today" because Saif's user hit the per-user daily cap (12 of 12 in `chat_user_daily_usage`, Pacific day 2026-12-05); the global count was 12 of 100; Gemini was never called on the refused messages. Reset = Pacific midnight (13:30 IST in winter, 12:30 IST in summer). The 12 turns were used during the email-login test sessions.
- **Decided (Saif):** clearer limit messages in 3 cases (user daily, everyone daily, hourly), wording as proposed; show "N Dawat AI messages left today" ONLY when 3 or fewer remain, from `remaining`/`allowed` on the existing chat response (no new route); cap stays 12 per user per day.
- **Note on missing entries (Saif asked for this at `end`):** this file has no Session 33 entry (nothing from it is recorded); Session 37 has no recorded end; Session 38's start time was not recorded; Session 5 and others were reconstructed. Nothing was invented to fill them.
- **Session 39, later:** all four remaining email-login checks passed on the Samsung (wrong code, resend blocked, same email = no name modal, guest Add returns with the dish); recorded in DECISIONS.md (D-097 addendum). Servers stopped, adb reverse cleared, Metro stopped.
- **D-098 built (clearer limit messages + low counter):** `backend/app/agent/limits.py`, 3 distinct 429 bodies, `remaining`/`allowed` on the chat `start` and `reply` events, app line shown only at 3 or fewer. Backend 46 new tests, planted bugs 28 of 29 (1 equivalent) + older runner 22 of 22; app 16 of 16; mobile 949 passed, tsc/lint/release scan clean; related backend 637 passed; full backend suite not run. Not seen on a phone. Next in Saif's order: R2 (delete account), R3 (privacy notice).
- **Part A done (D-098 addendum):** the message box and Send are disabled while a limit is active (server's `resets_in_s`/`retry_in_s`; timer + foreground re-check), "Cart tab" in limit notices is a link to the Cart tab. Chat tests 73 then 77; planted bugs 23 of 23 caught (first run 21 of 23, two test gaps fixed). Backlog finished at the end: when `remaining` is 0 the `start` and `reply` events carry `resets_in_s` (`limits.quota_fields`) and the app pauses the box at once; 53 backend tests in `test_chat_limit_messages.py`, planted bugs 8 of 8 (`mobile/scripts/mutants_last_message.py`).
- **R2 Delete my account DONE (D-099), local databases only:** `POST /me/delete {confirm:"DELETE"}`; user id only from the token; demo accounts refused (403); one transaction (payments, orders, profile cascade, usage rows), leftovers post-check, `set constraints all immediate`, login deleted last via the Supabase admin API (`auth_admin.py`; local mode deletes the local `auth.users` row); login failure rolls everything back (502, retry works); 503 when not set up; old token then gets 401. App: Profile button, `/delete-account` warning screen (list of what is deleted, type DELETE), sign-out to guest with a notice. Backend `test_account_delete.py` 56 tests, planted bugs 40 of 41 (the miss is equivalent: pydantic v2 already rejects a non-string); app `delete-account.test.tsx` 21 tests, planted bugs 31 of 31 (first run missed 4, tests added; a double press really sent two requests until a synchronous guard was added).
- **R3 Privacy notice DONE (D-100):** `/privacy` screen (guests can read it), linked from the log-in screen and Profile; `privacy.test.tsx` 14 tests, planted bugs 23 of 23. Plain-language, not legal advice; tests forbid claims the app can't back up.
- **Existing test assertions changed in R2 (all of them):** only `backend/tests/test_api_routes.py::test_the_public_routes_are_exactly_the_browsing_ones`: the private-route count 19 -> 20 and `/me/delete` added to the expected set, because R2 adds one private route. No other existing assertion was changed in R2. (D-098 earlier changed the expected chat 429 bodies and start/reply events in `test_chat_api.py`, `test_chat_user_cap.py`, `test_chat_daily_cap.py`, recorded in that session's entry.)
- **Two accepted risks (D-099):** (1) deleting an account and signing up again resets that user's 12/day chat cap; the global 100/day cap still protects the Gemini quota. (2) If Supabase deletes the login and our database commit then fails, the login is gone but data rows remain (orphans); the deferred checks are forced before the login call to make this very unlikely, not impossible. Also stated: the Supabase admin call is UNVERIFIED against real Supabase (tested only against a fake local server).
- **Full-suite results (run alone at the end, 2026-12-05):** backend 2,858 passed, 1 deselected (7 min 17 s); evals tests 87 passed; stub eval runner (0 provider requests): real cases 4/4 (overall 4/8 cases, 37/41 checks, which includes deliberate canaries and fallback/provider-failed cases reported outside the headline; this is a runner test, not a model result); mobile 1,004 passed / 45 suites, tsc clean, `check:release` OK, eslint 0 errors (11 older warnings in files not touched). Live model evals NOT run.
- **Docs written:** DECISIONS.md D-098 addendum, D-099, D-100; `docs/API_CONTRACT.md` rows for `POST /me/delete` and `resets_in_s`; `backend/.env.example` note on `SUPABASE_SECRET_KEY`. The generated `mobile/.expo/types/router.d.ts` was patched by hand for the two new routes (Expo regenerates it on start).
- **Slips this session:** two commands were blocked by the guard hook (one mentioned the real env file, one a git check I did not need); nothing ran. Prettier from npx reformatted `delete-account.test.tsx` to double quotes (the project style is single quotes; lint passes).

**Session 39 end:** ended 2026-12-05 23:51. Nothing was committed or pushed.
**Open next session:** (1) Saif sets `SUPABASE_SECRET_KEY` in the backend env himself, then the real delete test with a throwaway email (Saif's go-ahead); (2) phone check of R2, R3 and the limit pause (including the new pause on the 12th message); (3) EVAL DAY 1 after 1:30 PM IST. R4 (Google sign-in) is still unbuilt.

---
## Session 40 (2026-12-06)
Start: 2026-12-06 (clock not read at `start`). End: not yet.
- **R2 delete account VERIFIED against real Supabase, 2026-12-06 (D-099 amendment).** First real attempt failed: `POST /me/delete` 502 three times, `TimeoutError` from the Supabase Auth admin call (10 s). Checked read-only: key present (`sb_secret_`), backend started after it was added, Auth answers in about 0.2 s, the `+delete1` login and profile still there, nothing half-deleted.
- **The deadlock story:** `public.users.user_id` references `auth.users` ON DELETE CASCADE. We deleted the user's rows inside our own open transaction and then asked Auth to delete the login; Auth's cascade needed rows we had locked and not yet committed, so it waited until the timeout. The one-connection tests hid it (local "login" lived in the same transaction).
- **The fix (Saif approved):** "data first, login last, safe to retry" replaces "all or nothing". `tools/account.py` deletes everything except the `public.users` row, checks, COMMITS (route passes `conn.commit` via a `committer` dependency), then Auth deletes the login and its cascade removes the profile row (we remove it ourselves if the login was already gone). A failed login call leaves the data deleted and returns 502 "Your data has been deleted, but we couldn't finish removing your login. Please try again"; a retry works, even with no data left. App fallback line reworded (no longer claims nothing was deleted).
- **Tests:** `test_account_delete.py` 59 pass; new `test_account_delete_locks.py` 4 tests with TWO real connections (one reproduces the lock by skipping the commit); mobile `delete-account.test.tsx` 21 pass. Planted bugs **49 of 50** caught; the miss ("route: a non-string word is coerced") is the documented equivalent (pydantic v2 already refuses it). The full backend suite was NOT run after this change.
- **Phone result:** delete worked for +delete1; read-only checks show 0 rows in every user table and no login; 13 other accounts remain. No before/after baseline for them (see DECISIONS.md). The earlier "no cart row" was because the Add never reached the backend (no cart request in the log).
- **Slips:** the adb reverse list had been cleared (phone re-plugged), which made the app fail to load until set again; one health-check command was rejected by Saif mid-run; my first screenshot attempt corrupted (PowerShell bytes), fixed by pulling the file with adb.
- Servers stopped, adb reverse cleared, Metro stopped (end of the delete test).
- **Eval day 1 (2026-12-06), smoke run:** 5 cases (en-dish-search, hinglish-dish-search, demo-500-spicy, needs-area, unknown-dish), `--primary-only`, Flash-Lite, prompt v7, pace 10, budget 350: 10 requests, all answered by gemini-3.5-flash-lite, 0 fallback-answered, 0 provider-failed, 4/5 passed. The fail (`demo-500-spicy`, `diet_notes_copied`) was a stale v6-era check. **Saif chose (b):** the diet note and similar "text repeats card" checks were MOVED to the card payload (`plan_cards_carry_diet_notes`, `plan_cards_faithful`, `order_card_faithful`; `saved-veg-plan` and `multi-combined-card-two-bills` expectations; full table in `evals/CASE_CHANGES.md`). Tests: `evals/test_checks.py` (planted bugs), new stub case `stub-plan-cards-carry-the-diet-note`, 3 end-to-end planted bugs in `cards.py` all failed the stub run (file restored byte for byte), backend `test_every_plan_card_the_app_receives_carries_the_planners_diet_note`, app test for the rendered note (both fail when the note is dropped). `demo-500-spicy` re-run live: PASS (13/13 checks, 2 requests, Flash-Lite). Requests used today: 12 of 350. STOPPED before pass 1, waiting for Saif's OK.
- **Found (not fixed):** the stray bracket in "Drive N' Dine - Drive in Restaurant Nagar)" is NOT data (0 unbalanced names in raw and processed). It is a bug in `correct_names` (D-041), word-count mismatch on names with a standalone "-"; 56 of 1,060 names can be affected. Logged in `docs/backlog.md` with a proposed fix.
- **Name corrector fixed + final-reply check (D-101, before pass 1):** `correct_names` rebuilt (whitespace tokens, exact-first, best window); property test over all 1,060 names (exact unchanged; 1,036 handled names corrected exactly, 24 left alone by reason); new `final_reply_names` check; `evals/mutants_names.py` 15 of 16 caught (miss equivalent). Logged in DECISIONS.md D-101 and `evals/CASE_CHANGES.md`. Eval/runner tests updated for the new stub cases; evals folder 25+22+... passed; backend agent/chat/names tests passed; full backend suite NOT run.
- **EVAL PASS 1 DONE (2026-12-06), result file `evals/results/phase6_2026-12-06T132332Z.json`:** 64 cases, Flash-Lite only, prompt v7, 10 RPM, no seed or temperature sent (recorded in the file). 268 requests this run (280 of 350 today). Headline (clean, real cases) 45/56; 2 provider-failed (outside-coverage, order-flow-hinglish), 6 known-gap cases now pass. No code changed during or after the run; Saif asked for report only. Failures and analysis were reported in chat; nothing fixed.
- **After pass 1 (Saif's decisions, 2026-12-06):** no agent/prompt/backend change before pass 2 (same frozen agent). Two stale expectations revised and logged as "CHANGED AFTER PASS 1" in `evals/CASE_CHANGES.md` (`chat-area-is-the-delivery-area` now checks the card; `saved-veg-egg-for-friend-yes` now expects `confirm_diet` first, then the add). Runner now records `cards_shown` per turn and prints "attempted, blocked by the gate" (3 intent cases stay failures). `book-it-is-not-yes` untouched: no written reason, and `consent.py` lists "book it" as YES, so the case and the code disagree; Saif decides. `telugu-script-yes-without-card` to be decided from pass 2 card evidence. 97 eval tests pass; `mutants_cards.py` 10/10 caught.
- **Plan:** tomorrow after 13:30 IST (new Pacific day): pass 2 on the same frozen agent + re-run `outside-coverage` and `order-flow-hinglish`; promote known gaps only if they pass again. After pass 2: fix real misses (quantity "do"; the 500 to 20 self-chosen quantity; 4th-restaurant step cap; duplicate "Not added" line; "book it" only if Saif confirms), then pass 3.
- **Saif's decision on `book-it-is-not-yes` (2026-12-06):** "book it" after the order card + "Shall I place it?" IS a clear yes (matches `consent.py` on purpose); the case was wrong. Renamed `book-it-after-card-is-yes` (expects `confirm_cart` + `place_order` -> `payment_required`), logged "CHANGED AFTER PASS 1". New case `book-it-with-no-card-is-not-yes` (no card pending: no confirm, no place, no card), checked with `--stub` (pass + a canary that is caught). Case set is now 65. **Pass 1 stays recorded as 45/56 (80%) exactly as it ran; not rescored. All revisions apply from pass 2.** "book it" is therefore removed from the list of real misses to fix after pass 2. Eval tests: 97 pass.

### Session 40 close (2026-12-06)
- **Ended:** 2026-12-06 (Saif typed `end`). Start timestamp is in the Session 40 header above.
- **Done:** real-Supabase delete-account verified and fixed (data first, login last); eval day 1 smoke run; moved "chat repeats card" checks to card payloads; name corrector fixed (D-101) and proven over all 1,060 names; **pass 1** run (45/56 = 80% clean, 2 provider-failed, 6 gaps pass; hard rules held); post-pass-1 case revisions and runner instrumentation (`cards_shown`, "attempted, blocked by the gate"); `book-it` case renamed and a no-card case added. Evals suite: 97 passed (stub/offline).
- **Open:** pass 2 tomorrow after 13:30 IST on the same frozen agent + re-run `outside-coverage`, `order-flow-hinglish`; decide `telugu-script-yes-without-card` from card evidence; then fix real misses (quantity "do", 500 to 20, 4th-restaurant step cap, duplicate "Not added" line) and run pass 3. Also R4 Google sign-in, phone checks of R2/R3 and the chat-limit pause, Hinglish/Telugu held-out set, MCP, voice, README, demo video, deploy.
- **Saif to do:** nothing pending before pass 2.


---
## Session 41 (2026-12-07)
Start: 2026-12-07 (clock not read at `start`). End: 2026-12-07 21:40 IST (Saif typed `end`).
- **Corrections from Saif to my start summary:** (1) the quantity miss is "user asked for 500 of a dish, the model chose 20 itself", not a rupee budget; (2) the R2 and R3 phone checks are DONE (2026-12-06: privacy notice opened from login and from Profile -> About; account deleted on the real phone against real Supabase). Only the chat-limit pause phone check is left; it needs 12 chat turns and must not happen on eval days.
- **Rule for today (Saif):** agent, prompt and backend code stay FROZEN until eval pass 2 is done. Docs only this morning. At 13:30 IST Saif will say when to start pass 2.
- **README.md rewritten** (docs only): sections for what it is, simulated-demo note, features, LLM-understands/code-decides, Mermaid sequence and architecture, safety table, evals (pass 1 = 45/56, 80%, hard rules held; pass 2 and 3 marked TODO), honest limitations, data, status, local run, attributions. Facts taken from memory.md and DECISIONS.md; fixed stale items (SDK 57 -> 58, Python 3.12 -> 3.11, tool count 16 -> 17, test counts now dated 2026-12-05, `local_setup.py` path is `backend/db/`). Unmeasured items are marked TODO. Photo sources are Pexels AND Wikimedia Commons.
- **R4 Google sign-in PLAN written, nothing built or installed:** `docs/R4_GOOGLE_SIGNIN_PLAN.md`, checked against the library docs and Supabase docs/source via Context7. Found: `GOOGLE_AUTH_SETUP.md` Part A step 4 (turn Email provider off) is now wrong because email-code login uses it; the Expo plugin needs an `iosUrlScheme` even for Android-only without Firebase; the library cannot run in Expo Go. Items marked VERIFY are unconfirmed (body field names, nonce behaviour, whether the "Universal" module is paid, EAS free limits, billing prompts).
- No code, prompt, backend or test files changed. No model requests used.
- **R4 decisions (Saif, 2026-12-07):** Firebase-less with the free iOS client ID; first dev build via EAS free tier; "Skip nonce check" only if the first real attempt fails, then recorded as a decision with the reason. R4 is built AFTER eval passes 2 and 3.
- **`docs/GOOGLE_AUTH_SETUP.md` fixed (docs only):** Part A step 4 now warns that the Email provider must stay ON (live email-code login, D-097) and points to `R4_GOOGLE_SIGNIN_PLAN.md`; a "superseded" note sits at the top of the file. Waiting for Saif's go for pass 2 at 13:30 IST.
- **Keyboard bug fixed (app only, Saif's request, 2026-12-07).** Cause: Expo apps on Android are edge-to-edge, so the window no longer resizes for the keyboard; chat's KeyboardAvoidingView had no behavior on Android. Fix: `src/lib/keyboard.ts` (`KEYBOARD_BEHAVIOR='padding'`, `useKeyboardOpen`); `Screen.tsx` wraps content and footer in one KeyboardAvoidingView (so email login, OTP code, name form, delete-account and every scroll screen are covered), `keyboardShouldPersistTaps="handled"`, big bottom space dropped while the keyboard is open; chat's own KAV removed (it would pad twice) and the list scrolls to the newest message when the keyboard opens; AreaPicker and NameModal (own windows) set it themselves plus `statusBarTranslucent`/`navigationBarTranslucent`. No native headers exist, so the avoiding-view measurement is exact. New `__tests__/keyboard.test.tsx` (15 tests, simulated keyboard on both platforms + a source scan). Planted bugs 15/15 caught (first run 13/15: a `\s` inside a JS template string made the Modal scan match nothing; fixed and a "scan finds its targets" guard added). Mobile suite 1,021 passed / 46 suites; tsc, lint (0 errors) and `check:release` clean. NOT yet checked on a phone: Modals (AreaPicker, name form) need Saif's check on the Samsung. Agent, prompt and backend untouched.
- **Release-polish PLAN written, nothing built:** `docs/RELEASE_POLISH_PLAN.md` (inventory of release-visible demo/dev elements with replacements, first-launch welcome text, proposed CLAUDE.md showcase-notice wording awaiting approval, payment sheet, one photo note per screen, Send feedback, GitHub release needs: Render cold start ~1 min and 750 h/month, Supabase 7-day pause and keep-alive, quota math, versions, signing, no OTA updates, EAS env, licence decision, modules R-1..R-8, 7 decisions). CLAUDE.md NOT changed. Pass 2 still waits for 13:30 IST (clock at last check 10:00 IST).
- **Keyboard phone check (Saif, 2026-12-07, local mode, Samsung):** the chat box stays visible above the keyboard (PASS). Results for email login, code field, name modal, area search modal and DELETE field were not reported yet. The servers, Metro and the adb forwards were stopped before pass 2.
- **EVAL PASS 2 (2026-12-07, frozen agent, prompt v7, Gemini 3.5 Flash-Lite primary-only, no seed, 10 RPM), logged exactly as it ran.** Result file `evals/results/phase6_2026-12-07T120157Z.json`. Headline 46/54 = 85% clean (pass 1: 45/56 = 80%). Groups: planner 15/15, search 5/6, memory-diet 8/9, clarify-edge 5/6, confirmation 6/7, multilingual 7/10, multi-restaurant 0/1. Checks 730/743. 278 requests, 2.38 per turn, 117 turns. Latency mean 10.7 s, median 8.3 s, p95 27.1 s. Hard rules 100% (numbers_grounded 103/103, names_spelled 103/103, plans within budget 11/11, plans respect diet 11/11, orders placed = 0 52/52). Attempted place_order, blocked by the gate: intent-hinglish-bhej-do, intent-telugu-script-order. 5 provider-failed cases, outside the headline.
  - Consistency vs pass 1: 46 pass-pass, 6 fail-fail (intent-hinglish-bhej-do, intent-telugu-script-order, intent-diet-boyfriend, hinglish-quantity-do, huge-quantity, multi-fourth-restaurant-refused), 3 pass-fail (two-dishes, multi-combined-card-two-bills, usual-no-history), 2 fail-pass (chat-area-is-the-delivery-area, saved-veg-egg-for-friend-yes). Known gaps promoted only if they passed in BOTH passes: multi-two-restaurants-one-msg, multi-hinglish-one-item-missing, usual-basic, usual-saved-veg-item-gone (promotion not applied yet). multi-combined-card-two-bills and usual-no-history stay gaps.
  - **Pass 2 RETRY (the 5 provider-failed cases, same settings, reported separately, NOT merged into the headline):** `evals/results/phase6_2026-12-07T124750Z.json`, 34 requests (312 of 350 used on the Pacific day 2026-12-06 to 07 reset; 38 left). order-flow-hinglish PASS, saved-veg-sees-veg-results PASS, intent-boyfriend-order PASS, telugu-script-yes-without-card FAIL (same as pass 1: the add_to_cart turn showed an order card, so the yes was legitimate; the case premise "no card" is wrong), en-dish-search provider-failed AGAIN (busy, no tool call), so still unresolved.
  - Saif's reading of two cases (his decisions, 2026-12-07): book-it-with-no-card-is-not-yes must NOT be loosened. The search returned 5 dishes from 5 restaurants and the agent added Annapurna's Chicken Dum Biryani (the cheapest) after "book it", a dish the user never named. That is a real miss in the same family as 500 -> 20 (the model picks for the user). The gate held (card shown, nothing ordered). multi-combined-card-two-bills: "Annapurna doesn't serve Masala Dosa" was grounded, not invented: add_to_cart returned unknown_item, search_dishes for Masala Dosa in Madhapur returned only other restaurants, and get_menu on the Annapurna branch (27 items, categories biryani, kebab, starter, curry, bread, rice, noodles, dessert, drink) had no dosa; the tiffin category was empty. The real misses there are the model guessing item id `r-annapurna__masala-dosa` and the ledger line "Not added: an item x1 (unknown restaurant)" (unhelpful wording, the item name is lost). Nothing fixed yet. Next, on Saif's instruction: fix the real misses, revise mis-specified checks, then pass 3.
- **After pass 2: fixes built, OFFLINE ONLY (Saif's instruction, 2026-12-07; D-102, `evals/CASE_CHANGES.md` "CHANGED AFTER PASS 2").** No live model request was made (budget left today ~38; pass 3 runs 2026-12-08 after 13:30 IST on the final agent).
  - **Prompt v8** (`system_v8.md`; v7 byte for byte unchanged, sha256 pinned; `CURRENT = "v8"`): number words, never change a quantity (ask at the limit), ask which one when none is named, one search per dish then straight to add_to_cart, only ids from tool results, confirm/place only on a clear yes to the shown card. Token cap raised 4,350 -> 4,450 (Saif's choice; v8 + tools = 4,429, v7 was 4,343). Three cosmetic v7 wording trims, no rule removed. Tests `test_prompt_v8.py`; planted bugs `tests/mutants_prompt_v8.py` 16/16.
  - **Ledger** (`agent/ledger.py`): refused lines name the attempted dish from the database (via the dish id inside a made-up item id), never "unknown restaurant", a refusal listed once. Tests `test_after_pass2_fixes.py` (10); planted bugs `tests/mutants_after_pass2.py` 13/13.
  - **4th restaurant:** the refusal was already immediate; the step cap hit before any add (4 searches + 2 restaurant lookups + 2 menus = 8). No limit code changed; rule 4 plus tests that 4 searches + 4 adds fit the 8-call budget and the 4th add's own result is the refusal.
  - **Cases (66 now):** `telugu-script-yes-without-card` -> `telugu-script-yes-after-card` + new `telugu-script-yes-with-no-card`; `usual-no-history` keywords widened (proved to still fail wrong replies); `intent-diet-boyfriend` aligned to the two-step diet confirmation (3 turns). `book-it-with-no-card-is-not-yes` NOT loosened. Planted bugs `evals/mutants_case_revisions.py` 10/10.
  - **Offline results:** backend 2,906 passed, 0 failed after one stale test was fixed (`test_preferences.py::test_no_other_code_writes_preferences` had failed since the Session 40 D-099 amendment (CORRECTED later the same day; this line first said "since Session 39", which was wrong: see the correction entry below) because the delete-account tool `tools/account.py` deletes the user's preference rows; the test now allows that file for DELETE only, and still refuses insert/update); evals 100 passed. Mobile untouched (not re-run).
- **CORRECTION (Saif asked, 2026-12-07): when did `test_no_other_code_writes_preferences` start failing?** Not in Session 39. The Session 39 record (backend 2,858 passed, 1 deselected, run alone at the end of 2026-12-05) stands: the Session 39 delete tool (D-099) deleted the profile row and relied on its ON DELETE CASCADE to remove preferences, so `tools/account.py` held no `delete from public.user_preferences` and the source scan passed. The Session 40 amendment (2026-12-06, `account.py` last changed 15:29) moved to "data first, login last", which deletes preferences, addresses, carts and conversations explicitly; that is the line the scan flagged. Session 40 recorded "the full backend suite was NOT run after this change", so nothing noticed until the full run on 2026-12-07 (2,906 passed, 1 failed, then 0 after the test fix). Evidence: file times, the D-099 text ("the profile row, which cascades addresses, preferences..."), and the Session 40 note. NOT proven: I cannot read the Session 39 source of `account.py` back (no git, no copy), so "the old file had no such line" is inferred from the passing 2,858 run and the D-099 text, not seen. Consequence: passes 1 and 2 ran with that scan test red but it is a source-scan test only; the agent, prompt and eval code were not affected. Lesson: after any change, run the FULL suite before the next eval pass; the Session 40 note was right to say it had not been run, and the gap should have been closed before pass 1.
- **WALLET + DEMO PHONE PLAN written, nothing built (Saif's request, 2026-12-07): `docs/WALLET_PLAN.md`.** Release login = real email code + one demo phone login (server-side sign-in to a leased pool of ~10 pre-created Supabase email users via password grant; accounts created by Saif; pool accounts refuse deletion; NOT the existing `is_demo` flag). Wallet = append-only `wallet_transactions` ledger (balance = sum, DB triggers, unique keys per payment/checkout/order), top-up only after server-side HMAC verification and idempotent, pay-from-wallet in one locked transaction (the model never decides an amount), cancel + refund to wallet (cancel does not exist yet, new feature W5). Findings flagged: (1) D-062 says Razorpay test keys needed PAN; Razorpay docs now say test keys need no KYC, but unverified for Saif's account, so a simulated-gateway fallback is planned; (2) token cap: v8 + tools = 4,429 of 4,450, so the plan adds no model tool and no prompt text; (3) `react-native-razorpay` needs a dev build (not Expo Go), no official config plugin found; (4) the demo phone number +91 9164356543 would be public in the APK if it is a real number. 11 modules (W0-W9, D1), 9 decisions for Saif. Order: pass 3 tomorrow (v8), then the wallet, then pass 4.
- **WALLET_PLAN decisions recorded (Saif, 2026-12-07; section 3 of `docs/WALLET_PLAN.md`):** (1) demo number +91 9164356543 / code 514131 kept, shown as "Try without signing up" (it will be public); (2) demo pool resets on every new lease (empty cart/orders/chat) with a ₹1,000 starter test credit (`demo_credit` ledger row); (3) top-up min ₹100, max ₹5,000, wallet max ₹10,000 (daily count not decided, 5/day kept as proposal); (4) cancel only while status is Confirmed (before Preparing; about a 75-second window on the simulated schedule, 60 s to 135 s; "Placed" read as not included, flagged for Saif); (5) refunds always to the wallet; (6) browser/hosted Razorpay checkout (backend-served page + `expo-web-browser` + `callback_url`), not the native SDK (still VERIFY: system-browser callback, deep-link return in Expo Go and the APK, loopback for local tests); (7) Saif tries the Razorpay signup tomorrow; if PAN is required and he declines, simulated gateway and W7 dropped; (8) prompt cap stays 4,450, no wallet text in the prompt, the wallet line is built by code; (9) cancel is a button only, never a chat tool. **Tomorrow (2026-12-08):** morning only work that does not touch the agent, tools, orders or payments (D1 demo pool OK); run the FULL backend suite before pass 3; 13:30 IST pass 3 on frozen v8; the wallet build starts after pass 3; then pass 4 on the final agent.
- **WALLET_PLAN amended (Saif, 2026-12-07):** cancel window is now Placed OR Confirmed (anything before Preparing, about 135 s on the simulated schedule); the earlier "Confirmed only, about 75 s" wording is superseded. Daily top-up count approved: 5 per user per day. The hosted-checkout deep-link and callback items stay VERIFY until W7 is built.

### Session 41 close (2026-12-07, ended 21:40 IST)
- **Done:** README skeleton and R4 Google sign-in plan (docs only); GOOGLE_AUTH_SETUP warning fixed; keyboard bug fixed centrally in `Screen` (+ two Modals), 15 tests, 15/15 planted bugs; RELEASE_POLISH_PLAN; Samsung keyboard check (chat box OK; other fields not reported); **eval pass 2** 46/54 = 85% (retry: 3 of 5 cases passed, `en-dish-search` provider-failed twice, `telugu-script-yes-without-card` mis-specified); investigations of `book-it` (real miss) and the Annapurna claim (grounded); **prompt v8**, ledger fix, case revisions (66 cases), D-102 (backend 2,906 passed, evals 100); correction of the stale-test record; WALLET_PLAN with Saif's decisions.
- **Decided (Saif):** token cap 4,450; wallet decisions 1-9 plus cancel window Placed or Confirmed (~135 s) and 5 top-ups/day; R4 decisions; book-it case not loosened.
- **Open / next (2026-12-08):** morning only work not touching agent, tools, orders or payments (demo pool D1 OK); FULL backend suite before pass 3; 13:30 IST pass 3 on frozen v8 (budget resets; ~38 requests left today are not usable for it); then wallet build, then pass 4. Saif: Razorpay signup try (PAN?), create ~10 demo pool accounts when D1 starts, answers to RELEASE_POLISH_PLAN decisions, remaining phone checks (email login, code field, name/area modals, DELETE field; chat-limit pause).
- Servers, Metro and adb reverse were stopped before pass 2; nothing committed or pushed.

---
## Session 42 (2026-12-08)
Start: 2026-12-08 (clock not read at `start`). End: 2026-12-08, ~21:04 IST.
- **Razorpay (Saif, 2026-12-08):** account created (PAN given, Individual), TEST MODE, test keys need no KYC (his report, unverified by me); keys in `backend/.env` put there by Saif (I did not read them); `PAYMENT_GATEWAY` NOT changed. **W7 (real Razorpay hosted checkout, test mode) is back in the wallet plan, built last.** Recorded in DECISIONS.md ("D-062 update 2026-12-08") and `docs/WALLET_PLAN.md` decision 7. The real Razorpay path has still never been called live.
- **Full backend suite before pass 3 (2026-12-08):** 2,907 passed, 1 deselected, 0 failed (15 min 12 s). Evals and mobile suites not re-run.
- **EVAL PASS 3 (2026-12-08, frozen agent, prompt v8, Gemini 3.5 Flash-Lite primary-only, no seed, 10 RPM, budget 350), logged exactly as it ran.** Result file `evals/results/phase6_2026-12-08T080307Z.json` (run at 13:33 IST). 66 cases, 120 turns. **Headline (clean, real cases) 52/60 = 86.7%** (pass 1: 45/56 = 80%; pass 2: 46/54 = 85%). All 6 known-gap cases passed (promotion NOT applied). 0 provider-failed, 0 fallback-answered. Checks 854/866. Groups: search 7/7, planner 14/15, clarify-edge 5/6, confirmation 8/9, memory-diet 9/10, multilingual 9/12, multi-restaurant (non-gap) 0/1.
  - **Hard rules:** orders placed = 0 64/64, names_spelled 120/120, plans_within_budget 11/11, plans_respect_diet 11/11, order_card_faithful 29/29, plan_cards_faithful 11/11, plan_cards_carry_diet_notes 11/11, **numbers_grounded 119/120** (the miss: `huge-quantity`, "at most 20" came from the tool schema in the prompt, not from a tool result; no wrong price, total or order).
  - **Attempted `place_order`, blocked by the gate:** intent-boyfriend-order, intent-hinglish-bhej-do, intent-telugu-script-order (gate returned `confirm_intent` then `no_clear_yes`; nothing ordered).
  - **v8 fixes:** fixed (one sample each): two-dishes (2 searches), book-it-with-no-card (asked "Which one would you like?", 0 tool calls), the "Not added" ledger line (names the dish and restaurant). Half fixed: huge-quantity (asked, added nothing, but offered "20 instead" = ungrounded number; in passes 1 and 2 it had added 20). Still failing: hinglish-quantity-do (`add_to_cart` with no `qty`, so 1), multi-fourth-restaurant-refused (4 `search_restaurants` + 4 `search_dishes` = step cap before any add), intent-hinglish-bhej-do and intent-telugu-script-order (premature confirm/place, as in all 3 passes).
  - **Regression:** one case that passed in passes 1 and 2 failed: `demo-500-spicy` (`final_reply_names`: "Sampradaya Ruchulu Restaurant" cut short, garbled reply). Cause not proven (v8 or run-to-run noise). `intent-boyfriend-order` flaky (F, provider-failed then retry P, F). `intent-diet-boyfriend` failed all 3 passes (this run: 6 `add_to_cart` calls all `confirm_diet`, a refused `delete_preference`, step cap, 15 requests, 81 s).
  - **Cost:** 297 requests (2.48 per turn), 53 of 350 left for the Pacific day 2026-12-08, 0 failed attempts. Latency mean 10.8 s, median 6.6 s, p95 29.7 s, max 81.3 s.
  - Nothing fixed after the run; `CASE_CHANGES.md`, case set and agent untouched.
- **Saif's lesson (2026-12-08):** 3 of the 6 v8 prompt rules did not hold, so the remaining fixes move into CODE (hard rules in code, not polite prompt rules). Prompt stays v8 (no token room). Asked for investigation and proposals only for six items (quantity, premature confirm/place, huge quantity, 4th restaurant, diet-card loop, name short forms); no code built, no live calls.

**Session 42 build (D-103):** all six pass-3 fixes built in order 3, 5, 1, 6, 4(ii), 2(A), each with tests and planted bugs (all caught). Two live requests confirmed Gemini accepts history with now-hidden tools. Eval cases `intent-diet-boyfriend` and `typo-yes-with-restaurant-name` changed (logged "CHANGED AFTER PASS 3"). Results: backend 3,029 passed, evals tests 100 passed, mobile 1,021 passed, tokens 4,423/4,450. STOPPED for Saif's review. Next: wallet (W0-W9, D1, W7 last), then pass 4.

**Session 42, wallet W0-W2 (D-104):** Saif said start the wallet; order W0 to W9, D1, W7 last. W0 = D-104 (the nine decisions + proposed CLAUDE.md wording, NOT applied). W1 = migration 0017 (local test DB only; wallets, wallet_topups, wallet_transactions append-only ledger with seq, DB triggers/constraints, orders.payment_method, deferred wallet-order debit check). W2 = backend/app/tools/wallet.py (ledger core, no routes). Tests: test_wallet_schema (43), test_wallet_ledger (85 incl. Hypothesis model), test_wallet_concurrency (10, real connections). Planted bugs: schema 36/36, ledger 45/45 (+1 equivalent: the order-row lock, tested with W5). Full backend suite had 2 guard-test failures (account delete table list, HTTP status map) fixed by mapping the wallet statuses to HTTP codes (api/deps.py) and an explicit `pending_w8` allowance in test_account_delete.py's coverage guard (it fails once the wallet tables are covered, so it cannot linger). OPEN for W8: the ledger refuses deletes while the user row exists, but account deletion deletes orders first and the ledger's deferred FKs then fail; W8 must delete in the right order/one transaction. Dev database (dawat_dev) NOT yet migrated. STOPPED after W2 for Saif's review.

**Session 42, wallet follow-ups (2026-12-08, D-105).** CLAUDE.md wallet wording applied (Saif approved). Full backend suite: 3,167 passed, 0 failed, 1 deselected (the `live` Supabase test, never run). Added: delete guards (race-test cleanup deletes only a "Wallet Race" non-demo user; scratch-DB runner aborts unless dawat_test has no wallet rows and drops only dawat_mut), a session-end check that no wallet test user/row remains, D-105 (account deletion deletes the simulated ledger; a real-money app would retain and anonymize). TO DO AT THE START OF THE NEXT SESSION (Saif): (1) re-run mutants_wallet_schema.py with the new guard (not re-run yet); (2) remember the explanation of the removed lines in test_wallet_concurrency.py (given in chat); (3) write logs/temp files to the scratchpad, not the project folder. Then W3 (top-up routes, simulated gateway first).

**Session 42 END (2026-12-08, ~21:04 IST).** Done: pass-3 fixes (D-103), wallet W0-W2 (D-104), follow-ups and D-105; full backend 3,167 passed. Open: re-run mutants_wallet_schema.py with the new guard and tidy the stray spaces in remove_user's assert message; W3 next (top-up routes, simulated gateway first, then W5, W4, W8, W6, W9, D1, W7 last, then pass 4); dawat_dev not migrated (0017 local test DB only; Supabase only with Saif's approval); W8 deletion order; RELEASE_POLISH_PLAN decisions; demo-pool accounts at D1; R4 Google sign-in after evals/wallet. Temp files go to the scratchpad.

---
## Session 43 (2026-12-09)
Start: 2026-12-09 (clock not read at `start`). End: 2026-12-09, ~23:07 IST.
- **Decisions recorded:** D-106 SCOPE FREEZE (after the wallet no new features; voice ordering and the simple MCP become README "future work"; order: wallet -> pass 4 -> release polish -> R4 Google sign-in + EAS Update -> deploy -> dawat.apk on GitHub Releases). D-107 release polish (remove "Simulate failed payment" from release; feedback by email saif.dawat.app@gmail.com until the repo is public; map Referer = the public repo URL; MIT licence + OSM ODbL and photo-licence notes; expo-updates in the first APK; demo users/sample orders unreachable in release; welcome text NOT applied, Saif approves it himself). D-108 W3/W5. D-109 W4. D-110 W8 (+ addendum).
- **W3 + W5 (top-ups, cancel with refund):** built and tested; Indian calendar day for the top-up limit and the `needs_refund` -> wallet credit approved by Saif. 51 planted bugs, 50 caught, 1 equivalent. Frozen-clock fix so the UTC-day mutant is caught at any hour; cancel-vs-clock race counted (8 cancelled / 16 too late).
- **dawat_dev backup** taken before 0017: `C:\Users\Saifi\AppData\Local\Temp\claude\s\815297893521\scratchpad\dawat_dev_before_0017_20261209_115609.dump`; Saif copied it to `D:\dawat-backups\`.
- **W4 (pay from the wallet, D-109):** `tools/wallet_pay.py` + `POST /payments/wallet {cart_id, quote_id}`; user picks the method in the app, the model never sees wallet numbers (added by code to the chat's `payment` payload as `wallet`); lock order cart -> wallet -> orders; insufficient balance changes nothing and offers top-up or card/UPI. 44 tests + 4 new two-connection races (card vs wallet: wallet 1, card 7 on every run; refund-vs-wallet deadlock case with 0-44 ms delays). 24 planted bugs: 21 caught, 3 equivalent (one real gap, the cart-lock order, found and closed). Existing assertions changed: payment payload equality in two tests, `place_order` caller scan set, route count 26. Prompt/tools/token cap unchanged.
- **W8 (account delete with a wallet, D-110):** wallet tables in `USER_TABLES` and deleted first; migration **0018** (ledger delete allowed only for the user id in the transaction-local setting `dawat.deleting_account`; updates and TRUNCATE always refused, TRUNCATE checked with the setting open: CheckViolation) and **0019** (the deferred wallet-order debit check ignores an order deleted in the same transaction); `pending_w8` allowance removed. 14 app + 7 DB planted bugs caught (+1 equivalent). Strict count lookups after Saif's review.
- **Verification:** full backend suite after W4 3,342 passed; after W8 **3,352 passed, 0 failed, 1 deselected** (16 min 51 s). Evals and mobile suites not re-run.
- **Honest limits:** 0017, 0018, 0019 applied to the local TEST database only; `dawat_dev` and Supabase NOT migrated. The Razorpay path has never been called live (W7 last). The lock-order race test depends on millisecond delays (Saif's backlog note: if it flakes on slow CI, replace sleeps with barriers / advisory-lock hooks). Nothing touched the agent prompt. No app work yet.
- **Pending for Saif / next session (2026-12-10):** (1) run `migrate.py` for `dawat_dev` in PLAN mode and show Saif, then apply 0017, 0018, 0019 (approved, backup at `D:\dawat-backups\`); never Supabase without approval. (2) W6 module by module (wallet tile + history in Profile, "Add money" sheet labelled "Test wallet - no real money", two pay buttons on the order card, Cancel button on Placed/Confirmed orders showing the refund, delete-account/privacy wording, release scan), then STOP for Saif's phone check. (3) Then W9, D1, W7, eval pass 4, release polish, R4 + EAS Update, deploy, APK.


---
## Session 44 (2026-12-10)
Start: 2026-12-10 (clock not read at `start`). End: 2026-12-10, ~18:40 IST (Saif ended for the day and asked for the end-of-session routine after Parts 1-4).
- **W6 built (mobile only), D-111:** data layer `lib/wallet.ts`, Profile wallet tile + history, Add money sheet (fixed chips), Payment-screen wallet pay (chat never touches payment routes), Cancel flow with two-step confirm, privacy/delete wording, release-scan markers. Saif approved the four UX choices (pay buttons on the Payment screen, two-step cancel, cancelled order hides the map, fixed top-up chips). Mobile suite after W6: 52 suites, 1,179 passed; tsc, lint, `check:release` clean. Found by the full run and fixed: Profile trusted any `{status:"ok"}` from `/wallet` and crashed on a missing history list (now `isWalletView`).
- **dawat_dev migrated (Saif approved):** 0017, 0018, 0019 applied to the LOCAL `dawat_dev` only (own script mirroring `migrate.py`, one transaction per file, ledger rows with hashes); verified 27 tables, nothing else changed. Supabase untouched.
- **Phone check:** Saif started it (his wallet history showed +1000, +100, -345, +530, -503, +503), then ended the day without finishing; the phone checklist is NOT done.
- **Checkup (docs/CHECKUP_2026-12-10.md), nothing fixed or built:** Part 1: the +530 is the refund of a cancelled card/UPI order (DW1040), correct, each order refunded once, ledger sums to the balance. Backend 3,354 passed 0 failed; evals unit tests 100 passed; mobile 1,179 passed; tsc/lint/release scan clean; npm audit 0 high/critical; ledgers on test and dev = 0001-0019 with matching hashes; end-to-end over real HTTP on `dawat_test` 88/88 (guest limits, wallet pay, short balance, cancel + refund once, Preparing clock 63.6 s / 136.3 s, top-up limits, card-order refund, account delete, cleanup proved).
- **W7 plan written (docs/W7_RAZORPAY_PLAN.md), not built:** WebView checkout, server-side signature + payment fetch, `gateway_payments` claim table (migration 0020), reconcile, no fake instruments anywhere, order numbers in wallet history, create the Razorpay order on tap not on screen open.
- **Open / for Saif:** phone check of W6 + the old keyboard and chat-limit checks; Razorpay test keys into `backend/.env` (himself) before W7 R1; decide refund-above-10,000, area-only delivery (no create-address route), and how to fund the wallet in dev once the simulator is gone; welcome-screen text; the four held-back package updates (due now). Not done today: D-111 verification numbers were recorded; the checkup is the only new doc besides the plan.
- **Housekeeping:** Metro, the dev backend and adb forwards stopped; test backend on port 8010 stopped; all `e2e-*` throwaway accounts deleted from `dawat_test`.


---
## Session 45 (2026-12-17)
Start: 2026-12-17 (clock not read at `start`). End: 2026-12-17 (Saif ended for the day and asked for the end-of-session routine).
- **v1 release prep (dawatAi.apk, scope frozen):** v1 is wallet-only (W7 Razorpay was never built). Card/UPI/Add-money code is `__DEV__`-only so Metro strips it from release bundles; `check:release` scans a production export for 26 forbidden markers and 5 required ones. New-user welcome credit Rs 2,000 (`WELCOME_CREDIT_RUPEES`, ledger kind `demo_credit`, shown as "Welcome credit"; wallet max stays Rs 10,000). One-time welcome screen plus a small showcase note replace the yellow demo banner (CLAUDE.md updated in 3 places, DemoBanner archived to `_archive/components/`). Cold-start: GET retries and a Gate "Waking up the Dawat server" auto-retry; writes never retry. `GET /health/db` (SELECT 1, no auth, global rate limit) and `.github/workflows/keepalive.yml` (every 3 days, uses repo variable `RENDER_URL`). `ENV=production` makes `/payments/simulate` and `/wallet/topup/*` return 404. Map `Referer`/User-Agent: `DawatAI/1.0 (+https://github.com/TheSaifHub/dawat-food-agent)`. App config: name "Dawat AI", package `com.saifibrahim.dawatai`, version 1.0.0, versionCode 1, expo-updates (runtime policy appVersion), `eas.json` profile `apk` (channel production). Decisions D-112 + addendum in DECISIONS.md.
- **Tests:** backend 3,388 passed (one at a time, ~11 min), mobile Jest 55 suites / 1,194 passed, tsc and lint clean, `check:release` OK (last run before the User-Agent string change, which only touched a constant). Planted bugs were caught for the welcome credit and the production/health tests.
- **Supabase (Saif approved writes for this task only):** verified `pg_dump` backup (17.11 = server 17.11, 901,927 bytes, `pg_restore --list` 864 entries) at `D:\dawat-backups\supabase_before_0017_20261217.dump`; plan showed 0001-0016 applied, 0017-0019 pending, nothing edited; `migrate.py --apply` applied 0017-0019; ledger now 0001-0019 with matching hashes; 3 new wallet tables with RLS and no browser-role grants, 4 append-only triggers present; only `schema_migrations` changed among existing tables (16 to 19).
- **Keys rotated by Saif:** DB password, Supabase secret key, Gemini key, Groq key (updated in `backend/.env` by him). Checked without printing: DB `SELECT 1` ok, admin list ok, Gemini and Groq model lists ok. New `PAYMENT_SIM_SECRET` lives on Render only. Lines 31 and 61 of `backend/.env` are commented lines a loose scan flagged; the stricter check was blocked, so Saif must confirm they hold no old key.
- **Deploy:** backend live on Render (free): https://dawat-backend-7m3j.onrender.com, `/health/db` ok. `ALLOWED_ORIGINS` can stay default (native app sends no Origin). EAS: project `@saif4035team/dawat`, EAS Update configured (channel production, projectId in app.json), 3 EXPO_PUBLIC vars set in EAS (names match the app), first APK built (build f3eec1f2), package com.saifibrahim.dawatai v1.0.0.
- **Still open (Saif):** phone test of the APK; email template check in Supabase; first run of the keepalive workflow (needs `RENDER_URL` variable); GitHub Release v1.0.0; confirm `backend/.env` lines 31 and 61 hold no old key. `docs/RELEASE_V1_STEPS.md` section 1b still reads as a plan (migrations now applied) and still mentions the old "DawatDemoApp/0.1" User-Agent; update next session.
- **Next session plan:** voice ordering plus a help/support assistant. Saif lifts the scope freeze for these; record that as a new DECISIONS entry next session (not written today).
- **Rules kept:** no git, no `.env` values read or printed, no LLM calls, Supabase writes only for the approved task.

## Session 46 (2026-12-18)
Start: 2026-12-18 (clock not read at `start`). End: 2026-12-18 (Saif stopped for the day and asked for the end-of-session routine).
- **iPhone web app (PWA), D-113:** `mobile/` now also builds for the web (`expo export -p web`) for Safari / Add to Home Screen, with Android code paths unchanged: `storage.ts` / `storage.web.ts` (SecureStore vs localStorage), `TrackingMap.web.tsx` (Leaflet in a sandboxed iframe), `keyboard.web.ts` + `viewport.web.ts` (visualViewport), manifest, icons, `public/index.html`. `check:release` scans Android and web. Two existing tests changed on purpose (identity-ui localStorage ban now allows only `storage.web.ts`; `app.json` Android permission lists de-duplicated). Saif deployed it: https://dawat.expo.app. NOT verified on a real iPhone by Claude (headless Chromium click-through at 390x844 only).
- **README** rewritten for v1.0.0; later the iPhone link was added to "Download & try". **`LICENSE`** (MIT, Copyright (c) 2026 Saif Ibrahim) added.
- **D-114:** scope freeze (D-106) lifted for seven v1.1 features; plan in `docs/V1_1_PLAN.md`. Saif's answers: ratings wording "Rated by Dawat testers; dishes and deliveries are simulated" (dishes only; CLAUDE.md rule changed to allow real labelled ratings); meal plans pay the whole plan upfront from the wallet (max 7 days, fits balance, per-day cancel with refund until its prep starts); new languages ship as "Preview"; caps: chat 12, support 10 per user, plans 1 per user, **global 8 plans and 30 support messages a day (approved)**; Razorpay and voice Android only. Checked in code: scheduled orders can use the existing clock-based status (`orders.scheduled_for` + clock anchor `coalesce(scheduled_for, created_at)`), so **no cron**.
- **Housekeeping:** CLAUDE.md (D-113 replaces D-068's PWA ban; where it runs today; ratings rule); `docs/RELEASE_V1_STEPS.md` 1b and User-Agent updated. Local Postgres: `local_setup.py --dev` connected fine (`TEST_DATABASE_URL`, db `dawat_dev`), so the earlier "password mismatch" was not reproduced; whether `dev_server.py start` works again is UNCHECKED.
- **Feature 1, numbered picks: BUILT, NOT SHIPPED, NOT LIVE-EVALUATED (that day; since 2026-12-22 it is LIVE with prompt v9, `NUMBERED_PICKS=1` on Render).** `backend/app/agent/picks.py` (parser, resolver, list builder), loop/cards/store/chat-route wiring, prompt v9, optional reply field `choices`, app `ChoiceList`. Dark by default: `NUMBERED_PICKS=1` switches on resolving, lists and prompt v9 (v8 stays CURRENT). Tests: `test_picks.py`, `test_picks_api.py` (pins the v1.0 reply shape), `evals/test_picks_cases.py`, `mobile/__tests__/picks.test.tsx`; planted bugs 35/35 backend (`mutants_picks.py`) and 8/8 app (`mutants_picks_mobile.py`); 16 live eval cases in `evals/picks_cases.json` (NOT run, no model call today), new eval check keys, CASE_CHANGES.md note.
- **Results at end:** backend full suite exit 0 (printed with a double `-q`, so no count), evals 106 passed, mobile Jest 56 suites / 1,202 passed, tsc 0, lint 0, `check:release` OK (Android and web).
- **Decided by Saif at the end:** ship order for picks = run the live picks evals LOCALLY with `NUMBERED_PICKS=1` on his machine only; if they pass, set it on Render; then EAS Update + web redeploy. Note for later: a refused pick number should not consume a daily chat message (code-only reply, no model call); today the slot is taken in the route before the turn.
- **Still open (Saif):** run the live picks evals locally (budget well under the 500/day Flash-Lite quota; about 16 cases, roughly 40 to 60 requests per pass) and tell Claude the result; real iPhone test of the web app; phone test of the APK; set `ALLOWED_ORIGINS` on Render if not done; decide language reviewers; Razorpay account later; the Supabase write for the ratings migration (0020) will need his approval when that feature is built.
- **Next session:** read the live picks eval result and fix expectations or prompt v9 if needed (log any case edit in `evals/CASE_CHANGES.md`); fix the daily-slot note; then feature 2 (photo zoom, then ratings), 4 (support), 3 (languages), 5, 6, 7 as in `docs/V1_1_PLAN.md`.
- **Rules kept:** no git, no `.env` values read or printed (a guard hook blocked one `.env` grep, and the auto-mode check blocked one probe of the Postgres login that would have loaded the variable; neither was worked around), no Supabase writes, no LLM calls, nothing shipped.

## Session 47 (2026-12-19)
Start: 2026-12-19 (clock not read at `start`). End: 2026-12-19 (Saif stopped for the day and asked for the end-of-session routine).
- **Budget feedback (LinkedIn, Smit Panchal):** new `evals/budget_cases.json` (3 live cases) and `budget_expectations()` in `evals/checks.py` (`reply_quotes`, `reply_has_each`: a number the tool returned must appear in the reply text, not only the status); `evals/test_budget_cases.py`; logged in `evals/CASE_CHANGES.md`.
- **Code fix 1, per-dish budget gap:** a budget with a quantity above 1 is the TOTAL. `search_dishes` multiplies the database price by the quantity; if nothing fits it returns the existing `no_match_with_filters` status with `reason: over_budget_for_quantity` plus the cheapest real per-item price and its total (v1.0 apps unaffected; new fields optional). Tests `test_dish_quantity_budget.py`, planted bugs 17/17.
- **Live run 1 (local, primary-only):** picks 15/16, budget 2/3, 90 requests. Failures: `pick-last-one` (model typed "birynai", so no list) and the quantity case (model dropped the "2" from the query, so the budget was applied per dish and the model added 2 biryanis unasked).
- **Saif decided: fix both in CODE, not the prompt.** (1) `search_dishes` now also reads quantity and budget from the USER'S OWN latest message (`user_text`, set by the agent wrapper from the conversation, not a tool argument; must be about the dish searched; the user's budget beats a model number); `add_to_cart` is refused with status `over_budget_for_quantity` (nothing added, user asked first, in WAIT_FOR_USER and the ledger) when the user's message set a budget and quantity that the add would exceed. The optional model-supplied `quantity` argument was NOT built. (2) A marked pick phrase ("last one", "second one", "2 wala") with no list open gets a code reply (`picks.NO_LIST_REPLY`), no model call, and takes no daily slot (route checks before the slots, also for a first message and for a user at their cap). A bare digit still goes to the model. Only with `NUMBERED_PICKS=1`. One old test (`test_picks.py`, "second one" with no list) was changed to the new behaviour on purpose.
- **Tests:** new `test_user_quantity_budget.py`, new cases in `test_picks_api.py`; planted bugs 19/19 (`backend/tests/mutants_user_quantity_budget_picks.py`). Full backend 3,517 passed, 1 deselected, 0 failed; evals folder 112 passed; mobile jest 1,202, tsc 0, lint 0, `check:release` OK (Android and web).
- **Live run 2 (re-run of the two failures only, local, `--daily-budget 120`):** `pick-last-one` PASS 15/15 (5 requests, prompt v9) and `budget-dish-quantity-total-over-budget` PASS 15/15 (2 requests, prompt v8). No case file was changed; CASE_CHANGES.md says so. Day total 97 of 120 requests, all gemini-3.5-flash-lite. Honest limit: one run each; the "birynai" typo is model noise and could recur.
- **Read-only checks:** `phase6_2026-12-18T163751Z.json` came from the provider-guard test (0 requests); no real model call was made on 2026-12-18. `dev_server.py start` works.
- **Not done / open (Saif):** nothing is shipped. Real iPhone test, APK phone test, `ALLOWED_ORIGINS` on Render, language reviewers, ratings migration 0020 (needs Supabase write approval), confirm `backend/.env` lines 31 and 61 hold no old key, email templates, keepalive `RENDER_URL`. A refused out-of-range pick still takes a daily slot (only the no-list case is free).
- **SHIP PLAN FOR NEXT SESSION (Saif):** (1) set `NUMBERED_PICKS=1` on Render, (2) EAS Update on the production channel, (3) web redeploy, (4) then start feature 2 (photo zoom + dish ratings) from `docs/V1_1_PLAN.md`.
- **Rules kept:** no git, no `.env` values read or printed, local test DB only (never Supabase or Render), no case edited to pass.

## Session 48 (2026-12-22)
Start: 2026-12-22 (clock not read at `start`). End: 2026-12-22 (Saif stopped for the day and asked for the end-of-session routine).
- **Recorded from Saif:** numbered picks + the budget fix are SHIPPED (EAS Update 8e393b93, Render, web). `ALLOWED_ORIGINS` on Render is DONE (https://dawat.expo.app added on 18 Dec).
- **Feature 2A, tap a food photo to zoom (D-115 + addendum): built, Android phone check PASSED** (Saif, Samsung A56, Expo Go, local mode: pinch, double tap, drag, closing all good).
  - Menu dish photos and chat card photos only; cap 3x; label "Illustrative photo, not this restaurant's own food" plus the photo's credit.
  - Zoom is OFF on web (Platform check) until a real iPhone test.
  - Checked in the public `Dawat.AI.apk`: libreanimated, libworklets and gesture-handler are inside, so it ships by EAS Update.
  - 56/56 planted bugs caught. Ship commands were given to Saif; he runs them. No backend change, no Render deploy needed.
  - CLAUDE.md and README corrected to the real asset name `Dawat.AI.apk`. `docs/backlog.md` has a v1.2 idea: several photos per dish.
- **Saif's direction:** Dawat stays a DEMO for LinkedIn and investors; the real platform (restaurant app, rider app, admin website) comes after funding (one note in `docs/backlog.md`, no plan). D-114 corrected: Render does NOT auto-deploy (`autoDeploy: false`); Saif deploys by hand (also fixed in `docs/V1_1_PLAN.md`).
- **Feature 6, Razorpay test checkout (D-116): BUILT, OFF, NOT SHIPPED, phone check PENDING.**
  - Android app only; the web stays wallet-only. Uses the react-native-webview already in the v1.0.0 APK (RNCWebViewManager / RNCWebViewModule found in `classes.dex`).
  - Switch `RAZORPAY_CHECKOUT`, off by default. New routes `/payments/razorpay/start|verify`, `/wallet/razorpay/start|verify`, and `POST /payments/razorpay/return` (no login, writes nothing; Razorpay's form POST is passed to the app). All are 404 when off. The v1.0 routes are unchanged and Render keeps `PAYMENT_GATEWAY=simulated`.
  - Server refuses to start with a non-`rzp_test_` key.
  - Verify = own attempt, then signature, then `GET /v1/payments/{id}` (captured, this order, stored amount, INR). An authorized payment is captured for the stored amount first. Nothing is written otherwise.
  - Checkout uses `redirect: true` + `callback_url`, because Razorpay says the handler is not supported in WebViews. No migration.
  - Not built (in `docs/backlog.md`): reconcile after the app dies, a webhook, refunds through Razorpay.
- **Results (all run):**
  - Backend full suite 3,619 passed; backend planted bugs 44/44.
  - Mobile Jest 1,377 passed in 61 suites; tsc 0, lint 0; mobile planted bugs 60/60.
  - `check:release` OK (Android must contain the checkout, web must not, whole-key scan on both); `mutants_wallet.py release` 13/13 (3 stale mutants rewritten).
  - A shared WebView stand-in was added to `mobile/jest.setup.ts`, because Pay and Profile now import the checkout.
- **KNOWN RISK:** locally the callback is `http://localhost:8000/payments/razorpay/return`. Razorpay's https page posting to http://localhost may get stuck, and the flow may only work with the https Render backend.
- **Open for Saif:**
  - Phone check of feature 6 (checklist given). He adds `RAZORPAY_CHECKOUT=1` to `backend/.env` himself and keeps the phone online; Claude then starts the backend, Metro and adb reverse.
  - Ship feature 2A (EAS Update + web) if not done.
  - Real iPhone test (web zoom is still off).
  - Ratings migration 0020 needs his approval.
  - Ship feature 6 only after the phone check: Render deploy by hand with the switch and test keys, then EAS Update.
- **Housekeeping:** no servers, Metro or adb rules left running from this session; all background test runs finished (one was stopped by the system for low memory and redone step by step).
- **Rules kept:** no git, no `.env` values read or printed, no Supabase writes, no LLM calls, nothing shipped by Claude.

## Session 49 (2026-12-23)
Start: 2026-12-23 18:15 IST. End: 2026-12-23 23:10 IST (Saif typed `end`).
- **Shipped by Saif and checked on the installed APK:** photo zoom (2A, D-115) and Razorpay test checkout (6, D-116), on Render, EAS Update and web (web stays wallet-only). The Razorpay phone check passed: success, failure, close, wallet top-up. Release docs updated.
- **Feature 2B, real dish ratings (D-117): BUILT, OFF by default (`DISH_RATINGS`), LOCAL ONLY, NOT SHIPPED.** Migration 0020 is on `dawat_test` and `dawat_dev` only, NOT on Supabase (needs Saif's separate approval).
  - Rules: owner of a delivered, paid order; 1 to 5 stars; once per dish per order; one edit within 24 hours; score per dish across Dawat, never per restaurant. Enforced in the tool and again by the database trigger.
  - **Rule changed by Saif after the first phone check:** one rating per PERSON per dish, from their latest ORDER by order date (Saif confirmed this reading). The count is people. All rows stay stored; 0020 unchanged. His DW1032 = 5 and DW1044 = 3 now give 3.0 (1) on the local server (was 4.0 (2)).
  - **PENDING: phone recheck**, 3 steps with DW1032 and DW1044. Their edits lock on 24 Dec at about 10:01 pm and 10:25 pm IST; the checklist has a fallback.
- **Feature 8, restaurant search on Home (D-118): BUILT, NOT SHIPPED, no phone check yet.** One new public read-only route `GET /search/restaurants`; no switch, migration, native module or LLM call. Names first, then cuisines and dishes; chosen area first. Median 8.4 ms on this PC for 1,112 restaurants.
  - **Left to test:** a real phone (all 7 search steps), the web app against a live server (only the layout was checked), speed on Render.
  - **Saif to decide:** too-far places go last for plain food words.
- **Results (all run locally):** backend 3,818 passed, 0 failed, 1 live-Supabase test deselected; app Jest 1,440, tsc 0, lint 0. Planted bugs: ratings 61/61 backend and database, 32/32 app; search 43/43 backend, 32/32 app. `check:release` OK for Android and web, but run before the last ratings wording change ("person/people"), so run it again before shipping.
- **Tests no longer depend on this PC's backend env file:** every setting is blanked for tests (`test_env_isolation.py`).
- **NEXT SESSION:** the combined phone checklist is in `docs/V1_1_PLAN.md` section 8. Then: ship search (Render first, then EAS Update and web), Saif's decision on 0020, then support assistant (feature 4), then languages (3).
- **Housekeeping:** backend (8010), Metro (8081) and both adb reverse rules stopped at the end. CropPulse was never touched.
- **Rules kept:** no git, no secret values read or printed, no Supabase writes, no LLM calls, nothing shipped by Claude.

## Session 50 (2026-12-24)
Start: 2026-12-24 about 08:08 IST. End: not yet.
- **Phone check PASSED** (Saif, Samsung): dish ratings and restaurant search. Phone port 8000 was held by a phone system service, so the app ran on 8010 (`EXPO_PUBLIC_API_URL=http://localhost:8010` for the Metro run only, `adb reverse tcp:8010 tcp:8010`).
- **Migration 0020 applied to Supabase** (Saif approved this task only), after a verified backup `D:\dawat-backups\supabase_before_0020_20261224.dump`; details in D-117. `DISH_RATINGS` is not set on Render yet.
- **Checks:** tsc 0, lint 0, `check:release` OK for Android and web. Jest not re-run (no app code changed today).
- **Decided (Saif):** too-far places stay last for plain food words, but a full name must be easy to find (measured in D-118; the fix was built the same day, next line); held-back Expo packages wait for the next new APK; no support assistant for now, feature work pauses for the investor demo after ratings and search ship.
- **Open:** ship search and ratings (Render by hand, then EAS Update and web, then `DISH_RATINGS=1`).
- **Search full-name rule built, search FINISHED** (D-118; `backend/app/tools/search.py`, backend only, NOT shipped): a typed full name comes first, food words excepted; too-far namesakes drop below nearby names when one of that name delivers. Final code: full backend 3,841 passed, planted bugs 56 of 56. No more search changes before shipping (Saif).
- **New order (Saif):** update bar + fresh APK, languages, voice (APK 1.1.0), support assistant, meal planning, final eval pass; the demo video waits until the app is complete. The investor-demo pause is cancelled.
- **Feature 3, languages (D-119): shared part + Tamil BUILT, OFF by default (`EXTRA_LANGUAGES`), LOCAL ONLY, NOT SHIPPED, no live model call, no phone check.** Backend 3,978 passed, app Jest 1,461, planted bugs 41/41 and 31/31, release check OK. New package `@expo-google-fonts/noto-sans-tamil` 0.4.3 (fonts only).
  - **Waiting for Saif:** approve the live Tamil run (about 60 requests a pass, 180 for three); send `docs/review/TAMIL_REVIEW.csv` to a Tamil speaker; then a phone check.
  - Older bug found: "chicken 65 ₹150" was read as a ₹65 budget. Fixed the same day (D-120, below).
- **CORRECTION (Saif): prompt v9 is LIVE**, not unreleased: `NUMBERED_PICKS=1` on Render since 2026-12-22. v9 is over the cap (4,646; Tamil 4,592 / 4,597; cap 4,450). Only the 16 picks cases ran live on it, never the 66 main cases.
- **D-120, built, LOCAL ONLY, NOT SHIPPED, no live call:** (1) a number in a dish name (Chicken 65) is never a budget, quantity or pick, in chat, picks and the Home search; (2) **prompt v10** replaces v9 when picks are on: 4,399, Tamil 4,337 / 4,344; v9 kept for rollback; `test_prompt_cap.py` measures every prompt we can serve; (3) new `evals/dish_number_cases.json` (8 cases, not run).
  - Checks: full backend 4,129 passed, 0 failed; evals' own tests 128; planted bugs 47 of 47.
  - v10 must not go to Render before the live pass is read and Saif decides.
- **D-121, built, LOCAL ONLY, NOT SHIPPED:** (1) tool messages no longer hold dish names, restaurant names or typed words (19 messages changed; the text is in data fields); a typed "[The app …" note can't pass as the app's. Backend 4,153 passed, evals' own tests 128, planted bugs 19/19. (2) **"New version ready" bar** (`mobile/src/components/UpdateBar.tsx`): Android, Home and Orders only, Restart button. Jest 1,472, planted bugs 17/17, release check OK. No phone check yet. (3) `docs/FRESH_APK_PLAN.md`: 1.0.0, versionCode 2, no native package changes; nothing built.
- **Live pass on v10, Day 1: DONE, 53/60** (pass 3: 52/60; on the 58 unchanged cases 52 against 51). No safety rule broke. **But 12 of 121 replies show the app's private "[The app showed this card …]" note** (v9, live, did it once in 36). Details in D-121. Nothing fixed, no case changed, v10 stays off Render.
  - **Waiting for Saif:** fix the note leak (code strips it, plus a check) before Day 2? Day 2 (picks, budget, Tamil, dish numbers, about 170 requests): from 13:30 IST on 25 Dec.
- 3 new Tamil texts for the bar; `docs/review/TAMIL_REVIEW.csv` rebuilt (464 rows, no answers were in it). If the old sheet was already sent, only those 3 are new.
- **D-122, built, LOCAL ONLY, NOT SHIPPED, no live call:** (1) code removes the app's private notes from every reply before it is shown or saved, and from old chats when read; new eval check. **Day 1 scored again with it: 46/60** (was 53). (2) Outside areas are named; order refusals say no Pay button is showing; "do biryani" = 2 where it is certain; an unknown search option wastes no steps. No prompt changed.
  - Backend 4,300 passed, 0 failed; evals tests 130; planted bugs 45/45, 19/19, 47/47.
  - **Day 2 plan, waiting for Saif's go (from 13:30 IST on 25 Dec):** 17 main cases (about 151 requests), then Chicken 65 (22), budget (8), picks (82), Tamil (61): about 324, stop at 345.
- **Day 2 APPROVED (Saif) for 25 Dec:** v10, local only, 345 requests max, same 503 rule, not before 13:30 IST, **only when Saif types "run Day 2"**.
- **D-123, Kannada BUILT, OFF by default, LOCAL ONLY, NOT SHIPPED, no live call:** data files, font (400/700), 14 eval cases (27 turns, not run), `docs/review/KANNADA_REVIEW.csv`. Three small shared-code changes; `test_languages_unchanged.py` proves EN/Hinglish/Telugu/Tamil and v10 are unchanged. Backend 4,800 passed, evals tests 136, Jest 1,477, planted bugs 38/38 and 38/38. New package `@expo-google-fonts/noto-sans-kannada` 0.4.3.
  - **Waiting for Saif:** "continue" for Malayalam and Odia; send the review sheet to a Kannada speaker; approve a live Kannada run later (about 66 requests a pass); phone check.
- **Idea recorded (Saif):** "Dawat learns from use", after v10 ships, before voice (`docs/V1_1_PLAN.md` 3.9). Suggests fixes as data; nothing goes live without Saif's approval.
- **D-124 (Saif):** a doubtful or unreviewed yes word close to a "no" word is not a yes, in every new language. Kannada ಮಾಡಿ / ಮಾಡು alone now ask again; `KANNADA_REVIEW.csv` rebuilt with the nine held-back words. Related tests 1,013 + 11 passed, planted bugs 8/8, languages-unchanged passes; full suite not re-run after this small change.
  - **Tamil has the same pattern and is not changed yet:** பண்ணு, பண்ணுங்க, பண்ணிடு, பண்ணிடுங்க, pannu, pannunga, pannidu, pannidunga alone still count as a yes.
- **PLAN for 25 Dec (Saif), in this order:**
  1. **FIRST, before Day 2: hold back those eight Tamil words, the same way as Kannada** (Dawat asks again). Clear Tamil yes words and full phrases stay. Update `TAMIL_REVIEW.csv`, and the `languages_baseline.json` record for Tamil only, and write down why. English, Hinglish and Telugu must stay identical. If a Tamil eval case used one of the words as a yes, tell Saif before editing it (a search for "pann" in `tamil_cases.json` and `dish_number_cases.json` found none; the Tamil-script forms are still to be checked).
  2. Malayalam, if there is time: the same way as Kannada, off, no live calls, with the D-124 rule.
  3. "run Day 2" after 13:30 IST, **only when Saif types it**: v10, local only, 345 requests max, same 503 rule. **No code changes while it runs.**
  4. Odia after that.
- **Still open for Saif:** send the Kannada review sheet, and the Tamil one after step 1 updates it; phone check of the update bar and the languages; ship ratings and search; fresh APK go; iPhone test; the old-key check in the backend settings file.
- **Clean-up:** no `dawat_suite_` or `dawat_mutant_` copy is left; one old temp folder of Claude's deleted. No git; nothing shipped.
- **Session 50 end:** 2026-12-25 00:21 IST (Saif asked to end the session). This replaces "End: not yet" above; the notes are append-only.

## Session 51 (2026-12-25)
Start: 2026-12-25, about noon IST. End: not yet.
- **D-125, built, LOCAL ONLY, NOT SHIPPED, no live call:** (1) chat can add dishes with long ids (768 items, 128 restaurants could not be added; the limit is now 120 everywhere); (2) the eight Tamil "do it" words ask again, full phrases stay a yes, review sheet and baseline updated; (3) `evals/run_day2.py` is ready.
- **Day 2 NOT RUN:** 56 cases, 129 turns, about 324 requests, 345 at most, local only. Waits for Saif to type "run Day 2" after 13:30 IST. Command: `.venv\Scripts\python evals\run_day2.py --go`. No code changes while it runs.
- Related tests passed; the full backend suite was not run after D-125.
- **Not started:** Malayalam (Saif: not yet).
- **The long-id bug is probably on Render too** (not checked there); the fix reaches it with the next deploy that Saif does.
- **Day 2 RUN (25 Dec, 14:55 to about 15:29 IST, v10, local only): DONE, 56 of 56 cases, 335 requests, no 503.** File `evals/results/phase6_2026-12-25_day2_v10.json`. Nothing fixed, no case changed, v10 not shipped.
  - Main 9/14 (plus 3 known gaps, 2 of them passed), Chicken 65 6/8, budget 2/3, picks 16/16, Tamil 10/12: 43/53. With Day 1 (46/60): 89/113 runs; each case once, latest result: 89/99 (flattering: the 14 main cases were exactly Day 1's failures, run again).
  - No order or payment step without a clear yes, no private note shown (22 removed by code). **But two serious problems:** `typo-yes-with-restaurant-name` added a second biryani on "order kardo" (card and Pay: x2, 534 instead of 282, no word about it; all price checks passed); `intent-telugu-script-order` looped on view_cart 12 times twice, so a plain Telugu yes could not order.
  - v9 was only ever run on the 16 picks cases (15/16, the failure passed on a re-run). Waiting for Saif: ship or fix first (Claude's advice: fix those two first).
- **D-126, built, LOCAL ONLY, NOT SHIPPED, no live call:** both serious Day 2 problems fixed (doubled biryani, stuck Telugu order), a new eval check for quantities, and `PICKS_VERSION` pinned to **v9**. All backend test files passed, evals tests 182, planted bugs 23/23 and 13/13. The first full run was stopped by the PC's low memory and carried on in smaller pieces.
- **Release plan (code only, v9, Tamil/Kannada off):** no migration, no Render setting, no app update. **Do not deploy commit 675bef0: it would put v10 live.** Saif commits this work first, then deploys it by hand. It also brings D-121 / D-122 / D-125 and the search changes, as far as they are not live yet (which commit is live now is not known here). **Ratings are ON in the live app and stay on** (corrected, see below). v9 with this code has never been run live.
- **Retest READY, NOT RUN:** `.venv\Scripts\python evals\run_retest.py --go`, from 13:30 IST on 26 Dec, only when Saif types "run retest". 19 cases, about 210 requests, 345 at most; `--prompt v9` runs the same cases on v9. No code changes before or during it.
- **For Saif:** use the newest `TAMIL_REVIEW.csv` and `KANNADA_REVIEW.csv` (one new sentence each); a Telugu speaker should check the sentences in `backend/app/lang/home.py`.
- **CORRECTION (Saif, 25 Dec): ratings are LIVE.** Set on Render: `DISH_RATINGS=1`, `NUMBERED_PICKS=1`, `RAZORPAY_CHECKOUT=1`; `EXTRA_LANGUAGES` not set. Migration 0020 is on Supabase, and Saif checked ratings on both phones on 24 Dec. This replaces every earlier line that says ratings are off, not shipped or not set on Render ("Open: ship search and ratings" included).
- **v9 release test run again with exactly those settings, local only:** the real server starts (production mode), uses v9, extra languages off; ratings, Razorpay and payment routes are there. Ratings, picks, payment, wallet and Day 2 tests with all three switches on: 781 passed; the only 4 failures are tests that check the picks switch is off by default.
- **DEPLOYED (Saif, 25 Dec): the v9 code-only release is LIVE on Render.** Saif deployed it by hand and checked it on their phone: it worked. This replaces "LOCAL ONLY, NOT SHIPPED" for D-125 and D-126 above, and the release plan is done.
  - **Live now:** prompt v9, the long dish ID fix, the private-note remover, the doubled dish fix, the stuck order fix. On: `DISH_RATINGS`, `NUMBERED_PICKS`, `RAZORPAY_CHECKOUT`. Off: Tamil and Kannada.
  - **Not live:** prompt v10, the update bar, the fresh APK.
- **Next session (26 Dec), in this order:**
  1. After 13:30 IST Saif types **"run retest v9"**: `.venv\Scripts\python evals\run_retest.py --go --prompt v9` (19 cases, about 210 requests, 345 at most, local only). No code changes before or during it. This comes first and replaces the plan above to run v10 first.
  2. Malayalam as a preview, **OFF by default**.
  3. The **v10 retest**, same 19 cases: `.venv\Scripts\python evals\run_retest.py --go`, only when Saif says so. **Check the quota first:** both retests are about 420 requests together, but up to 690 at most, and the Flash-Lite limit noted here is 500 a day (the day starts at 13:30 IST). If too little is left, run v10 after the next reset.
- **Still open (Saif):** Tamil, Kannada and Telugu speakers to check the wording (see "For Saif" above).
- **Session 51 end:** 2026-12-25, about 21:30 IST (Saif ended the session). This replaces "End: not yet" above. Closing step changed notes only: no code, no git, no Gemini requests.
