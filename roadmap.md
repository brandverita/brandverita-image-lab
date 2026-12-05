# Roadmap — compliance finalisation + production split

## Milestone 2026-09-11 — production-ready image service

- [x] `MILESTONE-2026-09-11.md` records the accepted state of all three tools
      (Generate image, Smart resize, Product scene), their approval basis,
      measured cost/latency and settings fingerprints
- [x] `product_scene:v2` created: active, studio_safe, commercial_hosted,
      production_enabled, enabled_for_studio, `{staging,production}`, fingerprint
      `1fb1bd108b…`; `product_scene:v1` untouched as the research row
- [x] Handover pack + client constants point Product scene at `v2`
- [ ] Studio team: switch Product scene on with `workflow_version: "v2"` and drop
      the entitlement fallback for it
- [ ] Studio team: Track C disclosures now due for Product scene as well as
      Smart resize (promoted ahead of them by explicit decision)
- [ ] Duplicate environment: shape written up in the milestone document; which
      side keeps today's setup is still undecided


## Track F — Studio go-live for Generate image + BFL Smart resize (2026-09-10)

- [x] `flux_text_to_image:v2` — approved, studio_safe, enabled, config hash set
- [x] `outpaint:v3` — hosted BFL expand, approved, studio_safe, enabled, config hash set
- [x] Studio package updated: Smart resize points at `v3`, text-to-image gating doc corrected
- [x] `studio-export/07-team-requests.md` — per-team asks for Studio and myaccount
- [ ] Studio team: show Generate image on discovery, switch Smart resize to `v3`, retire Pixelcut path, confirm `origin=studio` on dispatch
- [ ] myaccount team: reprice `smart_resize` on the BFL cost, confirm key mapping, confirm `image_generation` in a real Pro handoff
- [ ] Track C disclosures now cover Smart resize too (BFL processing + no personal data)

## Track A — compliance record

- [x] Assign production app names (locked, see Track B)
- [x] Reconcile `LICENSE_REVIEW.md` decision summary + inventory with Approved status
- [x] Check §5.6 / §6.4 internal approval gates; label external BFL items
- [x] Fill `THIRD_PARTY_NOTICES.md` placeholder rows with real pins
- [x] Cross-link approval status from `COMPLIANCE.md`
- [x] Re-baseline Product Scene on BFL public API terms (2026-09-06): non-EU terms, clause 2b training licence accepted with user disclosure, no DPA sought
- [ ] Confirm fork artefacts in `brandverita/ComfyUI` (LICENSE, CHANGES.md, SBOM, tag `v6-flux-prod`) — action on the fork repo

## Track C — Studio-side obligations for Product Scene (Studio app team)

- [ ] Flow the FLUX Usage Policy down into Studio's end-user terms and AUP
- [ ] Add user-facing disclosure: third-party AI processing, may be used for model improvement
- [ ] Prohibit uploads containing identifiable personal data for Product Scene

## Track B — production split (execution outside this repo)

- [ ] Production Supabase project: replay 13 migrations, private buckets, grants, RLS, retention job
- [ ] Modal apps: `comfyui-generation-worker-prod`, `comfyui-outpaint-worker-prod`, then `brandverita-api-prod`
- [ ] Production secrets: `brandverita-supabase-prod`, `bfl-production`, `huggingface-secret`, `EXTRA_JWT_ISSUER_URLS`
- [ ] Production registry v2 rows for `flux_text_to_image:v2` and `outpaint:v2` (`allowed_envs = {production}`), plus `product_scene:v2` held disabled
- [ ] Run `set_config_hash.py` per new row against production Supabase
- [ ] Studio-token end-to-end check on production
- [ ] Product Scene promotion once the Track C obligations close
- [ ] Before the first non-internal account: turn on leaked-password protection in
      the production project's authentication settings and set a minimum password
      length (dashboard toggles — no code, no migration)

### Staging security notices — expected, not defects

Staging is intentionally left as is; these open warnings are deliberate and
should not be "fixed" later by mistake:

- Leaked-password protection off — staging only has a small allow-listed set of
  internal test accounts. Decision 2026-09-10: production only.
- Locked registry rows — immutability is enforced by design.
- Internal allow-list helper — security-definer email gate, intended.


## Track D — Studio CORS (staging)

- [x] Add `app.brandverita.io` + Lovable preview origin to `ALLOWED_ORIGINS` in `backend/phase2b/api.py`
- [x] Verified Supabase Storage CORS already open (`*`, PUT allowed) — no storage/policy change needed
- [ ] Redeploy `api.py` to Modal staging (user action) and confirm Studio upload round-trip

## Track E — Smart resize integrity check (staging)

- [x] Diagnose `source_region_integrity_failed` on Studio uploads (PNG metadata, not pixel damage)
- [x] Replace encoded-PNG digest with canonical pixel digest in `backend/phase2b/outpaint_geometry.py`
- [ ] Copy `outpaint_geometry.py` to `modal-project/phase1-v6-staging/`, clear `__pycache__`, `modal deploy api.py` (user action)
- [ ] Re-run `test_wp1_outpaint.py` (17/17) and repeat the Studio Smart resize at 1200x627

- [x] WP1b (2026-09-07): Smart resize dispatches to the hosted expand model
      (`bfl_outpaint` / `flux-pro-1.0-expand`, new staging-only `outpaint:v2`
      row); self-hosted `outpaint:v1` kept for comparison. Shared Studio export
      hook now keys results to the current module + source image, so a finished
      picture from a previous run can never stay on screen.

- WP1b follow-up (2026-09-07): hosted Smart resize invented subjects (a face in
  the new side bands) because the server instruction listed things "not" to add
  and Flux-family models read negations as requests. Instruction rewritten
  negation-free, with a promptless `bare` comparison mode behind
  `OUTPAINT_V2_PROMPT_MODE`. Registry row and config hash unchanged; redeploy of
  the Modal V6 app required.

## Track F — Studio go-live (2026-09-11)

- [x] Answer Studio: POST /v1/generations reads no origin (body, query, or header); origin=studio is only for GET /v1/workflows discovery
- [x] Extend `advanced.resolve_advanced_request` with a second admission path: active + studio_safe + production_enabled + approved commercial status + env allowed (research path unchanged). Verified 6/6 gate cases, py_compile OK
- [ ] Copy `backend/phase2b/advanced.py` to `modal-project/phase1-v6-staging/`, clear `__pycache__`, `modal deploy api.py` (user action)
- [ ] Re-run `test_wp1_outpaint.py` / `test_wp2_product_scene.py` after deploy; then one real Smart Resize run from app.brandverita.io against `outpaint:v3`
- [ ] Studio: wire Generate image to `flux_text_to_image:v2` (works today, no origin needed); retire Pixelcut for Smart resize in favor of `outpaint:v3`

## Track G — Brand consistency layers (2026-09-12)

- [x] Server-owned three-layer prompt catalogue (`backend/phase2b/prompt_layers.py`):
      Layer 1 occasion (Autumn, Sales, Promotion, Christmas, Halloween, Spring),
      Layer 2 setting/visual DNA byte-identical per world (Coastal terrace,
      Forest cabin, Urban loft), Layer 3 subject framing, fixed universal quality
      tail (only the aspect note varies). Wording never leaves the server.
- [x] `GET /v1/prompt-layers` — keys/labels/hints only, no wording.
- [x] `POST /v1/generations` accepts `style {season, world, subject}` in place of
      `prompt` (mutually exclusive, enum-only, subject <= 200 chars, newlines
      collapsed); server composes and records a wording fingerprint (SHA-256 per
      layer + `layer_table_version`) in `request_params.style` / `inputs.style`.
      No registry version bump needed: normalized inputs are unchanged.
- [x] Lab UI: two parallel modes — existing "Describe the picture you want"
      free text kept exactly as before, plus a "Branding" picker; brand setting
      and occasion remembered per device; seed field reusable for repeat runs.
- [x] `test_prompt_layers.py` 14/14 (Layer 2 byte-identity, tail identity,
      enum rejection, subject limits, prompt-length ceiling, no wording leak).
- [ ] Deploy: copy `prompt_layers.py` + `api.py` to
      `modal-project/phase1-v6-staging/`, clear `__pycache__`, `modal deploy api.py` (user action)
- [ ] Studio handoff: adopt `style` request + `/v1/prompt-layers` (see studio-export/06)

## Track H — Redeploy orphan fix (2026-09-12)

- [x] Diagnosed stuck job 4394c3b7: redeploy killed `run_generation` mid-flight at
      `uploading_output`; AsyncUsageWarning in modal_comfyui.py was benign, not the cause.
- [x] Closed the orphaned row (`failed`, `orphaned_by_deploy`, retry-safe message).
- [x] `backend/phase2b/stale_jobs.py`: pure sweep — any non-terminal job whose
      `updated_at` is older than 10 min is marked `expired`/`job_stale`; enforced
      lazily on `GET /v1/generations/{job_id}` in api.py.
- [x] `test_stale_jobs.py` 15/15; py_compile OK. Verified health 200 and
      `/v1/prompt-layers` 401 (route live, auth enforced) on the current deploy.
- [ ] Deploy: copy `stale_jobs.py` + `api.py` to `modal-project/phase1-v6-staging/`,
      clear `__pycache__`, `modal deploy api.py` (user action).
- [ ] Modal-side async fix (user action, outside this repo): in
      `modal-project/phase1-v6-staging/adapters/modal_comfyui.py` change
      `call = _dispatcher.spawn(` to `call = await _dispatcher.spawn.aio(`
      (same in `modal_research_outpaint.py` where the caller is async), redeploy.

## Track I — Module C: Editorial layouts (2026-09-19, plan approved)

- [x] `editorial_presets.py` — looks, people switch, copy zones, output presets,
      fingerprints (offline tests, no spend)
- [x] Typography layer (Pillow, open-licence fonts), layered output (offline tests)
- [x] Adapter wiring + copy-zone check + registry row `editorial_layout:v1`
      (staging/research only) + spend cap
- [x] Lab UI tab + eval scoring
- [x] Deploy 2026-09-19: `python -m modal deploy api.py` OK — `run_editorial_layout_job`
      created, `editorial_layout_adapter: bfl_editorial_layout` registered. First deploy
      showed `modules.editorial_layout: false` because the Mac had the stale pre-Module-C
      `advanced.py`; after swapping in the current file and redeploying, health reads
      `modules: {outpaint: true, product_scene: true, editorial_layout: true}`.
- [x] Registry migration `editorial_layout:v1` applied (staging/research-only row).
- [x] Config hash set 2026-09-19 via the managed Supabase connection (Python
      canonicalisation, verified identical to `registry.compute_config_hash`):
      `ebb4603df70ac6a6b5fb0ebd357a3da3837d917f7362d79082cf43cc3ca4c0c6`. Read back and
      confirmed; row stays `testing` / `research_only` / `internal`, prod + Studio off.
- [ ] Eval batch (user action): a few editorial jobs from the Lab "Editorial layout"
      tab, score them, confirm rows under `editorial_layout`. Respect the $10 cap.
- [ ] Close-out: BFL disclosures; Studio exposure decision (separate approval).
- [x] Magazine Promo Card staging design: fixed bright commercial picture
      treatment, fixed translucent placard, exact local typography, three
      output shapes, and narrowed Lab controls. Existing editorial presets remain.
- [ ] Magazine Promo Card capped evaluation: dark, light, and labelled products
      across landscape, square, and tall portrait; score exposure, fidelity,
      readability, and commercial usefulness.

## Flux dispatch stall (2026-09-21)

- [x] Diagnosed: `adapters/modal_comfyui.py` `submit_generation` is `async` while
      `api.py` calls it synchronously, so `spawn` never ran — jobs stranded at `queued`
      with no `modal_call_id` and no error. Only Flux affected; hosted modules fine.
- [x] `api.py`: dispatch now rejects a non-string call id (un-awaited coroutine included),
      closes it, and fails the job `dispatch_failed`; log line carries the exception detail.
- [x] `stale_jobs.py`: queued + no `modal_call_id` for >90s fails fast with
      `dispatch_never_started` (tests 20/20).
- [x] Three stranded runs closed out (two already swept as `job_stale`, one failed).
- [ ] User action: paste the synchronous `submit_generation` block into
      `adapters/modal_comfyui.py`, clear caches, `import api` check, `python -m modal deploy api.py`,
      then one Flux run + one hosted-module run to verify.

## Track J — Enhanced prompt test (Approach A, Hybrid)
- [x] `/v1/prompts/enhance` (Gemini 2.5 Flash Lite, DeepSeek fallback, max_tokens 200), Modal secret `enhanced-prompt`
- [x] Form toggle + editable "Enhanced version" preview
- [ ] User: copy `prompt_enhance.py` + `api.py`, deploy, then run the 10-prompt original vs enhanced comparison

## Track K — Studio prompt-enhancement export (2026-12-05)
- [x] Prepare a self-contained client, Hybrid hook, reference controls and integration guide; no Studio or staging-warning changes.
- [x] Verify exported client and Hybrid confirmation flow: 14 handoff tests plus 4 existing client tests passed; bundled test configuration also passed.
- [x] Inspect all eight archive entries and checksums; deliver the clean source ZIP in Files (no secrets, repository metadata, dependencies or build output).
