/**
 * Prompt-enhance test client. Calls only the Generation API, which rewrites the
 * idea server-side and returns text. No image job starts here. Never logs prompts.
 */
import { GenerationApiError, requestJson } from "@/lib/generationApi";

export interface EnhancedPrompt {
  enhanced_prompt: string;
  model: string;
  enhancer_version: string;
}

export const ENHANCE_TOGGLE_STORAGE_KEY = "bv.enhancePrompt";

export async function enhancePrompt(
  prompt: string,
  accessToken: string | null | undefined,
): Promise<EnhancedPrompt> {
  const result = await requestJson<EnhancedPrompt>("/v1/prompts/enhance", {
    method: "POST",
    accessToken,
    body: JSON.stringify({ prompt }),
  });
  if (!result || typeof result.enhanced_prompt !== "string" || !result.enhanced_prompt.trim()) {
    throw new GenerationApiError("server_error", "The enhancer returned no text.");
  }
  return result;
}

/** Which text the generation request should carry. */
export function promptToSend(
  original: string,
  enhanced: string | null,
  useEnhanced: boolean,
): string {
  const e = (enhanced ?? "").trim();
  return useEnhanced && e ? e : original.trim();
}
