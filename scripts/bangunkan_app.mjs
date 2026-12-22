// Membuka website dan menekan tombol "Yes, get this app back up!" bila aplikasi sedang tidur.
// Dijalankan terjadwal oleh .github/workflows/bangunkan-app.yml.
// Keluar dengan kode 1 (GitHub mengirim email gagal) bila aplikasi tetap tidur setelah ditunggu.
import { chromium } from "playwright";

const URL_APP = process.env.URL_APP || "https://indoecon-explorer.streamlit.app";
const TOMBOL = /get this app back up/i;
const BATAS_TUNGGU_MS = Number(process.env.BATAS_TUNGGU_MS || 5 * 60 * 1000);

const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  await page.goto(URL_APP, { waitUntil: "domcontentloaded", timeout: 60_000 });
  const tombol = page.getByRole("button", { name: TOMBOL });
  let tidur = false;
  try {
    await tombol.waitFor({ state: "visible", timeout: 20_000 });
    tidur = true;
  } catch {
    // Tombol tidak muncul: aplikasi sudah bangun.
  }
  if (!tidur) {
    console.log("Aplikasi sudah bangun; tidak ada yang perlu dilakukan.");
  } else {
    console.log("Aplikasi tidur; menekan tombol untuk membangunkan...");
    await tombol.click();
    await tombol.waitFor({ state: "hidden", timeout: BATAS_TUNGGU_MS });
    console.log("Aplikasi sedang dinyalakan kembali.");
  }
} catch (e) {
  console.error(`Gagal membangunkan aplikasi: ${e.name}: ${e.message.split("\n")[0]}`);
  process.exitCode = 1;
} finally {
  await browser.close();
}
