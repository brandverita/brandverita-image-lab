import { useCallback, useEffect, useState } from "react";
import { Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { StylePicker } from "@/components/generation/StylePicker";
import type { StyleRequest } from "@/lib/promptLayers";
import {
  DIMENSION_OPTIONS,
  NEGATIVE_PROMPT_MAX_LENGTH,
  PROMPT_MAX_LENGTH,
  SEED_MAX,
  WORKFLOW_ID,
} from "@/lib/generationApi";
import {
  ENHANCE_TOGGLE_STORAGE_KEY,
  enhancePrompt,
  promptToSend,
} from "@/lib/promptEnhanceApi";

export interface GenerationFormValues {
  prompt: string;
  negativePrompt: string;
  width: number;
  height: number;
  seed: number | null;
  /** Set in Branding mode; the API then composes the prompt from its own wording. */
  style?: StyleRequest | null;
}

interface GenerationFormProps {
  isSubmitting: boolean;
  disabled?: boolean;
  onSubmit: (values: GenerationFormValues) => void;
  onReset: () => void;
  accessToken?: string | null;
}

const DEFAULT_DIMENSION = "1024x1024";

type Mode = "free" | "branding";

export function GenerationForm({
  isSubmitting,
  disabled,
  onSubmit,
  onReset,
  accessToken,
}: GenerationFormProps) {
  const [mode, setMode] = useState<Mode>("free");
  const [prompt, setPrompt] = useState("");
  const [style, setStyle] = useState<StyleRequest>({ season: "", world: "", subject: "" });
  const [styleReady, setStyleReady] = useState(false);
  const [negativePrompt, setNegativePrompt] = useState("");
  const [dimension, setDimension] = useState(DEFAULT_DIMENSION);
  const [seed, setSeed] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [enhanceOn, setEnhanceOn] = useState(false);
  const [enhanced, setEnhanced] = useState<string | null>(null);
  const [enhancing, setEnhancing] = useState(false);
  const [enhanceError, setEnhanceError] = useState<string | null>(null);

  useEffect(() => {
    try {
      setEnhanceOn(window.localStorage.getItem(ENHANCE_TOGGLE_STORAGE_KEY) === "1");
    } catch {
      /* storage unavailable */
    }
  }, []);

  function toggleEnhance(next: boolean) {
    setEnhanceOn(next);
    setEnhanced(null);
    setEnhanceError(null);
    try {
      window.localStorage.setItem(ENHANCE_TOGGLE_STORAGE_KEY, next ? "1" : "0");
    } catch {
      /* storage unavailable */
    }
  }

  async function runEnhance(original: string) {
    setEnhancing(true);
    setEnhanceError(null);
    try {
      const result = await enhancePrompt(original, accessToken);
      setEnhanced(result.enhanced_prompt.slice(0, PROMPT_MAX_LENGTH));
    } catch (e) {
      setEnhanceError(
        e instanceof Error ? e.message : "The prompt could not be enhanced right now.",
      );
    } finally {
      setEnhancing(false);
    }
  }

  const busy = isSubmitting || Boolean(disabled) || enhancing;
  const handleStyleReady = useCallback((ready: boolean) => setStyleReady(ready), []);

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return; // guards against double submits

    let seedValue: number | null = null;
    const rawSeed = seed.trim();
    if (rawSeed) {
      if (!/^\d+$/.test(rawSeed) || Number(rawSeed) > SEED_MAX) {
        setError(`Seed must be a whole number between 0 and ${SEED_MAX}.`);
        return;
      }
      seedValue = Number(rawSeed);
    }

    const [width, height] = dimension.split("x").map(Number);
    const size = { width: width ?? 1024, height: height ?? 1024 };

    if (mode === "branding") {
      const subject = style.subject.trim();
      if (!style.season || !style.world) {
        setError("Choose an occasion and a brand setting.");
        return;
      }
      if (!subject) {
        setError("Say what you are selling.");
        return;
      }
      setError(null);
      onSubmit({
        // Not sent to the service in this mode — used locally for the image description.
        prompt: subject,
        negativePrompt: negativePrompt.trim(),
        ...size,
        seed: seedValue,
        style: { ...style, subject },
      });
      return;
    }

    const trimmed = prompt.trim();
    if (!trimmed) {
      setError("A prompt is required.");
      return;
    }
    if (trimmed.length > PROMPT_MAX_LENGTH) {
      setError(`The prompt must be ${PROMPT_MAX_LENGTH} characters or fewer.`);
      return;
    }

    setError(null);

    if (enhanceOn && !enhanced) {
      // Hybrid: show the enhanced version first; nothing is generated yet.
      void runEnhance(trimmed);
      return;
    }
    const finalPrompt = promptToSend(trimmed, enhanced, enhanceOn);
    if (finalPrompt.length > PROMPT_MAX_LENGTH) {
      setError(`The prompt must be ${PROMPT_MAX_LENGTH} characters or fewer.`);
      return;
    }
    onSubmit({
      prompt: finalPrompt,
      negativePrompt: negativePrompt.trim(),
      ...size,
      seed: seedValue,
      style: null,
    });
  }

  function handleReset() {
    setPrompt("");
    setEnhanced(null);
    setEnhanceError(null);
    setStyle((current) => ({ ...current, subject: "" }));
    setNegativePrompt("");
    setDimension(DEFAULT_DIMENSION);
    setSeed("");
    setError(null);
    onReset();
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-6" noValidate>
      <div
        role="tablist"
        aria-label="How to describe the image"
        className="inline-flex rounded-md border border-input bg-muted p-1"
      >
        {[
          { key: "free" as Mode, label: "Describe the picture you want" },
          { key: "branding" as Mode, label: "Branding" },
        ].map((tab) => (
          <button
            key={tab.key}
            type="button"
            role="tab"
            aria-selected={mode === tab.key}
            disabled={busy}
            onClick={() => {
              setMode(tab.key);
              setError(null);
            }}
            className={`rounded px-3 py-1.5 text-sm font-medium outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:opacity-60 ${
              mode === tab.key
                ? "bg-card text-foreground shadow-sm"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {mode === "branding" ? (
        <>
          <p className="text-sm text-muted-foreground">
            Same setting and finish every time, so a whole campaign looks like one series. Only the
            occasion and the product change.
          </p>
          <StylePicker
            value={style}
            disabled={busy}
            onChange={setStyle}
            onReadyChange={handleStyleReady}
          />
        </>
      ) : (
        <div className="space-y-2">
          <div className="flex items-baseline justify-between gap-4">
            <Label htmlFor="prompt">Describe the picture you want</Label>
            <span className="text-xs text-muted-foreground" aria-hidden="true">
              {prompt.length} / {PROMPT_MAX_LENGTH}
            </span>
          </div>
          <Textarea
            id="prompt"
            rows={6}
            maxLength={PROMPT_MAX_LENGTH}
            value={prompt}
            disabled={busy}
            onChange={(event) => {
              setPrompt(event.target.value);
              if (enhanced) setEnhanced(null);
            }}
            placeholder="Describe the image to generate…"
            aria-describedby="prompt-help"
          />
          <p id="prompt-help" className="text-xs text-muted-foreground">
            Required. Up to {PROMPT_MAX_LENGTH} characters.
          </p>

          <div className="flex items-center gap-3 pt-2">
            <Switch
              id="enhance-toggle"
              checked={enhanceOn}
              disabled={busy}
              onCheckedChange={toggleEnhance}
              aria-describedby="enhance-help"
            />
            <Label htmlFor="enhance-toggle">Enhance prompt</Label>
          </div>
          <p id="enhance-help" className="text-xs text-muted-foreground">
            Rewrites your idea into a richer description. You see and can edit it before any
            image is made.
          </p>

          {enhanceOn && enhancing ? (
            <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> Enhancing your
              prompt…
            </p>
          ) : null}

          {enhanceOn && enhanceError ? (
            <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">
              <p>{enhanceError}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <Button type="button" size="sm" variant="outline" onClick={() => void runEnhance(prompt.trim())}>
                  Retry
                </Button>
                <Button type="button" size="sm" variant="outline" onClick={() => toggleEnhance(false)}>
                  Use my original prompt
                </Button>
              </div>
            </div>
          ) : null}

          {enhanceOn && enhanced !== null ? (
            <div className="space-y-2 rounded-md border border-blue-200 bg-blue-50/60 p-3">
              <div className="flex items-baseline justify-between gap-4">
                <Label htmlFor="enhanced-prompt">Enhanced version (this is what will be sent)</Label>
                <span className="text-xs text-muted-foreground" aria-hidden="true">
                  {enhanced.length} / {PROMPT_MAX_LENGTH}
                </span>
              </div>
              <Textarea
                id="enhanced-prompt"
                rows={5}
                maxLength={PROMPT_MAX_LENGTH}
                value={enhanced}
                disabled={busy}
                onChange={(event) => setEnhanced(event.target.value)}
                className="bg-card"
              />
              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() => void runEnhance(prompt.trim())}
                >
                  Regenerate enhancement
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() => toggleEnhance(false)}
                >
                  Use my original
                </Button>
              </div>
            </div>
          ) : null}
        </div>
      )}

      <div className="space-y-2">
        <div className="flex items-baseline justify-between gap-4">
          <Label htmlFor="negative-prompt">Negative prompt</Label>
          <span className="text-xs text-muted-foreground" aria-hidden="true">
            {negativePrompt.length} / {NEGATIVE_PROMPT_MAX_LENGTH}
          </span>
        </div>
        <Textarea
          id="negative-prompt"
          rows={3}
          maxLength={NEGATIVE_PROMPT_MAX_LENGTH}
          value={negativePrompt}
          disabled={busy}
          onChange={(event) => setNegativePrompt(event.target.value)}
          placeholder="Elements to avoid (optional)"
          aria-describedby="negative-prompt-help"
        />
        <p id="negative-prompt-help" className="text-xs text-muted-foreground">
          Optional. Up to {NEGATIVE_PROMPT_MAX_LENGTH} characters.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="dimensions">Dimensions</Label>
          <select
            id="dimensions"
            value={dimension}
            disabled={busy}
            onChange={(event) => setDimension(event.target.value)}
            className="h-10 w-full rounded-md border border-input bg-card px-3 text-sm text-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:opacity-60"
          >
            {DIMENSION_OPTIONS.map((option) => (
              <option key={option.label} value={`${option.width}x${option.height}`}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-2">
          <Label htmlFor="seed">Seed</Label>
          <Input
            id="seed"
            inputMode="numeric"
            value={seed}
            disabled={busy}
            onChange={(event) => setSeed(event.target.value.replace(/[^\d]/g, ""))}
            placeholder="Random"
            aria-describedby="seed-help"
          />
          <p id="seed-help" className="text-xs text-muted-foreground">
            Optional. Leave blank for a random seed.
          </p>
        </div>
      </div>

      <div className="space-y-2">
        <Label htmlFor="workflow">Workflow</Label>
        <Input
          id="workflow"
          readOnly
          value={WORKFLOW_ID}
          aria-label="Workflow identifier (fixed)"
          className="bg-muted text-muted-foreground"
        />
      </div>

      {error ? (
        <p role="alert" className="text-sm font-medium text-destructive">
          {error}
        </p>
      ) : null}

      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={busy || (mode === "branding" && !styleReady)}>
          {isSubmitting
            ? "Generating…"
            : mode === "free" && enhanceOn && !enhanced
              ? "Enhance prompt"
              : "Generate image"}
        </Button>
        <Button type="button" variant="outline" onClick={handleReset} disabled={isSubmitting}>
          Reset
        </Button>
      </div>
    </form>
  );
}
