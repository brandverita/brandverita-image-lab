# Test: Enhanced prompt toggle (Approach A, Hybrid display)

## Goal
On the free-text image generation form of the Generation Test UI, add an "Enhance prompt" toggle. When on, the user's short prompt is rewritten into a richer Flux-ready description, shown in an editable "Enhanced version" box, and that text is what gets sent to generate the image. The existing generation flow, worker and pricing stay untouched.

## One adjustment to Approach A
The rewrite cannot run in the browser: it needs a private AI key, and the project rule is that the app only talks to the BrandVerita Generation API. So the "buffer" becomes a small, separate step on the Generation API that only returns text. Generation itself is unchanged — the enhanced text goes into the normal generation request as an ordinary prompt.

```text
User prompt --[toggle ON]--> POST /v1/prompts/enhance --> enhanced text (shown, editable)
                                                                 |
                                      Create image --> POST /v1/generations (unchanged)
```

## User experience (Hybrid)
- Toggle "Enhance prompt" under the prompt box, off by default, choice remembered on the device.
- When on: an "Enhance" step runs on Create (or via an "Enhance now" link). A panel "Enhanced version" appears below with the rewritten text, editable, with "Use my original" and "Regenerate enhancement".
- First click with a fresh enhancement shows the preview and asks to confirm; a second click on Create generates. No credit is spent until the user confirms.
- If enhancement fails or is slow (>10 s), show a light banner and offer "Generate with my original prompt".
- Result panel shows a small "Enhanced prompt used" badge with an expandable view of the exact text sent.
- Branding tab is not affected (its prompts are already server-composed).

## Enhancement rules
- Preserve every subject the user named; add no new main subjects, brands, text or people.
- Natural descriptive prose for Flux: placement, lighting, lens, texture, mood. No keyword lists.
- Output single paragraph, max 2,000 characters (same limit as the prompt).
- One optional style choice for the test: Photorealistic (default), Illustration, 3D stylised.

## Test plan
- 10 fixed short prompts, each generated twice with the same seed: original vs enhanced.
- Score side by side with the existing scoring card: subject fidelity, quality, "would use it".
- Record enhancement latency and model cost per call.

## Out of scope
Studio UI, Branding tab, Editorial/Product Scene, credits or billing, storing enhancements as a new database table, changes to the generation worker.

## Technical details
- Backend (Modal API, user deploys): new module `prompt_enhance.py` with server-owned system prompt + style enum; authenticated `POST /v1/prompts/enhance` `{prompt, style}` -> `{enhanced_prompt, model, enhancer_version}`. JWKS auth as other routes, per-user rate limit, 15 s timeout, no prompt logging. Model via an OpenRouter secret stored in Modal (`OPENROUTER_API_KEY`, user adds); default a fast low-cost model (e.g. gpt-4o-mini class), model id server-side only.
- `POST /v1/generations` unchanged; optionally pass `client_meta.prompt_enhanced=true` only if the existing schema already tolerates it — otherwise omit.
- Frontend: `src/lib/promptEnhanceApi.ts` (typed client, error mapping 401/429/5xx), `src/hooks/use-prompt-enhance.ts`, `GenerationForm.tsx` toggle + Enhanced version panel, `ResultPanel.tsx` badge. Toggle state in localStorage (SSR-safe).
- Tests: Python offline tests for request validation and length cap; frontend test that the generation request carries the confirmed enhanced text and the original when "Use my original" is chosen.
- Deploy checklist: copy `prompt_enhance.py` + `api.py`, clear `__pycache__`, import check, `python -m modal deploy api.py`, health shows `prompt_enhance: true`.

## Waiting on you
OpenRouter key added to Modal secrets, and the preferred model if not the default.
