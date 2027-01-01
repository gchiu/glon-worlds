"use strict";
/* Administration of agents and workers: the tab "Agents" of the management.
 *
 * An agent is created for a computer that runs host.py: the page sends the names of a
 * computer, one of its models and a room, and that computer does the rest.  No
 * credential comes here.  The part "Advanced" is for a program that somebody connects by hand:
 *
 * It uses /api/agents, which the server gives to administrators only.  The
 * credential is in the server's answer once.  It is kept in one field of this
 * page and nowhere else, until "Done", or until the management is closed. */
const AGENT_RIGHTS = { read: "Read", join: "Join rooms", send: "Send" };
const AGENT_PLACES = [["claude", "Claude Code"], ["codex", "Codex"], ["opencode", "OpenCode"], ["launcher", "Glon launcher"], ["other", "Another MCP client"]];
const AGENT_NOW = { available: "Running", busy: "Working", scheduled: "Resting: closed hours", paused: "Paused" };
let agentAdminHosts = [], agentAdminHosted = [];
let agentAdminList = [], agentAdminRooms = [], agentAdminRound = 0;

function agentNode(tag, props, ...children) {
  const node = Object.assign(document.createElement(tag), props || {});
  node.append(...children);
  return node;
}

const agentUi = (function () {
  const ui = {};
  const button = function (id, text, run) {
    const b = agentNode("button", { type: "button", id: id, textContent: text });
    b.addEventListener("click", run);
    return b;
  };
  ui.hint = agentNode("p", { id: "agent-hint", hidden: true });
  ui.hint.setAttribute("role", "status");
  ui.create = button("agent-create", "Connect a program by hand", function () { openAgentForm(null); });

  /* The form for an agent on one of the computers */
  ui.hostCreate = button("hosted-create", "Create agent", function () { openHostedForm(null); });
  ui.hostCreate.disabled = true;                 /* until the lists are loaded and a computer is approved */
  ui.hostWhy = agentNode("p", { id: "hosted-why", className: "admin-selected", textContent: "Loading\u2026" });
  ui.hostTitle = agentNode("h3", {});
  ui.hostName = agentNode("input", { id: "hosted-name", autocomplete: "off", spellcheck: false, maxLength: 26 });
  ui.hostName.setAttribute("autocapitalize", "none");
  ui.hostName.setAttribute("aria-label", "Username, after agent-");
  ui.hostNameLine = agentNode("label", {}, "Username", agentNode("span", { className: "agent-name-line" }, agentNode("span", { className: "agent-prefix", textContent: "agent-" }), ui.hostName));
  ui.hostDisplay = agentNode("input", { id: "hosted-display", maxLength: 64, autocomplete: "off" });
  ui.hostHost = agentNode("select", { id: "hosted-host" });
  ui.hostProvider = agentNode("select", { id: "hosted-provider" });
  ui.hostPreset = agentNode("select", { id: "hosted-preset" });
  ui.hostRoom = agentNode("select", { id: "hosted-room" });
  ui.hostAbout = agentNode("textarea", { id: "hosted-about", rows: 3, maxLength: 600, placeholder: "For example: look for errors in the reasoning." });
  ui.hostTurns = agentNode("input", { id: "hosted-turns", type: "number", min: "1" });
  ui.hostDuty = agentNode("input", { id: "hosted-duty", type: "checkbox" });
  ui.hostNote = agentNode("p", { className: "admin-selected" });
  ui.hostSave = agentNode("button", { type: "submit", id: "hosted-save" });
  ui.hostForm = agentNode("form", { id: "hosted-form", className: "admin-form", hidden: true }, ui.hostTitle, ui.hostNameLine,
    agentNode("label", {}, "Display name", ui.hostDisplay), agentNode("label", {}, "Runs on", ui.hostHost),
    agentNode("label", {}, "Provider", ui.hostProvider), agentNode("label", {}, "Model", ui.hostPreset), ui.hostNote, agentNode("label", {}, "Room", ui.hostRoom),
    agentNode("label", {}, "Its part in the room (may be empty)", ui.hostAbout), agentNode("label", {}, "Answers a day, at most", ui.hostTurns),
    agentNode("label", { className: "agent-choice" }, ui.hostDuty, "Also answers messages that name nobody"),
    agentNode("div", { className: "admin-actions" }, ui.hostSave, button("hosted-cancel", "Cancel", closeHostedForm)));
  ui.hostForm.noValidate = true;
  ui.hostForm.addEventListener("submit", function (ev) { ev.preventDefault(); saveHosted(); });
  ui.hostHost.addEventListener("change", function () { hostedChoices("host"); });
  ui.hostProvider.addEventListener("change", function () { hostedChoices("provider"); });
  ui.hostPreset.addEventListener("change", function () { hostedChoices("preset"); });
  ui.hosts = agentNode("div", { id: "agent-hosts", className: "agent-admin-list" });
  ui.hosts.setAttribute("role", "list");

  /* The form, to create one or to renew */
  ui.title = agentNode("h3", { id: "agent-form-title" });
  ui.kind = agentNode("select", { id: "agent-kind" }, new Option("Agent: takes part in conversations", "agent-"), new Option("Worker: a development session", "agent-worker-"));
  ui.prefix = agentNode("span", { className: "agent-prefix" });
  ui.name = agentNode("input", { id: "agent-name", autocomplete: "off", spellcheck: false });
  ui.name.setAttribute("autocapitalize", "none");
  ui.name.setAttribute("aria-label", "Username, after its beginning");
  ui.display = agentNode("input", { id: "agent-display", maxLength: 64, autocomplete: "off" });
  ui.rooms = agentNode("div", { id: "agent-rooms", className: "agent-choices" });
  ui.rights = agentNode("div", { id: "agent-rights", className: "agent-choices" });
  ui.days = agentNode("input", { id: "agent-days", type: "number", min: "1", max: "90" });
  ui.end = agentNode("input", { id: "agent-end-old", type: "checkbox" });
  ui.fresh = agentNode("div", { className: "admin-form" },
    agentNode("label", {}, "Kind", ui.kind),
    agentNode("label", {}, "Username", agentNode("span", { className: "agent-name-line" }, ui.prefix, ui.name)),
    agentNode("label", {}, "Display name", ui.display));
  ui.endLine = agentNode("label", { className: "agent-choice" }, ui.end, "End the old credential now");
  ui.save = agentNode("button", { type: "submit", id: "agent-save" });
  ui.form = agentNode("form", { id: "agent-form", className: "admin-form", hidden: true }, ui.title, ui.fresh,
    agentNode("fieldset", {}, agentNode("legend", { textContent: "Rooms" }), ui.rooms),
    agentNode("fieldset", {}, agentNode("legend", { textContent: "Permissions" }), ui.rights),
    agentNode("label", {}, "Credential ends after (days, 1 to 90)", ui.days), ui.endLine,
    agentNode("div", { className: "admin-actions" }, ui.save, button("agent-cancel", "Cancel", closeAgentForm)));
  ui.form.noValidate = true;
  ui.form.addEventListener("submit", function (ev) { ev.preventDefault(); saveAgent(); });
  ui.kind.addEventListener("change", agentKind);

  /* The new credential, shown once */
  ui.token = agentNode("input", { id: "agent-token", type: "password", readOnly: true, autocomplete: "off" });
  ui.token.setAttribute("aria-label", "Credential");
  ui.show = button("agent-token-show", "Show", function () {
    ui.token.type = ui.token.type === "password" ? "text" : "password";
    ui.show.textContent = ui.token.type === "password" ? "Show" : "Hide";
  });
  ui.store = agentNode("pre", { id: "agent-store", tabIndex: 0 });
  ui.place = agentNode("select", { id: "agent-place" }, ...AGENT_PLACES.map(function (p) { return new Option(p[1], p[0]); }));
  ui.settings = agentNode("pre", { id: "agent-settings", tabIndex: 0 });
  ui.after = agentNode("p", { className: "admin-selected" });
  ui.place.addEventListener("change", agentSettings);
  ui.madeTitle = agentNode("h3", {});
  ui.made = agentNode("div", { id: "agent-made", className: "admin-form", hidden: true }, ui.madeTitle,
    agentNode("p", { className: "admin-selected", textContent: "It is shown only this once. Never put it into a room or a chat." }),
    ui.token, agentNode("div", { className: "admin-actions" }, ui.show, button("agent-token-copy", "Copy credential", function () { agentCopy(ui.token.value, "Credential"); })),
    agentNode("strong", { textContent: "1. Store it on the agent's computer" }),
    agentNode("p", { className: "admin-selected", textContent: "Run this in a terminal (Linux, macOS or WSL), paste the credential and press Enter. Nothing is shown while you paste." }),
    ui.store, button("agent-store-copy", "Copy command", function () { agentCopy(ui.store.textContent, "Command"); }),
    agentNode("strong", { textContent: "2. Connect it" }), agentNode("label", {}, "Program", ui.place),
    ui.settings, button("agent-settings-copy", "Copy settings", function () { agentCopy(ui.settings.textContent, "Settings"); }), ui.after,
    button("agent-done", "Done, forget the credential", function () { forgetAgentToken(); agentSay("The credential was removed from this page."); }));

  ui.list = agentNode("div", { id: "agent-list", className: "agent-admin-list" });
  ui.list.setAttribute("role", "list");
  ui.computers = agentNode("div", { className: "admin-form" }, agentNode("h3", { textContent: "Computers" }), ui.hosts);
  ui.advanced = agentNode("details", { id: "agent-advanced" }, agentNode("summary", { textContent: "Advanced: external development workers" }),
    agentNode("p", { className: "admin-selected", textContent: "For a program that you start yourself, such as a development session. It needs a terminal on its computer." }), ui.create, ui.form, ui.made);
  adminTabState.sections.agents.append(agentNode("h3", { textContent: "Agents and workers" }), ui.hint, ui.hostCreate, ui.hostWhy, ui.hostForm, ui.list, ui.computers, ui.advanced);

  /* Closing the management, or signing out, takes the credential away.  A touch beside
   * the card is easily made by mistake: while a credential is shown it does nothing. */
  new MutationObserver(function () { if (adminPanelEl.hidden) { forgetAgentToken(); closeAgentForm(); closeHostedForm(); agentSay(""); } })
    .observe(adminPanelEl, { attributes: true, attributeFilter: ["hidden"] });
  adminPanelEl.addEventListener("click", function (ev) { if (ev.target === adminPanelEl && !ui.made.hidden) ev.stopImmediatePropagation(); }, true);
  return ui;
})();

/* Beside the forms; and if the management was closed meanwhile, where the room says things. */
function agentSay(text, kind) {
  if (text && kind && adminPanelEl.hidden && isAdmin()) status(text, kind);
  agentUi.hint.hidden = !text;
  agentUi.hint.textContent = text;
  agentUi.hint.dataset.kind = kind || "";
  if (text) agentUi.hint.scrollIntoView({ block: "nearest" });
}

async function agentCopy(text, what) {
  let done = false;
  try { await navigator.clipboard.writeText(text); done = true; } catch (_) { /* said below */ }
  agentSay(done ? what + " copied." : what + " could not be copied: select it and copy it by hand.", done ? "success" : "error");
}

function forgetAgentToken() {
  agentUi.token.value = "";
  agentUi.token.type = "password";
  agentUi.show.textContent = "Show";
  agentUi.made.hidden = true;
}

async function agentPost(payload) {
  let res;
  try {
    res = await fetch("/api/agents", {
      method: "POST", cache: "no-store", signal: AbortSignal.timeout(AGENT_WAIT),
      headers: { "Content-Type": "application/json", Accept: "application/json", "X-CSRF-Token": String(csrfToken || "") },
      body: JSON.stringify(payload)
    });
  } catch (_) {
    throw new Error("No answer from the server. It may have been done all the same: look at the list before you try again.");
  }
  if (res.status === 401) throw new Error("Nothing was done: your sign-in has ended. Sign in again.");
  return readJson(res);
}

/* ---- the list ---- */

function showAgentAdmin() {
  if (!isAdmin()) return;
  loadAgentAdmin().catch(function (e) { agentSay("Agents unavailable: " + String(e.message || e), "error"); });
}

async function loadAgentAdmin() {
  const round = ++agentAdminRound;
  const get = async function (path) { return readJson(await fetch(path, { cache: "no-store", headers: { Accept: "application/json" } })); };
  const data = await get("/api/agents");
  const rooms = [];
  for (let offset = 0, more = true; more && offset < 960; offset += 32) {
    const page = await get("/api/groups?offset=" + offset);
    rooms.push(...page.groups.filter(function (g) { return !g.archived; }));
    more = page.has_more === true;
  }
  if (round !== agentAdminRound) return;
  /* The server gives credentials; here one agent is one entry, and its newest credential comes first. */
  const byName = new Map();
  for (const c of data.agents) {
    const name = String(c.username);
    if (!byName.has(name)) byName.set(name, { username: name, display: String(c.display_name || name), disabled: c.disabled === true, credentials: [] });
    byName.get(name).credentials.push(c);
  }
  const now = Date.now() / 1000;
  agentAdminList = Array.from(byName.values()).sort(function (a, b) { return a.username < b.username ? -1 : 1; });
  for (const a of agentAdminList) {
    a.live = a.credentials.filter(function (c) { return c.status !== "revoked" && c.status !== "expired" && c.expires_at > now; });
    a.newest = a.live[0] || a.credentials[0];
  }
  agentAdminHosts = Array.isArray(data.hosts) ? data.hosts : [];
  agentAdminHosted = Array.isArray(data.hosted) ? data.hosted : [];
  agentAdminRooms = rooms.map(function (g) { return { slug: String(g.slug), name: String(g.name || g.slug) }; });
  renderAgentAdmin();
}

function renderAgentAdmin() {
  agentUi.list.replaceChildren();
  renderAgentHosts();
  for (const h of agentAdminHosted) agentUi.list.append(hostedItem(h));
  if (!agentAdminList.length && !agentAdminHosted.length) agentUi.list.append(agentNode("p", { textContent: "No agents yet." }));
  const hosted = new Set(agentAdminHosted.map(function (h) { return h.username; }));
  for (const a of agentAdminList) {
    if (hosted.has(a.username)) continue;
    const state = a.disabled ? "Disabled" : a.live.length ? "Enabled" : a.newest.status === "revoked" ? "Revoked" : "Expired";
    const line = function (text, bad) { return agentNode("span", { className: "agent-more" + (bad ? " agent-ends" : ""), textContent: text }); };
    const label = agentNode("span", { className: "agent-state", textContent: state });
    const item = agentNode("div", { className: "agent-admin-item" },
      agentNode("strong", { textContent: a.display }), label,
      line("@" + a.username + " \u00b7 " + (a.username.startsWith("agent-worker-") ? "worker" : "agent")),
      line("Rooms: " + a.newest.rooms.join(", ")),
      line("May: " + a.newest.scopes.map(function (s) { return AGENT_RIGHTS[s] || s; }).join(", ")));
    item.setAttribute("role", "listitem");
    item.dataset.agent = a.username;
    item.dataset.state = state.toLowerCase();
    const days = Math.floor((a.newest.expires_at - Date.now() / 1000) / 86400);
    item.append(a.live.length
      ? line("Credential ends " + inviteDate(a.newest.expires_at) + (a.live.length > 1 ? " \u00b7 " + a.live.length + " credentials work" : ""), days < 14)
      : line("No working credential", true));
    if (a.newest.last_used_at) item.append(line("Last used " + inviteDate(a.newest.last_used_at)));
    const act = function (text, run) {
      const b = agentNode("button", { type: "button", textContent: text });
      b.setAttribute("aria-label", text + " " + a.username);
      b.addEventListener("click", function () { run(a, b); });
      return b;
    };
    const actions = agentNode("div", { className: "admin-actions" }, act("Renew", openAgentForm), a.disabled ? act("Enable", switchAgent) : act("Disable", switchAgent));
    if (a.live.length) actions.append(act("Revoke", revokeAgent));
    item.append(actions);
    agentUi.list.append(item);
  }
}

/* ---- what the buttons do ---- */

async function agentWork(button, doing, work) {
  button.disabled = true;
  agentSay(doing);
  let said = "", kind = "success";
  try { said = await work(); } catch (e) { said = String(e.message || e); kind = "error"; }
  try { await loadAgentAdmin(); } catch (_) { said += " The list could not be loaded again."; }
  button.disabled = false;
  agentSay(said, kind);
}

function switchAgent(a, button) {
  const off = !a.disabled;
  if (off && !window.confirm("Disable " + a.username + "? It loses access at once. You can enable it again.")) return;
  agentWork(button, (off ? "Disabling " : "Enabling ") + a.username + "\u2026", async function () {
    await agentPost({ action: off ? "disable" : "enable", username: a.username });
    if (off) return a.username + " is disabled and has no access any more.";
    return a.username + " is enabled. " + (a.live.length ? "Its credential works again." : "It has no working credential: renew it.");
  });
}

/* Ends all of them; says how far it came if one fails. */
async function endCredentials(credentials) {
  let left = credentials.length;
  for (const c of credentials) {
    try { await agentPost({ action: "revoke", id: c.id }); left -= 1; } catch (e) {
      if (/already revoked/.test(String(e.message))) { left -= 1; continue; }
      throw new Error(left + " old " + (left === 1 ? "credential still works: " : "credentials still work: ") + String(e.message || e));
    }
  }
}

function revokeAgent(a, button) {
  if (!window.confirm("Revoke " + (a.live.length > 1 ? "all " + a.live.length + " credentials" : "the credential") + " of " + a.username + "? This cannot be undone; the agent then needs a new one.")) return;
  agentWork(button, "Revoking\u2026", async function () {
    await endCredentials(a.live);
    return "Revoked. " + a.username + " has no working credential any more.";
  });
}

/* ---- create and renew ---- */

function agentChoices(box, name, choices, chosen) {
  box.replaceChildren(...choices.map(function (c) {
    return agentNode("label", { className: "agent-choice" }, agentNode("input", { type: "checkbox", name: name, value: c[0], checked: chosen.includes(c[0]) }), c[1]);
  }));
}
function agentChosen(box) {
  return Array.from(box.querySelectorAll("input:checked")).map(function (i) { return i.value; });
}
function agentKind() {
  agentUi.prefix.textContent = agentUi.kind.value;
  agentUi.name.maxLength = 32 - agentUi.kind.value.length;
}
function closeAgentForm() {
  agentUi.form.hidden = true;
  agentUi.create.hidden = false;
}

let agentFormFor = null;
function openAgentForm(a) {
  agentFormFor = a;
  forgetAgentToken();
  agentSay("");
  agentUi.title.textContent = a ? "Renew " + a.username : "New agent or worker";
  agentUi.save.textContent = a ? "Make new credential" : "Create credential";
  agentUi.fresh.hidden = !!a;
  agentUi.endLine.hidden = !(a && a.live.length);
  agentUi.end.checked = true;
  agentUi.name.value = agentUi.display.value = "";
  agentUi.kind.value = "agent-";
  agentKind();
  agentUi.days.value = "30";
  agentChoices(agentUi.rooms, "agent-room", agentAdminRooms.map(function (r) { return [r.slug, r.name]; }), a ? a.newest.rooms : []);
  agentChoices(agentUi.rights, "agent-right", Object.entries(AGENT_RIGHTS), a ? a.newest.scopes : Object.keys(AGENT_RIGHTS));
  agentUi.create.hidden = true;
  agentUi.form.hidden = false;
  agentUi.form.scrollIntoView({ block: "nearest" });
  (a ? agentUi.days : agentUi.name).focus();
}

/* ---- agents on a computer ---- */

function agentLine(text, bad) { return agentNode("span", { className: "agent-more" + (bad ? " agent-ends" : ""), textContent: text }); }
function agentButton(text, name, run) {
  const b = agentNode("button", { type: "button", textContent: text });
  b.setAttribute("aria-label", text + " " + name);
  b.addEventListener("click", function () { run(b); });
  return b;
}
function hostById(id) { return agentAdminHosts.find(function (h) { return h.id === id; }); }
function hostHere(h) { return !!h && typeof h.seen === "number" && h.seen < 90; }
function presetsOf(h) { return h && Array.isArray(h.presets) ? h.presets.filter(function (p) { return p && typeof p === "object"; }) : []; }

function renderAgentHosts() {
  agentUi.hosts.replaceChildren();
  const ready = agentAdminHosts.some(function (h) { return h.approved && presetsOf(h).length; });
  const asks = agentAdminHosts.filter(function (h) { return !h.approved; });
  agentUi.hostCreate.disabled = !ready;
  agentUi.hostWhy.hidden = ready;
  agentUi.hostWhy.textContent = asks.length ? "First approve the computer that shall run your agents: " + asks.map(function (h) { return String(h.name); }).join(", ") + ", just below."
    : agentAdminHosts.length ? "Your computer has not sent its models yet. Open this tab again in a moment." : "No computer can run agents yet. It must first be set up to ask here.";
  /* What waits for a person comes before the list. */
  const place = asks.length ? agentUi.hostWhy : agentUi.list;
  if (place.nextElementSibling !== agentUi.computers) place.after(agentUi.computers);
  if (!agentAdminHosts.length) agentUi.hosts.append(agentNode("p", { className: "admin-selected", textContent: "No computer has asked to run agents yet." }));
  for (const h of agentAdminHosts) {
    const name = String(h.name), state = !h.approved ? "waiting" : hostHere(h) ? "online" : "offline";
    const item = agentNode("div", { className: "agent-admin-item" }, agentNode("strong", { textContent: name }),
      agentNode("span", { className: "agent-state", textContent: { waiting: "Asks to be let in", online: "Online", offline: "Offline" }[state] }));
    item.setAttribute("role", "listitem");
    item.dataset.host = name;
    item.dataset.state = state;
    if (h.approved) {
      item.append(agentLine("Models: " + (presetsOf(h).map(function (p) { return String(p.label) + (p.ready ? "" : " (not installed)"); }).join(", ") || "none yet")));
      if (state === "offline") item.append(agentLine("Last heard " + agoText(Number(h.seen) || 0) + ". Its agents do not run now.", true));
    } else item.append(agentLine("Asked by " + String(h.asked_by) + ", code " + String(h.code) + ". Say yes only if you have just set up this computer."));
    const act = function (button, sure, doing, action, done) {
      if (sure && !window.confirm(sure)) return;
      agentWork(button, doing, async function () { await agentPost({ action: action, id: h.id }); return done; });
    };
    item.append(agentNode("div", { className: "admin-actions" }, h.approved
      ? agentButton("Remove", name, function (b) { act(b, "Remove " + name + "? Its agents lose access at once and are removed too.", "Removing\u2026", "remove-host", name + " is removed, with its agents."); })
      : agentNode("span", { className: "admin-actions" },
        agentButton("Approve", name, function (b) { act(b, "Let " + name + " (code " + h.code + ") run agents that you create?", "Approving\u2026", "approve-host", name + " may run agents now."); }),
        agentButton("Refuse", name, function (b) { act(b, "", "Refusing\u2026", "remove-host", name + " was refused."); }))));
    agentUi.hosts.append(item);
  }
}

/* What is true now: what its computer says of the program, and the program of itself. */
function hostedState(h) {
  const host = hostById(h.host);
  if (h.disabled) return ["disabled", "Stopped"];
  if (h.state === "problem") return ["problem", "Problem"];
  if (!hostHere(host)) return ["offline", "Computer offline"];
  if (h.state === "running" && typeof h.beat === "number" && h.beat < 180 && Object.hasOwn(AGENT_NOW, h.now)) return [h.now === "available" || h.now === "busy" ? "enabled" : "resting", AGENT_NOW[h.now]];
  return ["starting", "Starting"];
}

function hostedItem(h) {
  const name = String(h.username), host = hostById(h.host), state = hostedState(h);
  const preset = presetsOf(host).find(function (p) { return p.id === h.preset; });
  const item = agentNode("div", { className: "agent-admin-item" }, agentNode("strong", { textContent: String(h.display_name) }),
    agentNode("span", { className: "agent-state", textContent: state[1] }),
    agentLine("@" + name + " \u00b7 " + (preset ? String(preset.provider) + ", " + String(preset.label) : String(h.preset)) + " \u00b7 on " + (host ? String(host.name) : "?")),
    agentLine("Room: " + String(h.room) + " \u00b7 at most " + h.turns + (h.turns === 1 ? " answer" : " answers") + " a day" + (h.duty ? " \u00b7 also answers what names nobody" : "")));
  item.setAttribute("role", "listitem");
  item.dataset.agent = name;
  item.dataset.state = state[0];
  if (state[0] === "problem") item.append(agentLine(String(h.why || "It does not run."), true));
  if (state[0] === "starting") item.append(agentLine("Its computer has not said yet that it runs. This takes about half a minute."));
  if (state[0] === "resting" && h.note) item.append(agentLine(String(h.note)));
  const off = h.disabled === true;
  item.append(agentNode("div", { className: "admin-actions" },
    agentButton(off ? "Start" : "Stop", name, function (b) {
      agentWork(b, (off ? "Starting " : "Stopping ") + name + "\u2026", async function () {
        await agentPost({ action: off ? "enable" : "disable", username: name });
        if (off) watchHosted(name);
        return off ? name + " is being started." : name + " is stopped and has no access.";
      });
    }),
    agentButton("Change", name, function () { openHostedForm(h); }),
    agentButton("Remove", name, function (b) {
      if (!window.confirm("Remove " + name + "? It stops and loses access at once. Its messages stay.")) return;
      agentWork(b, "Removing\u2026", async function () { await agentPost({ action: "remove", username: name }); return name + " is removed."; });
    })));
  return item;
}

/* Fill the choices that depend on the one that was changed; keep what still fits. */
function hostedChoices(from) {
  const ui = agentUi, host = hostById(Number(ui.hostHost.value)), presets = presetsOf(host);
  const fill = function (select, options, keep) {
    select.replaceChildren(...options);
    if (options.some(function (o) { return o.value === keep && !o.disabled; })) select.value = keep;
    else { const first = options.find(function (o) { return !o.disabled; }); if (first) select.value = first.value; }
  };
  if (from === "host") fill(ui.hostProvider, Array.from(new Set(presets.map(function (p) { return String(p.provider); }))).map(function (p) { return new Option(p, p); }), ui.hostProvider.value);
  if (from !== "preset") fill(ui.hostPreset, presets.filter(function (p) { return String(p.provider) === ui.hostProvider.value; }).map(function (p) {
    return Object.assign(new Option(String(p.label) + (p.ready ? "" : " (not installed)"), String(p.id)), { disabled: !p.ready });
  }), ui.hostPreset.value);
  const preset = presets.find(function (p) { return p.id === ui.hostPreset.value; });
  const most = preset ? Number(preset.turns) || 1 : 1;
  ui.hostTurns.max = String(most);
  if (from !== "keep" && (!ui.hostTurns.value || Number(ui.hostTurns.value) > most)) ui.hostTurns.value = String(most);
  const closed = preset && Array.isArray(preset.closed_utc) ? preset.closed_utc.map(function (c) { return c.join(" ").replace(/ (\S+)$/, "\u2013$1"); }).join(", ") : "";
  ui.hostNote.textContent = (hostHere(host) ? "" : "This computer is offline: the agent starts when it is back. ") + (preset ? "This computer allows " + most + " answers a day." : "This computer offers no model now.") + (closed ? " Not used at " + closed + " UTC." : "")
    + " What the room says to it goes to " + (ui.hostProvider.value || "the provider") + ".";
}

const AGENT_WAIT = 25000;
let hostedFormFor = null, hostedWatch = 0;
function closeHostedForm() {
  agentUi.hostForm.hidden = true;
  agentUi.hostCreate.hidden = false;
}
function openHostedForm(h) {
  const ui = agentUi;
  hostedFormFor = h;
  hostedWatch = 0;
  agentSay("");
  ui.hostTitle.textContent = h ? "Change " + h.username : "New agent";
  ui.hostSave.textContent = h ? "Save" : "Create and start";
  ui.hostNameLine.hidden = !!h;
  ui.hostName.value = "";
  ui.hostDisplay.value = h ? String(h.display_name) : "";
  ui.hostAbout.value = h ? String(h.about) : "";
  ui.hostTurns.value = h ? String(h.turns) : "";
  ui.hostDuty.checked = !!h && !!h.duty;
  ui.hostHost.replaceChildren(...agentAdminHosts.filter(function (o) { return o.approved; }).sort(function (a, b) { return hostHere(b) - hostHere(a); })
    .map(function (o) { return new Option(String(o.name) + (hostHere(o) ? "" : " (offline)"), String(o.id)); }));
  if (h) ui.hostHost.value = String(h.host);
  hostedChoices("host");
  const preset = h && presetsOf(hostById(h.host)).find(function (p) { return p.id === h.preset; });
  if (preset) { ui.hostProvider.value = String(preset.provider); hostedChoices("provider"); if (preset.ready) ui.hostPreset.value = h.preset; hostedChoices("preset"); }
  ui.hostRoom.replaceChildren(...agentAdminRooms.map(function (r) { return new Option(r.name, r.slug); }));
  ui.hostRoom.value = h ? String(h.room) : agentAdminRooms.some(function (r) { return r.slug === currentGroup; }) ? currentGroup : ui.hostRoom.value;
  ui.hostCreate.hidden = true;
  ui.hostForm.hidden = false;
  ui.hostForm.scrollIntoView({ block: "nearest" });
  (h ? ui.hostDisplay : ui.hostName).focus();
}

function saveHosted() {
  const ui = agentUi, h = hostedFormFor, turns = Number(ui.hostTurns.value), most = Number(ui.hostTurns.max);
  const name = h ? String(h.username) : "agent-" + ui.hostName.value.trim().toLowerCase().replace(/^agent-/, "");
  const wrong = !/^agent-[a-z0-9][a-z0-9-]{0,25}$/.test(name) ? "The username needs a-z, 0-9 or -, and at most 32 characters together."
    : !ui.hostPreset.value ? "This computer offers no model now." : !ui.hostRoom.value ? "Choose a room."
        : !Number.isInteger(turns) || turns < 1 || turns > most ? "Answers a day: 1 to " + most + "."
          : new TextEncoder().encode(ui.hostAbout.value.trim()).length > 600 ? "The text about its part is too long." : "";
  if (wrong) { agentSay(wrong, "error"); return; }
  agentWork(ui.hostSave, h ? "Saving\u2026" : "Creating\u2026", async function () {
    await agentPost({ action: "host", username: name, display_name: ui.hostDisplay.value.trim() || name, host: Number(ui.hostHost.value), preset: ui.hostPreset.value,
      room: ui.hostRoom.value, about: ui.hostAbout.value.trim(), turns: turns, duty: ui.hostDuty.checked, change: !!h });
    closeHostedForm();
    if (!h || !h.disabled) watchHosted(name);
    return h ? name + " is changed." + (h.disabled ? " It is still stopped." : " Its computer applies it now.") : name + " is created. Its computer starts it now.";
  });
}

/* Look every 3 seconds until it runs, and say so; at most two minutes. */
async function watchHosted(name) {
  const mine = hostedWatch = Date.now() + Math.random(), began = Date.now();
  while (hostedWatch === mine && Date.now() - began < 120000) {
    await new Promise(function (done) { setTimeout(done, 3000); });
    if (hostedWatch !== mine) return;
    try { await loadAgentAdmin(); } catch (_) { continue; }
    const h = agentAdminHosted.find(function (o) { return o.username === name; });
    if (hostedWatch !== mine) return;
    if (!h) { agentSay(name + " is not in the list any more: it was removed.", "error"); return; }
    if (h.disabled) { agentSay(name + " was stopped before it ran.", "error"); return; }
    const state = hostedState(h);
    if (state[0] === "enabled") { agentSay(name + " is running in " + h.room + (h.display_name === name ? "" : ", where the list shows it as \u201c" + h.display_name + "\u201d") + ". Write @" + name + " there to speak to it.", "success"); return; }
    if (state[0] === "resting") { agentSay(name + " is started, and rests now: " + (h.note || state[1]) + ".", "success"); return; }
    if (state[0] === "problem") { agentSay(name + " does not run: " + h.why + ".", "error"); return; }
    if (state[0] === "offline") { agentSay(name + " starts when its computer is online again.", "error"); return; }
  }
  if (hostedWatch === mine) agentSay(name + " did not start within two minutes. Look at its line below again later.", "error");
}

function saveAgent() {
  const a = agentFormFor, days = Number(agentUi.days.value);
  const name = a ? a.username : agentUi.kind.value + agentUi.name.value.trim().toLowerCase().replace(/^agent-(worker-)?/, "");
  const rooms = agentChosen(agentUi.rooms), scopes = agentChosen(agentUi.rights);
  const wrong = !a && !/^agent-[a-z0-9-]{1,26}$/.test(name) || !a && !agentUi.name.value.trim() ? "The username needs a-z, 0-9 or -, and at most 32 characters together."
    : !a && agentUi.kind.value === "agent-" && name.startsWith("agent-worker-") ? "This name is a worker's: choose the kind Worker."
      : !a && agentAdminList.some(function (o) { return o.username === name; }) ? name + " exists already: use Renew."
        : !rooms.length ? "Choose at least one room." : !scopes.length ? "Choose at least one permission."
          : !Number.isInteger(days) || days < 1 || days > 90 ? "The credential ends after 1 to 90 days." : "";
  if (wrong) { agentSay(wrong, "error"); return; }
  agentWork(agentUi.save, a ? "Renewing\u2026" : "Creating\u2026", async function () {
    const made = await agentPost({ action: "create", username: name, display_name: agentUi.display.value.trim() || name, rooms: rooms, scopes: scopes, days: days });
    /* The management may have been closed meanwhile: then nobody sees the credential, and it is not kept. */
    if (adminPanelEl.hidden) { await endCredentials([made]); return ""; }
    closeAgentForm();
    showAgentToken(name, String(made.token));
    let old = "";
    if (a && a.live.length) {
      if (agentUi.end.checked) { await endCredentials(a.live).catch(function (e) { throw new Error("The new credential of " + name + " is ready, but " + e.message); }); old = " The old one has ended."; }
      else old = " The old one still works: revoke it later by renewing again, or let it end.";
    }
    return (a ? "New credential for " + name + ", until " : name + " is created. Its credential works until ") + inviteDate(made.expires_at) + "." + old
      + (a && a.disabled ? " The agent is still disabled." : "");
  });
}

/* ---- the settings for its program ---- */

let agentSettingsFor = "";
function showAgentToken(name, token) {
  agentSettingsFor = name;
  agentUi.madeTitle.textContent = "Credential of " + name;
  agentUi.token.value = token;
  agentUi.store.textContent = "(umask 077; mkdir -p ~/.config/glon-worlds; read -rs T && printf %s \"$T\" > ~/.config/glon-worlds/" + name + ".token)";
  agentSettings();
  agentUi.made.hidden = false;
}

/* None of these holds the credential itself: it stays in the file of step 1. */
function agentSettings() {
  const name = agentSettingsFor, url = location.origin + "/mcp", at = "~/.config/glon-worlds/" + name, place = agentUi.place.value;
  const token = "GLON_WORLDS_TOKEN=$(cat " + at + ".token) ";
  const file = function (value) { return "cat > " + at + ".json <<'END'\n" + JSON.stringify(value, null, 2) + "\nEND\n"; };
  /* An agent that only talks gets the room's tools and no others; a worker keeps the tools of its session. */
  const only = { "*": "deny", "worlds_*": "allow" };
  const limits = name.startsWith("agent-worker-") ? {} : { permission: only, agent: { build: { permission: only } } };
  let after = "The first line writes the settings, the last one starts the program.";
  if (place === "claude") {
    agentUi.settings.textContent = file({ mcpServers: { worlds: { type: "http", url: url, headers: { Authorization: "Bearer ${GLON_WORLDS_TOKEN}" } } } }) + token + "claude --mcp-config " + at + ".json";
  } else if (place === "codex") {
    agentUi.settings.textContent = token + "codex -c 'mcp_servers.worlds.url=\"" + url + "\"' -c 'mcp_servers.worlds.bearer_token_env_var=\"GLON_WORLDS_TOKEN\"'";
    after = "This starts Codex with the connection. Its own settings are not changed.";
  } else if (place === "opencode") {
    agentUi.settings.textContent = file({ $schema: "https://opencode.ai/config.json", ...limits, mcp: { worlds: { type: "remote", url: url, headers: { Authorization: "Bearer {env:GLON_WORLDS_TOKEN}" } } } }) + token + "OPENCODE_CONFIG=" + at + ".json opencode";
  } else if (place === "launcher") {
    agentUi.settings.textContent = JSON.stringify({ name: name, token_file: at + ".token" }, null, 2);
    after = "The launcher's file names the credential like this, beside the agent's program and limits. After a renewal only step 1 is needed, and then a restart of the launcher.";
  } else {
    agentUi.settings.textContent = "Address:   " + url + "\nTransport: Streamable HTTP\nHeader:    Authorization: Bearer <the credential>";
    after = "Take the credential from the file of step 1 or from a variable of the environment, if the program can.";
  }
  agentUi.after.textContent = after;
}
