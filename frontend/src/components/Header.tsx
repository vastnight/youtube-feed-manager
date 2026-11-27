import { NavLink } from "react-router-dom";
import { RefreshCw, Settings } from "lucide-react";
import { useAuth, useStartSync, useSyncStatus } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { timeAgo } from "@/lib/format";
import { AiStatusBadge } from "./AiStatusBadge";

const NAV = [
  { to: "/feed", label: "Feed" },
  { to: "/channels", label: "Channels" },
  { to: "/usage", label: "Usage" },
];

export function Header() {
  const { data: auth } = useAuth();
  const { data: sync } = useSyncStatus();
  const start = useStartSync();
  const running = sync?.running || start.isPending;

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-6 border-b border-line bg-ink/90 px-6 backdrop-blur">
      <span className="text-[15px] font-semibold tracking-tight">Subfeed</span>
      <nav className="flex gap-1">
        {NAV.map((n) => (
          <NavLink
            key={n.to}
            to={n.to}
            className={({ isActive }) =>
              cn("rounded-md px-3 py-1.5 text-sm transition-colors duration-200", isActive ? "bg-surface-3 text-fg" : "text-muted hover:text-fg")
            }
          >
            {n.label}
          </NavLink>
        ))}
      </nav>
      <div className="ml-auto flex items-center gap-4 text-sm">
        <AiStatusBadge />
        {auth?.status === "signed_in" && auth.warn && (
          <NavLink to="/settings" className="text-light">Sign-in expires in {auth.expires_in_days} days</NavLink>
        )}
        <button
          onClick={() => start.mutate()}
          disabled={running}
          className="flex items-center gap-1.5 text-muted hover:text-fg disabled:opacity-70"
          title={sync?.job?.message || "Sync now"}
        >
          <RefreshCw className={cn("size-4", running && "animate-spin text-score")} />
          {running ? sync?.job?.message || "Syncing…" : `Synced ${timeAgo(sync?.last_sync_at)}`}
        </button>
        <NavLink to="/settings" title="Settings" className="text-muted hover:text-fg">
          <Settings className="size-4" />
        </NavLink>
      </div>
    </header>
  );
}
