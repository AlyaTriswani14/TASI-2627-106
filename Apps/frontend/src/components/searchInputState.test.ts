import { describe, expect, it } from "vitest";
import {
  isBusinessSearchBusy,
  isKbliSearchBusy,
  searchInputPaddingClass,
} from "./searchInputState";

describe("isBusinessSearchBusy", () => {
  it("mengembalikan false saat belum ada kata kunci dikirim atau permintaan sudah selesai", () => {
    expect(isBusinessSearchBusy("", false, true)).toBe(false);
    expect(isBusinessSearchBusy("", true, false)).toBe(false);
    expect(isBusinessSearchBusy("ulos", false, false)).toBe(false);
  });

  it("mengembalikan true hanya saat kata kunci sudah dikirim dan pemuatan sedang berjalan", () => {
    expect(isBusinessSearchBusy("ulos", true, false)).toBe(true);
    expect(isBusinessSearchBusy("ulos", false, true)).toBe(true);
  });
});

describe("isKbliSearchBusy", () => {
  it("mengembalikan false pada halaman awal kategori yang idle", () => {
    expect(isKbliSearchBusy("", "SEMUA", null, "idle")).toBe(false);
  });

  it("mengembalikan true saat mengetik sebelum debounce selesai atau saat hasil sedang dimuat", () => {
    expect(isKbliSearchBusy("keripik", "SEMUA", null, "idle")).toBe(true);
    expect(
      isKbliSearchBusy("keripik", "KELOMPOK", { q: "keripik", level: "SEMUA" }, "ready"),
    ).toBe(true);
    expect(
      isKbliSearchBusy("keripik", "SEMUA", { q: "keripik", level: "SEMUA" }, "loading"),
    ).toBe(true);
  });

  it("mengembalikan false saat hasil sudah siap atau saat input baru dibersihkan dan sudah sinkron", () => {
    expect(
      isKbliSearchBusy("keripik", "SEMUA", { q: "keripik", level: "SEMUA" }, "ready"),
    ).toBe(false);
    expect(isKbliSearchBusy("", "SEMUA", { q: "keripik", level: "SEMUA" }, "ready")).toBe(true);
    expect(isKbliSearchBusy("", "SEMUA", null, "ready")).toBe(false);
  });
});

describe("searchInputPaddingClass", () => {
  it("mengembalikan kelas padding sesuai keberadaan nilai dan status sibuk", () => {
    expect(searchInputPaddingClass(false, false)).toBe("");
    expect(searchInputPaddingClass(true, false)).toBe("pr-12");
    expect(searchInputPaddingClass(false, true)).toBe("pr-28");
    expect(searchInputPaddingClass(true, true)).toBe("pr-36");
  });
});
