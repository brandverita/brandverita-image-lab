<!-- LOVABLE:BEGIN -->
> [!IMPORTANT]
> This project is connected to [Lovable](https://lovable.dev). Avoid rewriting
> published git history — force pushing, or rebasing/amending/squashing commits
> that are already pushed — as it rewrites history on Lovable's side and the
> user will likely lose their project history.
>
> Commits you push to the connected branch sync back to Lovable and show up in
> the editor, so keep the branch in a working state.
<!-- LOVABLE:END -->

- Keep experimental editorial marketing designs as enum-selected server-owned picture instructions plus deterministic local typography, because provider-generated text is not reliable.
- Prompt enhancement runs only on the Generation API (`/v1/prompts/enhance`) and returns text; the browser never calls an AI provider, so no provider key reaches the client.
- Keep the Studio prompt-enhancement handoff self-contained with an injected current-token getter and an existing-submit callback; this prevents coupling Studio to Lab auth, workers or billing.
