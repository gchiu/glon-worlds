// A page that is open and seen, first with nobody at it and then with somebody
// who moves the mouse.  Prints which of its requests for messages said so.
//   node idle.mjs URL ROOM-NAME
import { createRequire } from "node:module";
const from = process.env.PLAYWRIGHT_DIR || "/opt/node22/lib/node_modules/";
const { chromium } = createRequire(from)("playwright");
const [url, room] = process.argv.slice(2);
const browser = await chromium.launch();
const page = await (await browser.newContext({ ignoreHTTPSErrors: true })).newPage();
await page.clock.install();                         // time goes on only when told
let polls = [];
page.on("request", (request) => {
  const at = new URL(request.url());
  if (at.pathname === "/api/messages" && at.searchParams.has("after")) polls.push(at.searchParams.get("active"));
});
async function pass(seconds) {
  polls = [];
  for (let i = 0; i < seconds; i += 2) { await page.clock.runFor(2000); await new Promise((done) => setTimeout(done, 60)); }
  return { polls: polls.length, active: polls.filter((v) => v === "1").length };
}
const seen = {};
await page.goto(url);
await page.fill("#login-username", "alice");
await page.fill("#login-password", "password123");
await page.click("#login-button");
await page.locator("#group-list").getByText(room, { exact: false }).first().click();
await new Promise((done) => setTimeout(done, 1500));
seen.settling = await pass(70);                     // the click itself is told
seen.alone = await pass(130);
await page.mouse.move(200, 200); await page.mouse.move(220, 210);
seen.moved = await pass(20);
await page.keyboard.press("Shift");
seen.soon = await pass(20);                         // within the minute: not yet
seen.later = await pass(60);
seen.after = await pass(130);
seen.open = await page.isVisible("#chat");
await browser.close();
console.log(JSON.stringify(seen));
