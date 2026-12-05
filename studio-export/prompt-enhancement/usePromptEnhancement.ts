import { useEffect, useRef, useState } from "react";
import { validatePrompt, type EnhancedPrompt, type PromptEnhancementClient } from "./promptEnhancementClient";

export const STUDIO_ENHANCE_STORAGE_KEY = "bv.studio.enhancePrompt";

/** Keeps drafts in memory only. Enabling never dispatches an image or an enhancement. */
export function usePromptEnhancement(client: PromptEnhancementClient, original: string) {
  const [enabled, setEnabled] = useState(false);
  const [draft, setDraft] = useState<{ source: string; text: string; result: EnhancedPrompt } | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inFlight = useRef<AbortController | null>(null);
  const source = useRef(original);
  source.current = original;

  useEffect(() => {
    try { setEnabled(localStorage.getItem(STUDIO_ENHANCE_STORAGE_KEY) === "1"); } catch { /* optional preference */ }
    return () => { inFlight.current?.abort(); };
  }, []);

  useEffect(() => {
    inFlight.current?.abort();
    inFlight.current = null;
    setPending(false);
    setDraft(null);
    setError(null);
  }, [original, client]);

  function toggle(next: boolean) {
    inFlight.current?.abort();
    inFlight.current = null;
    setPending(false);
    setEnabled(next);
    setDraft(null);
    setError(null);
    try { localStorage.setItem(STUDIO_ENHANCE_STORAGE_KEY, next ? "1" : "0"); } catch { /* optional preference */ }
  }

  const enhanced = enabled && draft?.source === original ? draft.text : null;

  async function enhance() {
    if (!enabled || inFlight.current) return;
    const controller = new AbortController();
    inFlight.current = controller;
    const requested = original;
    setPending(true);
    setError(null);
    try {
      const result = await client.enhance(validatePrompt(requested), controller.signal);
      if (controller.signal.aborted || source.current !== requested) return;
      setDraft({ source: requested, text: result.enhanced_prompt, result });
    } catch (cause) {
      if (!controller.signal.aborted && source.current === requested) {
        setError(cause instanceof Error ? cause.message : "Prompt enhancement failed. Please retry.");
      }
    } finally {
      if (inFlight.current === controller) {
        inFlight.current = null;
        setPending(false);
      }
    }
  }

  function edit(text: string) {
    setDraft(current => current?.source === original ? { ...current, text } : null);
  }

  /** Invoke only on the user's Generate click; never silently fall back from an empty draft. */
  function confirmedPrompt(): string {
    if (pending || inFlight.current) throw new Error("Wait for prompt enhancement to finish.");
    if (enabled && enhanced === null) throw new Error("Enhance and review your prompt first.");
    return validatePrompt(enabled ? enhanced ?? "" : original);
  }

  return { enabled, toggle, enhanced, edit, pending, error, enhance, confirmedPrompt };
}
