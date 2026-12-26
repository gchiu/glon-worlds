// A person in a real browser: log in, open a room, send messages with the
// button, one after the other.  Prints one JSON object.
//   node browser.mjs URL ROOM-NAME COUNT PREFIX [HEADERS-TO-ADD]
import { createRequire } from "node:module";
const from = process.env.PLAYWRIGHT_DIR || "/opt/node22/lib/node_modules/";
const { chromium } = createRequire(from)("playwright");
const [url, room, count, prefix, extra] = process.argv.slice(2);

const browser = await chromium.launch();
const context = await browser.newContext({
  ignoreHTTPSErrors: true,
  extraHTTPHeaders: Object.fromEntries(Array.from({ length: +(extra || 0) }, (_, i) => ["X-Extra-" + i, "v"])),
});
const page = await context.newPage();
const seen = { posts: [], refused: [], headers: 0, loggedOut: null, shown: 0 };
page.on("response", async (response) => {
  const request = response.request(), path = new URL(request.url()).pathname;
  if (!path.startsWith("/api/")) return;
  if (request.method() === "POST" && path === "/api/messages") {
    seen.posts.push(response.status());
    const headers = await request.headersArray().catch(() => []);
    seen.headers = Math.max(seen.headers, headers.length);
  }
  if (response.status() >= 400) seen.refused.push(path + " " + response.status());
});
// The first room answers slowly, and the person opens another meanwhile.  The
// message box stayed off then.
let first = true;
await page.route("**/api/messages?*", async (route) => {
  if (first) { first = false; await new Promise((done) => setTimeout(done, 800)); }
  await route.continue().catch(() => {});
});
await page.goto(url);
await page.fill("#login-username", "alice");
await page.fill("#login-password", "password123");
await page.click("#login-button");
await page.locator("#group-list").getByText(room, { exact: false }).first().click();
await page.waitForTimeout(500);
for (let i = 0; i < +count; i++) {
  await page.fill("#text", prefix + i);
  const answer = page.waitForResponse((r) => r.request().method() === "POST" && r.url().endsWith("/api/messages"), { timeout: 20000 });
  await page.click("#send-button");
  await answer;
  await page.waitForTimeout(150);
  if (!(await page.isVisible("#chat"))) { seen.loggedOut = i; break; }
}
await page.waitForTimeout(1000);
seen.shown = await page.locator("#messages").getByText(prefix, { exact: false }).count();
if (process.env.SHOT) await page.screenshot({ path: process.env.SHOT });
await browser.close();
console.log(JSON.stringify(seen));
