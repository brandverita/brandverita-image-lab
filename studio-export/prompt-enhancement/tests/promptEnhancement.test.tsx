import { useState } from "react";
import { act, cleanup, fireEvent, render, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createPromptEnhancementClient, validatePrompt, type EnhancedPrompt, type PromptEnhancementClient } from "../promptEnhancementClient";
import { STUDIO_ENHANCE_STORAGE_KEY, usePromptEnhancement } from "../usePromptEnhancement";
import { PromptEnhancementField } from "../PromptEnhancementField";

const output: EnhancedPrompt = {
  enhanced_prompt: "A cup of coffee rests on weathered wood beside a rain-streaked window in diffused daylight.",
  model: "google/gemini-2.5-flash-lite",
  enhancer_version: "prompt-enhance-1",
};
const baseUrl = "https://generation.example.test";
beforeEach(() => { localStorage.clear(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); });

function response(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("Studio enhancement contract", () => {
  it("calls only the Generation API with the current token and text-only body", async () => {
    const fetcher = vi.fn().mockResolvedValue(response(output));
    vi.stubGlobal("fetch", fetcher);
    const getAccessToken = vi.fn().mockResolvedValueOnce("first-test-token").mockResolvedValueOnce("refreshed-test-token");
    const client = createPromptEnhancementClient({ baseUrl: `${baseUrl}/`, getAccessToken });
    await client.enhance(" coffee ");
    fetcher.mockResolvedValue(response(output));
    await client.enhance("coffee");
    expect(fetcher).toHaveBeenNthCalledWith(2, `${baseUrl}/v1/prompts/enhance`, expect.objectContaining({
      method: "POST", body: JSON.stringify({ prompt: "coffee" }), credentials: "omit",
      headers: { "Content-Type": "application/json", Authorization: "Bearer refreshed-test-token" },
    }));
    expect(getAccessToken).toHaveBeenCalledTimes(2);
  });
  it("allows exactly 2000 characters and rejects 2001 before any request", () => {
    expect(validatePrompt("a".repeat(2000))).toHaveLength(2000);
    expect(() => validatePrompt("a".repeat(2001))).toThrow();
    expect(() => validatePrompt("  ")).toThrow();
  });
  it("rejects missing sessions without making a request", async () => {
    const fetcher = vi.fn(); vi.stubGlobal("fetch", fetcher);
    await expect(createPromptEnhancementClient({ baseUrl, getAccessToken: () => null }).enhance("coffee"))
      .rejects.toMatchObject({ kind: "signed_out" });
    expect(fetcher).not.toHaveBeenCalled();
  });
  it.each([[401, "signed_out"], [403, "forbidden"], [429, "rate_limited"], [503, "unavailable"]])(
    "maps status %s without leaking provider details", async (status, kind) => {
      vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response({ detail: "private provider diagnostic" }, Number(status))));
      await expect(createPromptEnhancementClient({ baseUrl, getAccessToken: () => "test-token" }).enhance("coffee"))
        .rejects.toMatchObject({ kind });
    },
  );
  it("rejects an empty or oversized response", async () => {
    const fetcher = vi.fn().mockResolvedValueOnce(response({ ...output, enhanced_prompt: " " }))
      .mockResolvedValueOnce(response({ ...output, enhanced_prompt: "a".repeat(2001) }));
    vi.stubGlobal("fetch", fetcher);
    const client = createPromptEnhancementClient({ baseUrl, getAccessToken: () => "test-token" });
    await expect(client.enhance("coffee")).rejects.toMatchObject({ kind: "unavailable" });
    await expect(client.enhance("coffee")).rejects.toMatchObject({ kind: "unavailable" });
  });
  it("times out after 30 seconds", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("fetch", vi.fn((_url: string, options: RequestInit) => new Promise((_resolve, reject) => {
      options.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
    })));
    const promise = createPromptEnhancementClient({ baseUrl, getAccessToken: () => "test-token" }).enhance("coffee");
    const assertion = expect(promise).rejects.toMatchObject({ kind: "timeout" });
    await vi.advanceTimersByTimeAsync(30000);
    await assertion;
  });
});

describe("Hybrid flow", () => {
  it("requires preview confirmation, sends edited text, and returns to the original explicitly", async () => {
    const enhance = vi.fn().mockResolvedValue(output);
    const client: PromptEnhancementClient = { enhance };
    const { result } = renderHook(() => usePromptEnhancement(client, "coffee"));
    act(() => result.current.toggle(true));
    expect(enhance).not.toHaveBeenCalled();
    expect(() => result.current.confirmedPrompt()).toThrow();
    await act(async () => { await result.current.enhance(); });
    act(() => result.current.edit("A ceramic cup beside a rainy window."));
    expect(result.current.confirmedPrompt()).toBe("A ceramic cup beside a rainy window.");
    act(() => result.current.edit(" "));
    expect(() => result.current.confirmedPrompt()).toThrow();
    act(() => result.current.toggle(false));
    expect(result.current.confirmedPrompt()).toBe("coffee");
    expect(localStorage.getItem(STUDIO_ENHANCE_STORAGE_KEY)).toBe("0");
    expect(localStorage.length).toBe(1);
  });
  it("ignores a late result after the original changes", async () => {
    let finish: ((value: EnhancedPrompt) => void) | undefined;
    const client: PromptEnhancementClient = { enhance: () => new Promise(resolve => { finish = resolve; }) };
    const { result, rerender } = renderHook(({ original }) => usePromptEnhancement(client, original), { initialProps: { original: "coffee" } });
    act(() => result.current.toggle(true));
    let request: Promise<void> | undefined;
    act(() => { request = result.current.enhance(); });
    rerender({ original: "headphones" });
    await act(async () => { finish?.(output); await request; });
    expect(result.current.enhanced).toBeNull();
    expect(() => result.current.confirmedPrompt()).toThrow();
  });
  it("does not issue duplicate enhancements while pending", async () => {
    let finish: ((value: EnhancedPrompt) => void) | undefined;
    const enhance = vi.fn(() => new Promise<EnhancedPrompt>(resolve => { finish = resolve; }));
    const client: PromptEnhancementClient = { enhance };
    const { result } = renderHook(() => usePromptEnhancement(client, "coffee"));
    act(() => result.current.toggle(true));
    let request: Promise<void> | undefined;
    act(() => { request = result.current.enhance(); void result.current.enhance(); });
    expect(enhance).toHaveBeenCalledTimes(1);
    expect(() => result.current.confirmedPrompt()).toThrow();
    await act(async () => { finish?.(output); await request; });
    expect(result.current.confirmedPrompt()).toBe(output.enhanced_prompt);
  });
  it("keeps original available after provider failure", async () => {
    const client: PromptEnhancementClient = { enhance: vi.fn().mockRejectedValue(new Error("Unavailable")) };
    const { result } = renderHook(() => usePromptEnhancement(client, "coffee"));
    act(() => result.current.toggle(true));
    await act(async () => { await result.current.enhance(); });
    expect(result.current.enhanced).toBeNull();
    expect(() => result.current.confirmedPrompt()).toThrow();
    act(() => result.current.toggle(false));
    expect(result.current.confirmedPrompt()).toBe("coffee");
  });
  it("runs the field through text-only enhancement, preview editing and existing generation callback", async () => {
    const fetcher = vi.fn().mockResolvedValue(response(output)); vi.stubGlobal("fetch", fetcher);
    const client = createPromptEnhancementClient({ baseUrl, getAccessToken: () => "test-token" });
    const generate = vi.fn();
    function Screen() {
      const [original, setOriginal] = useState("a cup of coffee on a rustic wooden table by a rain-streaked window");
      return <PromptEnhancementField client={client} original={original} onOriginalChange={setOriginal} onGenerate={generate} />;
    }
    const screen = render(<Screen />);
    fireEvent.click(screen.getByRole("switch"));
    expect(fetcher).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Enhance prompt" }));
    await waitFor(() => expect(screen.getByLabelText("Enhanced version — prompt to generate")).toBeTruthy());
    expect(generate).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Enhanced version — prompt to generate"), { target: { value: "A blue ceramic coffee cup beside a rain-streaked window." } });
    fireEvent.click(screen.getByRole("button", { name: "Generate image" }));
    expect(generate).toHaveBeenCalledExactlyOnceWith("A blue ceramic coffee cup beside a rain-streaked window.");
    expect(fetcher).toHaveBeenCalledTimes(1);
  });
});
