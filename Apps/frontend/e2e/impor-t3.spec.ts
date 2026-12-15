// Alur browser fitur 002 / T3 (T107, research R24) pada desktop dan 390 px.
// Seed sintetis direset sebelum setiap proyek agar unggahan berkas yang sama tidak menjadi impor ulang.
// Berkas: Apps/data/synthetic/impor_002_campuran.xlsx (hasil pembangun fixture sintetis).
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test, type Locator, type Page } from "@playwright/test";
import { resetSeed, resolveSeedPassword } from "./globalSetup";

const DEMO_PASSWORD = resolveSeedPassword();
const E2E_DIR = path.dirname(fileURLToPath(import.meta.url));
const MIXED_FILE = path.resolve(E2E_DIR, "../../data/synthetic/impor_002_campuran.xlsx");
const OWNER = "Pengusaha Contoh 101"; // baris 4: valid, Hutanamora, modal 2.500.000
const DENIED = "Akses ditolak. Halaman ini hanya untuk staf dinas.";
const NOT_FOUND = "Data tidak ditemukan atau Anda tidak berhak mengaksesnya.";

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

async function logout(page: Page) {
  await page.getByRole("button", { name: "Keluar" }).click();
  await expect(page).toHaveURL(/\/masuk$/);
}

function previewRow(page: Page, rowNumber: number): Locator {
  return page
    .locator("tbody tr")
    .filter({ has: page.locator('td[data-label="Baris"]', { hasText: new RegExp(`^${rowNumber}$`) }) });
}

async function openCorrection(page: Page, rowNumber: number): Promise<Locator> {
  await previewRow(page, rowNumber).getByRole("button", { name: "Koreksi" }).click();
  const dialog = page.getByRole("dialog", { name: `Koreksi baris ${rowNumber}` });
  await expect(dialog).toBeVisible();
  return dialog;
}

async function chooseVillage(page: Page, rowNumber: number) {
  const dialog = await openCorrection(page, rowNumber);
  await dialog.getByRole("combobox", { name: /^Kecamatan/ }).selectOption({ label: "Balige" });
  const village = dialog.getByRole("combobox", { name: /^Desa/ });
  await expect(village.locator("option", { hasText: "Matio" })).toHaveCount(1);
  await village.selectOption({ label: "Hutanamora" });
  await dialog.getByLabel(/Terapkan ke semua baris/).check();
  await dialog.getByRole("button", { name: "Simpan desa" }).click();
  await expect(dialog).toBeHidden();
}

async function filterStatus(page: Page, label: string) {
  await page.getByLabel("Status baris").selectOption({ label });
}

test("alur impor T3: unggah sampai konfirmasi, antrean duplikat, nilai sumber, akses per peran", async ({
  page,
}, testInfo) => {
  test.setTimeout(240_000);

  // 1. Staf: unggah berkas campuran.
  await login(page, "staf.dinas");
  await page.goto("/impor");
  await expect(page.getByRole("heading", { name: "Impor data" })).toBeVisible();
  await page.getByRole("link", { name: /Unggah/ }).click();
  await expect(page).toHaveURL(/\/impor\/baru$/);
  await page.getByLabel("Berkas .xlsx").setInputFiles(MIXED_FILE);
  await page.getByRole("button", { name: "Unggah" }).click();
  await expect(page).toHaveURL(/\/impor\/[0-9a-f-]+$/);
  const batchUrl = page.url();

  // 2. Pilih sheet dan baris header; periksa usulan pemetaan.
  const sheet = page.getByRole("combobox", { name: /^Sheet/ });
  await expect(sheet.locator("option", { hasText: "Arsip" })).toContainText("tersembunyi");
  await sheet.selectOption("Data");
  await page.getByLabel("Nomor baris header").fill("3");
  await page.getByRole("button", { name: "Baca header" }).click();
  await expect(page.getByLabel("Kolom untuk Nama Pengusaha")).toHaveValue("B");
  await expect(page.getByLabel("Kolom untuk Kecamatan")).toHaveValue("F");
  await expect(page.getByLabel("Kolom untuk Jumlah Modal Usaha")).toHaveValue("I");
  await expect(page.getByLabel("Kolom untuk No. Telpon")).toHaveValue("J");
  await page.getByRole("button", { name: "Bangun pratinjau" }).click();

  // Ringkasan sama dengan kunci fixture (impor_002_campuran.kunci.json, seed memuat kembaran baris 16).
  const summary = page.getByLabel("Ringkasan pratinjau");
  await expect(summary).toContainText("Bermasalah13");
  await expect(summary).toContainText("Valid dengan temuan5");
  await expect(summary).toContainText("Baris kosong dilewati1");
  if (testInfo.project.name === "desktop") {
    await expect(page.locator(".table-wrap-sticky .data-table thead th").first()).toHaveCSS("position", "sticky");
  }

  // 3. Perbaiki wilayah (massal) dan modal.
  await chooseVillage(page, 6);
  await expect(previewRow(page, 6)).toContainText("Valid dengan temuan");
  const capitalDialog = await openCorrection(page, 8);
  await capitalDialog.getByLabel(/Modal koreksi/).fill("1000000");
  await capitalDialog.getByRole("button", { name: "Simpan modal" }).click();
  await expect(capitalDialog).toBeHidden();
  await expect(previewRow(page, 8)).toContainText("Valid dengan temuan");
  const ambiguous = await openCorrection(page, 7);
  await ambiguous.getByLabel(/Modal koreksi/).fill("3000000");
  await ambiguous.getByRole("button", { name: "Simpan modal" }).click();
  await expect(ambiguous).toBeHidden();
  await chooseVillage(page, 7);
  await expect(previewRow(page, 7)).toContainText("Valid dengan temuan");

  // 4. Putuskan kandidat duplikat: tiga diimpor terpisah dengan alasan, satu dikecualikan.
  for (const rowNumber of [14, 16, 18]) {
    const dialog = await openCorrection(page, rowNumber);
    await dialog.getByLabel("Usaha berbeda menurut sumber").check();
    await dialog.getByRole("button", { name: "Impor sebagai usaha terpisah" }).click();
    await expect(dialog).toBeHidden();
  }
  const dupExclude = await openCorrection(page, 15);
  await dupExclude.getByRole("button", { name: "Kecualikan baris (duplikat)" }).click();
  await expect(dupExclude).toBeHidden();
  await expect(previewRow(page, 15)).toContainText("Dikecualikan");

  // 5. Konfirmasi ditolak selama masih ada baris bermasalah.
  await page.getByRole("button", { name: "Konfirmasi impor" }).click();
  const commit = page.getByRole("dialog", { name: "Konfirmasi impor" });
  await commit.getByRole("button", { name: "Konfirmasi impor" }).click();
  await expect(commit.getByRole("alert")).toContainText("Masih ada baris bermasalah");
  await commit.getByRole("button", { name: "Batal" }).click();

  // 6. Kecualikan sisa baris bermasalah, lalu konfirmasi.
  await filterStatus(page, "Bermasalah");
  await expect(page.locator('tbody td[data-label="Status"]').first()).toContainText("Bermasalah");
  const remaining = (await page.locator('tbody td[data-label="Baris"]').allTextContents()).map(Number);
  expect(remaining.length).toBeGreaterThan(0);
  for (const rowNumber of remaining) {
    const dialog = await openCorrection(page, rowNumber);
    await dialog.getByRole("button", { name: "Kecualikan baris ini" }).click();
    await expect(dialog).toBeHidden();
    await expect(previewRow(page, rowNumber)).toHaveCount(0);
  }
  await expect(page.getByText("Tidak ada baris dengan status ini.")).toBeVisible();
  await expect(summary).toContainText("Bermasalah0");

  await page.getByRole("button", { name: "Konfirmasi impor" }).click();
  await commit.getByRole("button", { name: "Konfirmasi impor" }).click();
  await expect(page.locator(".alert-success")).toContainText("usaha baru");
  await expect(page.getByRole("heading", { name: "Riwayat batch" })).toBeVisible();
  await expect(page.locator(".event-list")).toContainText("Impor dikonfirmasi");

  // 7. Antrean duplikat: tandai satu pasangan.
  await page.goto("/duplikat");
  await page.getByLabel("Sumber").selectOption("IMPOR");
  const firstPair = page.locator('tbody td[data-label="Usaha"] a').first();
  await expect(firstPair).toBeVisible();
  await firstPair.click();
  await expect(page).toHaveURL(/\/duplikat\/[0-9a-f-]+$/);
  await expect(page.getByRole("heading", { name: "Riwayat penandaan" })).toBeVisible();
  for (const card of [
    page.locator("div.card", { hasText: "Alasan cocok:" }),
    page.locator("section.card", { hasText: "Riwayat penandaan" }),
  ]) {
    const pad = await card.evaluate((el) => {
      const cs = getComputedStyle(el);
      return { pl: parseFloat(cs.paddingLeft), pt: parseFloat(cs.paddingTop) };
    });
    expect(pad.pl).toBeGreaterThanOrEqual(16);
    expect(pad.pt).toBeGreaterThanOrEqual(12);
  }
  await page.getByRole("button", { name: "Tandai pasangan" }).click();
  await page.getByLabel(/^Penilaian/).selectOption("USAHA_BERBEDA");
  await page.getByLabel(/^Alasan/).selectOption("PEMILIK_ATAU_JENIS_BERBEDA");
  await page.getByRole("button", { name: "Simpan penandaan" }).click();
  await expect(page.locator(".finding-list")).toContainText("Versi 1: Usaha berbeda");
  await logout(page);

  // 8. Operator desa A: usaha impor tampil dengan skala per kriteria, lalu diubah (modal).
  await login(page, "operator.desa.a");
  await page.goto("/umkm");
  await page.getByLabel("Cari nama pengusaha atau nama usaha").fill(OWNER);
  await page.getByRole("button", { name: "Cari" }).click();
  const listRow = page.locator("tbody tr").filter({ hasText: OWNER });
  await expect(listRow).toHaveCount(1);
  await expect(listRow).toContainText("Impor");
  await expect(listRow).toContainText("Modal:");
  await expect(listRow).toContainText("Penjualan:");
  await listRow.getByRole("link").click();
  await expect(page).toHaveURL(/\/umkm\/[0-9a-f-]+$/);
  const detailUrl = page.url();
  const main = page.locator("main");
  await expect(main).toContainText("Menurut modal");
  await expect(main).toContainText("Menurut penjualan tahunan");
  await expect(main).not.toContainText("Nilai sumber impor");
  await expect(main).not.toContainText("impor_002_campuran.xlsx");

  await page.getByRole("link", { name: "Ubah data" }).click();
  await expect(page).toHaveURL(/\/ubah$/);
  await page.getByLabel(/^Modal/).fill("5000000");
  await page.getByLabel(/^Alasan perubahan/).selectOption("KOREKSI_ISIAN");
  await page.getByRole("button", { name: "Simpan data" }).click();
  await expect(page).toHaveURL(detailUrl);
  await logout(page);

  // 9. Staf: panel "Nilai sumber impor" menampilkan sumber berdampingan dengan nilai terkini yang berbeda.
  await login(page, "staf.dinas");
  await page.goto(detailUrl);
  const panel = page.getByRole("region", { name: "Nilai sumber impor" });
  await expect(panel).toBeVisible();
  const capitalRow = panel.locator("tbody tr").filter({ hasText: "Jumlah Modal Usaha" });
  await expect(capitalRow.locator('td[data-label="Nilai sumber"]')).toContainText("2500000");
  await expect(capitalRow.locator('td[data-label="Keterangan"]')).toContainText("Berbeda dari sumber");
  await logout(page);

  // 10. Operator desa B: tidak melihat usaha itu, URL ditolak, halaman staf ditolak (KT-121).
  await login(page, "operator.desa.b");
  await page.goto("/umkm");
  await page.getByLabel("Cari nama pengusaha atau nama usaha").fill(OWNER);
  await page.getByRole("button", { name: "Cari" }).click();
  await expect(page.getByText("Tidak ada usaha yang cocok dengan pencarian.")).toBeVisible();
  await page.goto(detailUrl);
  await expect(page.getByText(NOT_FOUND)).toBeVisible();
  for (const url of ["/impor", "/duplikat", new URL(batchUrl).pathname]) {
    await page.goto(url);
    await expect(page.getByText(DENIED)).toBeVisible();
  }
  await expect(page.getByRole("navigation", { name: "Menu staf" })).toHaveCount(0);
  await logout(page);

  // 11. Pimpinan: /impor dan /duplikat ditolak.
  await login(page, "pimpinan");
  for (const url of ["/impor", "/duplikat"]) {
    await page.goto(url);
    await expect(page.getByText(DENIED)).toBeVisible();
  }
});
