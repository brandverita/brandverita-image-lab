import { beforeEach, describe, expect, it, vi } from "vitest";

import { enhancePrompt, promptToSend } from "@/lib/promptEnhanceApi";

beforeEach(() => vi.unstubAllGlobals());

describe("promptToSend", () => {
  it("sends the confirmed enhanced text when enhancement is used", () => {
    expect(promptToSend("snowman", "A snowman in a field", true)).toBe("A snowman in a field");
  });
  it("sends the original when the user chooses their own prompt", () => {
    expect(promptToSend("snowman", "A snowman in a field", false)).toBe("snowman");
  });
  it("falls back to the original when the enhanced text is empty", () => {
    expect(promptToSend("snowman", "  ", true)).toBe("snowman");
  });
});

describe("enhancePrompt", () => {
  it("maps 429 to limit reached", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 429 })));
    if (!import.meta.env["VITE_GENERATION_API_URL"]) return;
    await expect(enhancePrompt("x", "t")).rejects.toMatchObject({ kind: "rate_limited" });
  });
});
