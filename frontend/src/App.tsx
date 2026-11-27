import { useEffect } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useAppSettings, useAuth } from "@/api/hooks";
import { Header } from "@/components/Header";
import { ToastProvider } from "@/components/Toast";
import { Button } from "@/components/ui";
import { ChannelsPage } from "@/features/channels/ChannelsPage";
import { FeedPage } from "@/features/feed/FeedPage";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { UsagePage } from "@/features/usage/UsagePage";
import { ChatPanel } from "@/features/channels/ChatPanel";

export default function App() {
  const { data: settings } = useAppSettings();
  useEffect(() => {
    document.documentElement.dataset.reduceMotion = String(!!settings?.reduce_motion);
  }, [settings?.reduce_motion]);

  return (
    <ToastProvider>
      <div className="flex min-h-full flex-col">
        <Header />
        <main className="flex-1">
          <SignInGate>
            <Routes>
              <Route path="/" element={<Navigate to="/feed" replace />} />
              <Route path="/feed" element={<FeedPage />} />
              <Route path="/channels" element={<ChannelsPage aside={<ChatPanel />} />} />
              <Route path="/usage" element={<UsagePage />} />
              <Route path="/settings" element={<SettingsPage />} />
            </Routes>
          </SignInGate>
        </main>
      </div>
    </ToastProvider>
  );
}

/** When Google rejects the sign-in, page loads go to a screen that says why (plan §4.1).
 * The library stays readable: the user can continue without syncing. */
function SignInGate({ children }: { children: React.ReactNode }) {
  const { data: auth } = useAuth();
  const { pathname } = useLocation();
  const dismissed = sessionStorage.getItem("subfeed.expiredSeen") === "1";
  if (auth?.status !== "expired" || dismissed || pathname === "/settings") return <>{children}</>;
  return (
    <div className="mx-auto mt-24 max-w-md space-y-4 rounded-xl border border-line bg-surface-1 p-8 text-center">
      <h1 className="text-lg font-semibold">Sign in again</h1>
      <p className="text-sm text-muted">{auth.reason} Syncing is paused until you do. Your library and watched state are untouched.</p>
      <div className="flex justify-center gap-2">
        <Button variant="primary" onClick={() => (window.location.href = "/settings")}>Sign in again</Button>
        <Button variant="ghost" onClick={() => (sessionStorage.setItem("subfeed.expiredSeen", "1"), window.location.reload())}>
          Browse without syncing
        </Button>
      </div>
    </div>
  );
}
