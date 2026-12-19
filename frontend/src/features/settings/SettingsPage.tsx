import { useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { api, upload, unwrap } from "@/api/client";
import { useAppSettings, useAuth } from "@/api/hooks";
import type { AppSettings } from "@/api/types";
import { Button, Card, Input } from "@/components/ui";
import { useToast } from "@/components/Toast";
import { AiSettings } from "./AiSettings";
import { Interests } from "./Interests";
import { TagManager } from "./TagManager";

export function SettingsPage() {
  return (
    <div className="mx-auto max-w-3xl space-y-6 p-6">
      <h1 className="text-xl font-semibold">Settings</h1>
      <Account />
      <Imports />
      <SyncSettings />
      <Interests />
      <AiSettings />
      <TagManager />
    </div>
  );
}

export function usePatchSettings() {
  const qc = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: (body: Partial<AppSettings>) => unwrap(api.PATCH("/api/settings", { body })),
    onSuccess: (d) => qc.setQueryData(["settings"], d),
    onError: (e) => toast({ text: (e as Error).message }),
  });
}

function Account() {
  const { data: auth } = useAuth();
  const qc = useQueryClient();
  const [params] = useSearchParams();
  const login = useMutation({
    mutationFn: () => unwrap(api.POST("/api/auth/login")),
    onSuccess: (d) => window.location.assign(d.auth_url),
  });
  const logout = useMutation({
    mutationFn: () => unwrap(api.POST("/api/auth/logout")),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["auth"] }),
  });
  return (
    <Card>
      <h2 className="mb-1 font-medium">YouTube account</h2>
      {params.get("signin") === "failed" && <p className="mb-2 text-sm text-danger">Sign-in failed. Please try again.</p>}
      {!auth?.configured && (
        <p className="text-sm text-muted">
          Google sign-in isn't configured on this install (set <code>SUBFEED_GOOGLE_CLIENT_ID</code> and
          <code> SUBFEED_GOOGLE_CLIENT_SECRET</code>). You can still import subscriptions.csv from Google Takeout below.
        </p>
      )}
      {auth?.configured && auth.status === "signed_in" && (
        <div className="flex items-center justify-between text-sm">
          <span className="text-muted">
            Signed in. Google ends test-mode sign-ins after 7 days: {auth.expires_in_days} days left.
          </span>
          <Button variant="danger" onClick={() => logout.mutate()}>Sign out</Button>
        </div>
      )}
      {auth?.configured && auth.status !== "signed_in" && (
        <div className="flex items-center justify-between gap-4 text-sm">
          <span className="text-muted">
            {auth.status === "expired" ? auth.reason : "Sign in to import subscriptions and sync on a schedule."} Your library
            and watched state stay either way.
          </span>
          <Button variant="primary" onClick={() => login.mutate()}>Sign in with Google</Button>
        </div>
      )}
    </Card>
  );
}

function Imports() {
  const toast = useToast();
  const qc = useQueryClient();
  const { data: auth } = useAuth();
  const file = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const done = (detail: string) => {
    toast({ text: detail });
    qc.invalidateQueries();
  };
  const fromApi = useMutation({
    mutationFn: () => unwrap(api.POST("/api/import/subscriptions")),
    onSuccess: (r) => done(r.detail),
    onError: (e) => toast({ text: (e as Error).message }),
  });
  return (
    <Card>
      <h2 className="mb-1 font-medium">Import</h2>
      <p className="mb-3 text-sm text-muted">
        From Google Takeout, upload <b>subscriptions.csv</b> (YouTube → subscriptions) or <b>watch-history.json</b> (My Activity → YouTube) so
        videos you watched on your phone or TV count too. You can repeat it any time.
      </p>
      <div className="flex gap-2">
        {auth?.status === "signed_in" && (
          <Button onClick={() => fromApi.mutate()} disabled={fromApi.isPending}>Re-import subscriptions</Button>
        )}
        <Button onClick={() => file.current?.click()} disabled={busy}>{busy ? "Importing…" : "Upload Takeout file"}</Button>
        <input
          ref={file}
          type="file"
          accept=".csv,.json"
          hidden
          onChange={async (e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (!f) return;
            setBusy(true);
            try {
              done((await upload<{ detail: string }>("/api/import/takeout", f)).detail);
            } catch (err) {
              toast({ text: (err as Error).message });
            } finally {
              setBusy(false);
            }
          }}
        />
      </div>
    </Card>
  );
}

function SyncSettings() {
  const { data: s } = useAppSettings();
  const patch = usePatchSettings();
  if (!s) return null;
  const num = (key: keyof AppSettings, label: string, hint: string) => (
    <label className="flex items-center justify-between gap-4 py-1.5 text-sm">
      <span>
        {label}
        <span className="block text-xs text-muted">{hint}</span>
      </span>
      <Input
        type="number"
        className="w-28 text-right"
        defaultValue={s[key] as number}
        onBlur={(e) => Number(e.target.value) !== s[key] && patch.mutate({ [key]: Number(e.target.value) })}
      />
    </label>
  );
  return (
    <Card>
      <h2 className="mb-2 font-medium">Sync and YouTube quota</h2>
      <label className="flex items-center justify-between gap-4 py-1.5 text-sm">
        <span>
          How far back to sync
          <span className="block text-xs text-muted">
            Shorter is faster and uses less quota. Older videos are removed at the daily cleanup (saved ones are kept).
          </span>
        </span>
        <select
          className="rounded-md border border-line bg-surface-1 px-2 py-1.5 text-sm"
          value={s.window_days}
          onChange={(e) => patch.mutate({ window_days: Number(e.target.value) })}
        >
          {[1, 3, 7, 14, 30].map((d) => (
            <option key={d} value={d}>{d === 1 ? "1 day" : `${d} days`}</option>
          ))}
        </select>
      </label>
      <p className="pb-1 text-sm text-muted">Syncing is manual: use the Sync button in the header. New uploads come from RSS feeds, which cost no quota.</p>
      {num("quota_soft_limit", "Daily target (units/day)", "Shown on the Usage screen as a warning level.")}
      {num("quota_hard_limit", "Hard limit (units/day)", "Syncs stop here. YouTube's own limit is 10,000.")}
      <label className="flex items-center justify-between py-1.5 text-sm">
        Reduce motion
        <input type="checkbox" className="accent-accent" checked={s.reduce_motion} onChange={(e) => patch.mutate({ reduce_motion: e.target.checked })} />
      </label>
    </Card>
  );
}
