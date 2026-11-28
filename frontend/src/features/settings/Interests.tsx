import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Star, ThumbsDown } from "lucide-react";
import { api, unwrap } from "@/api/client";
import { Card } from "@/components/ui";
import { cn } from "@/lib/cn";

/** Stars give relevance a head start before there's watch history (cold start, plan §7). */
export function Interests() {
  const qc = useQueryClient();
  const { data = [] } = useQuery({ queryKey: ["interests"], queryFn: () => unwrap(api.GET("/api/interests")) });
  const { data: picks } = useQuery({ queryKey: ["picks"], queryFn: () => unwrap(api.GET("/api/feedback/pick")) });
  const set = useMutation({
    mutationFn: (v: { tag_id: number; explicit: -1 | 0 | 1 }) =>
      unwrap(api.PUT("/api/interests/{tag_id}", { params: { path: { tag_id: v.tag_id } }, body: { explicit: v.explicit } })),
    onSuccess: () => (qc.invalidateQueries({ queryKey: ["interests"] }), qc.invalidateQueries({ queryKey: ["videos"] })),
  });
  return (
    <Card>
      <h2 className="mb-1 font-medium">Interests</h2>
      <p className="mb-3 text-sm text-muted">
        The match score comes mostly from what you watch. Star topics you want more of, or mark ones you want less of.
        {picks?.precision_at_10 != null &&
          ` Top-10 picks you rated good: ${Math.round(picks.precision_at_10 * 100)}% (${picks.good}/${picks.answered}).`}
      </p>
      <div className="grid grid-cols-2 gap-x-6 sm:grid-cols-3">
        {data.map((i) => (
          <div key={i.tag_id} className="flex items-center gap-2 py-1 text-sm">
            <button title="Star" onClick={() => set.mutate({ tag_id: i.tag_id, explicit: i.explicit === 1 ? 0 : 1 })}>
              <Star className={cn("size-4", i.explicit === 1 ? "fill-light text-light" : "text-muted")} />
            </button>
            <button title="Less of this" onClick={() => set.mutate({ tag_id: i.tag_id, explicit: i.explicit === -1 ? 0 : -1 })}>
              <ThumbsDown className={cn("size-4", i.explicit === -1 ? "text-heavy" : "text-muted")} />
            </button>
            <span className="flex-1 truncate">{i.name}</span>
            <span className="h-1.5 w-12 overflow-hidden rounded-full bg-surface-3">
              <span className="block h-full bg-score" style={{ width: `${i.weight * 100}%` }} />
            </span>
          </div>
        ))}
      </div>
    </Card>
  );
}
