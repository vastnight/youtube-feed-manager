import { useEffect, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Tags } from "lucide-react";
import { api, unwrap } from "@/api/client";
import type { Video } from "@/api/types";
import { TagEditor } from "@/features/channels/TagEditor";

/** Manual corrections for video-level AI: mood and tags. Corrections always win. */
export function VideoAiControls({ video: v }: { video: Video }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const refresh = () => qc.invalidateQueries({ queryKey: ["videos"] });
  const mood = useMutation({
    mutationFn: (m: "light" | "neutral" | "heavy" | null) =>
      unwrap(api.PUT("/api/videos/{video_id}/mood", { params: { path: { video_id: v.id } }, body: { mood: m } })),
    onSuccess: refresh,
  });
  const tags = useMutation({
    mutationFn: (tag_ids: number[]) =>
      unwrap(api.PUT("/api/videos/{video_id}/tags", { params: { path: { video_id: v.id } }, body: { tag_ids } })),
    onSuccess: refresh,
  });
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  return (
    <div ref={ref} className="relative flex items-center gap-2">
      {!v.classified && <span className="text-[11px] text-muted" title="Not classified by AI yet">not classified yet</span>}
      <select
        aria-label="Mood"
        value={v.mood ?? ""}
        onChange={(e) => mood.mutate((e.target.value || null) as "light" | "neutral" | "heavy" | null)}
        className="rounded border border-line bg-surface-1 px-1 py-0.5 text-[11px] text-muted"
      >
        <option value="">mood?</option>
        <option value="light">light</option>
        <option value="neutral">neutral</option>
        <option value="heavy">heavy</option>
      </select>
      <button title="Edit this video's tags" className="text-muted hover:text-fg" onClick={() => setOpen((o) => !o)}>
        <Tags className="size-4" />
      </button>
      {open && (
        <div className="absolute right-0 top-full z-20 mt-1">
          <TagEditor selected={v.tag_ids} onChange={(ids) => tags.mutate(ids)} />
        </div>
      )}
    </div>
  );
}
