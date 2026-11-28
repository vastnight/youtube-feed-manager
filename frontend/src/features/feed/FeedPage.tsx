import { useEffect, useMemo, useRef, useState } from "react";
import { useInfiniteQuery, useMutation, useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { BookmarkCheck, CircleCheck, Feather, LayoutGrid, List, Mountain, Rows3, Search, X } from "lucide-react";
import { api, unwrap } from "@/api/client";
import { useTags } from "@/api/hooks";
import type { Video } from "@/api/types";
import { Button, Chip, Input, Segmented, Select } from "@/components/ui";
import { type CardProps, CompactTable, GridCard, ListRow } from "./VideoCard";
import { GoodPick } from "./GoodPick";
import { useFeedActions } from "./useFeedActions";

type Layout = "grid" | "list" | "compact";
type Range = "1" | "3" | "7" | "30";

export function FeedPage() {
  const [params, setParams] = useSearchParams();
  const channel = params.get("channel");
  const { data: tags = [] } = useTags();
  const tagName = useMemo(() => new Map(tags.map((t) => [t.id, t.name])), [tags]);
  const { data: prefs } = useQuery({ queryKey: ["prefs"], queryFn: () => unwrap(api.GET("/api/prefs")) });

  const [tagIds, setTagIds] = useState<number[]>([]);
  const [format, setFormat] = useState<"video" | "short">("video");
  const [range, setRange] = useState<Range>("7");
  const [sort, setSort] = useState<"relevance" | "newest">("relevance");
  const [mood, setMood] = useState("");
  const [unwatched, setUnwatched] = useState(true);
  const [q, setQ] = useState("");
  const [layout, setLayoutState] = useState<Layout>("grid");
  const [selected, setSelected] = useState<string[]>([]);
  const { open, setState } = useFeedActions();

  useEffect(() => {
    const l = (prefs as Record<string, unknown> | undefined)?.feed_layout;
    if (l === "grid" || l === "list" || l === "compact") setLayoutState(l);
  }, [prefs]);
  const savePref = useMutation({
    mutationFn: (value: Layout) => unwrap(api.PUT("/api/prefs/{key}", { params: { path: { key: "feed_layout" } }, body: { value } })),
  });
  const setLayout = (l: Layout) => (setLayoutState(l), savePref.mutate(l));

  const publishedAfter = useMemo(
    () => new Date(Date.now() - Number(range) * 86400_000).toISOString(),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [range],
  );
  const query = {
    format,
    tag_ids: tagIds,
    channel_ids: channel ? [channel] : [],
    published_after: publishedAfter,
    state: unwatched ? ("unwatched" as const) : ("any" as const),
    mood: mood || undefined,
    q,
    sort,
  };
  const feed = useInfiniteQuery({
    queryKey: ["videos", query],
    queryFn: ({ pageParam }) =>
      unwrap(api.GET("/api/videos", { params: { query: { ...query, cursor: pageParam ?? undefined, limit: 48 } } })),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
    placeholderData: (prev) => prev,
  });
  const first = feed.data?.pages[0];
  const videos: Video[] = feed.data?.pages.flatMap((p) => p.items) ?? [];

  const sentinel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = sentinel.current;
    if (!el) return;
    const io = new IntersectionObserver((es) => {
      if (es[0].isIntersecting && feed.hasNextPage && !feed.isFetchingNextPage) feed.fetchNextPage();
    });
    io.observe(el);
    return () => io.disconnect();
  }, [feed]);

  const toggle = (id: string) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));
  const cards: CardProps[] = videos.map((v) => ({
    video: v,
    tagName,
    videoAi: !!first?.has_mood,
    selected: selected.includes(v.id),
    selecting: selected.length > 0,
    onToggle: () => toggle(v.id),
    onOpen: () => open([v.id]),
    onState: (s) => setState.mutate({ ids: [v.id], ...s }),
  }));
  const channelTitle = channel ? videos.find((v) => v.channel_id === channel)?.channel_title ?? "this channel" : null;

  return (
    <div className="pb-24">
      <div className="sticky top-14 z-20 space-y-3 border-b border-line bg-ink/95 px-6 py-3 backdrop-blur">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2 size-4 text-muted" />
            <Input className="w-56 pl-8" placeholder="Search titles, channels" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          {channel && (
            <Chip active onClick={() => setParams({})}>
              <span className="flex items-center gap-1">{channelTitle} <X className="size-3" /></span>
            </Chip>
          )}
          <Segmented value={format} onChange={setFormat} options={[{ value: "video", label: "Videos" }, { value: "short", label: "Shorts" }]} />
          <Select value={range} onChange={(e) => setRange(e.target.value as Range)} aria-label="Date range">
            <option value="1">Last 24 h</option>
            <option value="3">Last 3 days</option>
            <option value="7">Last week</option>
            <option value="30">Last 30 days</option>
          </Select>
          <Select value={sort} onChange={(e) => setSort(e.target.value as "relevance" | "newest")} aria-label="Sort">
            <option value="relevance">Best for you</option>
            <option value="newest">Newest</option>
          </Select>
          {first?.has_mood && (
            <Select value={mood} onChange={(e) => setMood(e.target.value)} aria-label="Mood">
              <option value="">Any mood</option>
              <option value="light">Light</option>
              <option value="neutral">Neutral</option>
              <option value="not_heavy">Nothing heavy</option>
              <option value="heavy">Heavy</option>
            </Select>
          )}
          <label className="flex items-center gap-1.5 text-sm text-muted">
            <input type="checkbox" className="accent-accent" checked={unwatched} onChange={(e) => setUnwatched(e.target.checked)} />
            Unwatched only
          </label>
          <span className="ml-auto text-sm text-muted">{first?.total ?? 0} videos</span>
          <Segmented<Layout>
            value={layout}
            onChange={setLayout}
            options={[
              { value: "grid", label: <LayoutGrid className="size-4" />, title: "Grid" },
              { value: "list", label: <List className="size-4" />, title: "List" },
              { value: "compact", label: <Rows3 className="size-4" />, title: "Compact" },
            ]}
          />
        </div>
        <div className="flex gap-1.5 overflow-x-auto pb-0.5">
          <Chip active={tagIds.length === 0} onClick={() => setTagIds([])}>All</Chip>
          {tags.filter((t) => t.channel_count > 0).map((t) => (
            <Chip key={t.id} active={tagIds.includes(t.id)} onClick={() => setTagIds((s) => (s.includes(t.id) ? s.filter((x) => x !== t.id) : [...s, t.id]))}>
              {t.name}
            </Chip>
          ))}
        </div>
      </div>

      <div className="px-6 pt-5">
        {sort === "relevance" && videos.length >= 10 && <GoodPick videos={videos} />}
        {(layout === "grid" || format === "short") && (
          <div className={format === "short" ? "grid grid-cols-[repeat(auto-fill,minmax(150px,1fr))] gap-4" : "grid grid-cols-[repeat(auto-fill,minmax(260px,1fr))] gap-x-4 gap-y-6"}>
            {cards.map((c) => <GridCard key={c.video.id} {...c} />)}
          </div>
        )}
        {layout === "list" && format !== "short" && <div className="space-y-1">{cards.map((c) => <ListRow key={c.video.id} {...c} />)}</div>}
        {layout === "compact" && format !== "short" && <CompactTable rows={cards} tags={tags} />}
        {!feed.isLoading && videos.length === 0 && (
          <p className="py-20 text-center text-muted">Nothing matches these filters. Try a wider date range, or sync from the header.</p>
        )}
        <div ref={sentinel} className="h-10" />
        <Legend scores={!!first?.has_scores} mood={!!first?.has_mood} />
      </div>

      {selected.length > 0 && (
        <div className="fixed inset-x-0 bottom-4 z-40 mx-auto flex w-fit items-center gap-3 rounded-xl border border-line bg-surface-3 px-4 py-2.5 shadow-2xl">
          <span className="text-sm">{selected.length} selected</span>
          <Button variant="primary" onClick={() => (open(selected), setSelected([]))}>Open {selected.length} on YouTube</Button>
          <Button onClick={() => (setState.mutate({ ids: selected, watched: true }), setSelected([]))}>Mark watched</Button>
          <Button variant="ghost" onClick={() => setSelected([])}>Clear</Button>
        </div>
      )}
    </div>
  );
}

function Legend({ scores, mood }: { scores: boolean; mood: boolean }) {
  const item = "flex items-center gap-1.5";
  return (
    <footer className="mt-8 flex flex-wrap gap-5 border-t border-line pt-4 text-xs text-muted">
      {scores && <span className={item}><span className="rounded bg-surface-3 px-1 text-score">87</span> match score (hover for why)</span>}
      {mood && <span className={item}><Feather className="size-3.5 text-light" /> light</span>}
      {mood && <span className={item}><Mountain className="size-3.5 text-heavy" /> heavy</span>}
      <span className={item}><BookmarkCheck className="size-3.5 text-accent" /> saved</span>
      <span className={item}><CircleCheck className="size-3.5 text-score" /> watched</span>
      <span className={item}><span className="size-1.5 rounded-full bg-accent" /> channel you've missed</span>
    </footer>
  );
}
