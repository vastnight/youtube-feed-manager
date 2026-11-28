import { Bookmark, BookmarkCheck, Check, CircleCheck, EyeOff, Feather, Mountain } from "lucide-react";
import type { Tag, Video } from "@/api/types";
import { VideoAiControls } from "./VideoAiControls";
import { cn } from "@/lib/cn";
import { compact, duration, thumbUrl, timeAgo } from "@/lib/format";

export type CardProps = {
  video: Video;
  selected: boolean;
  selecting: boolean;
  onToggle: () => void;
  onOpen: () => void;
  onState: (s: { watched?: boolean; saved?: boolean; hidden?: boolean }) => void;
  tagName: Map<number, string>;
  videoAi?: boolean;
};

export function MoodIcon({ mood }: { mood: string | null | undefined }) {
  if (mood === "light") return <Feather className="size-3.5 text-light" aria-label="Light" />;
  if (mood === "heavy") return <Mountain className="size-3.5 text-heavy" aria-label="Heavy" />;
  return null;
}

export function Score({ v }: { v: Video }) {
  if (v.score == null) return null;
  return (
    <span className="rounded bg-ink/80 px-1.5 py-0.5 text-[11px] font-semibold text-score" title={v.reasons.join("\n") || "Match score"}>
      {v.score}
    </span>
  );
}

function HoverActions({ video: v, onState }: Pick<CardProps, "video" | "onState">) {
  const btn = "grid size-7 place-items-center rounded-md bg-ink/85 text-fg hover:bg-accent hover:text-ink";
  return (
    <div className="absolute bottom-2 right-2 flex gap-1 opacity-0 transition-opacity duration-200 group-hover:opacity-100">
      <button className={btn} title={v.watched ? "Mark unwatched" : "Mark watched"} onClick={(e) => (e.stopPropagation(), onState({ watched: !v.watched }))}>
        <Check className="size-4" />
      </button>
      <button className={btn} title={v.saved ? "Unsave" : "Save"} onClick={(e) => (e.stopPropagation(), onState({ saved: !v.saved }))}>
        {v.saved ? <BookmarkCheck className="size-4" /> : <Bookmark className="size-4" />}
      </button>
      <button className={btn} title="Not interested (hide)" onClick={(e) => (e.stopPropagation(), onState({ hidden: !v.hidden }))}>
        <EyeOff className="size-4" />
      </button>
    </div>
  );
}

function Checkbox({ checked, visible, onToggle }: { checked: boolean; visible: boolean; onToggle: () => void }) {
  return (
    <button
      role="checkbox"
      aria-checked={checked}
      aria-label="Select"
      onClick={(e) => (e.stopPropagation(), onToggle())}
      className={cn(
        "absolute left-2 top-2 grid size-5 place-items-center rounded border transition-opacity duration-200",
        checked ? "border-accent bg-accent text-ink" : "border-fg/60 bg-ink/60",
        visible || checked ? "opacity-100" : "opacity-0 group-hover:opacity-100",
      )}
    >
      {checked && <Check className="size-3.5" />}
    </button>
  );
}

export function GridCard(p: CardProps) {
  const v = p.video;
  const short = v.format === "short";
  return (
    <article
      className={cn(
        "group cursor-pointer transition-transform duration-200 hover:-translate-y-0.5",
        v.watched && "opacity-60 hover:opacity-100",
      )}
      onClick={p.selecting ? p.onToggle : p.onOpen}
    >
      <div className={cn("relative overflow-hidden rounded-lg bg-surface-3", short ? "aspect-[9/16]" : "aspect-video", p.selected && "ring-2 ring-accent")}>
        <img src={thumbUrl(v.id)} alt="" loading="lazy" referrerPolicy="no-referrer" className="size-full object-cover" />
        <Checkbox checked={p.selected} visible={p.selecting} onToggle={p.onToggle} />
        <div className="absolute right-2 top-2 flex items-center gap-1">
          <Score v={v} />
          {v.mood && v.mood !== "neutral" && (
            <span className="rounded bg-ink/80 p-1"><MoodIcon mood={v.mood} /></span>
          )}
          {v.saved && <span className="rounded bg-ink/80 p-1"><BookmarkCheck className="size-3.5 text-accent" /></span>}
        </div>
        {v.watched && <CircleCheck className="absolute bottom-2 left-2 size-4 text-score" aria-label="Watched" />}
        {v.duration_s != null && (
          <span className="absolute bottom-2 right-2 rounded bg-ink/85 px-1.5 py-0.5 text-[11px] group-hover:opacity-0">{duration(v.duration_s)}</span>
        )}
        <HoverActions video={v} onState={p.onState} />
      </div>
      <h3 className="mt-2 line-clamp-2 text-sm font-medium leading-snug">{v.title}</h3>
      <p className="mt-0.5 flex items-center gap-1.5 text-xs text-muted">
        {v.channel_title}
        {v.missed_channel && <span className="size-1.5 rounded-full bg-accent" title="From a channel you've missed" />}
      </p>
      <p className="text-xs text-muted">
        {v.view_count != null && `${compact(v.view_count)} views · `}
        {timeAgo(v.published_at)}
      </p>
    </article>
  );
}

export function ListRow(p: CardProps) {
  const v = p.video;
  return (
    <article className={cn("group flex cursor-pointer gap-4 rounded-lg p-2 transition-colors duration-200 hover:bg-surface-2", p.selected && "bg-accent/10", v.watched && "opacity-60")} onClick={p.selecting ? p.onToggle : p.onOpen}>
      <div className="relative aspect-video w-44 shrink-0 overflow-hidden rounded-md bg-surface-3">
        <img src={thumbUrl(v.id)} alt="" loading="lazy" referrerPolicy="no-referrer" className="size-full object-cover" />
        <Checkbox checked={p.selected} visible={p.selecting} onToggle={p.onToggle} />
        {v.duration_s != null && <span className="absolute bottom-1 right-1 rounded bg-ink/85 px-1 text-[11px]">{duration(v.duration_s)}</span>}
      </div>
      <div className="min-w-0 flex-1">
        <h3 className="line-clamp-1 font-medium">{v.title}</h3>
        <p className="text-xs text-muted">
          {v.channel_title} · {timeAgo(v.published_at)}
        </p>
        <div className="mt-2 flex flex-wrap gap-1">
          {v.tag_ids.map((id) => (
            <span key={id} className="rounded-full bg-surface-3 px-2 py-0.5 text-[11px] text-muted">{p.tagName.get(id)}</span>
          ))}
        </div>
      </div>
      <div className="flex items-start gap-2" onClick={(e) => e.stopPropagation()}>
        <Score v={v} />
        {p.videoAi && <VideoAiControls video={v} />}
        <button className="text-muted hover:text-accent" title={v.saved ? "Unsave" : "Save"} onClick={(e) => (e.stopPropagation(), p.onState({ saved: !v.saved }))}>
          {v.saved ? <BookmarkCheck className="size-4 text-accent" /> : <Bookmark className="size-4" />}
        </button>
      </div>
    </article>
  );
}

export function CompactTable({ rows, tags: _tags }: { rows: CardProps[]; tags: Tag[] }) {
  return (
    <table className="w-full text-sm">
      <thead className="text-left text-xs uppercase tracking-wide text-muted">
        <tr>
          <th className="w-8 px-2 py-2" />
          <th className="px-2 py-2 font-medium">Match</th>
          <th className="px-2 py-2 font-medium">Title</th>
          <th className="px-2 py-2 font-medium">Channel</th>
          <th className="px-2 py-2 font-medium">Published</th>
          <th className="px-2 py-2 text-right font-medium">Length</th>
          <th className="px-2 py-2 font-medium">Mood</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((p) => (
          <tr key={p.video.id} className={cn("cursor-pointer border-t border-line hover:bg-surface-2", p.selected && "bg-accent/10", p.video.watched && "text-muted")} onClick={p.selecting ? p.onToggle : p.onOpen}>
            <td className="px-2 py-1.5" onClick={(e) => (e.stopPropagation(), p.onToggle())}>
              <input type="checkbox" checked={p.selected} readOnly className="accent-accent" aria-label="Select" />
            </td>
            <td className="px-2 py-1.5 text-score">{p.video.score ?? ""}</td>
            <td className="max-w-md truncate px-2 py-1.5">{p.video.title}</td>
            <td className="px-2 py-1.5 text-muted">{p.video.channel_title}</td>
            <td className="px-2 py-1.5 text-muted">{timeAgo(p.video.published_at)}</td>
            <td className="px-2 py-1.5 text-right text-muted">{duration(p.video.duration_s)}</td>
            <td className="px-2 py-1.5"><MoodIcon mood={p.video.mood} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
