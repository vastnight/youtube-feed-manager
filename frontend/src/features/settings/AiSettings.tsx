import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "@/api/client";
import { useAppSettings } from "@/api/hooks";
import type { AppSettings } from "@/api/types";
import { Button, Card, Input, Select } from "@/components/ui";
import { useToast } from "@/components/Toast";
import { usePatchSettings } from "./SettingsPage";

const MODELS = [
  { id: "claude-haiku-5-5", label: "Claude Haiku 5.5", price: [0.1, 0.5] },
  { id: "claude-sonnet-5-5", label: "Claude Sonnet 5.5", price: [2, 10] },
  { id: "claude-opus-5-5", label: "Claude Opus 5.5", price: [4, 20] },
];

export function AiSettings() {
  const { data: s } = useAppSettings();
  const patch = usePatchSettings();
  const qc = useQueryClient();
  const toast = useToast();
  const [key, setKey] = useState("");
  const { data: status } = useQuery({ queryKey: ["ai-status"], queryFn: () => unwrap(api.GET("/api/ai/status")) });
  const refresh = () => qc.invalidateQueries({ queryKey: ["ai-status"] });
  const saveKey = useMutation({
    mutationFn: () => unwrap(api.PUT("/api/settings/ai-key", { body: { api_key: key } })),
    onSuccess: () => (setKey(""), refresh(), toast({ text: "API key saved." })),
    onError: (e) => toast({ text: (e as Error).message }),
  });
  const test = useMutation({
    mutationFn: () => unwrap(api.POST("/api/ai/test")),
    onSuccess: (st) => (refresh(), toast({ text: st.state === "paused" ? st.message : st.message || "AI is ready." })),
    onError: (e) => toast({ text: (e as Error).message }),
  });
  const run = useMutation({
    mutationFn: async (v: { scope: "channels" | "videos"; rerun: boolean }) => {
      const est = await unwrap(api.POST("/api/classify/estimate", { body: v }));
      if (!est.items) throw new Error("Nothing to classify.");
      const ok = window.confirm(
        `About ${est.items} ${v.scope}, ~${(est.input_tokens + est.output_tokens).toLocaleString()} tokens, ~${s?.currency}${est.cost.toFixed(2)}. Go ahead?`,
      );
      if (!ok) return null;
      return unwrap(api.POST("/api/classify", { body: v }));
    },
    onSuccess: (r) => r && toast({ text: "Started. Progress shows in Usage." }),
    onError: (e) => toast({ text: (e as Error).message }),
  });
  if (!s) return null;

  const toggle = (k: keyof AppSettings, label: string, hint?: string) => (
    <label className="flex items-center justify-between gap-4 py-1.5 text-sm">
      <span>
        {label}
        {hint && <span className="block text-xs text-muted">{hint}</span>}
      </span>
      <input type="checkbox" className="accent-accent" checked={!!s[k]} onChange={(e) => patch.mutate({ [k]: e.target.checked })} />
    </label>
  );
  const money = (k: keyof AppSettings, label: string) => (
    <label className="flex items-center justify-between py-1.5 text-sm">
      {label}
      <Input type="number" step="0.01" min="0" className="w-28 text-right" defaultValue={s[k] as number}
        onBlur={(e) => Number(e.target.value) !== s[k] && patch.mutate({ [k]: Number(e.target.value) })} />
    </label>
  );

  return (
    <Card>
      <h2 className="mb-1 font-medium">AI tagging and chat</h2>
      <p className="mb-3 text-xs text-muted">
        Everything is stored on this computer, but with AI on, the provider (Anthropic) receives channel names, video titles and
        descriptions for tagging, and parts of your watch history when the chat answers a question about it. A local model
        (Ollama) keeps all of it on this computer.
      </p>
      {toggle("ai_enabled", "Use AI")}
      <label className="flex items-center justify-between py-1.5 text-sm">
        Provider
        <Select value={s.ai_provider} onChange={(e) => patch.mutate({ ai_provider: e.target.value as AppSettings["ai_provider"] })}>
          <option value="anthropic">Anthropic (API key)</option>
          <option value="ollama">Local model only (Ollama)</option>
        </Select>
      </label>
      {s.ai_provider === "anthropic" &&
        toggle(
          "local_fallback",
          "Fall back to a local model",
          "When the API is paused, unreachable or over budget, Ollama answers instead, for free. Slower and less accurate, especially in the chat.",
        )}
      {(s.ai_provider === "ollama" || s.local_fallback) && (
        <label className="flex items-center justify-between py-1.5 text-sm">
          <span>
            Local model
            <span className="block text-xs text-muted">Pull it first: ollama pull {s.local_model}</span>
          </span>
          <Input className="w-40" defaultValue={s.local_model} key={s.local_model}
            onBlur={(e) => e.target.value.trim() && e.target.value.trim() !== s.local_model && patch.mutate({ local_model: e.target.value.trim() })} />
        </label>
      )}
      {status?.state === "paused" && (
        <div className="my-2 flex items-center justify-between rounded-md bg-light/10 px-3 py-2 text-sm text-light">
          {status.message}
          <Button variant="ghost" onClick={() => test.mutate()}>Retry now</Button>
        </div>
      )}
      <div className="flex items-center gap-2 py-1.5 text-sm">
        <span className="flex-1">
          API key <span className="text-xs text-muted">{status?.key_set ? "(saved; never shown again)" : "(not set)"}</span>
        </span>
        <Input type="password" autoComplete="off" placeholder="sk-ant-…" value={key} onChange={(e) => setKey(e.target.value)} className="w-56" />
        <Button onClick={() => saveKey.mutate()} disabled={key.length < 10}>Save</Button>
        <Button variant="ghost" onClick={() => test.mutate()}>Test</Button>
      </div>
      <label className="flex items-center justify-between py-1.5 text-sm">
        Model for tagging
        <ModelSelect value={s.tagging_model} onChange={(id) => {
          const m = MODELS.find((x) => x.id === id);
          patch.mutate({ tagging_model: id, ...(m && { price_input_per_mtok: m.price[0], price_output_per_mtok: m.price[1] }) });
        }} />
      </label>
      <label className="flex items-center justify-between py-1.5 text-sm">
        Model for chat
        <ModelSelect value={s.chat_model} onChange={(id) => patch.mutate({ chat_model: id })} />
      </label>
      <p className="pt-1 text-xs text-muted">Prices change: check them on the provider's pricing page and enter them below (per million tokens).</p>
      {money("price_input_per_mtok", "Input price / M tokens")}
      {money("price_output_per_mtok", "Output price / M tokens")}
      {money("daily_budget", `Daily budget (${s.currency})`)}
      {money("monthly_budget", `Monthly budget (${s.currency})`)}
      {toggle("dry_run", "Dry run", "Runs the pipeline without calling the AI and records what it would have cost.")}
      {toggle("auto_classify_after_sync", "Tag new channels and videos after each sync")}
      {toggle("video_ai_enabled", "Tag individual videos and their mood", "For channels that cover many topics. Costs a little per new video.")}
      {toggle("classify_shorts", "Include Shorts")}
      <div className="mt-3 flex flex-wrap gap-2">
        <Button onClick={() => run.mutate({ scope: "channels", rerun: false })}>Tag untagged channels</Button>
        <Button variant="ghost" onClick={() => run.mutate({ scope: "channels", rerun: true })}>Re-tag all channels</Button>
        {s.video_ai_enabled && <Button variant="ghost" onClick={() => run.mutate({ scope: "videos", rerun: false })}>Tag new videos</Button>}
      </div>
    </Card>
  );
}

function ModelSelect({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  return (
    <Select value={value} onChange={(e) => onChange(e.target.value)}>
      {MODELS.map((m) => (
        <option key={m.id} value={m.id}>
          {m.label} (${m.price[0]} / ${m.price[1]})
        </option>
      ))}
    </Select>
  );
}
