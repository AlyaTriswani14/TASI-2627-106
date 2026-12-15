import { expect, test } from "@playwright/test";
import { resolveSeedPassword } from "./globalSetup";

const DEMO_PASSWORD = resolveSeedPassword();

test("alur demo T0-T2: operator A tambah/validasi/ubah/status/audit dan isolasi operator B", async ({
  page,
}, testInfo) => {
  const suffix = testInfo.project.name === "desktop" ? "01" : "02";
  const nik = `09990101019088${suffix}`;
  const nib = `01234567890${suffix}`;
  const phone = `080012345${suffix}`;
  const ownerName = `Pengusaha Demo E2E ${suffix}`;
  const businessName = `Usaha Demo E2E ${suffix}`;

  // 1. Masuk sebagai operator desa A.
  await page.goto("/masuk");
  await page.getByLabel("Nama pengguna").fill("operator.desa.a");
  await page.getByLabel("Kata sandi").fill(DEMO_PASSWORD);
  await page.getByRole("button", { name: "Masuk" }).click();

  await expect(page).toHaveURL(/\/umkm$/);
  await expect(page.getByRole("heading", { name: "Daftar usaha" })).toBeVisible();
  await expect(page.locator("tbody tr").first()).toBeVisible();
  await expect(page.locator("tbody")).toContainText("Hutanamora");
  await expect(page.locator("tbody")).not.toContainText("Sintong Marnipi");
  await expect(page.locator("tbody tr").first()).toContainText("Simulasi — belum distandardisasi");

  // Buka pop-up Detail ringkas untuk melihat Revisi dan Verifikasi terakhir,
  // sekaligus uji focus trap Tab/Shift+Tab, penutupan Escape, & pemulihan fokus pemicu.
  const detailTrigger = page.locator("tbody tr").first().getByRole("button", { name: /detail/i });
  await detailTrigger.click();
  const detailPopup = page.getByRole("dialog");
  await expect(detailPopup).toBeVisible();
  await expect(detailPopup).toContainText("Revisi");
  await expect(detailPopup).toContainText("Verifikasi terakhir");
  for (let i = 0; i < 4; i += 1) {
    await page.keyboard.press("Tab");
    await expect(detailPopup.locator(":focus")).toHaveCount(1);
  }
  for (let i = 0; i < 2; i += 1) {
    await page.keyboard.press("Shift+Tab");
    await expect(detailPopup.locator(":focus")).toHaveCount(1);
  }
  await page.keyboard.press("Escape");
  await expect(detailPopup).toBeHidden();
  await expect(detailTrigger).toBeFocused();

  // 2. Tambah usaha -> modal "2,5 jt" ditolak di dekat isian -> perbaiki ke 2500000 -> simpan.
  await page.getByRole("link", { name: /Tambah usaha/ }).click();
  await expect(page).toHaveURL(/\/umkm\/baru$/);

  await page.getByLabel(/^Nama pengusaha/).fill(ownerName);
  await page.getByLabel(/^NIK/).fill(nik);
  await page.getByLabel(/^Nomor telepon/).fill(phone);
  await page.getByLabel(/^Nama usaha/).fill(businessName);
  await page.getByLabel(/^Jenis usaha/).fill("tenun ulos");
  await page.getByLabel(/^Modal/).fill("2,5 jt");
  await page.getByLabel(/^Memiliki NIB/).selectOption("ya");
  await page.getByLabel(/^Nomor NIB/).fill(nib);

  await page.getByRole("button", { name: "Simpan data" }).click();
  await expect(page.locator("#capital_idr-error")).toContainText("Modal harus bilangan bulat");

  await page.getByLabel(/^Modal/).fill("2500000");
  await page.getByRole("button", { name: "Simpan data" }).click();

  // 3. Buka ulang halaman detail -> nol awal utuh.
  await expect(page).toHaveURL(/\/umkm\/[0-9a-f-]+$/);
  const detailUrl = page.url();
  await page.reload();
  const main = page.locator("main");
  await expect(main).toContainText(nik);
  await expect(main).toContainText(nib);
  await expect(main).toContainText(phone);

  // 4. Ubah satu atribut dengan memilih alasan opsional (revisi naik ke 2).
  await page.getByRole("link", { name: "Ubah data" }).click();
  await expect(page).toHaveURL(/\/umkm\/[0-9a-f-]+\/ubah$/);
  await page.getByLabel(/^Lama usaha/).fill("5");
  await page.getByLabel(/^Alasan perubahan/).selectOption("KOREKSI_ISIAN");
  await page.getByRole("button", { name: "Simpan data" }).click();

  await expect(page).toHaveURL(detailUrl);
  await expect(page.locator(".summary-facts")).toContainText("2");

  // 5. Ubah status tanpa alasan ditolak, lalu dengan pilihan alasan terstruktur.
  await page.getByRole("button", { name: "Ubah status" }).click();
  await page.getByLabel(/^Status baru/).selectOption("BERHENTI");
  await page.getByRole("button", { name: "Simpan status" }).click();
  await expect(page.locator("#status-reason-error")).toContainText("Pilih alasan perubahan status");

  await page.getByLabel(/^Alasan perubahan status/).selectOption("PERUBAHAN_KEADAAN_USAHA");
  await page.getByRole("button", { name: "Simpan status" }).click();
  await expect(page.locator(".summary-status")).toContainText("Berhenti");
  await expect(page.locator(".summary-facts")).toContainText("3");

  // 6. Riwayat audit memuat tiga kejadian dan identitas hanya "berubah".
  await page.getByRole("link", { name: "Lihat riwayat perubahan" }).click();
  await expect(page).toHaveURL(/\/umkm\/[0-9a-f-]+\/riwayat$/);
  const items = page.locator(".audit-item");
  await expect(items).toHaveCount(3);
  await expect(page.locator(".audit-list")).toContainText("Pendataan baru");
  await expect(page.locator(".audit-list")).toContainText("Perubahan data");
  await expect(page.locator(".audit-list")).toContainText("Perubahan status");
  await expect(page.locator(".audit-list")).toContainText("berubah");
  await expect(page.locator(".audit-list")).not.toContainText(nik);
  await expect(page.locator(".audit-list")).not.toContainText(ownerName);
  await expect(page.locator(".audit-list")).not.toContainText(phone);

  // 7. Keluar -> masuk operator desa B -> akses langsung ditolak & pencarian kosong.
  await page.getByRole("button", { name: "Keluar" }).click();
  await expect(page).toHaveURL(/\/masuk$/);

  await page.getByLabel("Nama pengguna").fill("operator.desa.b");
  await page.getByLabel("Kata sandi").fill(DEMO_PASSWORD);
  await page.getByRole("button", { name: "Masuk" }).click();
  await expect(page).not.toHaveURL(/\/masuk$/);

  await page.goto(detailUrl);
  await expect(page.getByText("Data tidak ditemukan atau Anda tidak berhak mengaksesnya.")).toBeVisible();

  await page.goto("/umkm");
  await page.getByLabel("Cari nama pengusaha atau nama usaha").fill(businessName);
  await page.getByRole("button", { name: "Cari" }).click();
  await expect(page.getByText("Tidak ada usaha yang cocok dengan pencarian.")).toBeVisible();
});
