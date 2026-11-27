import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "./client";

export const useTags = () =>
  useQuery({ queryKey: ["tags"], queryFn: () => unwrap(api.GET("/api/tags")) });

export const useAuth = () =>
  useQuery({ queryKey: ["auth"], queryFn: () => unwrap(api.GET("/api/auth/status")) });

export const useAppSettings = () =>
  useQuery({ queryKey: ["settings"], queryFn: () => unwrap(api.GET("/api/settings")) });

export function useSyncStatus() {
  return useQuery({
    queryKey: ["sync"],
    queryFn: () => unwrap(api.GET("/api/sync/status")),
    refetchInterval: (q) => (q.state.data?.running ? 2000 : 30_000),
  });
}

export function useStartSync() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/api/sync")),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sync"] }),
  });
}

export function useCreateTag() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (name: string) => unwrap(api.POST("/api/tags", { body: { name, description: "" } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tags"] }),
  });
}
