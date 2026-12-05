# Integration guide

## 1. Preserve the boundary

```text
Original idea → user clicks Enhance prompt
             → BrandVerita Generation API /v1/prompts/enhance
             → editable enhanced text → user clicks Generate image
             → existing Studio submit → Generation API /v1/generations
             → existing Modal/ComfyUI FLUX worker → existing result flow
```

No generation runs when the toggle is turned on or when enhancement completes. No browser calls to OpenRouter, Google, BFL or Modal worker endpoints. Studio calls only its configured Generation API base URL; the externally hosted API URL is not a direct worker call. This workflow remains FLUX Schnell, not a new BFL image-generation workflow.

Do not route traffic through Image Lab. Do not copy Lab credentials/configuration into Studio, add storage policies, change schemas, or deploy a server proxy. Credits and privileges remain owned by myaccount; preserve Studio's existing checks. Enhancement creates no image job or image-credit charge, but it does incur a small server-side text-provider cost. The current API rate limiter is 20 requests per user per minute **per container**, not a globally enforced billing allowance.

## 2. Configure the client

Copy the folder to `src/features/prompt-enhancement/`. Use Studio's existing Generation API URL and Studio Supabase session. Do not use the Lab's Supabase project as Studio auth.

```tsx
import { useMemo, useState } from "react";
import { createPromptEnhancementClient } from "./promptEnhancementClient";
import { PromptEnhancementField } from "./PromptEnhancementField";

// Inside the EXISTING Studio free-text generation component:
const [original, setOriginal] = useState("");
const enhancer = useMemo(() => createPromptEnhancementClient({
  baseUrl: generationApiUrl, // existing Studio environment configuration
  getAccessToken: async () => {
    const { data } = await studioSupabase.auth.getSession();
    if (data.session?.access_token) return data.session.access_token;
    const refreshed = await studioSupabase.auth.refreshSession();
    return refreshed.data.session?.access_token ?? null;
  },
}), [generationApiUrl]);

// Replace the existing free-text prompt field and its submit action only:
<PromptEnhancementField
  client={enhancer}
  original={original}
  onOriginalChange={setOriginal}
  busy={isGenerating || !canGenerate}
  onGenerate={(confirmedPrompt) => {
    // Keep all existing checks, dimensions, negative prompt, seed,
    // idempotency key generation, billing, polling and download behavior.
    submitExistingGeneration({ ...existingFormValues, prompt: confirmedPrompt });
  }}
/>
```

The example variable names refer to Studio's existing objects; this bundle cannot know their exact names. Keep the client stable with `useMemo`, or changing its identity will reset pending enhancement state. Mount one field per screen; labels use stable IDs. Unmount or reset the field when the active user changes or the form is reset (e.g. a `key` from user ID plus reset counter); prompt drafts must not carry into a different account.

If Studio's outer form has keyboard submission, make that handler use the same `enhance()` / `confirmedPrompt()` logic. Do not permit the outer form's Enter key to bypass preview confirmation. The reference buttons are `type="button"`; it does not add a nested form.

For tighter integration, use `usePromptEnhancement` directly and retain Studio's own primary action. When enabled with no preview, that action calls `enhance()`; when ready, it calls `confirmedPrompt()` then existing submit. During enhancement/generation, disable competing actions. An empty edited enhancement is rejected, never silently replaced by the original.

## 3. HTTP contract

Authenticated `POST /v1/prompts/enhance`:

```json
{"prompt":"a cup of coffee on a rustic wooden table by a rain-streaked window"}
```

Headers: `Content-Type: application/json` and `Authorization: Bearer <current Studio access token>`. No `Idempotency-Key` header, cookies, provider key, model ID, style ID or workflow JSON.

Response shape (example text only, not a generated image):

```json
{
  "enhanced_prompt":"A ceramic coffee cup rests on weathered wood beside a rain-streaked window, framed by soft diffused light and a muted exterior.",
  "model":"google/gemini-2.5-flash-lite",
  "enhancer_version":"prompt-enhance-1"
}
```

Input and output maximum: 2,000 characters. Output targets 50–90 words, natural prose describing subject, composition, lighting, palette and medium. Subject preservation is a model instruction, not a guarantee: preview remains editable.

Current server implementation owns the system prompt, 200-token cap, primary `google/gemini-2.5-flash-lite`, and fallback `deepseek/deepseek-chat` (not a verified V4.1 Flash ID). Both provider attempts may take 12 seconds each; the client allows 30 seconds. Never send model selection from the browser. `enhanced-prompt` is the existing Modal secret object containing `OPENROUTER_API_KEY`; no value belongs in this bundle or Studio environment.

Errors: 400/422 check input; 401 re-sign-in; 403 feature/session unavailable; 429 wait and retry; 5xx retry or explicitly use the original; network/timeout likewise. API error bodies may use `detail`, including provider codes; the reference client intentionally shows safe messages rather than exposing raw provider responses. Keep the original text after every error.

Generation request remains unchanged: substitute only the final prompt in the existing `inputs.prompt` (or existing accepted legacy payload). Do **not** add `enhance_prompt`, `original_prompt`, `enhanced_prompt`, `model` or `enhancer_version` to `/v1/generations`; the schema does not promise those fields. Keep the existing standard UUID v4 idempotency key in its accepted body location.

## 4. Studio verification before release

- Use an actual signed-in Studio user. Confirm the deployed API accepts Studio's issuer/JWKS and the Studio origin in CORS; health alone does not prove endpoint access. Existing configured Studio issuer is `https://bowhzbhwrflbsefxpucn.supabase.co/auth/v1`, audience `authenticated`.
- Off: original text follows the existing generation path unchanged.
- On: enabling makes no request. First click returns text and shows editable preview, with no generation job or image-credit debit yet.
- Edit the preview; second click sends exactly that confirmed text through the existing generation path. Confirm a real image reads back through Studio's existing result pane.
- Retry/regenerate starts text enhancement only. Changing original text invalidates the old preview; a late response cannot overwrite a new idea.
- Use original turns enhancement off and preserves the original; the next Generate uses it.
- Test signed-out/expired token, forbidden access, 429, provider failure, timeout, empty draft, repeated clicks, reset and account change.
- Check keyboard submission and mobile layout in Studio; reuse existing controls and focus states. Device preference is the only local-storage value.
- Confirm image credits are unchanged for enhancement and follow the existing confirmed generation path only. No new allowance enforcement here.
- No prompt/token/provider-key console logs; do not persist prompt drafts in browser storage or analytics. Existing job history handling stays unchanged.
- Revert by unmounting this field and restoring Studio's existing prompt field; no API, worker or database rollback is needed.

The staging `is_email_allowed` history warning is deliberately untouched and is not a dependency for this handoff. Editorial/Social Proof remains on standby. No Studio production activation or deployment is included.
