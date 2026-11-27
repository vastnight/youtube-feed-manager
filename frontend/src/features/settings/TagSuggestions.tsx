import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "@/api/client";
import { Button } from "@/components/ui";

/** AI-proposed tag names: always shown, never added silently (plan §0). */
export function TagSuggestions() {
  const qc = useQueryClient();
  const { data = [] } = useQuery({ queryKey: ["suggestions"], queryFn: () => unwrap(api.GET("/api/tags/suggestions")) });
  const decide = useMutation({
    mutationFn: (v: { id: number; action: "accept" | "reject" }) =>
      unwrap(api.POST("/api/tags/suggestions/{sid}/{action}", { params: { path: { sid: v.id, action: v.action } } })),
    onSuccess: () => (qc.invalidateQueries({ queryKey: ["suggestions"] }), qc.invalidateQueries({ queryKey: ["tags"] })),
  });
  if (!data.length) return null;
  return (
    <div className="mb-4 rounded-lg border border-accent/30 bg-accent/5 p-3">
      <p className="mb-2 text-sm">Suggested by AI</p>
      {data.map((s) => (
        <div key={s.id} className="flex items-center gap-3 py-1 text-sm">
          <span className="flex-1">
            {s.name} <span className="text-xs text-muted">({s.count}× · e.g. {s.example})</span>
          </span>
          <Button onClick={() => decide.mutate({ id: s.id, action: "accept" })}>Add</Button>
          <Button variant="ghost" onClick={() => decide.mutate({ id: s.id, action: "reject" })}>Dismiss</Button>
        </div>
      ))}
    </div>
  );
}
