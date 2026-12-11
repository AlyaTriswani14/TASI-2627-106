// Klien API benchmark pengembangan (contracts/api.md §3.1–§3.8, T113).
import { apiRequest } from "../../lib/api";
import type {
  AvailableManifestItem,
  BenchmarkOptions,
  BenchmarkRecordItem,
  BenchmarkRunCreateBody,
  BenchmarkRunDetail,
  BenchmarkRunListItem,
  DevManifest,
  ManifestDirectory,
  ManifestKind,
  ModelCallItem,
} from "./types";

export function fetchBenchmarkOptions(signal?: AbortSignal): Promise<BenchmarkOptions> {
  return apiRequest<BenchmarkOptions>("/api/benchmark/options", { signal });
}

export function fetchAvailableManifests(signal?: AbortSignal): Promise<{ items: AvailableManifestItem[] }> {
  return apiRequest<{ items: AvailableManifestItem[] }>("/api/benchmark/manifests/available", { signal });
}

export function fetchRegisteredManifests(signal?: AbortSignal): Promise<{ items: DevManifest[] }> {
  return apiRequest<{ items: DevManifest[] }>("/api/benchmark/manifests", { signal });
}

export function registerManifest(
  body: { directory: ManifestDirectory; filename: string; kind: ManifestKind },
  idempotencyKey: string,
): Promise<DevManifest> {
  return apiRequest<DevManifest>("/api/benchmark/manifests", {
    method: "POST",
    body,
    idempotencyKey,
  });
}

export function fetchBenchmarkRuns(
  page: number,
  pageSize = 20,
  signal?: AbortSignal,
): Promise<{ items: BenchmarkRunListItem[]; page: number; page_size: number; total: number }> {
  return apiRequest(`/api/benchmark/runs?page=${page}&page_size=${pageSize}`, { signal });
}

export function createBenchmarkRun(
  body: BenchmarkRunCreateBody,
  idempotencyKey: string,
): Promise<BenchmarkRunDetail> {
  return apiRequest<BenchmarkRunDetail>("/api/benchmark/runs", {
    method: "POST",
    body,
    idempotencyKey,
  });
}

export function fetchBenchmarkRun(runId: string, signal?: AbortSignal): Promise<BenchmarkRunDetail> {
  return apiRequest<BenchmarkRunDetail>(`/api/benchmark/runs/${encodeURIComponent(runId)}`, { signal });
}

export function fetchBenchmarkRecords(
  runId: string,
  params: { configKey?: string; page: number; pageSize?: number },
  signal?: AbortSignal,
): Promise<{ items: BenchmarkRecordItem[]; page: number; page_size: number; total: number }> {
  const query = new URLSearchParams({
    page: String(params.page),
    page_size: String(params.pageSize ?? 20),
  });
  if (params.configKey) query.set("config_key", params.configKey);
  return apiRequest(`/api/benchmark/runs/${encodeURIComponent(runId)}/records?${query.toString()}`, { signal });
}

export function fetchBenchmarkCalls(
  runId: string,
  params: { page: number; pageSize?: number },
  signal?: AbortSignal,
): Promise<{ items: ModelCallItem[]; page: number; page_size: number; total: number }> {
  const query = new URLSearchParams({
    page: String(params.page),
    page_size: String(params.pageSize ?? 20),
  });
  return apiRequest(`/api/benchmark/runs/${encodeURIComponent(runId)}/calls?${query.toString()}`, { signal });
}

export function runManifestDownloadUrl(runId: string): string {
  return `/api/benchmark/runs/${encodeURIComponent(runId)}/manifest`;
}

export function runExportDownloadUrl(runId: string): string {
  return `/api/benchmark/runs/${encodeURIComponent(runId)}/export`;
}
