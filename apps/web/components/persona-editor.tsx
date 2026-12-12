"use client";

import { useState } from "react";
import { SelectField } from "@/components/select-field";
import { savePersona, type Persona } from "@/lib/api";

const NAME = /^[A-Za-z0-9_-]{1,64}$/;
export const PROMPT_MAX = 8000;

/** One rule for "edited", shared by the editor and the form. With no saved text (Langfuse), any text is an override. */
export function isEdited(draft: string, saved: string | undefined): boolean {
  return saved === undefined ? draft.trim() !== "" : draft.trim() !== saved.trim();
}

/**
 * Pick a persona, then edit its prompt for this call. Edits stay with the call unless saved as a persona file
 * (the voice server allows that only with VANA_PERSONA_WRITE=1).
 */
export function PersonaEditor({
  personas,
  setPersonas,
  persona,
  setPersona,
  draft,
  setDraft,
}: {
  personas: Persona[];
  setPersonas: (p: Persona[]) => void;
  persona: string;
  setPersona: (name: string) => void;
  draft: string;
  setDraft: (text: string) => void;
}) {
  const info = personas.find((p) => p.name === persona);
  const saved = info?.prompt;
  const edited = isEdited(draft, saved);
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  function choose(next: string) {
    setPersona(next);
    setDraft(personas.find((p) => p.name === next)?.prompt ?? "");
    setSaving(false);
    setMsg(null);
  }

  function openSave() {
    setName(personas.some((p) => p.name === `${persona}-edit`) ? "" : `${persona}-edit`);
    setSaving(true);
    setMsg(null);
  }

  async function save(e: React.FormEvent | React.MouseEvent) {
    e.preventDefault();
    const n = name.trim();
    if (!NAME.test(n)) return setMsg({ ok: false, text: "Use 1 to 64 letters, numbers, - or _." });
    if (!draft.trim()) return setMsg({ ok: false, text: "The prompt is empty." });
    setBusy(true);
    try {
      const p = await savePersona(n, draft);
      setPersonas([...personas.filter((x) => x.name !== p.name), p].sort((a, b) => a.name.localeCompare(b.name)));
      setPersona(p.name);
      setDraft(p.prompt ?? draft);
      setSaving(false);
      setMsg({ ok: true, text: `Saved as ${p.name}.` });
    } catch (err) {
      setMsg({ ok: false, text: err instanceof Error ? err.message : "Could not save the persona." });
    } finally {
      setBusy(false);
    }
  }

  const overwrite = personas.some((p) => p.name === name.trim());
  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)] lg:gap-8">
      <SelectField
        id="persona" label="Who is the agent?" value={persona} onChange={choose}
        hint={<>The system prompt the agent follows. {info && <span className="mono">{edited ? "edited" : info.hash}</span>}</>}
      >
        {personas.map((p) => <option key={p.name} value={p.name}>{p.name}</option>)}
      </SelectField>

      <div>
        <div className="flex items-baseline justify-between gap-3">
          <label htmlFor="prompt" className="label">Prompt for this call</label>
          <span className="caption" aria-live="polite">
            {edited ? "Edited. Applies to this call only." : saved === undefined ? "Managed outside vAna" : "As saved"}
          </span>
        </div>
        <textarea
          id="prompt" value={draft} onChange={(e) => { setDraft(e.target.value); setMsg(null); }}
          maxLength={PROMPT_MAX} rows={4} spellCheck
          placeholder={saved === undefined ? "This persona's prompt comes from Langfuse. Type here to replace it for this call." : undefined}
          className="field mt-2 h-auto min-h-[7.5rem] resize-y py-3 text-[13px] leading-relaxed"
        />
        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-muted">
          <span className="mono">{draft.length.toLocaleString()} / {PROMPT_MAX.toLocaleString()}</span>
          {edited && (
            <button type="button" onClick={() => { setDraft(saved ?? ""); setMsg(null); }} className="underline underline-offset-4 hover:text-ink">
              Reset to saved
            </button>
          )}
          {edited && !saving && saved !== undefined && (
            <button type="button" onClick={openSave} className="underline underline-offset-4 hover:text-ink">
              Save as persona
            </button>
          )}
          {msg && <span role={msg.ok ? "status" : "alert"} className={msg.ok ? "text-good" : "text-bad"}>{msg.text}</span>}
        </div>

        {saving && (
          <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-end">
            <div className="min-w-0 flex-1">
              <label htmlFor="persona-name" className="label">Persona name</label>
              <input
                id="persona-name" value={name} onChange={(e) => setName(e.target.value)} autoFocus
                onKeyDown={(e) => { if (e.key === "Enter") save(e as unknown as React.FormEvent); if (e.key === "Escape") setSaving(false); }}
                placeholder="my-agent" className="field mono mt-2 text-[13px]"
              />
            </div>
            <div className="flex gap-2">
              <button type="button" onClick={save} disabled={busy} className="btn btn-quiet h-[46px] px-5 text-[14px]">
                {busy ? "Saving" : overwrite ? "Overwrite" : "Save"}
              </button>
              <button type="button" onClick={() => setSaving(false)} className="btn btn-quiet h-[46px] px-5 text-[14px]">
                Cancel
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
