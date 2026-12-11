// Alur peramban halaman Benchmark Pengembangan fitur 003 / T4 (T125, R20) pada desktop dan 390 px.
// Seed sintetis direset per proyek (pola KT-124); alur penjelajah KBLI sudah diuji di e2e/kbli-t4.spec.ts.
import { expect, test, type Locator, type Page } from "@playwright/test";
import { resetSeed, resolveSeedPassword } from "./globalSetup";

const DEMO_PASSWORD = resolveSeedPassword();
const DENIED = "Akses ditolak. Halaman ini hanya untuk staf dinas.";
const SIM_LABEL = "simulasi/sintetis — bukan hasil penelitian";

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

async function expectNoHorizontalScroll(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
}

function availableManifestRow(page: Page, filename: string): Locator {
  return page
    .locator("table")
    .filter({ hasText: "Berkas" })
    .first()
    .locator("tbody tr")
    .filter({ has: page.locator('td[data-label="Berkas"] code', { hasText: new RegExp(`^${filename.replaceAll(".", "\\.")}$`) }) });
}

test("staf mendaftarkan manifest, menjalankan B0 simulasi, dan operator/pimpinan ditolak", async ({
  page,
}) => {
  test.setTimeout(90_000);

  // 1. Staf membuka /benchmark lewat navigasi.
  await login(page, "staf.dinas");
  await page.locator("nav.app-nav").getByRole("link", { name: "Benchmark" }).click();
  await expect(page).toHaveURL(/\/benchmark$/);
  await expect(page.getByRole("heading", { level: 1, name: "Benchmark Pengembangan" })).toBeVisible();
  await expect(page.getByText("BELUM_DICOCOKKAN")).toBeVisible();
  await expect(page.getByText("Menunggu dokumen dinas").first()).toBeVisible();
  await expectNoHorizontalScroll(page);

  // 2. Daftarkan daftar ID uji dan manifest pengembangan kecil.
  await availableManifestRow(page, "daftar_id_uji_sintetis.json")
    .getByRole("button", { name: /^Daftarkan/ })
    .click();
  await expect(availableManifestRow(page, "daftar_id_uji_sintetis.json")).toContainText("Terdaftar");

  await availableManifestRow(page, "manifest_pengembangan_kecil.json")
    .getByRole("button", { name: /^Daftarkan/ })
    .click();
  await expect(availableManifestRow(page, "manifest_pengembangan_kecil.json")).toContainText(
    "Terdaftar",
  );

  // 3. Manifest dengan split uji ditolak beserta ID record pelanggar.
  await availableManifestRow(page, "manifest_split_uji.json")
    .getByRole("button", { name: /^Daftarkan/ })
    .click();
  const alert = page.locator(".benchmark-alert[role='alert']");
  await expect(alert).toBeVisible();
  await expect(alert).toContainText("SPLIT_BUKAN_PENGEMBANGAN");
  await expect(alert).toContainText("DEVS-0003");

  // 4. Jalankan run B0 k=5 simulasi dan tunggu sampai SELESAI.
  const manifestSelect = page.getByLabel("Manifest pengembangan terdaftar");
  await expect(manifestSelect).toContainText("manifest_pengembangan_kecil.json");
  await page.getByRole("button", { name: "Mulai Run Benchmark" }).click();

  const runLink = page
    .locator("section[aria-labelledby='runs-heading'] tbody tr")
    .first()
    .locator("td[data-label='Run'] a");
  await expect(runLink).toBeVisible();
  const runRow = page.locator("section[aria-labelledby='runs-heading'] tbody tr").first();
  await expect(runRow).toContainText("Selesai", { timeout: 30_000 });
  await expect(runRow).toContainText("10 / 10");
  await expect(runRow).toContainText(SIM_LABEL);

  const runHref = await runLink.getAttribute("href");
  expect(runHref).toMatch(/^\/benchmark\/[0-9a-f-]+$/);
  await runLink.click();
  await expect(page).toHaveURL(new RegExp(`${runHref}$`));

  // 5. Buka ringkasan dan hasil per record berlabel simulasi; tidak ada nilai sensitif atau "pemenang".
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Selesai");
  await expect(page.getByText(SIM_LABEL).first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Ringkasan Metrik Pengembangan" })).toBeVisible();
  await expect(page.locator("section[aria-labelledby='summary-heading']")).toContainText("B0|k=5|RRF");
  await expect(page.locator("section[aria-labelledby='summary-heading']")).not.toContainText(
    /pemenang/i,
  );
  const recordsSection = page.locator("section[aria-labelledby='records-heading']");
  await expect(recordsSection).toContainText("[DISAMARKAN]");
  await expect(recordsSection).not.toContainText("0999000000000003");
  await expect(recordsSection).not.toContainText("0800-1234-0001");
  await expect(recordsSection).not.toContainText("Ibu Contoh");
  const filterBox = await recordsSection.getByLabel("Filter konfigurasi").boundingBox();
  expect(filterBox).not.toBeNull();
  const viewportWidth = page.viewportSize()?.width ?? 1280;
  expect(filterBox!.x).toBeGreaterThanOrEqual(0);
  expect(filterBox!.x + filterBox!.width).toBeLessThanOrEqual(viewportWidth);
  await expectNoHorizontalScroll(page);

  // 5b. Penolakan awal P2a (glosarium dinas kosong) menampilkan alert langsung di form /benchmark.
  await page.getByRole("link", { name: "Kembali ke Benchmark" }).click();
  await expect(page).toHaveURL(/\/benchmark$/);
  const runSection = page.locator("section[aria-labelledby='run-form-heading']");
  await runSection.getByLabel("B0").uncheck();
  await runSection.getByLabel("P2a").check();
  await runSection.getByRole("button", { name: "Mulai Run Benchmark" }).click();
  const formAlert = runSection.locator(".benchmark-alert[role='alert']");
  await expect(formAlert).toBeVisible();
  await expect(formAlert).toContainText("GLOSARIUM_MENUNGGU_DOKUMEN_DINAS");
  await expectNoHorizontalScroll(page);
  await formAlert.getByRole("link", { name: "Lihat detail run" }).click();
  await expect(page.getByRole("heading", { name: "Run Ditolak Pemeriksaan Awal" })).toBeVisible();
  await expectNoHorizontalScroll(page);

  // 6. Operator dan pimpinan ditolak di /benchmark dan /benchmark/<id>, tanpa tautan di navigasi.
  for (const roleUser of ["operator.desa.a", "pimpinan"]) {
    await logout(page);
    await login(page, roleUser);
    await expect(page.locator("nav.app-nav").getByRole("link", { name: "Benchmark" })).toHaveCount(
      0,
    );
    await page.goto("/benchmark");
    await expect(page.getByText(DENIED)).toBeVisible();
    await page.goto(runHref!);
    await expect(page.getByText(DENIED)).toBeVisible();
    await expectNoHorizontalScroll(page);
  }
});
