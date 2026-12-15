// Alur peramban penjelajah KBLI 2025 fitur 003 / T4 (T065, R20) pada desktop dan 390 px.
// Seed sintetis direset per proyek (pola KT-124); seed memuat kamus KBLI 2025 resmi (Fase 3).
// Kamus berstatus BELUM_DICOCOKKAN (pencocokan PDF menunggu pemeriksa manusia).
import { expect, test, type Page } from "@playwright/test";
import { resetSeed, resolveSeedPassword } from "./globalSetup";

const DEMO_PASSWORD = resolveSeedPassword();
const NOT_FOUND = "Kode tidak ditemukan pada KBLI 2025";

test.beforeAll(() => {
  resetSeed();
});

async function login(page: Page, username: string) {
  await page.goto("/masuk");
  await page.getByLabel("Nama pengguna").fill(username);
  await page.getByLabel("Kata sandi").fill(DEMO_PASSWORD);
  await page.getByRole("button", { name: "Masuk" }).click();
  await expect(page).not.toHaveURL(/\/masuk$/);
}

async function openKbliFromMenu(page: Page) {
  await page.locator("nav.app-nav").getByRole("link", { name: "KBLI 2025" }).click();
  await expect(page).toHaveURL(/\/referensi\/kbli$/);
  await expect(page.getByRole("heading", { level: 1, name: "KBLI 2025" })).toBeVisible();
}

async function expectNoHorizontalScroll(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
}

function categoryCards(page: Page) {
  return page.getByRole("list", { name: "Kategori KBLI 2025" }).getByRole("link");
}

async function clickChild(page: Page, code: string) {
  await page.locator(".kbli-children-list").getByRole("link", { name: new RegExp(`^${code} `) }).click();
  await expect(page).toHaveURL(new RegExp(`/referensi/kbli/${code}$`));
}

test("operator: kartu kategori sampai kelompok 10794, pencarian, dan kode tidak ada", async ({ page }) => {
  await login(page, "operator.desa.a");
  await openKbliFromMenu(page);
  await expect(page.getByText("KBLI 2025 — Peraturan BPS Nomor 7 Tahun 2025")).toBeVisible();
  await expect(page.getByText("Belum dicocokkan dengan PDF BPS")).toBeVisible();
  await expect(categoryCards(page)).toHaveCount(22);
  await expectNoHorizontalScroll(page);

  // C → 10 → 107 → 1079 → 10794: lima klik (SC-003).
  await categoryCards(page).filter({ hasText: /^C/ }).click();
  await expect(page).toHaveURL(/\/referensi\/kbli\/C$/);
  await expect(page.getByRole("heading", { name: "Struktur Klasifikasi" })).toBeVisible();
  await clickChild(page, "10");
  await clickChild(page, "107");
  await clickChild(page, "1079");
  await clickChild(page, "10794");

  const structure = page.locator(".kbli-structure");
  await expect(structure.locator('[aria-current="page"]')).toContainText("10794");
  await expect(structure.getByText("Anda di sini")).toBeVisible();
  await expect(structure).toContainText("tidak ada tingkat turunan");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("10794");
  await expect(page.getByRole("heading", { name: "Uraian" })).toBeVisible();
  await expect(page.getByText(/Buku hlm\. \d+ · PDF hlm\. \d+/)).toBeVisible();
  await expect(page.getByText(/bukan bagian\s+prototipe ini/)).toBeVisible();
  await expectNoHorizontalScroll(page);

  // Jalur dapat diklik kembali ke golongan pokok 10.
  await structure.getByRole("link", { name: /^10 / }).click();
  await expect(page).toHaveURL(/\/referensi\/kbli\/10$/);

  // Cari kode 10794 secara live: urutan pertama, kode boleh di URL (?kode=).
  await openKbliFromMenu(page);
  await page.getByLabel("Cari kode, judul, atau uraian").fill("10794");
  const results = page.getByRole("list", { name: "Hasil pencarian KBLI 2025" }).getByRole("listitem");
  await expect(results.first()).toContainText("10794");
  await expect(results.first()).toContainText("Kode persis");
  await expect(page).toHaveURL(/\?kode=10794$/);

  // Cari teks bebas "keripik" + filter kelompok secara live: q tidak pernah masuk URL.
  await page.getByLabel("Cari kode, judul, atau uraian").fill("keripik");
  await page.getByLabel("Tingkat").selectOption("KELOMPOK");
  await expect(results.first()).toContainText("Kelompok (5 digit)");
  await expect(page.getByRole("list", { name: "Hasil pencarian KBLI 2025" })).toContainText("10794");
  await expect(page).not.toHaveURL(/keripik/);
  await expect(page).not.toHaveURL(/kode=/);
  await expectNoHorizontalScroll(page);

  // Kode yang tidak ada: pesan tanpa saran, dengan tautan kembali.
  await page.goto("/referensi/kbli/99999");
  await expect(page.getByText(NOT_FOUND)).toBeVisible();
  await expect(page.getByRole("link", { name: "Kembali ke penjelajah KBLI 2025" })).toBeVisible();
});

test("staf: menu KBLI 2025 membuka penjelajah dan detail", async ({ page }) => {
  await login(page, "staf.dinas");
  await openKbliFromMenu(page);
  await expect(categoryCards(page)).toHaveCount(22);
  await categoryCards(page).filter({ hasText: /^A/ }).click();
  await expect(page).toHaveURL(/\/referensi\/kbli\/A$/);
  await expect(page.getByRole("heading", { name: "Struktur Klasifikasi" })).toBeVisible();
  await expect(page.locator(".kbli-children-list").getByRole("link").first()).toBeVisible();
  await expectNoHorizontalScroll(page);
});

test("pimpinan: menu KBLI 2025 dan detail terbuka tanpa data usaha", async ({ page }) => {
  await login(page, "pimpinan");
  await expect(page).toHaveURL(/\/rekap$/);
  const nav = page.locator("nav.app-nav");
  await expect(nav.getByRole("link", { name: "Data usaha" })).toHaveCount(0);
  await openKbliFromMenu(page);
  await page.getByLabel("Cari kode, judul, atau uraian").fill("10794");
  await page
    .getByRole("list", { name: "Hasil pencarian KBLI 2025" })
    .getByRole("link", { name: /^10794 / })
    .click();
  await expect(page).toHaveURL(/\/referensi\/kbli\/10794$/);
  await expect(page.getByText("Anda di sini")).toBeVisible();
  await expect(page.locator("main")).not.toContainText("Hutanamora");
  await expectNoHorizontalScroll(page);
});

test("publik tanpa login: halaman awal membuka penjelajah KBLI 2025, tombol Masuk, dan /umkm tetap wajib masuk", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/referensi\/kbli$/);
  await expect(page.getByRole("heading", { level: 1, name: "KBLI 2025" })).toBeVisible();
  await expect(categoryCards(page)).toHaveCount(22);
  await expectNoHorizontalScroll(page);

  await page.getByLabel("Cari kode, judul, atau uraian").fill("keripik");
  await expect(page.getByRole("list", { name: "Hasil pencarian KBLI 2025" })).toBeVisible();
  await page.getByRole("button", { name: "Bersihkan kata kunci" }).click();
  await expect(page.getByLabel("Cari kode, judul, atau uraian")).toHaveValue("");
  await expect(categoryCards(page)).toHaveCount(22);

  await page.getByLabel("Cari kode, judul, atau uraian").fill("10794");
  await page
    .getByRole("list", { name: "Hasil pencarian KBLI 2025" })
    .getByRole("link", { name: /^10794 / })
    .click();
  await expect(page).toHaveURL(/\/referensi\/kbli\/10794$/);
  await expect(page.getByText("Anda di sini")).toBeVisible();
  await expect(page.locator("main")).not.toContainText("Hutanamora");

  await page.emulateMedia({ media: "print" });
  await expect(page.locator("header.app-header")).toBeHidden();
  await expect(page.getByRole("link", { name: "Penjelajah KBLI 2025" })).toBeHidden();
  await expect(page.getByRole("heading", { name: "Uraian" })).toBeVisible();
  await expect(page.locator(".kbli-structure")).toBeVisible();
  await page.emulateMedia({ media: "screen" });
  await expect(page.locator("header.app-header")).toBeVisible();

  await expectNoHorizontalScroll(page);

  const loginButton = page.locator("header.app-header").getByRole("link", { name: "Masuk" });
  await expect(loginButton).toBeVisible();
  await loginButton.click();
  await expect(page).toHaveURL(/\/masuk$/);

  await page.goto("/umkm");
  await expect(page).toHaveURL(/\/masuk$/);
});
