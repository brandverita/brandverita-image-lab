/** Browser-safe text buffer. No provider credentials or image dispatch. */
export const PROMPT_MAX_LENGTH = 2000;
export const ENHANCEMENT_TIMEOUT_MS = 30000;

export interface EnhancedPrompt {
  enhanced_prompt: string;
  model: string;
  enhancer_version: string;
}
export type EnhancementErrorKind =
  | "invalid_request" | "signed_out" | "forbidden" | "rate_limited"
  | "not_configured" | "unavailable" | "network" | "timeout";
export class PromptEnhancementError extends Error {
  constructor(public readonly kind: EnhancementErrorKind, message: string) {
    super(message);
    this.name = "PromptEnhancementError";
  }
}
export interface PromptEnhancementClient {
  enhance(prompt: string, signal?: AbortSignal): Promise<EnhancedPrompt>;
}
export interface PromptEnhancementConfig {
  baseUrl: string;
  /** Read Studio's current session at call time, not a token captured on mount. */
  getAccessToken: () => string | null | Promise<string | null>;
}
export function validatePrompt(prompt: string): string {
  const text = prompt.trim();
  if (!text || text.length > PROMPT_MAX_LENGTH) {
    throw new PromptEnhancementError("invalid_request", "Enter a prompt of 1–2,000 characters.");
  }
  return text;
}
export function createPromptEnhancementClient(config: PromptEnhancementConfig): PromptEnhancementClient {
  const baseUrl = config.baseUrl.replace(/\/+$/, "");
  if (baseUrl) {
    const url = new URL(baseUrl);
    if (url.protocol !== "https:" && !(url.protocol === "http:" && ["localhost", "127.0.0.1"].includes(url.hostname))) {
      throw new PromptEnhancementError("not_configured", "Use a secure Generation API address.");
    }
  }
  return {
    async enhance(prompt, signal) {
      const text = validatePrompt(prompt);
      if (!baseUrl) throw new PromptEnhancementError("not_configured", "Prompt enhancement is not configured.");
      const token = await config.getAccessToken();
      if (!token) throw new PromptEnhancementError("signed_out", "Session expired. Please sign in again.");
      const controller = new AbortController();
      const cancel = () => controller.abort();
      signal?.addEventListener("abort", cancel, { once: true });
      if (signal?.aborted) controller.abort();
      let timedOut = false;
      const timer = setTimeout(() => { timedOut = true; controller.abort(); }, ENHANCEMENT_TIMEOUT_MS);
      try {
        const response = await fetch(`${baseUrl}/v1/prompts/enhance`, {
          method: "POST",
          headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
          body: JSON.stringify({ prompt: text }),
          signal: controller.signal,
          credentials: "omit",
        });
        if (!response.ok) {
          if (response.status === 401) throw new PromptEnhancementError("signed_out", "Session expired. Please sign in again.");
          if (response.status === 403) throw new PromptEnhancementError("forbidden", "Prompt enhancement is not available for this session.");
          if (response.status === 429) throw new PromptEnhancementError("rate_limited", "Too many enhancement requests. Please wait a moment and retry.");
          if (response.status === 400 || response.status === 422) throw new PromptEnhancementError("invalid_request", "Check your prompt and try again.");
          throw new PromptEnhancementError("unavailable", "Prompt enhancement is temporarily unavailable. Retry or use your original prompt.");
        }
        const result: unknown = await response.json();
        if (!result || typeof result !== "object" || !("enhanced_prompt" in result)
          || typeof result.enhanced_prompt !== "string" || !result.enhanced_prompt.trim()
          || result.enhanced_prompt.length > PROMPT_MAX_LENGTH
          || !("model" in result) || typeof result.model !== "string"
          || !("enhancer_version" in result) || typeof result.enhancer_version !== "string") {
          throw new PromptEnhancementError("unavailable", "The enhancer returned an unreadable response. Please retry.");
        }
        return { enhanced_prompt: result.enhanced_prompt.trim(), model: result.model, enhancer_version: result.enhancer_version };
      } catch (error) {
        if (error instanceof PromptEnhancementError) throw error;
        if (timedOut) throw new PromptEnhancementError("timeout", "Prompt enhancement timed out. Retry or use your original prompt.");
        if (controller.signal.aborted) throw error;
        throw new PromptEnhancementError("network", "Prompt enhancement could not be reached. Retry or use your original prompt.");
      } finally {
        clearTimeout(timer);
        signal?.removeEventListener("abort", cancel);
      }
    },
  };
}
