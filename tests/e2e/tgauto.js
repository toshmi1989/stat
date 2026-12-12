// Web App: the figure the page counts itself (inpatient flu visits = all − ambulatory) must appear in the field and follow the changes.
// Run: a demo DB with a Telegram person 700111 assigned to a facility, the server on :8220 with TELEGRAM_BOT_TOKEN=123456:TEST-TOKEN, then `node tests/e2e/tgauto.js` (expects 18 and 10).
const { chromium } = require("playwright"); const crypto = require("crypto");
const TOKEN = "123456:TEST-TOKEN";
function initData(uid) { const f = { auth_date: String(Math.floor(Date.now() / 1000)), query_id: "AAH", user: JSON.stringify({ id: uid, first_name: "Али" }) };
  const check = Object.keys(f).sort().map(k => `${k}=${f[k]}`).join("\n"); const secret = crypto.createHmac("sha256", "WebAppData").update(TOKEN).digest();
  f.hash = crypto.createHmac("sha256", secret).update(check).digest("hex"); return new URLSearchParams(f).toString(); }
(async () => {
  const b = await chromium.launch(); const p = await (await b.newContext({ viewport: { width: 390, height: 800 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true })).newPage(); const errs = [];
  p.on("pageerror", e => errs.push(String(e)));
  await p.route("https://telegram.org/**", r => r.abort());
  await p.addInitScript(d => { window.Telegram = { WebApp: { initData: d, themeParams: {}, ready() {}, expand() {}, close() {}, enableClosingConfirmation() {}, disableClosingConfirmation() {}, disableVerticalSwipes() {}, BackButton: { show() {}, hide() {}, onClick() {} }, HapticFeedback: { notificationOccurred() {}, impactOccurred() {}, selectionChanged() {} } } }; }, initData(700111));
  await p.goto("http://localhost:8220/tg"); await p.waitForTimeout(1500);
  for (let i = 0; i < 4 && !(await p.$("#i-visits_flu_amb")); i++) { for (const c of await p.$$eval(".field input:not([readonly])", e => e.map(x => x.id))) await p.fill("#" + c, "5").catch(() => {}); await p.click("#nx").catch(() => {}); await p.waitForTimeout(500); }
  console.log("inp placeholder:", await p.getAttribute("#i-visits_flu_inp", "placeholder"), "value before:", JSON.stringify(await p.inputValue("#i-visits_flu_inp")));
  await p.fill("#i-visits_flu", "30"); await p.fill("#i-visits_flu_amb", "12"); await p.waitForTimeout(900);
  console.log("inp value after:", await p.inputValue("#i-visits_flu_inp"), errs);
  await p.fill("#i-visits_flu_amb", "20"); await p.waitForTimeout(900);
  console.log("after change:", await p.inputValue("#i-visits_flu_inp"));
  
  await b.close();
})();
