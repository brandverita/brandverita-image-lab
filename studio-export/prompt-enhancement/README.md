# BrandVerita Studio — Prompt Enhancement Handoff

Prepared 2026-12-05. **Copy-in reference bundle; not installed or deployed to Studio.**

The staging enhancement flow has been deployed and evaluated by the owner across coffee, headphones and skincare examples. This package adds the same text-only buffer to Studio's existing free-text image-generation form. The running Lab, Studio, Generation API, workers, billing, account privileges and staging history warning are not changed by this handoff.

## Contents

- `promptEnhancementClient.ts`: dependency-free Generation API client, current-token getter, validation, safe errors, cancellation and 30-second timeout.
- `usePromptEnhancement.ts`: React state for opt-in, preview editing, retry/regenerate, original fallback, stale-response protection and confirmation.
- `PromptEnhancementField.tsx`: reference field and actions using Studio's design-system controls.
- `INTEGRATION.md`: wiring, contract, boundaries and rollout checklist.
- `tests/promptEnhancement.test.tsx`: executable client and Hybrid-flow tests.
- `vitest.config.ts`: test configuration with Studio's `@/` alias.

## Reference defaults, not additional product approvals

Toggle below the original prompt; off on a new device; only the toggle preference remembered on this device. Prompt text stays in memory. No new job-history metadata is sent: the ordinary generation request carries only the user's confirmed final prompt. Saving both versions in history remains a separate decision and is not required to integrate this bundle.

Mount in **free-text image generation only**, not Branding, Editorial, Smart Resize or Product Scene. Remove/replace the existing free-text submit button when using this complete reference field: never leave two independent generation paths.

## Dependencies

Existing React 19, TypeScript, Tailwind semantic tokens, lucide-react, and Button/Label/Switch/Textarea components. Map the four `@/components/ui/*` imports if Studio uses different locations. No new runtime provider SDK, server proxy or Supabase client is needed. Use Studio's existing session getter.

For tests: Vitest, jsdom, React Testing Library, vite-tsconfig-paths. After copying this folder to `src/features/prompt-enhancement/`, from Studio's root:

```sh
bunx vitest run --config src/features/prompt-enhancement/vitest.config.ts --maxWorkers=2
```

## Readiness

Automated tests cover HTTP requests and confirmation/state rules with simulated responses; they are not evidence of a live Studio rollout. A real signed-in Studio check and the existing billing/entitlement path must be verified by the Studio team before enabling this for users. Preparing this export grants no permission to deploy Studio or change production dispatch.
