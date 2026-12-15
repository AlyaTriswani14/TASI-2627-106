import { describe, expect, it } from "vitest";
import { resolveTabWrapIndex, shouldDismissOnEscape } from "./modalFocus";

describe("resolveTabWrapIndex", () => {
  it("mengembalikan null bila tidak ada elemen fokus", () => {
    expect(resolveTabWrapIndex(0, -1, false)).toBeNull();
    expect(resolveTabWrapIndex(0, 0, true)).toBeNull();
  });

  it("masuk ke elemen pertama atau terakhir saat fokus berada di kontainer dialog (activeIndex < 0)", () => {
    expect(resolveTabWrapIndex(3, -1, false)).toBe(0);
    expect(resolveTabWrapIndex(3, -1, true)).toBe(2);
  });

  it("membungkus Tab dari elemen terakhir ke elemen pertama", () => {
    expect(resolveTabWrapIndex(4, 3, false)).toBe(0);
  });

  it("membungkus Shift+Tab dari elemen pertama ke elemen terakhir", () => {
    expect(resolveTabWrapIndex(4, 0, true)).toBe(3);
  });

  it("mengembalikan null saat berpindah di elemen tengah", () => {
    expect(resolveTabWrapIndex(4, 1, false)).toBeNull();
    expect(resolveTabWrapIndex(4, 2, true)).toBeNull();
  });

  it("membungkus ke indeks 0 saat hanya ada satu elemen fokus", () => {
    expect(resolveTabWrapIndex(1, 0, false)).toBe(0);
    expect(resolveTabWrapIndex(1, 0, true)).toBe(0);
  });
});

describe("shouldDismissOnEscape", () => {
  it("hanya mengizinkan penutupan jika handler tersedia dan tidak sedang dinonaktifkan", () => {
    expect(shouldDismissOnEscape(true, false)).toBe(true);
    expect(shouldDismissOnEscape(false, false)).toBe(false);
    expect(shouldDismissOnEscape(true, true)).toBe(false);
    expect(shouldDismissOnEscape(false, true)).toBe(false);
  });
});
