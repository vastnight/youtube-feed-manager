import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "@/api/client";
import { useToast } from "@/components/Toast";
import { videoUrl } from "@/lib/format";

const POPUP_HINT_KEY = "subfeed.popupHintShown";

export function useFeedActions() {
  const qc = useQueryClient();
  const toast = useToast();
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["videos"] });
    qc.invalidateQueries({ queryKey: ["channels"] });
  };

  const setState = useMutation({
    mutationFn: (v: { ids: string[]; watched?: boolean; saved?: boolean; hidden?: boolean }) =>
      unwrap(api.POST("/api/videos/state", { body: v })),
    onSuccess: refresh,
  });

  /** Opens tabs synchronously inside the click handler, then records them as watched. */
  function open(ids: string[]) {
    if (ids.length > 10 && !window.confirm(`Open ${ids.length} videos in new tabs?`)) return;
    for (const id of ids) {
      const url = videoUrl(id);
      if (url) window.open(url, "_blank", "noopener,noreferrer");
    }
    // With noopener, window.open can't tell us whether a tab was blocked, so the pop-up
    // hint is shown once, on the first bulk open.
    if (ids.length > 1 && !localStorage.getItem(POPUP_HINT_KEY)) {
      localStorage.setItem(POPUP_HINT_KEY, "1");
      toast({ text: "Only one tab opened? Allow pop-ups for this site in your browser (one click in the address bar)." });
    }
    unwrap(api.POST("/api/videos/opened", { body: { ids } })).then((r) => {
      refresh();
      toast({
        text: ids.length > 1 ? `Opened ${ids.length} videos, marked watched` : "Marked watched",
        action: {
          label: ids.length > 1 ? `Undo for all ${ids.length}` : "Undo",
          run: () => unwrap(api.POST("/api/videos/opened/undo", { body: { undo_token: r.undo_token } })).then(refresh),
        },
      });
    });
  }

  return { open, setState };
}
