import { isChannelId, isVideoId } from "@/lib/format";

export type Part =
  | { kind: "text"; text: string }
  | { kind: "channel"; id: string; label: string }
  | { kind: "video"; id: string; label: string };

const TOKEN = /\[\[(channel|video):([A-Za-z0-9_-]+)\|([^\]]{1,200})\]\]/g;

/** Splits a chat answer into text and links the app builds itself from validated IDs. */
export function parseAnswer(text: string): Part[] {
  const parts: Part[] = [];
  let last = 0;
  for (const m of text.matchAll(TOKEN)) {
    const [whole, kind, id, label] = m;
    const valid = kind === "channel" ? isChannelId(id) : isVideoId(id);
    if (m.index > last) parts.push({ kind: "text", text: text.slice(last, m.index) });
    parts.push(valid ? { kind: kind as "channel" | "video", id, label } : { kind: "text", text: label });
    last = m.index + whole.length;
  }
  if (last < text.length) parts.push({ kind: "text", text: text.slice(last) });
  return parts;
}
