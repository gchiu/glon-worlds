// The line that says who is there, in a real browser.  Prints one JSON object.
//   node agents.mjs URL ROOM-NAME OTHER-ROOM [PICTURE]
import { createRequire } from "node:module";
const { chromium } = createRequire(process.env.PLAYWRIGHT_DIR || "/opt/node22/lib/node_modules/")("playwright");
const [url, room, other, picture] = process.argv.slice(2);
const browser = await chromium.launch();
const page = await (await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width: 1000, height: 560 } })).newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
let asked = 0;
page.on("request", (r) => { if (r.url().includes("agents=1")) asked++; });
await page.goto(url);
await page.fill("#login-username", "alice");
await page.fill("#login-password", "password123");
await page.click("#login-button");
const line = page.locator("#agents-line");
const open = async (name) => {
  if (await page.isVisible("#nav-toggle")) await page.click("#nav-toggle");      // on a phone the rooms are in a drawer
  await page.locator("#group-list").getByText(name, { exact: false }).first().click();
};
await open(room);
await line.locator(".agent-item").first().waitFor({ timeout: 8000 });
const items = await line.locator(".agent-item").evaluateAll((all) => all.map((e) => [e.dataset.state, ...[...e.children].map((c) => c.textContent)]));
if (picture) await page.screenshot({ path: picture });
await page.setViewportSize({ width: 390, height: 700 });
const wide = await page.evaluate(() => document.documentElement.scrollWidth);
if (picture) await page.screenshot({ path: picture.replace(".png", "-phone.png") });
const before = asked;
await page.waitForTimeout(4000);
const extra = asked - before;
await open(other);
await page.waitForTimeout(1500);
const hidden = await line.isHidden();
await browser.close();
console.log(JSON.stringify({ items, wide, extra, hidden, errors }));
