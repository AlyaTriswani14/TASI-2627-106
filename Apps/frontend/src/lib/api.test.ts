// Pembungkus fetch: amplop kesalahan, kegagalan jaringan, Idempotency-Key (T032; FR-006).
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiRequest } from "./api";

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
