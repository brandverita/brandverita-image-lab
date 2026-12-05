import { useState } from "react";
import { Loader2 } from "lucide-react";
// Map these four imports to Studio's existing design-system components.
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { PROMPT_MAX_LENGTH, type PromptEnhancementClient } from "./promptEnhancementClient";
import { usePromptEnhancement } from "./usePromptEnhancement";

export interface PromptEnhancementFieldProps {
  client: PromptEnhancementClient;
  original: string;
  onOriginalChange: (text: string) => void;
  /** Forward only this text to Studio's EXISTING validated generation submit. */
  onGenerate: (confirmedPrompt: string) => void;
  busy?: boolean;
}

/** Reference free-text field, not a new page or generation engine. */
export function PromptEnhancementField({ client, original, onOriginalChange, onGenerate, busy = false }: PromptEnhancementFieldProps) {
  const enhancement = usePromptEnhancement(client, original);
  const [validation, setValidation] = useState<string | null>(null);
  const blocked = busy || enhancement.pending;
  const needsEnhancement = enhancement.enabled && enhancement.enhanced === null;

  function submit() {
    setValidation(null);
    if (blocked) return;
    if (needsEnhancement) { void enhancement.enhance(); return; }
    let prompt: string;
    try { prompt = enhancement.confirmedPrompt(); }
    catch (error) { setValidation(error instanceof Error ? error.message : "Check your prompt."); return; }
    onGenerate(prompt);
  }

  return (
    <div className="space-y-3">
      <Label htmlFor="studio-original-prompt">Describe the picture you want</Label>
      <Textarea id="studio-original-prompt" rows={5} value={original} maxLength={PROMPT_MAX_LENGTH} disabled={blocked}
        onChange={event => { setValidation(null); onOriginalChange(event.target.value); }} />
      <div className="flex items-center gap-3">
        <Switch id="studio-enhance-toggle" checked={enhancement.enabled} disabled={blocked}
          onCheckedChange={next => { setValidation(null); enhancement.toggle(next); }} />
        <Label htmlFor="studio-enhance-toggle">Enhance prompt</Label>
      </div>
      {enhancement.pending ? <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
        <Loader2 aria-hidden="true" className="h-4 w-4 animate-spin motion-reduce:animate-none" /> Enhancing prompt…
      </p> : null}
      {enhancement.error ? <div role="alert" className="space-y-2 text-sm text-destructive">
        <p>{enhancement.error}</p>
        <Button type="button" variant="outline" disabled={blocked} onClick={() => void enhancement.enhance()}>Retry enhancement</Button>
      </div> : null}
      {enhancement.enhanced !== null ? <div className="space-y-2 border-t border-border pt-3">
        <Label htmlFor="studio-enhanced-prompt">Enhanced version — prompt to generate</Label>
        <Textarea id="studio-enhanced-prompt" rows={5} value={enhancement.enhanced} maxLength={PROMPT_MAX_LENGTH}
          disabled={blocked} onChange={event => { setValidation(null); enhancement.edit(event.target.value); }} />
        <p className="text-xs text-muted-foreground">{enhancement.enhanced.length} / {PROMPT_MAX_LENGTH}</p>
        <Button type="button" variant="outline" disabled={blocked} onClick={() => void enhancement.enhance()}>Regenerate enhancement</Button>
      </div> : null}
      {enhancement.enabled ? <Button type="button" variant="outline" disabled={blocked}
        onClick={() => { setValidation(null); enhancement.toggle(false); }}>Use my original prompt</Button> : null}
      {validation ? <p role="alert" className="text-sm text-destructive">{validation}</p> : null}
      <Button type="button" disabled={blocked} onClick={submit}>
        {busy ? "Generating…" : enhancement.pending ? "Enhancing…" : needsEnhancement ? "Enhance prompt" : "Generate image"}
      </Button>
    </div>
  );
}
