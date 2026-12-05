# Studio export package — Generation Platform

## Prompt enhancement handoff (2026-12-05)

The self-contained `prompt-enhancement/` folder adds a text-only enhancement
buffer to Studio's existing free-text image-generation form. Start with its
`README.md` and `INTEGRATION.md`; it includes a client, Hybrid state hook,
reference controls and executable tests. This is a preparation-only handoff,
not a Studio deployment. The staging history warning is deliberately unchanged.

The transformation package below remains separate and unchanged.

Handover package for the BrandVerita Studio team. It contains everything needed
to integrate the two image-transformation features that were built and accepted
in the isolated staging Generation Platform:

| Feature                               | Registry workflow                     | Status today (2026-09-11)   |
| ------------------------------------- | ------------------------------------- | --------------------------- |
| Smart Resize / Outpaint (Module A)    | `outpaint:v3` (`bfl_outpaint`)        | approved, offered to Studio |
| Generate image (text to image)        | `flux_text_to_image:v2` (self-hosted) | approved, offered to Studio |
| Product Background / Scene (Module B) | `product_scene:v2` (`bfl_kontext`)    | approved, offered to Studio |

All three rows are now `active`, `studio_safe`, commercially approved,
`production_enabled` and `enabled_for_studio`, so `GET
/v1/workflows?origin=studio` returns all three. The older `outpaint:v1` /
`outpaint:v2`, `product_scene:v1` and `flux_text_to_image:v1` rows remain
internal research rows for the score bench — Studio must never call them.
Team-by-team actions still open are listed in `07-team-requests.md`; the accepted
state is frozen in `MILESTONE-2026-09-11.md` at the repository root.

## Read in this order

| File                         | What it is for                                                                          |
| ---------------------------- | --------------------------------------------------------------------------------------- |
| `01-contract.md`             | The API surface: endpoints, exact request bodies, responses, error codes, gating rules. |
| `02-catalogs.md`             | The option catalogs (enums + labels) and the output presets for each feature.           |
| `03-integration-guide.md`    | Step-by-step wiring, using the code in `client/`.                                       |
| `04-production-readiness.md` | Everything blocking customer use, in order.                                             |
| `05-security-boundaries.md`  | Hard rules for the Studio client.                                                       |

## Code

| Path                                   | What it is                                                                      |
| -------------------------------------- | ------------------------------------------------------------------------------- |
| `client/types.ts`                      | Request, response, asset and catalog types.                                     |
| `client/generationClient.ts`           | Dependency-free typed client: assets, catalogs, submit, poll, fresh result URL. |
| `client/useTransformation.ts`          | React hook: submit, 2s polling, terminal-state halt, timeout, retry.            |
| `reference-ui/TransformationPanel.tsx` | Reference two-pane screen for both features.                                    |
| `reference-ui/SourceAssetPicker.tsx`   | Input image upload/selection pane.                                              |
| `reference-ui/OptionControls.tsx`      | Enum-only controls (no free text anywhere).                                     |
| `reference-ui/ResultPane.tsx`          | Result preview, download, empty/loading/error states.                           |

The code is copy-in reference material: plain TypeScript and React with Tailwind
class names, no imports from this repository, no Supabase coupling. The client
takes a base URL and an async token getter, so Studio keeps its own session
handling.

## Two invariants behind the whole design

1. **Enums only for transformations.** A transformation client can never send prompt text, geometry, a mask, a URL
   or workflow JSON. Every instruction that reaches a model is server-owned.
   Anything outside the allow-list is refused before storage or a provider is
   touched. Free-text image generation and `/v1/prompts/enhance` accept prompt
   text through their own contracts; they do not accept workflow JSON.
2. **Private assets, signed reads.** Images move by asset ID. The browser only
   ever receives short-lived signed URLs, issued after a server-side ownership
   check. Storage paths and provider credentials never leave the server.

Studio must not weaken either one; both are enforced server-side, so attempting
to is simply a rejected request.
