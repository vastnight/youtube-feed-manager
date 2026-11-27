import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "@/api/client";
import { useTags } from "@/api/hooks";
import { Button, Card, Input, Select } from "@/components/ui";
import { useToast } from "@/components/Toast";
import { TagSuggestions } from "./TagSuggestions";

export function TagManager() {
  const { data: tags = [] } = useTags();
  const qc = useQueryClient();
  const toast = useToast();
  const refresh = () => (qc.invalidateQueries({ queryKey: ["tags"] }), qc.invalidateQueries({ queryKey: ["channels"] }));
  const onError = (e: Error) => toast({ text: e.message });
  const rename = useMutation({
    mutationFn: (v: { id: number; name: string }) => unwrap(api.PATCH("/api/tags/{tag_id}", { params: { path: { tag_id: v.id } }, body: { name: v.name } })),
    onSuccess: refresh,
    onError,
  });
  const remove = useMutation({
    mutationFn: (id: number) => unwrap(api.DELETE("/api/tags/{tag_id}", { params: { path: { tag_id: id } } })),
    onSuccess: refresh,
  });
  const merge = useMutation({
    mutationFn: (v: { id: number; into: number }) => unwrap(api.POST("/api/tags/{tag_id}/merge", { params: { path: { tag_id: v.id } }, body: { into_id: v.into } })),
    onSuccess: refresh,
  });
  return (
    <Card>
      <h2 className="mb-1 font-medium">Tags</h2>
      <p className="mb-3 text-sm text-muted">Rename, merge or delete. Add tags to channels from the Channels screen.</p>
      <TagSuggestions />
      <ul className="divide-y divide-line">
        {tags.map((t) => (
          <li key={t.id} className="flex items-center gap-3 py-1.5 text-sm">
            <Input
              defaultValue={t.name}
              className="flex-1"
              onBlur={(e) => e.target.value.trim() && e.target.value !== t.name && rename.mutate({ id: t.id, name: e.target.value.trim() })}
            />
            <span className="w-24 text-xs text-muted">{t.channel_count} channels</span>
            <Select
              value=""
              aria-label={`Merge ${t.name} into`}
              onChange={(e) => e.target.value && window.confirm(`Merge “${t.name}” into another tag?`) && merge.mutate({ id: t.id, into: Number(e.target.value) })}
            >
              <option value="">Merge into…</option>
              {tags.filter((o) => o.id !== t.id).map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </Select>
            <Button variant="ghost" onClick={() => window.confirm(`Delete “${t.name}”?`) && remove.mutate(t.id)}>Delete</Button>
          </li>
        ))}
      </ul>
    </Card>
  );
}
