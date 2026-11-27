import { useState } from "react";
import { Check, Plus } from "lucide-react";
import { useCreateTag, useTags } from "@/api/hooks";
import { Input } from "@/components/ui";
import { cn } from "@/lib/cn";

/** Popover body: toggle a channel's tags, or create a new one. */
export function TagEditor({ selected, onChange }: { selected: number[]; onChange: (ids: number[]) => void }) {
  const { data: tags = [] } = useTags();
  const create = useCreateTag();
  const [q, setQ] = useState("");
  const shown = tags.filter((t) => t.name.toLowerCase().includes(q.toLowerCase()));
  const exact = tags.some((t) => t.name.toLowerCase() === q.trim().toLowerCase());
  const toggle = (id: number) =>
    onChange(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);

  return (
    <div className="w-60 rounded-lg border border-line bg-surface-2 p-2 shadow-xl">
      <Input autoFocus placeholder="Find or create a tag" value={q} onChange={(e) => setQ(e.target.value)} className="mb-2 w-full" />
      <ul className="max-h-60 overflow-auto">
        {shown.map((t) => (
          <li key={t.id}>
            <button
              type="button"
              onClick={() => toggle(t.id)}
              className="flex w-full items-center gap-2 rounded px-2 py-1 text-left text-sm hover:bg-surface-3"
            >
              <Check className={cn("size-3.5", selected.includes(t.id) ? "text-accent" : "opacity-0")} />
              {t.name}
            </button>
          </li>
        ))}
      </ul>
      {q.trim() && !exact && (
        <button
          type="button"
          className="mt-1 flex w-full items-center gap-2 rounded px-2 py-1 text-sm text-accent hover:bg-surface-3"
          onClick={async () => {
            const tag = await create.mutateAsync(q.trim());
            onChange([...selected, tag.id]);
            setQ("");
          }}
        >
          <Plus className="size-3.5" /> Create “{q.trim()}”
        </button>
      )}
    </div>
  );
}
