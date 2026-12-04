// Logger proksi Vite tidak mencatat URL/query saat backend gagal dihubungi (T010; KT-29, KT-33).
import { afterEach, describe, expect, it, vi } from "vitest";
import config from "../vite.config";

const SENTINEL = "Pengusaha Penanda Rahasia";

afterEach(() => {
  vi.restoreAllMocks();
});

function captureConsoleError(): () => string {
  const spy = vi.spyOn(console, "error").mockImplementation(() => {});
  return () => spy.mock.calls.map((call) => call.join(" ")).join("\n");
}

describe("customLogger Vite", () => {
  it("mengganti pesan proxy error dengan teks tetap tanpa URL atau query", () => {
    const output = captureConsoleError();
    config.customLogger!.error(
      `http proxy error: /api/businesses?q=${encodeURIComponent(SENTINEL)}&nik=0999777766665555\n` +
        "Error: connect ECONNREFUSED 127.0.0.1:8000",
    );
    const text = output();
    expect(text).toContain("galat proksi /api: backend tidak dapat dihubungi (URL tidak dicatat)");
    expect(text).not.toContain("q=");
    expect(text).not.toContain("Penanda");
    expect(text).not.toContain("0999777766665555");
    expect(text).not.toContain("/api/businesses");
  });

  it("meneruskan galat lain apa adanya", () => {
    const output = captureConsoleError();
    config.customLogger!.error("galat build lain");
    expect(output()).toContain("galat build lain");
  });
});
