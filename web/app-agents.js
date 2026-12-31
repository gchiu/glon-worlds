"use strict";
/* Administration of agents and workers: the tab "Agents" of the management.
 *
 * It uses /api/agents, which the server gives to administrators only.  The
 * credential is in the server's answer once.  It is kept in one field of this
 * page and nowhere else, until "Done", or until the management is closed. */
const AGENT_RIGHTS = { read: "Read", join: "Join rooms", send: "Send" };
const AGENT_PLACES = [["claude", "Claude Code"], ["codex", "Codex"], ["opencode", "OpenCode"], ["launcher", "Glon launcher"], ["other", "Another MCP client"]];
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
  ui.create = button("agent-create", "Create agent or worker", function () { openAgentForm(null); });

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
  adminTabState.sections.agents.append(agentNode("h3", { textContent: "Agents and workers" }), ui.hint, ui.made, ui.create, ui.form, ui.list);

  /* Closing the management, or signing out, takes the credential away.  A touch beside
   * the card is easily made by mistake: while a credential is shown it does nothing. */
  new MutationObserver(function () { if (adminPanelEl.hidden) { forgetAgentToken(); closeAgentForm(); agentSay(""); } })
    .observe(adminPanelEl, { attributes: true, attributeFilter: ["hidden"] });
  adminPanelEl.addEventListener("click", function (ev) { if (ev.target === adminPanelEl && !ui.made.hidden) ev.stopImmediatePropagation(); }, true);
  return ui;
})();

function agentSay(text, kind) {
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
  return readJson(await fetch("/api/agents", {
    method: "POST", cache: "no-store",
    headers: { "Content-Type": "application/json", Accept: "application/json", "X-CSRF-Token": String(csrfToken || "") },
    body: JSON.stringify(payload)
  }));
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
  agentAdminRooms = rooms.map(function (g) { return { slug: String(g.slug), name: String(g.name || g.slug) }; });
  renderAgentAdmin();
}

function renderAgentAdmin() {
  agentUi.list.replaceChildren();
  if (!agentAdminList.length) agentUi.list.append(agentNode("p", { textContent: "No agents yet." }));
  for (const a of agentAdminList) {
    const state = a.disabled ? "Disabled" : a.live.length ? "Enabled" : a.newest.status === "revoked" ? "Revoked" : "Expired";
    const line = function (text, bad) { return agentNode("span", { className: "agent-more" + (bad ? " agent-ends" : ""), textContent: text }); };
    const label = agentNode("span", { className: "agent-state", textContent: state });
    const item = agentNode("div", { className: "agent-admin-item" },
      agentNode("strong", { textContent: a.display }), label,
      line(a.username + " \u00b7 " + (a.username.startsWith("agent-worker-") ? "worker" : "agent")),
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
  agentUi.save.textContent = a ? "Make new credential" : "Create";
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

function saveAgent() {
  const a = agentFormFor, days = Number(agentUi.days.value);
  const name = a ? a.username : agentUi.kind.value + agentUi.name.value.trim().toLowerCase();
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
