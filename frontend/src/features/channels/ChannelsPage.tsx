import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Search, Tag as TagIcon, ThumbsDown } from "lucide-react";
import { api, unwrap } from "@/api/client";
import { useTags } from "@/api/hooks";
import type { Channel } from "@/api/types";
import { Input, Segmented, Select } from "@/components/ui";
import { compact, timeAgo } from "@/lib/format";
import { TagEditor } from "./TagEditor";

type View = "all" | "missed" | "quiet" | "new";
type Sort = "latest" | "az" | "last_watched" | "unwatched";

export function ChannelsPage({ aside }: { aside?: React.ReactNode }) {
  const [q, setQ] = useState("");
  const [view, setView] = useState<View>("all");
  const [sort, setSort] = useState<Sort>("latest");
  const { data: tags = [] } = useTags();
  const tagName = new Map(tags.map((t) => [t.id, t.name]));
  const { data: channels = [], isLoading } = useQuery({
    queryKey: ["channels", q, view, sort],
    queryFn: () => unwrap(api.GET("/api/channels", { params: { query: { q, view, sort } } })),
    placeholderData: (prev) => prev,
  });

  return (
    <div className="flex gap-6 p-6">
      <div className="min-w-0 flex-1">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2 size-4 text-muted" />
            <Input className="w-64 pl-8" placeholder="Search channels" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <Segmented<View>
            value={view}
            onChange={setView}
            options={[
              { value: "all", label: "All" },
              { value: "missed", label: "Missed", title: "Channels you used to watch, with uploads you haven't opened in 4+ weeks" },
              { value: "quiet", label: "Gone quiet", title: "No upload in 3+ months" },
              { value: "new", label: "New uploads", title: "Uploads in the last 7 days" },
            ]}
          />
          <Select value={sort} onChange={(e) => setSort(e.target.value as Sort)} aria-label="Sort">
            <option value="latest">Latest upload</option>
            <option value="az">A–Z</option>
            <option value="last_watched">Last watched</option>
            <option value="unwatched">Most unwatched</option>
          </Select>
          <span className="ml-auto text-sm text-muted">{channels.length} channels</span>
        </div>
        <div className="overflow-hidden rounded-xl border border-line">
          <table className="w-full text-sm">
            <thead className="bg-surface-1 text-left text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="px-4 py-2.5 font-medium">Channel</th>
                <th className="px-4 py-2.5 font-medium">Tags</th>
                <th className="px-4 py-2.5 font-medium">Latest upload</th>
                <th className="px-4 py-2.5 font-medium">Last watched</th>
                <th className="px-4 py-2.5 text-right font-medium">Unwatched</th>
                <th className="w-8" />
              </tr>
            </thead>
            <tbody>
              {channels.map((c) => (
                <ChannelRow key={c.id} channel={c} tagName={tagName} />
              ))}
              {!isLoading && channels.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-muted">
                    No channels here. Import your subscriptions from Settings.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
      {aside}
    </div>
  );
}

function ChannelRow({ channel: c, tagName }: { channel: Channel; tagName: Map<number, string> }) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLTableCellElement>(null);
  const save = useMutation({
    mutationFn: (tag_ids: number[]) =>
      unwrap(api.PUT("/api/channels/{channel_id}/tags", { params: { path: { channel_id: c.id } }, body: { tag_ids } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["channels"] }),
  });
  const less = useMutation({
    mutationFn: (less_of_this: boolean) =>
      unwrap(api.PATCH("/api/channels/{channel_id}", { params: { path: { channel_id: c.id } }, body: { less_of_this } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["channels"] }),
  });
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  return (
    <tr className="group border-t border-line bg-surface-2/40 transition-colors duration-200 hover:bg-surface-2">
      <td className="px-4 py-2.5">
        <button className="flex items-center gap-3 text-left" onClick={() => navigate(`/feed?channel=${c.id}`)} title="Show this channel's videos">
          {c.thumbnail_url ? (
            <img src={c.thumbnail_url} alt="" className="size-8 rounded-full" loading="lazy" referrerPolicy="no-referrer" />
          ) : (
            <span className="grid size-8 place-items-center rounded-full bg-surface-3 text-xs">{c.title.slice(0, 1)}</span>
          )}
          <span>
            <span className="flex items-center gap-1.5 font-medium">
              {c.title}
              {c.missed && <span className="size-1.5 rounded-full bg-accent" title="Missed" />}
            </span>
            {c.subscriber_count != null && <span className="text-xs text-muted">{compact(c.subscriber_count)} subscribers</span>}
          </span>
        </button>
      </td>
      <td className="relative px-4 py-2.5" ref={ref}>
        <button className="flex flex-wrap items-center gap-1" onClick={() => setOpen((o) => !o)} title="Edit tags">
          {c.tag_ids.length === 0 && (
            <span className="flex items-center gap-1 text-xs text-muted">
              <TagIcon className="size-3" /> Add tags
            </span>
          )}
          {c.tag_ids.map((id) => (
            <span key={id} className="rounded-full bg-surface-3 px-2 py-0.5 text-xs">{tagName.get(id)}</span>
          ))}
        </button>
        {open && (
          <div className="absolute left-4 top-full z-20 mt-1">
            <TagEditor selected={c.tag_ids} onChange={(ids) => save.mutate(ids)} />
          </div>
        )}
      </td>
      <td className="px-4 py-2.5 text-muted">{timeAgo(c.last_upload_at)}</td>
      <td className="px-4 py-2.5 text-muted">{timeAgo(c.last_watched_at)}</td>
      <td className="px-4 py-2.5 text-right">{c.unwatched_count || ""}</td>
      <td className="px-2 py-2.5">
        <button
          title={c.less_of_this ? "Ranked lower. Click to undo" : "Less of this channel"}
          onClick={() => less.mutate(!c.less_of_this)}
          className={c.less_of_this ? "text-heavy" : "text-muted opacity-0 group-hover:opacity-100"}
        >
          <ThumbsDown className="size-4" />
        </button>
      </td>
    </tr>
  );
}
