import { useQuery } from "@tanstack/react-query";
import { NavLink } from "react-router-dom";
import { api, unwrap } from "@/api/client";

/** One clear message when AI is paused (plan §6). */
export function AiStatusBadge() {
  const { data } = useQuery({ queryKey: ["ai-status"], queryFn: () => unwrap(api.GET("/api/ai/status")), refetchInterval: 60_000 });
  if (!data?.enabled || data.state !== "paused") return null;
  return (
    <NavLink to="/settings" className="max-w-sm truncate text-light" title={data.message}>
      {data.message}
    </NavLink>
  );
}
