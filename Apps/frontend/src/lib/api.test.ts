// Pembungkus fetch: amplop kesalahan, kegagalan jaringan, Idempotency-Key (T032; FR-006).
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiRequest, apiUpload } from "./api";

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function mockFetch(impl: (...args: Parameters<typeof fetch>) => Promise<Response>) {
  const fn = vi.fn(impl);
  vi.stubGlobal("fetch", fn);
  return fn;
}

async function captureError(promise: Promise<unknown>): Promise<ApiError> {
  try {
    await promise;
  } catch (error) {
    expect(error).toBeInstanceOf(ApiError);
    return error as ApiError;
  }
  throw new Error("permintaan seharusnya gagal");
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("apiRequest", () => {
  it.each([
    ["VALIDATION_ERROR", 422],
    ["ACCESS_DENIED", 403],
    ["ACCESS_DENIED", 404],
    ["REVISION_CONFLICT", 409],
    ["SERVICE_UNAVAILABLE", 503],
    ["UNAUTHENTICATED", 401],
    ["DUPLICATE_REVIEW_REQUIRED", 409],
  ])("memetakan amplop %s (%i)", async (code, status) => {
    mockFetch(async () =>
      jsonResponse(status, { error: { code, message: "Pesan server." } }),
    );
    const error = await captureError(apiRequest("/api/x"));
    expect(error.kind).toBe(code);
    expect(error.status).toBe(status);
    expect(error.message).toBe("Pesan server.");
  });

  it("menyertakan fields[] dan candidates[]", async () => {
    mockFetch(async () =>
      jsonResponse(422, {
        error: {
          code: "VALIDATION_ERROR",
          message: "Periksa kembali isian yang ditandai.",
          fields: [{ field: "capital_idr", message: "Harus bilangan bulat." }],
        },
      }),
    );
    const error = await captureError(apiRequest("/api/x", { method: "POST", body: {} }));
    expect(error.fields).toEqual([{ field: "capital_idr", message: "Harus bilangan bulat." }]);

    mockFetch(async () =>
      jsonResponse(409, {
        error: { code: "DUPLICATE_REVIEW_REQUIRED", message: "m", candidates: [{ id: "u1" }] },
      }),
    );
    const dup = await captureError(apiRequest("/api/x", { method: "POST", body: {} }));
    expect(dup.candidates).toEqual([{ id: "u1" }]);
  });

  it("kegagalan jaringan menjadi 'Koneksi terputus', berbeda dari 503", async () => {
    mockFetch(async () => {
      throw new TypeError("Failed to fetch");
    });
    const network = await captureError(apiRequest("/api/x"));
    expect(network.kind).toBe("NETWORK");
    expect(network.status).toBeNull();
    expect(network.message).toContain("Koneksi terputus");

    mockFetch(async () =>
      jsonResponse(503, { error: { code: "SERVICE_UNAVAILABLE", message: "Layanan tidak tersedia." } }),
    );
    const unavailable = await captureError(apiRequest("/api/x"));
    expect(unavailable.kind).toBe("SERVICE_UNAVAILABLE");
    expect(unavailable.message).not.toContain("Koneksi terputus");
  });

  it("502/504 tanpa amplop (proksi, backend mati) dianggap layanan tidak tersedia", async () => {
    mockFetch(async () => new Response("Bad Gateway", { status: 502 }));
    const error = await captureError(apiRequest("/api/x"));
    expect(error.kind).toBe("SERVICE_UNAVAILABLE");
  });

  it("mengirim Idempotency-Key bila diberikan, JSON, dan cookie satu origin", async () => {
    const fetchMock = mockFetch(async () => jsonResponse(201, { id: "baru" }));
    const result = await apiRequest<{ id: string }>("/api/businesses", {
      method: "POST",
      body: { a: 1 },
      idempotencyKey: "kunci-1",
    });
    expect(result).toEqual({ id: "baru" });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/businesses");
    const headers = new Headers(init?.headers);
    expect(headers.get("Idempotency-Key")).toBe("kunci-1");
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(init?.credentials).toBe("same-origin");
    expect(init?.body).toBe(JSON.stringify({ a: 1 }));
  });

  it("tanpa Idempotency-Key bila tidak diberikan; 204 menghasilkan undefined", async () => {
    const fetchMock = mockFetch(async () => new Response(null, { status: 204 }));
    const result = await apiRequest("/api/auth/logout", { method: "POST" });
    expect(result).toBeUndefined();
    expect(new Headers(fetchMock.mock.calls[0][1]?.headers).has("Idempotency-Key")).toBe(false);
  });
});

describe("impor (fitur 002, T045)", () => {
  it.each([
    ["FILE_REJECTED", 422],
    ["FILE_TOO_LARGE", 413],
    ["ROWS_UNRESOLVED", 409],
    ["BATCH_STATE_CONFLICT", 409],
    ["REIMPORT_CONFIRMATION_REQUIRED", 409],
  ])("mengenali kode %s (%i)", async (code, status) => {
    mockFetch(async () => jsonResponse(status, { error: { code, message: "Pesan server." } }));
    const error = await captureError(apiRequest("/api/imports/x/commit", { method: "POST", body: {} }));
    expect(error.kind).toBe(code);
  });

  it("membaca reason, row_numbers, dan total dari amplop", async () => {
    mockFetch(async () =>
      jsonResponse(409, {
        error: { code: "ROWS_UNRESOLVED", message: "m", row_numbers: [6, 7], total: 9 },
      }),
    );
    const rows = await captureError(apiRequest("/api/x", { method: "POST", body: {} }));
    expect(rows.details).toEqual({ row_numbers: [6, 7], total: 9 });

    mockFetch(async () =>
      jsonResponse(422, { error: { code: "FILE_REJECTED", message: "m", reason: "RUSAK" } }),
    );
    const rejected = await captureError(apiRequest("/api/x"));
    expect(rejected.details.reason).toBe("RUSAK");
  });

  it("mengirim PATCH berisi JSON", async () => {
    const fetchMock = mockFetch(async () => jsonResponse(200, { rows: [] }));
    await apiRequest("/api/imports/x/rows/4", { method: "PATCH", body: { action: "KECUALIKAN" } });
    expect(fetchMock.mock.calls[0][1]?.method).toBe("PATCH");
  });

  it("mengunggah isi mentah dengan nama berkas dikodekan URL dan Idempotency-Key", async () => {
    const fetchMock = mockFetch(async () => jsonResponse(201, { id: "batch" }));
    const file = new Blob([new Uint8Array([80, 75, 3, 4])]);
    const result = await apiUpload<{ id: string }>("/api/imports", file, "Data UMKM #1.xlsx", "kunci-unggah");
    expect(result).toEqual({ id: "batch" });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/imports");
    expect(init?.method).toBe("POST");
    expect(init?.body).toBe(file);
    const headers = new Headers(init?.headers);
    expect(headers.get("Content-Type")).toBe("application/octet-stream");
    expect(headers.get("X-Nama-Berkas")).toBe("Data%20UMKM%20%231.xlsx");
    expect(headers.get("Idempotency-Key")).toBe("kunci-unggah");
    expect(init?.credentials).toBe("same-origin");
  });

  it("kegagalan jaringan saat unggah menjadi NETWORK", async () => {
    mockFetch(async () => {
      throw new TypeError("Failed to fetch");
    });
    const error = await captureError(apiUpload("/api/imports", new Blob([]), "a.xlsx", "k"));
    expect(error.kind).toBe("NETWORK");
  });
});
