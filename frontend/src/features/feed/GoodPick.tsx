import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api, unwrap } from "@/api/client";
import type { Video } from "@/api/types";
import { Button } from "@/components/ui";

const KEY = "subfeed.pickAskedAt";
const EVERY_MS = 24 * 3600_000;

/** Occasionally asks whether a top-ranked pick was good: feeds precision@10 (plan §7). */
export function GoodPick({ videos }: { videos: Video[] }) {
  const [rank] = useState(() => Math.floor(Math.random() * 10));
  const [hidden, setHidden] = useState(() => Date.now() - Number(localStorage.getItem(KEY) ?? 0) < EVERY_MS);
  const send = useMutation({
    mutationFn: (good: boolean) => unwrap(api.POST("/api/feedback/pick", { body: { video_id: videos[rank].id, rank, good } })),
  });
  const v = videos[rank];
  if (hidden || !v || v.score == null) return null;
  const answer = (good: boolean | null) => {
    localStorage.setItem(KEY, String(Date.now()));
    setHidden(true);
    if (good !== null) send.mutate(good);
  };
  return (
    <div className="mb-4 flex items-center gap-3 rounded-lg border border-line bg-surface-1 px-4 py-2 text-sm">
      <span className="flex-1">
        Is <b>{v.title}</b> a good pick for you?
      </span>
      <Button onClick={() => answer(true)}>Yes</Button>
      <Button onClick={() => answer(false)}>No</Button>
      <Button variant="ghost" onClick={() => answer(null)}>Skip</Button>
    </div>
  );
}
