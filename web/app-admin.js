"use strict";
/* M11B: page the lists that index.html owns (groups, members) and the admin
 * lists below.  Keeping the markup untouched preserves the deployed PWA shell
 * copy byte-for-byte; this asset is loaded by both shells. */
let groupsOffset = 0, groupsHasMore = false;
let membersOffset = 0, membersHasMore = false;
let adminUsersOffset = 0, adminUsersHasMore = false;
let invitesOffset = 0, invitesHasMore = false;
let groupsPager = null, membersPager = null;
let adminUsersPager = null, invitesPager = null;
let adminGroupsPager = null;
let adminTabState = null;

function m11bPager(parent, onPrev, onNext) {
  const wrap = document.createElement("div");
  wrap.className = "pager";
  wrap.style.display = "flex";
  wrap.style.gap = ".3rem";
  wrap.style.margin = ".35rem 0";
  const prev = document.createElement("button");
  prev.type = "button";
  prev.textContent = "Previous";
  prev.disabled = true;
  prev.style.flex = "1";
  const next = document.createElement("button");
  next.type = "button";
  next.textContent = "Next";
  next.disabled = true;
  next.style.flex = "1";
  prev.addEventListener("click", function () { if (!prev.disabled) onPrev(); });
  next.addEventListener("click", function () { if (!next.disabled) onNext(); });
  wrap.append(prev, next);
  parent.append(wrap);
  return {
    prev: prev,
    next: next,
    update: function (offset, hasMore) {
      prev.disabled = offset <= 0;
      next.disabled = !hasMore;
    }
  };
}

function loadGroupsPage(delta) {
  const next = groupsOffset + delta;
  if (next < 0) return;
  loadGroups(next, { preserveSelection: true }).catch(function (e) {
    status("Groups unavailable: " + String(e.message || e), "error");
  });
}

function loadMembersPage(delta) {
  const next = membersOffset + delta;
  if (next < 0) return;
  loadMembers(next);
}

function loadAdminUsersPage(delta) {
  const next = adminUsersOffset + delta;
  if (next < 0) return;
  loadAdminUsers(next);
}

function loadInvitesPage(delta) {
  const next = invitesOffset + delta;
  if (next < 0) return;
  loadInvites(next);
}

(function () {
  const card = document.querySelector("#admin-panel .admin-card");
  if (!card) return;
  const section = document.createElement("div");
  section.id = "registered-users-section";
  const heading = document.createElement("h3");
  heading.textContent = "Registered users";
  const label = document.createElement("label");
  label.textContent = "Search";
  const search = document.createElement("input");
  search.id = "user-search";
  search.maxLength = 64;
  search.autocomplete = "off";
  search.placeholder = "Username or display name";
  label.append(search);
  const list = document.createElement("div");
  list.id = "user-list";
  list.className = "member-list";
  section.append(heading, label, list);
  adminUsersPager = m11bPager(section, function () { loadAdminUsersPage(-32); },
    function () { loadAdminUsersPage(32); });
  card.append(section);

  const inviteSection = document.createElement("div");
  inviteSection.id = "invite-section";
  const inviteHeading = document.createElement("h3");
  inviteHeading.textContent = "Invitations";
  /* Invite user form: collapsed behind the Create invitation button. */
  const inviteLabelLabel = document.createElement("label");
  inviteLabelLabel.textContent = "Label (optional)";
  const inviteLabel = document.createElement("input");
  inviteLabel.id = "invite-label";
  inviteLabel.maxLength = 64;
  inviteLabel.autocomplete = "off";
  inviteLabelLabel.append(inviteLabel);
  const inviteDaysLabel = document.createElement("label");
  inviteDaysLabel.textContent = "Expiry (days)";
  const inviteDays = document.createElement("input");
  inviteDays.id = "invite-days";
  inviteDays.type = "number";
  inviteDays.min = "1";
  inviteDays.max = "365";
  inviteDays.value = "7";
  inviteDaysLabel.append(inviteDays);
  const inviteGroupLabel = document.createElement("label");
  inviteGroupLabel.textContent = "Add to group";
  const inviteGroup = document.createElement("select");
  inviteGroup.id = "invite-group";
  inviteGroupLabel.append(inviteGroup);
  const inviteCreate = document.createElement("button");
  inviteCreate.type = "button";
  inviteCreate.id = "invite-create";
  inviteCreate.textContent = "Generate invitation";
  const inviteResult = document.createElement("div");
  inviteResult.id = "invite-result";
  inviteResult.hidden = true;
  const inviteCode = document.createElement("input");
  inviteCode.id = "invite-code";
  inviteCode.readOnly = true;
  const inviteLink = document.createElement("input");
  inviteLink.id = "invite-link";
  inviteLink.readOnly = true;
  const inviteCopyCode = document.createElement("button");
  inviteCopyCode.type = "button";
  inviteCopyCode.textContent = "Copy code";
  const inviteCopyLink = document.createElement("button");
  inviteCopyLink.type = "button";
  inviteCopyLink.textContent = "Copy link";
  inviteResult.append(inviteCode, inviteLink, inviteCopyCode, inviteCopyLink);
  const inviteForm = document.createElement("div");
  inviteForm.id = "invite-form";
  inviteForm.className = "admin-form";
  inviteForm.hidden = true;
  inviteForm.append(inviteLabelLabel, inviteDaysLabel, inviteGroupLabel, inviteCreate);
  const inviteList = document.createElement("div");
  inviteList.id = "invite-list";
  inviteList.className = "member-list";
  inviteSection.append(inviteHeading, inviteForm, inviteResult, inviteList);
  invitesPager = m11bPager(inviteSection, function () { loadInvitesPage(-32); },
    function () { loadInvitesPage(32); });
  card.append(inviteSection);
})();

groupsPager = m11bPager(document.getElementById("groups-panel"),
  function () { loadGroupsPage(-32); }, function () { loadGroupsPage(32); });
membersPager = m11bPager(document.getElementById("members-section"),
  function () { loadMembersPage(-32); }, function () { loadMembersPage(32); });

/* W5.8: four compact administration tabs.  The markup in index.html is
 * unchanged for PWA byte parity; this script regroups the existing sections
 * into Groups / Members / Users / Invitations panels. */
(function () {
  const card = document.querySelector("#admin-panel .admin-card");
  if (!card) return;

  const tabs = document.createElement("div");
  tabs.className = "admin-tabs";
  tabs.setAttribute("role", "tablist");
  const panels = document.createElement("div");
  panels.className = "admin-panels";

  const defs = [
    ["groups", "Groups"],
    ["members", "Members"],
    ["users", "Users"],
    ["invites", "Invitations"],
    ["agents", "Agents"]
  ];
  const buttons = {};
  const sections = {};
  for (const [name, label] of defs) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "admin-tab";
    btn.id = "admin-tab-" + name;
    btn.dataset.tab = name;
    btn.textContent = label;
    btn.setAttribute("role", "tab");
    btn.setAttribute("aria-selected", name === "groups" ? "true" : "false");
    tabs.append(btn);
    buttons[name] = btn;

    const panel = document.createElement("section");
    panel.className = "admin-panel";
    panel.id = "admin-panel-" + name;
    panel.setAttribute("role", "tabpanel");
    panel.hidden = name !== "groups";
    panels.append(panel);
    sections[name] = panel;
    btn.addEventListener("click", function () { setAdminTab(name); });
  }

  card.append(tabs, panels);

  // Groups: current page, selected-group summary, create form and archive.
  const groupsPanel = sections.groups;
  const groupsHeading = document.createElement("h3");
  groupsHeading.textContent = "Groups";
  const groupList = document.createElement("div");
  groupList.id = "admin-group-list";
  groupList.className = "admin-group-list";
  const selectedLine = document.createElement("p");
  selectedLine.className = "admin-selected";
  selectedLine.append(document.createTextNode("Selected: "));
  const selectedName = document.createElement("span");
  selectedName.id = "admin-selected-group";
  selectedName.textContent = "None";
  selectedLine.append(selectedName);
  const createToggle = document.createElement("button");
  createToggle.type = "button";
  createToggle.id = "admin-group-create-toggle";
  createToggle.textContent = "Create group";
  createToggle.className = "admin-toggle";
  createToggle.addEventListener("click", function () {
    const show = createGroupFormEl.hidden;
    createGroupFormEl.hidden = !show;
    createToggle.textContent = show ? "Hide create form" : "Create group";
    if (show && newGroupNameEl) newGroupNameEl.focus();
  });

  createGroupFormEl.hidden = true;
  createGroupFormEl.classList.add("admin-form");
  groupsPanel.append(groupsHeading, groupList);
  adminGroupsPager = m11bPager(groupsPanel,
    function () { loadGroupsPage(-32); }, function () { loadGroupsPage(32); });
  archiveGroupEl.remove();
  groupsPanel.append(selectedLine, createToggle, createGroupFormEl, archiveGroupEl);

  // Members: reuse the existing section, including its add form and pager.
  membersSectionEl.remove();
  sections.members.append(membersSectionEl);

  // Users: the M11B search/list/pager section.
  const users = document.getElementById("registered-users-section");
  if (users) {
    users.remove();
    sections.users.append(users);
  }

  // Invitations: collapse the create form behind a button.
  const invites = document.getElementById("invite-section");
  const inviteForm = document.getElementById("invite-form");
  if (invites) {
    const inviteToggle = document.createElement("button");
    inviteToggle.type = "button";
    inviteToggle.id = "admin-invite-toggle";
    inviteToggle.textContent = "Create invitation";
    inviteToggle.className = "admin-toggle";
    inviteToggle.addEventListener("click", function () {
      if (!inviteForm) return;
      const show = inviteForm.hidden;
      inviteForm.hidden = !show;
      inviteToggle.textContent = show ? "Hide create form" : "Create invitation";
      if (show) {
        const first = document.getElementById("invite-label");
        if (first) first.focus();
      }
    });
    invites.remove();
    sections.invites.append(inviteToggle, invites);
  }

  adminTabState = { tabs: tabs, panels: panels, buttons: buttons, sections: sections };
  setAdminTab("groups");
})();

function setAdminTab(name) {
  if (!adminTabState) return;
  const active = adminTabState.buttons[name] ? name : "groups";
  for (const key of Object.keys(adminTabState.buttons)) {
    adminTabState.buttons[key].setAttribute("aria-selected", key === active ? "true" : "false");
  }
  for (const key of Object.keys(adminTabState.sections)) {
    adminTabState.sections[key].hidden = key !== active;
  }
  if (active === "groups") renderAdminGroups();
  if (active === "agents") openAgentAdmin();
}

/* The agents' part is a file of its own (this one has nearly the size that the
 * server can send).  Only administrators who open its tab load it. */
let agentAdminAsset = null;
function openAgentAdmin() {
  if (typeof showAgentAdmin === "function") { showAgentAdmin(); return; }
  if (agentAdminAsset) return;
  agentAdminAsset = document.createElement("script");
  agentAdminAsset.src = "/app-agents.js";
  agentAdminAsset.addEventListener("load", function () { showAgentAdmin(); });
  agentAdminAsset.addEventListener("error", function () {
    agentAdminAsset.remove();
    agentAdminAsset = null;
    adminHintEl.hidden = false;
    adminHintEl.textContent = "The agents' section was not loaded. Choose the tab again.";
  });
  document.head.append(agentAdminAsset);
}

function renderAdminGroups() {
  const list = document.getElementById("admin-group-list");
  if (!list) return;
  list.replaceChildren();
  for (const g of groups) {
    const row = document.createElement("button");
    row.type = "button";
    row.className = "admin-group-row";
    if (g.slug === currentGroup) row.setAttribute("aria-current", "true");
    const name = document.createElement("span");
    name.className = "admin-group-name";
    name.textContent = groupName(g);
    const meta = document.createElement("span");
    meta.className = "admin-group-meta";
    meta.textContent = "#" + String(g.slug) + (g.archived ? " · archived" : "");
    row.append(name, meta);
    row.addEventListener("click", function () { adminSelectGroup(String(g.slug)); });
    list.append(row);
  }
  if (!groups.length) {
    const p = document.createElement("p");
    p.textContent = "No groups.";
    list.append(p);
  }
  const selected = document.getElementById("admin-selected-group");
  if (selected) {
    selected.textContent = currentGroupInfo ? groupName(currentGroupInfo) : "None";
  }
  if (adminGroupsPager) adminGroupsPager.update(groupsOffset, groupsHasMore);
}

async function adminSelectGroup(slug) {
  const g = groupBySlug(slug);
  if (!g) return;
  await selectGroup(slug, { force: true });
  if (typeof openAdmin === "function") await openAdmin();
  resetAdminForms();
  setAdminTab("groups");
}

if (typeof groupNewEl !== "undefined" && groupNewEl) {
  groupNewEl.addEventListener("click", function () {
    resetAdminForms();
    setAdminTab("groups");
    renderAdminGroups();
  });
}
if (typeof groupManageEl !== "undefined" && groupManageEl) {
  groupManageEl.addEventListener("click", function () {
    resetAdminForms();
    setAdminTab("groups");
    renderAdminGroups();
  });
}

function resetAdminForms() {
  const groupForm = document.getElementById("create-group-form");
  const groupToggle = document.getElementById("admin-group-create-toggle");
  const inviteForm = document.getElementById("invite-form");
  const inviteToggle = document.getElementById("admin-invite-toggle");
  if (groupForm) groupForm.hidden = true;
  if (groupToggle) groupToggle.textContent = "Create group";
  if (inviteForm) inviteForm.hidden = true;
  if (inviteToggle) inviteToggle.textContent = "Create invitation";
}

let adminSearchTimer = null;

function adminUserSearch() {
  return document.getElementById("user-search");
}

function adminUserList() {
  return document.getElementById("user-list");
}

async function loadGroups(offset, options) {
  const opts = options || {};
  const off = Math.max(0, Math.floor(Number(offset) || 0) / 32 * 32);
  const res = await fetch("/api/groups?offset=" + off, {
    cache: "no-store", headers: { Accept: "application/json" }
  });
  const data = await readJson(res);
  if (!data || !Array.isArray(data.groups)) throw new Error("Malformed group list.");
  groups = data.groups.filter(g => g && typeof g.slug === "string");
  groupsCanCreate = data.can_create === true;
  groupsOffset = off;
  groupsHasMore = data.has_more === true;
  if (!opts.preserveSelection) {
    if (!groupBySlug(currentGroup)) {
      currentGroup = groupBySlug(DEFAULT_GROUP) ? DEFAULT_GROUP
        : (groups.length ? groups[0].slug : DEFAULT_GROUP);
    }
  }
  const found = groupBySlug(currentGroup);
  if (found) currentGroupInfo = found;
  else if (!opts.preserveSelection) currentGroupInfo = null;
  else if (!currentGroupInfo) {
    currentGroupInfo = groups.length ? groups[0] : null;
    if (currentGroupInfo) currentGroup = currentGroupInfo.slug;
  }
  renderGroups();
  renderGroupChrome();
  if (groupsPager) groupsPager.update(off, groupsHasMore);
  renderAdminGroups();
}

async function loadMembers(offset) {
  const list = document.getElementById("member-list");
  if (!list) return;
  const off = Math.max(0, Math.floor(Number(offset) || 0) / 32 * 32);
  membersOffset = off;
  list.replaceChildren();
  try {
    const res = await fetch("/api/groups?members=" + encodeURIComponent(currentGroup) +
                            "&offset=" + off, {
      cache: "no-store", headers: { Accept: "application/json" }
    });
    const data = await readJson(res);
    const members = Array.isArray(data.members) ? data.members : [];
    membersHasMore = data.has_more === true;
    if (!members.length) {
      const p = document.createElement("p");
      p.textContent = currentGroup === DEFAULT_GROUP
        ? "No explicit member rows." : "No members.";
      list.append(p);
      if (membersPager) membersPager.update(off, false);
      return;
    }
    for (const m of members) {
      const row = document.createElement("div");
      row.className = "member-row";
      const name = document.createElement("span");
      name.className = "member-name";
      name.textContent = String(m.display_name || m.username || m.user_id);
      const role = document.createElement("span");
      role.className = "member-role";
      role.textContent = String(m.role || "member");
      row.append(name, role);
      if (currentGroup !== DEFAULT_GROUP) {
        const remove = document.createElement("button");
        remove.type = "button";
        remove.textContent = "Remove";
        remove.addEventListener("click", function () {
          removeMember(String(m.username || ""));
        });
        row.append(remove);
      }
      list.append(row);
    }
    if (membersPager) membersPager.update(off, membersHasMore);
  } catch (e) {
    const hint = document.getElementById("admin-hint");
    if (hint) {
      hint.hidden = false;
      hint.textContent = "Members unavailable: " + String(e.message || e);
    }
    if (membersPager) membersPager.update(off, false);
  }
}

async function addMemberToGroup(username) {
  const name = String(username || "").trim();
  if (!name) {
    adminHintEl.hidden = false;
    adminHintEl.textContent = "Username is required.";
    return;
  }
  if (!currentGroupInfo || currentGroupInfo.archived) {
    adminHintEl.hidden = false;
    adminHintEl.textContent = "This group is archived and read-only.";
    return;
  }
  adminHintEl.hidden = false;
  adminHintEl.textContent = "Adding " + name + "…";
  try {
    await groupPost({ action: "add", group: currentGroup, username: name });
    adminHintEl.textContent = "Added " + name + " to " + groupName(currentGroupInfo) + ".";
    status(adminHintEl.textContent, "success");
    memberUsernameEl.value = "";
    await loadMembers();
    await loadAdminUsers();
  } catch (e) {
    adminHintEl.textContent = String(e.message || e);
  }
}

async function addAdminUser(username) {
  await addMemberToGroup(username);
}

async function addMember() {
  const username = memberUsernameEl.value.trim();
  if (!username) {
    adminHintEl.hidden = false;
    adminHintEl.textContent = "Username is required.";
    return;
  }
  addMemberBtn.disabled = true;
  try {
    await addMemberToGroup(username);
  } finally {
    addMemberBtn.disabled = false;
  }
}

async function loadAdminUsers(offset) {
  const list = adminUserList();
  if (!list) return;
  const off = Math.max(0, Math.floor(Number(offset) || 0) / 32 * 32);
  adminUsersOffset = off;
  list.replaceChildren();
  try {
    const q = adminUserSearch().value.trim();
    const res = await fetch("/api/groups?users=1&q=" + encodeURIComponent(q) +
                            "&offset=" + off, {
      cache: "no-store", headers: { Accept: "application/json" }
    });
    const data = await readJson(res);
    const users = Array.isArray(data.users) ? data.users : [];
    adminUsersHasMore = data.has_more === true;
    if (!users.length) {
      const p = document.createElement("p");
      p.textContent = q ? "No matching users." : "No registered users.";
      list.append(p);
      if (adminUsersPager) adminUsersPager.update(off, false);
      return;
    }
    for (const u of users) {
      const memberGroups = String(u.groups || "").split(",").filter(Boolean);
      const already = memberGroups.includes(currentGroup);
      const row = document.createElement("div");
      row.className = "member-row";
      const name = document.createElement("span");
      name.className = "member-name";
      name.textContent = String(u.username || "");
      const meta = document.createElement("span");
      meta.className = "member-role";
      const parts = [String(u.display_name || ""), String(u.status || "")];
      parts.push(memberGroups.length ? memberGroups.join(", ") : "no groups");
      meta.textContent = parts.filter(Boolean).join(" · ");
      row.append(name, meta);
      if (currentGroup !== DEFAULT_GROUP && !isReadOnly()) {
        if (already) {
          const tag = document.createElement("span");
          tag.className = "member-role";
          tag.textContent = "member";
          row.append(tag);
        } else {
          const add = document.createElement("button");
          add.type = "button";
          add.textContent = "Add";
          add.addEventListener("click", function () {
            addAdminUser(String(u.username || ""));
          });
          row.append(add);
        }
      }
      list.append(row);
    }
    if (adminUsersPager) adminUsersPager.update(off, adminUsersHasMore);
  } catch (e) {
    adminHintEl.hidden = false;
    adminHintEl.textContent = "Users unavailable: " + String(e.message || e);
    if (adminUsersPager) adminUsersPager.update(off, false);
  }
}

const searchEl = adminUserSearch();
if (searchEl) {
  searchEl.addEventListener("input", function () {
    if (adminSearchTimer) clearTimeout(adminSearchTimer);
    adminSearchTimer = setTimeout(function () { loadAdminUsers(0); }, 200);
  });
}

function inviteEl(id) {
  return document.getElementById(id);
}

function fillInviteGroups() {
  const select = inviteEl("invite-group");
  if (!select) return;
  const keep = select.value;
  select.replaceChildren(new Option("General only", ""));
  if (typeof groups !== "undefined" && Array.isArray(groups)) {
    for (const g of groups) {
      if (!g || !g.slug || g.slug === "general" || g.archived) continue;
      select.append(new Option(String(g.name || g.slug), String(g.slug)));
    }
  }
  if (keep && Array.from(select.options).some(function (o) { return o.value === keep; })) {
    select.value = keep;
  } else if (typeof currentGroup !== "undefined" && currentGroup &&
             currentGroup !== "general" &&
             Array.from(select.options).some(function (o) { return o.value === currentGroup; })) {
    select.value = currentGroup;
  }
}

function inviteDate(value) {
  const n = Number(value);
  if (!Number.isFinite(n) || n <= 0) return "";
  return new Date(n * 1000).toLocaleString();
}

function inviteStatusLabel(value) {
  const text = String(value || "");
  if (text === "pending") return "Pending";
  if (text === "used") return "Used";
  if (text === "expired") return "Expired";
  if (text === "revoked") return "Revoked";
  return text || "Unknown";
}

async function loadInvites(offset) {
  const list = inviteEl("invite-list");
  if (!list) return;
  const off = Math.max(0, Math.floor(Number(offset) || 0) / 32 * 32);
  invitesOffset = off;
  fillInviteGroups();
  list.replaceChildren();
  try {
    const res = await fetch("/api/invites?offset=" + off, {
      cache: "no-store", headers: { Accept: "application/json" }
    });
    const data = await readJson(res);
    const invites = Array.isArray(data.invitations) ? data.invitations : [];
    invitesHasMore = data.has_more === true;
    if (!invites.length) {
      const p = document.createElement("p");
      p.textContent = "No invitations yet.";
      list.append(p);
      if (invitesPager) invitesPager.update(off, false);
      return;
    }
    for (const inv of invites) {
      const row = document.createElement("div");
      row.className = "member-row";
      const name = document.createElement("span");
      name.className = "member-name";
      name.textContent = String(inv.label || "Invitation");
      const meta = document.createElement("span");
      meta.className = "member-role";
      const parts = [inv.group ? "Group " + inv.group : "General only",
                     inviteStatusLabel(inv.status)];
      if (inv.used_by) parts.push("by " + inv.used_by);
      if (inv.status === "used" && inv.used_at) parts.push(inviteDate(inv.used_at));
      else if (inv.expires_at) parts.push("expires " + inviteDate(inv.expires_at));
      meta.textContent = parts.filter(Boolean).join(" · ");
      row.append(name, meta);
      if (inv.status === "pending" || inv.status === "expired") {
        const revoke = document.createElement("button");
        revoke.type = "button";
        revoke.textContent = "Revoke";
        revoke.addEventListener("click", function () {
          revokeInvite(Number(inv.id));
        });
        row.append(revoke);
      }
      list.append(row);
    }
    if (invitesPager) invitesPager.update(off, invitesHasMore);
  } catch (e) {
    adminHintEl.hidden = false;
    adminHintEl.textContent = "Invitations unavailable: " + String(e.message || e);
    if (invitesPager) invitesPager.update(off, false);
  }
}

async function invitePost(payload) {
  const res = await fetch("/api/invites", {
    method: "POST",
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      "X-CSRF-Token": String(csrfToken || "")
    },
    body: JSON.stringify(Object.assign({ csrf: csrfToken }, payload))
  });
  return readJson(res);
}

async function createInvite() {
  const button = inviteEl("invite-create");
  if (!button) return;
  const label = inviteEl("invite-label").value.trim();
  const days = Number(inviteEl("invite-days").value || "7");
  const group = inviteEl("invite-group").value;
  if (!Number.isInteger(days) || days < 1 || days > 365) {
    adminHintEl.hidden = false;
    adminHintEl.textContent = "Expiry must be 1 to 365 days.";
    return;
  }
  button.disabled = true;
  adminHintEl.hidden = false;
  adminHintEl.textContent = "Creating invitation…";
  try {
    const data = await invitePost({
      action: "create", label: label || "Invitation", days: days, group: group
    });
    const code = String(data.code || "");
    inviteEl("invite-code").value = code;
    inviteEl("invite-link").value = location.origin + String(data.link || ("/?invite=" + code));
    inviteEl("invite-result").hidden = false;
    inviteEl("invite-label").value = "";
    adminHintEl.textContent = "Invitation created. The code is shown once.";
    await loadInvites();
  } catch (e) {
    adminHintEl.textContent = String(e.message || e);
  } finally {
    button.disabled = false;
  }
}

async function revokeInvite(id) {
  if (!Number.isInteger(id) || id < 1) return;
  if (!window.confirm("Revoke this unused invitation?")) return;
  adminHintEl.hidden = false;
  adminHintEl.textContent = "Revoking invitation…";
  try {
    await invitePost({ action: "revoke", id: id });
    adminHintEl.textContent = "Invitation revoked.";
    await loadInvites();
  } catch (e) {
    adminHintEl.textContent = String(e.message || e);
  }
}

async function copyInviteText(text) {
  if (!text) return;
  let copied = false;
  try {
    await navigator.clipboard.writeText(text);
    copied = true;
  } catch (e) {}
  if (!copied) {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.append(area);
    area.select();
    try { document.execCommand("copy"); } finally { area.remove(); }
  }
  adminHintEl.hidden = false;
  adminHintEl.textContent = "Invitation copied.";
}

const inviteCreateButton = inviteEl("invite-create");
if (inviteCreateButton) inviteCreateButton.addEventListener("click", createInvite);
const inviteCopyCodeButton = inviteEl("invite-result");
if (inviteCopyCodeButton) {
  inviteCopyCodeButton.children[2].addEventListener("click", function () {
    copyInviteText(inviteEl("invite-code").value);
  });
  inviteCopyCodeButton.children[3].addEventListener("click", function () {
    copyInviteText(inviteEl("invite-link").value);
  });
}

/* If the session resolved before this asset finished loading, startChat may
 * already have used the non-paged list.  Re-fetch only the first page. */
if (typeof currentUser !== "undefined" && currentUser) {
  setTimeout(function () {
    if (!currentUser) return;
    loadGroups(0, { preserveSelection: true }).catch(function (e) {
      status("Groups unavailable: " + String(e.message || e), "error");
    });
  }, 0);
}

/* ==== W5.9 PRIVATE MESSAGES ==============================================
 * The server represents a private conversation as a hidden two-member group
 * with a reserved @pm-<low-id>-<high-id> slug.  This keeps the ordinary
 * message/reply/media path and its membership checks, while the sidebar
 * exposes conversations separately under the other participant's name.
 * index.html remains byte-identical to the PWA shell. */
let pmConversations = [];
const pmBySlug = new Map();
let pmLoaded = false;
let pmSectionEl = null;
let pmFormEl = null;
let pmInputEl = null;
let pmListEl = null;
let pmToggleEl = null;

function isPMView() {
  return !!(currentGroup && pmBySlug.has(String(currentGroup)));
}

function pmName(pm) {
  return String((pm && (pm.name || pm.username)) || "Private conversation");
}

function renderPM() {
  const list = pmListEl || document.getElementById("pm-list");
  if (!list) return;
  list.replaceChildren();
  if (!pmConversations.length) {
    const empty = document.createElement("p");
    empty.className = "pm-empty";
    empty.textContent = "No private messages.";
    list.append(empty);
    return;
  }
  for (const pm of pmConversations) {
    const item = document.createElement("button");
    item.type = "button";
    item.className = "pm-item";
    item.dataset.slug = String(pm.slug);
    item.setAttribute("role", "listitem");
    if (String(currentGroup) === String(pm.slug)) {
      item.setAttribute("aria-current", "true");
    }
    const name = document.createElement("span");
    name.className = "pm-name";
    name.textContent = pmName(pm);
    const meta = document.createElement("span");
    meta.className = "pm-meta";
    meta.textContent = "@" + String(pm.username || pm.slug);
    item.append(name, meta);
    item.addEventListener("click", function () {
      selectGroup(String(pm.slug), { force: true });
    });
    list.append(item);
  }
}

async function loadPM() {
  if (typeof currentUser === "undefined" || !currentUser) {
    pmConversations = [];
    pmBySlug.clear();
    pmLoaded = false;
    renderPM();
    return;
  }
  try {
    const res = await fetch("/api/groups?pm=1", {
      cache: "no-store", headers: { Accept: "application/json" }
    });
    const data = await readJson(res);
    const list = data && Array.isArray(data.conversations) ? data.conversations : [];
    const next = [];
    const bySlug = new Map();
    for (const c of list) {
      if (!c || typeof c.slug !== "string" || !c.slug) continue;
      const pm = {
        slug: c.slug,
        username: String(c.username || ""),
        name: String(c.display_name || c.username || c.slug),
        description: "Private conversation",
        archived: false,
        role: "member",
        pm: true
      };
      next.push(pm);
      bySlug.set(pm.slug, pm);
    }
    pmConversations = next;
    pmBySlug.clear();
    for (const [slug, pm] of bySlug) pmBySlug.set(slug, pm);
    pmLoaded = true;
    if (currentGroup && pmBySlug.has(String(currentGroup))) {
      currentGroupInfo = pmBySlug.get(String(currentGroup));
    }
    renderPM();
    renderGroupChrome();
  } catch (e) {
    pmLoaded = false;
    renderPM();
    if (typeof status === "function") {
      status("Private messages unavailable: " + String(e.message || e), "error");
    }
  }
}

async function openPM(username) {
  const name = String(username == null ? "" : username).trim();
  if (!name) {
    status("Enter a username.", "error");
    return false;
  }
  try {
    const res = await fetch("/api/groups", {
      method: "POST",
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        "X-CSRF-Token": String(csrfToken || "")
      },
      body: JSON.stringify({ action: "pm", username: name, csrf: csrfToken })
    });
    if (!res.ok) throw await parseError(res);
    const data = await res.json();
    if (!data || typeof data.slug !== "string" || !data.slug) {
      throw new Error("Malformed private conversation.");
    }
    const pm = {
      slug: data.slug,
      username: String(data.username || name),
      name: String(data.display_name || data.username || name),
      description: "Private conversation",
      archived: false,
      role: "member",
      pm: true
    };
    pmBySlug.set(pm.slug, pm);
    if (!pmConversations.some(function (x) { return x.slug === pm.slug; })) {
      pmConversations.push(pm);
    }
    renderPM();
    await loadPM();
    await selectGroup(pm.slug, { force: true });
    return true;
  } catch (e) {
    status(String(e.message || e), "error");
    return false;
  }
}

function pmCommand(value) {
  const text = String(value == null ? "" : value);
  const m = /^\s*@pm(?:\s+([^\s]{1,64})(?:\s+([\s\S]*))?)?\s*$/i.exec(text);
  if (!m) return null;
  return { username: m[1] || "", rest: m[2] || "" };
}

function markPMDraft(name) {
  textEl.classList.add("pm-draft");
  textEl.setAttribute("data-draft", name);
  textEl.placeholder = "Draft for " + name + " — press Send to post";
  textEl.setAttribute("aria-label", "Unsent private draft for " + name);
  status("Draft for " + name + " is in the composer. Nothing has been posted — press Send.", "success");
}

function clearPMDraft() {
  if (!textEl.classList.contains("pm-draft")) return;
  textEl.classList.remove("pm-draft");
  textEl.removeAttribute("data-draft");
  textEl.setAttribute("aria-label", "Message");
  renderGroupChrome();
}

async function runPmCommand(cmd) {
  if (!cmd.username) {
    status("Use @pm username to open a private conversation.", "error");
    return;
  }
  const ok = await openPM(cmd.username);
  if (!ok) return;
  textEl.value = cmd.rest || "";
  if (cmd.rest) {
    textEl.focus();
    markPMDraft(pmName(pmBySlug.get(String(currentGroup))));
  } else {
    clearPMDraft();
    status("Private conversation opened.", "success");
  }
}

(function initPMUI() {
  if (typeof groupManageEl !== "undefined" && groupManageEl) {
    groupManageEl.textContent = "Management";
  }
  if (pmSectionEl) return;
  const panel = document.getElementById("groups-panel");
  if (!panel) return;
  const section = document.createElement("section");
  section.id = "pm-section";
  section.className = "pm-section";
  section.setAttribute("aria-label", "Private messages");

  const head = document.createElement("div");
  head.className = "pm-head";
  const heading = document.createElement("h2");
  heading.textContent = "Private messages";
  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.id = "pm-new";
  toggle.textContent = "New";
  head.append(heading, toggle);

  const form = document.createElement("form");
  form.id = "pm-new-form";
  form.className = "pm-new-form";
  form.hidden = true;
  const input = document.createElement("input");
  input.id = "pm-new-username";
  input.maxLength = 64;
  input.autocomplete = "off";
  input.placeholder = "Username";
  input.setAttribute("aria-label", "Username for a new private message");
  const submit = document.createElement("button");
  submit.type = "submit";
  submit.textContent = "Open";
  form.append(input, submit);

  const list = document.createElement("div");
  list.id = "pm-list";
  list.className = "pm-list";
  list.setAttribute("role", "list");
  section.append(head, form, list);
  panel.append(section);

  pmSectionEl = section;
  pmFormEl = form;
  pmInputEl = input;
  pmListEl = list;
  pmToggleEl = toggle;

  toggle.addEventListener("click", function () {
    const show = form.hidden;
    form.hidden = !show;
    toggle.textContent = show ? "Close" : "New";
    if (show) pmInputEl.focus();
  });
  form.addEventListener("submit", async function (ev) {
    ev.preventDefault();
    const name = pmInputEl.value.trim();
    if (!name) {
      status("Enter a username.", "error");
      return;
    }
    const ok = await openPM(name);
    if (ok) {
      pmInputEl.value = "";
      form.hidden = true;
      toggle.textContent = "New";
    }
  });
  renderPM();
})();

/* Preserve the existing group UI and add private conversations as a second
 * lookup source.  The PM objects are never inserted into `groups`, so the
 * Groups list and the administration tabs continue to show groups only. */
const pmBaseGroupBySlug = groupBySlug;
groupBySlug = function (slug) {
  return pmBaseGroupBySlug(slug) || pmBySlug.get(String(slug)) || null;
};

const pmBaseSelectGroup = selectGroup;
selectGroup = async function (slug, options) {
  const result = await pmBaseSelectGroup(slug, options);
  clearPMDraft();
  renderPM();
  return result;
};

const pmBaseRenderGroups = renderGroups;
renderGroups = function () {
  pmBaseRenderGroups();
  renderPM();
  if (isPMView()) {
    if (typeof groupNewEl !== "undefined" && groupNewEl) groupNewEl.hidden = true;
    if (typeof groupManageEl !== "undefined" && groupManageEl) groupManageEl.hidden = true;
  }
};

const pmBaseRenderGroupChrome = renderGroupChrome;
renderGroupChrome = function () {
  pmBaseRenderGroupChrome();
  if (isPMView()) {
    const pm = pmBySlug.get(String(currentGroup));
    groupEl.textContent = pmName(pm);
    groupArchivedEl.hidden = true;
    textEl.placeholder = "Private message…";
    if (typeof groupNewEl !== "undefined" && groupNewEl) groupNewEl.hidden = true;
    if (typeof groupManageEl !== "undefined" && groupManageEl) groupManageEl.hidden = true;
  } else if (typeof groupNewEl !== "undefined" && groupNewEl) {
    groupNewEl.hidden = !isAdmin();
  }
};

const pmBaseRender = render;
render = function (options) {
  pmBaseRender(options);
  if (isPMView() && byId.size === 0) {
    for (const child of Array.from(messagesEl.children || [])) {
      if (child.className === "empty") child.textContent = "No private messages yet.";
    }
    status("No private messages yet.", null);
  }
};

const pmBaseLoadGroups = loadGroups;
loadGroups = async function (offset, options) {
  const result = await pmBaseLoadGroups(offset, options);
  await loadPM();
  return result;
};

const pmBaseSetUser = setUser;
setUser = function (user) {
  pmBaseSetUser(user);
  if (!user) {
    pmConversations = [];
    pmBySlug.clear();
    pmLoaded = false;
    if (pmFormEl) pmFormEl.hidden = true;
    if (pmToggleEl) pmToggleEl.textContent = "New";
    clearPMDraft();
    renderPM();
  }
};

const pmBaseHandleGroupLost = handleGroupLost;
handleGroupLost = async function (slug, err) {
  if (pmBySlug.has(String(slug))) {
    status("That private conversation is no longer available.", "error");
    await loadPM();
    if (String(currentGroup) === String(slug)) {
      await selectGroup(DEFAULT_GROUP, { force: true });
    }
    return;
  }
  return pmBaseHandleGroupLost(slug, err);
};

const pmBaseOpenAdmin = openAdmin;
openAdmin = async function () {
  if (isPMView()) {
    status("Select a group to manage it.", null);
    return;
  }
  return pmBaseOpenAdmin();
};

/* Form submit and Ctrl/Cmd+Enter run in document capture so the ordinary
 * composer listener never sees an @pm navigation command as public text. */
document.addEventListener("submit", function (ev) {
  if (!formEl || ev.target !== formEl) return;
  const cmd = pmCommand(textEl.value);
  if (!cmd) {
    clearPMDraft();
    return;
  }
  ev.preventDefault();
  ev.stopImmediatePropagation();
  runPmCommand(cmd);
}, true);

document.addEventListener("keydown", function (ev) {
  if (!textEl || ev.target !== textEl) return;
  if (ev.key !== "Enter" || (!ev.ctrlKey && !ev.metaKey)) return;
  const cmd = pmCommand(textEl.value);
  if (!cmd) {
    clearPMDraft();
    return;
  }
  ev.preventDefault();
  ev.stopImmediatePropagation();
  runPmCommand(cmd);
}, true);

textEl.addEventListener("input", function () {
  if (!textEl.value) clearPMDraft();
});

if (typeof currentUser !== "undefined" && currentUser && !pmLoaded) {
  setTimeout(function () {
    if (currentUser && !pmLoaded) loadPM();
  }, 0);
}

/* Asking for new messages does not by itself keep a session open.  Once a
   minute at most, such a request says that the person has used the mouse or the
   keyboard since the last time.  (index.html must stay under 65,536 bytes, so
   this is here.) */
let personActive = false;
let activeToldAt = 0;
["pointerdown", "pointermove", "keydown", "wheel", "touchstart"].forEach(function (type) {
  document.addEventListener(type, function () { personActive = true; }, { passive: true, capture: true });
});
window.activeMark = function () {
  if (!personActive || Date.now() - activeToldAt < 60000) return "";
  personActive = false;
  activeToldAt = Date.now();
  return "&active=1";
};

/* ==== AGENTS: AVAILABLE, OR WHY NOT ====================================
 * The roll call: the agents that share a room with this person, whatever room
 * is open.  Their launchers tell the server about once a minute what they do,
 * and the server works out the state (mcp/roll in app/mcp.glon).  Asking for
 * it asks no model.  The page asks twice a minute while it is seen, which does
 * not keep a session open.  A server without the agents' connector sends no
 * list, and then nothing is shown. */
const AGENT_STATES = {
  available: "Available", busy: "Busy", scheduled: "Scheduled pause", paused: "Paused",
  offline: "Offline", unknown: "Unknown", manual: "Manual"
};
let agentsUser = null, agentsAt = 0, agentsGoodAt = 0, agentsAsking = false, agentsSeen = [];
const agentsEl = document.createElement("details");
const agentsCountEl = document.createElement("span");
const agentsListEl = document.createElement("div");
const agentsWhenEl = document.createElement("span");
const agentsRefreshEl = document.createElement("button");
(function () {
  const summary = document.createElement("summary"), title = document.createElement("h2"), foot = document.createElement("div");
  agentsEl.id = "agents-panel";
  agentsEl.hidden = true;
  agentsEl.open = true;
  try { agentsEl.open = localStorage.getItem("agents-panel") !== "closed"; } catch (_) { /* then it is open */ }
  agentsEl.addEventListener("toggle", function () {
    try { localStorage.setItem("agents-panel", agentsEl.open ? "open" : "closed"); } catch (_) { /* not kept */ }
  });
  title.textContent = "Agents";
  agentsCountEl.id = "agents-count";
  summary.append(title, agentsCountEl);
  agentsListEl.id = "agents-list";
  agentsListEl.setAttribute("role", "list");
  agentsListEl.setAttribute("aria-label", "Agents");
  foot.className = "agents-foot";
  agentsRefreshEl.id = "agents-refresh";
  agentsRefreshEl.type = "button";
  agentsRefreshEl.textContent = "Refresh";
  agentsRefreshEl.setAttribute("aria-label", "Refresh the agents' states");
  agentsRefreshEl.addEventListener("click", function () { loadAgents(true); });
  foot.append(agentsWhenEl, agentsRefreshEl);
  agentsEl.append(summary, agentsListEl, foot);
  document.getElementById("groups-panel").append(agentsEl);
})();

function agoText(seconds) {
  if (seconds < 60) return seconds + " s ago";
  if (seconds < 3600) return Math.round(seconds / 60) + " min ago";
  if (seconds < 172800) return Math.round(seconds / 3600) + " h ago";
  return Math.round(seconds / 86400) + " days ago";
}

function untilText(seconds) {
  const end = new Date(seconds * 1000), clock = { hour: "2-digit", minute: "2-digit" };
  return "until " + (end.toDateString() === new Date().toDateString() ? end.toLocaleTimeString([], clock)
    : end.toLocaleString([], { weekday: "short", ...clock }));
}

/* The small line: who makes the model, why it is paused and how long, and the last heartbeat. */
function agentDetails(a, state) {
  const parts = [];
  if (a.provider) parts.push(String(a.provider));
  if (!a.credential) parts.push("no valid credential");
  if (state === "paused" && a.note) parts.push(String(a.note));
  if (typeof a.until === "number" && (state === "paused" || state === "scheduled")) parts.push(untilText(a.until));
  if (typeof a.heartbeat === "number") parts.push("heartbeat " + agoText(a.heartbeat));
  else if (typeof a.seen === "number") parts.push((state === "manual" ? "no launcher, last used " : "no heartbeat yet, last used ") + agoText(a.seen));
  else parts.push("no heartbeat yet");
  return parts.join(" \u00b7 ");
}

function renderAgents(agents, lost) {
  agentsEl.hidden = !agents.length;
  agentsListEl.replaceChildren();
  let free = 0;
  for (const a of agents) {
    const state = !lost && Object.hasOwn(AGENT_STATES, a.state) ? a.state : "unknown";
    if (state === "available") free += 1;
    const item = document.createElement("div");
    item.className = "agent-item";
    item.dataset.agent = String(a.username);
    item.dataset.state = state;
    item.setAttribute("role", "listitem");
    const name = document.createElement("strong");
    name.textContent = String(a.display_name || a.username);
    const label = document.createElement("span");
    label.className = "agent-state";
    label.textContent = AGENT_STATES[state];
    const more = document.createElement("span");
    more.className = "agent-more";
    more.textContent = lost ? "the server was not reached" : agentDetails(a, state);
    item.append(name, label);
    if (a.display_name && a.display_name !== a.username) {         /* what one writes to speak to it */
      const handle = document.createElement("span");
      handle.className = "agent-handle";
      handle.textContent = "@" + a.username;
      item.append(handle);
    }
    item.append(more);
    if (typeof a.ends_in_days === "number" && a.ends_in_days < 14) {
      const ends = document.createElement("span");
      ends.className = "agent-more agent-ends";
      ends.textContent = "credential ends in " + a.ends_in_days + (a.ends_in_days === 1 ? " day" : " days");
      item.append(ends);
    }
    agentsListEl.append(item);
  }
  agentsCountEl.textContent = lost ? "not up to date" : free + " of " + agents.length + " available";
  if (!lost) agentsWhenEl.textContent = "Updated " + new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

async function loadAgents(now) {
  const user = currentUser ? String(currentUser.username || currentUser) : null;
  if (user !== agentsUser) {
    agentsUser = user;
    agentsAt = agentsGoodAt = 0;
    agentsSeen = [];
    renderAgents([]);
  }
  if (!user || agentsAsking || (now !== true && (document.visibilityState === "hidden" || Date.now() - agentsAt < 30000))) return;
  agentsAt = Date.now();
  agentsAsking = true;
  agentsRefreshEl.disabled = true;
  try {
    const res = await fetch("/api/messages?after=0&agents=all", { cache: "no-store", headers: { Accept: "application/json" } });
    const data = res.ok ? await res.json() : null;
    if (user === agentsUser && data) {
      agentsGoodAt = Date.now();
      agentsSeen = Array.isArray(data.agents) ? data.agents : [];
      renderAgents(agentsSeen);
    }
  } catch (_) {
    /* The messages' own polling says when the server is away. */
  } finally {
    agentsAsking = false;
    agentsRefreshEl.disabled = false;
    /* What was true a while ago is not shown as if it were true now. */
    if (user === agentsUser && agentsSeen.length && Date.now() - agentsGoodAt > (now === true ? 0 : 75000) && agentsGoodAt < agentsAt) renderAgents(agentsSeen, true);
  }
}
setInterval(loadAgents, 1000);

/* ==== PHONES =============================================================
 * On a narrow screen, or a phone on its side, the groups, the private
 * messages, the management, the agents and the account are in a drawer; the room's name is in the header, and
 * the conversation has the rest.  app.css decides what that looks like, under
 * the same condition as PHONE.  On a wider screen everything is where
 * index.html puts it, and what is made here is not shown.  (It is here because
 * index.html must stay as it is: see above.) */
const PHONE = "(max-width: 48rem), (max-height: 31rem) and (max-width: 64rem) and (pointer: coarse)";
const phoneQuery = typeof window !== "undefined" && typeof window.matchMedia === "function" ? window.matchMedia(PHONE) : null;
if (phoneQuery) (function () {
  const headerEl = document.querySelector(".app-header");
  const panelEl = document.getElementById("groups-panel");
  const toolbarEl = document.querySelector(".chat-main .toolbar");
  const mainEl = document.querySelector(".chat-main main");
  const attachEl = document.querySelector("#send .attach");
  const make = function (tag, id, label, text) {
    const el = document.createElement(tag);
    el.id = id;
    if (tag === "button") el.type = "button";
    if (label) el.setAttribute("aria-label", label);
    if (text) el.textContent = text;
    return el;
  };
  const isPhone = function () { return phoneQuery.matches; };

  /* ---- the drawer ---- */
  const navEl = make("button", "nav-toggle", "Groups, private messages and account");
  navEl.setAttribute("aria-controls", "groups-panel");
  navEl.setAttribute("aria-expanded", "false");
  const scrimEl = make("div", "nav-scrim");
  const accountEl = make("div", "nav-account");
  headerEl.prepend(navEl);
  document.querySelector(".workspace").append(scrimEl);
  panelEl.append(accountEl);

  function setNav(open, focus) {
    const was = document.body.classList.contains("nav-open");
    document.body.classList.toggle("nav-open", open);
    navEl.setAttribute("aria-expanded", open ? "true" : "false");
    if (open && !was) {
      if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
      const first = panelEl.querySelector('[aria-current="true"]') || panelEl.querySelector("button");
      if (first) first.focus({ preventScroll: true });
    } else if (was && !open && focus) navEl.focus();
  }
  navEl.addEventListener("click", function () { setNav(!document.body.classList.contains("nav-open"), true); });
  scrimEl.addEventListener("click", function () { setNav(false, true); });
  panelEl.addEventListener("click", function (ev) {
    if (ev.target.closest(".group-item, .pm-item, #group-manage, #group-new, #logout")) setNav(false);
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "Escape" || !document.body.classList.contains("nav-open")) return;
    ev.stopImmediatePropagation();
    setNav(false, true);
  }, true);
  /* Not in selectGroup: the page calls that by itself too, when it has loaded the groups again. */
  const phoneBaseOpenPM = openPM;
  openPM = async function (username) {
    const ok = await phoneBaseOpenPM(username);
    if (ok) setNav(false);
    return ok;
  };

  /* ---- what the line under the header says is shown only if it matters ---- */
  const phoneBaseStatus = status;
  status = function (message, kind) {
    phoneBaseStatus(message, kind);
    const minor = kind !== "error" && (kind !== "success" || /loaded\.$|^Loaded |^Message sent\.$|^Signed in\.$/.test(String(message)));
    statusEl.classList.toggle("minor", minor);
    statusEl.classList.remove("toast");
    if (kind === "success" && !minor) {
      void statusEl.offsetWidth;                       // so that the same animation starts again
      statusEl.classList.add("toast");
    }
  };

  /* ---- the number of a message, and its text ---- */
  async function copyText(text, what) {
    const from = document.activeElement;
    let done = false;
    try { await navigator.clipboard.writeText(text); done = true; } catch (_) { /* the older way */ }
    if (!done) {
      const area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.cssText = "position:fixed;top:0;left:0;opacity:0";
      document.body.append(area);
      area.select();
      try { done = document.execCommand("copy"); } catch (_) { done = false; }
      area.remove();
      if (from && from.focus) from.focus({ preventScroll: true });
    }
    status(done ? "Copied " + what : "Could not copy " + what, done ? "success" : "error");
    return done;
  }
  /* Two sheets of paper, or a tick.  Drawn, because not every phone has a letter for it. */
  const SVG = "http://www.w3.org/2000/svg";
  const SHEETS = "M5.5 5.5h8v8h-8zM10.5 5.5v-3h-8v8h3", TICK = "M3 8.5l3.5 3.5L13 4.5";
  function copyButton(m) {
    const button = document.createElement("button");
    const label = "Copy the text of message " + String(m.id);
    button.type = "button";
    button.className = "copy-action";
    button.title = "Copy text";
    button.setAttribute("aria-label", label);
    const icon = document.createElementNS(SVG, "svg"), line = document.createElementNS(SVG, "path");
    icon.setAttribute("viewBox", "0 0 16 16");
    icon.setAttribute("aria-hidden", "true");
    line.setAttribute("d", SHEETS);
    icon.append(line);
    button.append(icon);
    let back = 0;
    function tick(on) {
      button.classList.toggle("copied", on);
      line.setAttribute("d", on ? TICK : SHEETS);
      clearTimeout(back);
      if (on) back = setTimeout(tick, 1500, false);
    }
    button.addEventListener("click", async function () {
      /* What was written, not what is drawn: no name, time, quotation, button or preview gets into it. */
      tick(await copyText(String(m.text), "message #" + m.id));
    });
    return button;
  }
  const phoneBaseMessageElement = messageElement;
  messageElement = function (m) {
    const row = phoneBaseMessageElement(m);
    const number = document.createElement("button");
    number.type = "button";
    number.className = "message-id";
    number.textContent = "#" + String(m.id);
    number.setAttribute("aria-label", "Copy message number " + String(m.id));
    number.addEventListener("click", function () { copyText("#" + m.id, "#" + m.id); });
    row.querySelector(".author").after(number);
    if (String(m.text ?? "").trim()) row.querySelector(".text").after(copyButton(m));        // a picture alone has no text
    return row;
  };

  /* ---- staying at the end, and what has come since ---- */
  const newerEl = make("button", "newer");
  newerEl.hidden = true;
  mainEl.append(newerEl);
  let atEnd = true, unseen = 0, whole = false;
  function showNewer() {
    newerEl.hidden = !unseen;
    newerEl.textContent = unseen + (unseen === 1 ? " new message" : " new messages") + " \u2193";
  }
  let size = "";
  function moved() {
    /* If the room for messages or their height has changed, it was not the reader who moved. */
    const now = messagesEl.scrollHeight + "/" + messagesEl.clientHeight, changed = now !== size;
    size = now;
    if (changed && atEnd && isPhone()) scrollToBottom();
    atEnd = isAtBottom();
    if (atEnd && unseen) { unseen = 0; showNewer(); }
    mainEl.classList.toggle("at-top", messagesEl.scrollTop < 24);
  }
  messagesEl.addEventListener("scroll", moved, { passive: true });
  newerEl.addEventListener("click", scrollToBottom);
  const phoneBaseAppendMessages = appendMessages;
  appendMessages = function (messages) {
    const wasAtEnd = isAtBottom();
    phoneBaseAppendMessages(messages);
    if (!whole && !wasAtEnd) { unseen += messages.length; showNewer(); }
  };
  const phoneBaseRender = render;
  render = function (options) {
    whole = true;
    try { phoneBaseRender(options); } finally { whole = false; }
    unseen = 0;
    showNewer();
    atEnd = isAtBottom();
    moved();
  };
  if (typeof ResizeObserver === "function") {
    /* The keyboard, a longer draft or a turned phone changes the room for messages: the last one stays in view. */
    new ResizeObserver(moved).observe(messagesEl);
    /* So does a picture that has been loaded, on a phone. */
    messagesEl.addEventListener("load", moved, true);
  }

  /* ---- the message box grows with the text ---- */
  function fit() {
    textEl.style.height = "";
    if (!isPhone() || !textEl.scrollHeight) return;
    const borders = textEl.offsetHeight - textEl.clientHeight;
    textEl.style.height = textEl.scrollHeight + borders + "px";        // max-height in app.css
  }
  textEl.addEventListener("input", fit);
  const phoneBaseMarkDraft = markPMDraft;
  markPMDraft = function (name) { phoneBaseMarkDraft(name); fit(); };

  /* ---- the chosen picture ---- */
  const chosenEl = make("div", "attach-chosen");
  const chosenNameEl = make("span", "attach-name");
  const chosenOffEl = make("button", "attach-remove", "Remove the image", "\u00d7");
  chosenEl.hidden = true;
  chosenEl.append(chosenNameEl, chosenOffEl);
  formEl.prepend(chosenEl);
  imageEl.setAttribute("aria-label", "Attach an image");
  function showChosen() {
    const file = imageEl.files && imageEl.files[0];
    chosenEl.hidden = !file;
    chosenNameEl.textContent = file ? file.name + " \u00b7 " + Math.max(1, Math.round(file.size / 1024)) + " KB" : "";
    attachEl.classList.toggle("has-image", !!file);
  }
  imageEl.addEventListener("change", showChosen);
  chosenOffEl.addEventListener("click", function () { imageEl.value = ""; showChosen(); });

  /* The page empties the box and the picture by itself, after sending and in another room, and then calls setBusy. */
  const phoneBaseSetBusy = setBusy;
  setBusy = function (value) {
    phoneBaseSetBusy(value);
    attachEl.classList.toggle("off", imageEl.disabled);
    showChosen();
    fit();
  };

  /* ---- the keyboard: an iPhone lays it over the page and does not make the page smaller ---- */
  const view = window.visualViewport;
  function room() {
    const style = document.documentElement.style;
    if (!view || !isPhone() || view.scale > 1.01) {
      style.removeProperty("--app-height");
      style.removeProperty("--app-top");
      document.body.classList.remove("low");
      return;
    }
    style.setProperty("--app-height", view.height + "px");
    style.setProperty("--app-top", Math.max(0, view.offsetTop) + "px");
    document.body.classList.toggle("low", view.height < 230);
  }
  if (view) {
    view.addEventListener("resize", room);
    view.addEventListener("scroll", room);
  }

  /* ---- a few things have another place on a phone ---- */
  function arrange() {
    if (isPhone()) {
      headerEl.append(refreshEl);
      refreshEl.setAttribute("aria-label", "Refresh");
      accountEl.append(userEl, logoutEl);
    } else {
      setNav(false);
      toolbarEl.append(refreshEl);
      refreshEl.removeAttribute("aria-label");
      headerEl.append(userEl, logoutEl);
    }
    room();
    fit();
    moved();
  }
  phoneQuery.addEventListener("change", arrange);
  arrange();
})();

/* AGPL, section 13: whoever changes Glon Worlds points this link to their own source.
   It is made here because index.html is almost as long as the server can send. */
for (const id of ["auth", "groups-panel"]) {
  const line = document.createElement("p"), link = document.createElement("a");
  line.className = "source-link";
  link.href = "https://github.com/gchiu/glon-worlds";
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.textContent = "Source code";
  line.append(link);
  document.getElementById(id).append(line);
}
