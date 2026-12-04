// Pembungkus fetch satu origin (research R7, R22; contracts/api.md §1).
// Membedakan kegagalan jaringan ("Koneksi terputus") dari 503 (layanan tidak tersedia) (FR-006).

export type ApiErrorKind =
  | "VALIDATION_ERROR"
  | "ACCESS_DENIED"
  | "REVISION_CONFLICT"
  | "SERVICE_UNAVAILABLE"
  | "UNAUTHENTICATED"
  | "LOGIN_FAILED"
  | "DUPLICATE_REVIEW_REQUIRED"
  | "IDEMPOTENCY_KEY_REUSED"
  | "NETWORK"
  | "UNKNOWN";

export interface FieldError {
  field: string;
  message: string;
}

const KNOWN_CODES: ReadonlySet<string> = new Set([
  "VALIDATION_ERROR",
  "ACCESS_DENIED",
  "REVISION_CONFLICT",
  "SERVICE_UNAVAILABLE",
  "UNAUTHENTICATED",
  "LOGIN_FAILED",
  "DUPLICATE_REVIEW_REQUIRED",
  "IDEMPOTENCY_KEY_REUSED",
]);

export const NETWORK_MESSAGE =
  "Koneksi terputus. Isian Anda belum tersimpan; periksa koneksi lalu coba lagi.";
const UNAVAILABLE_MESSAGE =
  "Layanan tidak tersedia. Isian Anda belum tersimpan; coba lagi beberapa saat.";
const UNKNOWN_MESSAGE = "Terjadi kesalahan yang tidak terduga. Coba lagi beberapa saat.";

const networkListeners = new Set<(online: boolean) => void>();

export function onNetworkStatus(listener: (online: boolean) => void): () => void {
  networkListeners.add(listener);
  return () => {
    networkListeners.delete(listener);
  };
}

function notifyNetwork(online: boolean) {
  for (const listener of networkListeners) listener(online);
}

export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly status: number | null;
  readonly fields: FieldError[];
  readonly candidates: unknown[] | undefined;

  constructor(
    kind: ApiErrorKind,
    message: string,
    status: number | null,
    fields: FieldError[] = [],
    candidates?: unknown[],
  ) {
    super(message);
    this.name = "ApiError";
    this.kind = kind;
    this.status = status;
    this.fields = fields;
    this.candidates = candidates;
  }
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "DELETE";
  body?: unknown;
  idempotencyKey?: string;
  signal?: AbortSignal;
}

async function toApiError(response: Response): Promise<ApiError> {
  let envelope: { error?: { code?: string; message?: string; fields?: FieldError[]; candidates?: unknown[] } } | null =
    null;
  try {
    envelope = await response.json();
  } catch {
    envelope = null;
  }
  const error = envelope?.error;
  if (error?.code && KNOWN_CODES.has(error.code)) {
    return new ApiError(
      error.code as ApiErrorKind,
      error.message ?? UNKNOWN_MESSAGE,
      response.status,
      error.fields ?? [],
      error.candidates,
    );
  }
  // Tanpa amplop: proksi gagal menghubungi backend (502/503/504).
  if ([502, 503, 504].includes(response.status)) {
    return new ApiError("SERVICE_UNAVAILABLE", UNAVAILABLE_MESSAGE, response.status);
  }
  return new ApiError("UNKNOWN", UNKNOWN_MESSAGE, response.status);
}

export async function apiRequest<T = unknown>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.idempotencyKey) headers["Idempotency-Key"] = options.idempotencyKey;

  let response: Response;
  try {
    response = await fetch(path, {
      method: options.method ?? "GET",
      headers,
      credentials: "same-origin",
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: options.signal,
    });
  } catch {
    notifyNetwork(false);
    throw new ApiError("NETWORK", NETWORK_MESSAGE, null);
  }

  notifyNetwork(true);
  if (!response.ok) throw await toApiError(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
