import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { MessageCircle, Send, Trash2 } from "lucide-react";
import { api, unwrap } from "@/api/client";
import { Button, Input } from "@/components/ui";
import { cn } from "@/lib/cn";
import { videoUrl } from "@/lib/format";
import { parseAnswer } from "./chatLinks";

const EXAMPLES = [
  "Which cooking channel did I watch a lot last spring?",
  "Who stopped posting?",
  "Something light to watch, under 20 minutes",
];

/** "Ask about your channels" (plan §1a.7). Answers are plain text plus app-built links. */
export function ChatPanel() {
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const { data: messages = [] } = useQuery({ queryKey: ["chat"], queryFn: () => unwrap(api.GET("/api/chat")) });
  const { data: ai } = useQuery({ queryKey: ["ai-status"], queryFn: () => unwrap(api.GET("/api/ai/status")) });
  const ask = useMutation({
    mutationFn: (message: string) => unwrap(api.POST("/api/chat", { body: { message } })),
    onSettled: () => qc.invalidateQueries({ queryKey: ["chat"] }),
  });
  const clear = useMutation({
    mutationFn: () => unwrap(api.DELETE("/api/chat")),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["chat"] }),
  });
  useEffect(() => end.current?.scrollIntoView({ block: "end" }), [messages.length, ask.isPending]);
  const unavailable = !ai?.enabled ? "Turn on AI in Settings to ask questions." : ai.state === "paused" ? ai.message : null;
  const send = (q: string) => {
    if (!q.trim() || ask.isPending) return;
    ask.mutate(q.trim());
    setText("");
  };

  return (
    <aside className="sticky top-20 flex h-[calc(100vh-7rem)] w-[360px] shrink-0 flex-col rounded-xl border border-line bg-surface-1">
      <div className="flex items-center gap-2 border-b border-line px-4 py-3">
        <MessageCircle className="size-4 text-accent" />
        <span className="text-sm font-medium">Ask about your channels</span>
        {messages.length > 0 && (
          <button className="ml-auto text-muted hover:text-fg" title="Clear chat" onClick={() => clear.mutate()}>
            <Trash2 className="size-4" />
          </button>
        )}
      </div>
      <div className="flex-1 space-y-3 overflow-y-auto p-4 text-sm">
        {messages.length === 0 &&
          EXAMPLES.map((e) => (
            <button key={e} disabled={!!unavailable} onClick={() => send(e)} className="block w-full rounded-lg border border-line px-3 py-2 text-left text-muted hover:text-fg disabled:opacity-50">
              {e}
            </button>
          ))}
        {messages.map((m) => (
          <div key={m.id} className={cn("whitespace-pre-wrap rounded-lg px-3 py-2", m.role === "user" ? "ml-8 bg-accent/15" : "mr-4 bg-surface-3")}>
            {m.role === "user" ? m.content : <Answer text={m.content} />}
          </div>
        ))}
        {ask.isPending && <div className="mr-4 animate-pulse rounded-lg bg-surface-3 px-3 py-2 text-muted">Looking it up…</div>}
        {ask.isError && <p className="text-xs text-danger">{(ask.error as Error).message}</p>}
        <div ref={end} />
      </div>
      <form className="flex gap-2 border-t border-line p-3" onSubmit={(e) => (e.preventDefault(), send(text))}>
        <Input
          className="flex-1"
          placeholder={unavailable ?? "Ask a question"}
          disabled={!!unavailable}
          value={text}
          maxLength={1000}
          onChange={(e) => setText(e.target.value)}
        />
        <Button type="submit" variant="primary" disabled={!!unavailable || !text.trim() || ask.isPending} aria-label="Send">
          <Send className="size-4" />
        </Button>
      </form>
    </aside>
  );
}

function Answer({ text }: { text: string }) {
  return (
    <>
      {parseAnswer(text).map((p, i) => {
        if (p.kind === "text") return <span key={i}>{p.text}</span>;
        if (p.kind === "channel")
          return <Link key={i} to={`/feed?channel=${p.id}`} className="text-accent hover:underline">{p.label}</Link>;
        return (
          <a key={i} href={videoUrl(p.id) ?? "#"} target="_blank" rel="noopener noreferrer" className="text-accent hover:underline">
            {p.label}
          </a>
        );
      })}
    </>
  );
}
