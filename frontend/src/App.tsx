import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { cn } from "@/lib/cn";
import { ChannelsPage } from "@/features/channels/ChannelsPage";

const NAV = [
  { to: "/feed", label: "Feed" },
  { to: "/channels", label: "Channels" },
  { to: "/usage", label: "Usage" },
];

export default function App() {
  return (
    <div className="flex min-h-full flex-col">
      <header className="sticky top-0 z-30 flex h-14 items-center gap-6 border-b border-line bg-ink/90 px-6 backdrop-blur">
        <span className="text-[15px] font-semibold tracking-tight">Subfeed</span>
        <nav className="flex gap-1">
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              className={({ isActive }) =>
                cn(
                  "rounded-md px-3 py-1.5 text-sm transition-colors duration-200",
                  isActive ? "bg-surface-3 text-fg" : "text-muted hover:text-fg",
                )
              }
            >
              {n.label}
            </NavLink>
          ))}
        </nav>
        <NavLink to="/settings" className="ml-auto text-sm text-muted hover:text-fg">
          Settings
        </NavLink>
      </header>
      <main className="flex-1">
        <Routes>
          <Route path="/" element={<Navigate to="/feed" replace />} />
          <Route path="/feed" element={<Placeholder title="Feed" />} />
          <Route path="/channels" element={<ChannelsPage />} />
          <Route path="/usage" element={<Placeholder title="Usage" />} />
          <Route path="/settings" element={<Placeholder title="Settings" />} />
        </Routes>
      </main>
    </div>
  );
}

function Placeholder({ title }: { title: string }) {
  return <div className="p-8 text-muted">{title} is coming soon.</div>;
}
