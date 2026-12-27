# Licences: findings, no decision

**No licence has been chosen for Glon Worlds.** Until its owner does, nobody else has
the right to copy, change or distribute it, even though the source can be read.
These are findings for that decision, not legal advice.

| Part | Licence today | With AGPL v3 for Glon Worlds |
|---|---|---|
| Glon Worlds (`app`, `web`, `launcher`, `tests`, the command) | none stated | the owner may choose it |
| Glon runtime, at the pinned commit | none stated there; Apache 2.0 on Glon's branch `release/v0.2.0` | Apache 2.0 can be combined with AGPL v3; state the licence at the pinned commit first |
| CivetWeb 1.16 | MIT | compatible; keep its notice |
| OpenSSL 3.0 | Apache 2.0 | compatible with version 3 of the (A)GPL; keep its licence |
| SQLite 3 | public domain | no conditions |
| glibc (not in the package) | LGPL 2.1 or later | the system's own; linked dynamically |
| Claude Code, Codex, OpenCode, Caddy | their own | separate programs that are not in the package |

What AGPL v3 would mean:

1. **Section 13.** Whoever runs a *changed* version for others over a network must offer
   them its source. The page would need a visible link to the source.
2. **Agents stay free.** Programs that only talk to the server over MCP are separate.
3. **The runtime** is linked with nothing of ours, but the package ships both together.
   Apache 2.0 for Glon and AGPL v3 for Glon Worlds can stand side by side; the
   runtime need not change its licence.
4. **It cannot be taken back** for a version that was published under it.

To settle before choosing:

- **Who holds the rights.** The commits are by Zhaoshirong (the owner's Git name) and by
  Claude, an AI, working for the owner. How far code by an AI is protected by copyright differs between
  countries and is unsettled; a licence binds only as far as there is protection.
- **Contributions.** With AGPL v3 and outside contributors, a later change of licence or a
  second, commercial one needs their agreement. Decide on that before the first one.
- **A licence for the runtime** at the pinned commit, for example by the `LICENSE` and
  `NOTICE` of `release/v0.2.0`.
