import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "@/api/client";
import { Card } from "@/components/ui";
import { timeAgo } from "@/lib/format";

function Meter({ value, max, warn }: { value: number; max: number; warn?: number }) {
  const pct = Math.min(100, (value / Math.max(max, 1e-9)) * 100);
  const color = warn != null && value >= warn ? "bg-light" : "bg-score";
  return (
    <div className="h-2 overflow-hidden rounded-full bg-surface-3" role="meter" aria-valuenow={value} aria-valuemax={max}>
      <div className={`h-full ${color} transition-[width] duration-200`} style={{ width: `${pct}%` }} />
    </div>
  );
}

export function UsagePage() {
  const { data: u } = useQuery({ queryKey: ["usage"], queryFn: () => unwrap(api.GET("/api/usage")), refetchInterval: 15_000 });
  const { data: jobs = [] } = useQuery({ queryKey: ["jobs"], queryFn: () => unwrap(api.GET("/api/jobs")), refetchInterval: 5_000 });
  if (!u) return null;
  const yt = u.youtube;
  const ai = u.llm;
  const cur = ai.currency;
  return (
    <div className="mx-auto grid max-w-5xl gap-6 p-6 md:grid-cols-2">
      <Card>
        <h2 className="mb-3 font-medium">YouTube quota today</h2>
        <p className="mb-2 text-2xl font-semibold">
          {yt.units_today.toLocaleString()} <span className="text-sm font-normal text-muted">/ {yt.soft_limit.toLocaleString()} units</span>
        </p>
        <Meter value={yt.units_today} max={yt.soft_limit} warn={yt.soft_limit * 0.8} />
        <p className="mt-2 text-xs text-muted">
          Scheduled syncs stop at {yt.soft_limit.toLocaleString()}, manual ones at {yt.hard_limit.toLocaleString()}. Resets {timeAgo(yt.resets_at)}.
        </p>
        {yt.paused_until && <p className="mt-2 text-sm text-light">Quota exhausted: syncing resumes {timeAgo(yt.paused_until)}.</p>}
        <table className="mt-4 w-full text-sm">
          <tbody>
            {yt.by_operation.map((o) => (
              <tr key={o.operation} className="border-t border-line">
                <td className="py-1.5 text-muted">{o.operation}</td>
                <td className="py-1.5 text-right">{o.units}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <Card>
        <h2 className="mb-3 font-medium">AI spend</h2>
        {!ai.enabled && <p className="mb-2 text-sm text-muted">AI is off. Turn it on in Settings.</p>}
        {ai.status.state === "paused" && <p className="mb-2 text-sm text-light">{String(ai.status.message)}</p>}
        <p className="text-sm text-muted">Today</p>
        <p className="mb-1 text-xl font-semibold">{cur}{ai.today_cost.toFixed(3)} <span className="text-sm font-normal text-muted">/ {cur}{ai.daily_budget.toFixed(2)}</span></p>
        <Meter value={ai.today_cost} max={ai.daily_budget} warn={ai.daily_budget * 0.8} />
        <p className="mt-3 text-sm text-muted">This month</p>
        <p className="mb-1 text-xl font-semibold">{cur}{ai.month_cost.toFixed(2)} <span className="text-sm font-normal text-muted">/ {cur}{ai.monthly_budget.toFixed(2)}</span></p>
        <Meter value={ai.month_cost} max={ai.monthly_budget} warn={ai.monthly_budget * 0.8} />
        <table className="mt-4 w-full text-sm">
          <thead className="text-left text-xs text-muted">
            <tr><th className="py-1 font-medium">Purpose</th><th className="text-right font-medium">Tokens in / out</th><th className="text-right font-medium">Cost</th></tr>
          </thead>
          <tbody>
            {ai.by_purpose.map((p) => (
              <tr key={p.purpose} className="border-t border-line">
                <td className="py-1.5 text-muted">{p.purpose.replace("_", " ")}</td>
                <td className="text-right">{p.input_tokens.toLocaleString()} / {p.output_tokens.toLocaleString()}</td>
                <td className="text-right">{cur}{p.cost.toFixed(3)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <Card className="md:col-span-2">
        <h2 className="mb-3 font-medium">Recent jobs</h2>
        <table className="w-full text-sm">
          <tbody>
            {jobs.map((j) => (
              <tr key={j.id} className="border-t border-line">
                <td className="py-1.5">{j.kind.replace("_", " ")}</td>
                <td className={j.status === "failed" ? "text-danger" : j.status === "running" ? "text-score" : "text-muted"}>{j.status}</td>
                <td className="max-w-md truncate text-muted" title={j.error ?? j.message}>{j.error ?? j.message}</td>
                <td className="text-right text-muted">{timeAgo(j.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
