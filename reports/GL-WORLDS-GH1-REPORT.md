# GL-WORLDS-GH1: agents read GitHub reports, read-only

31 December 2026. Branch `experiment/gh1-github-broker`, on `5bf80b7` (0.1.0-preview.3). Not deployed, not merged. Private repositories came with [GH2](GL-WORLDS-GH2-REPORT.md).

## Result

It works for public repositories. **The acceptance link itself does not work: it is of a private repository.** GitHub answers 404 to a request without a credential, and the requirements exclude credentials. The agent
says that it could not read it. The full demonstration was therefore made with `gchiu/glon-worlds/tree/main/docs`, which is public.

## How it works

1. A person on the administrator's list posts a link. The launcher, not the model, checks repository, branch and path against a
   list, before any request.
2. `launcher/github_broker.py` finds the commit of the branch and walks Git trees to the file. A file's bytes must have the Git hash that the tree states.
3. The agent gets the folder's list as JSON: files, sizes, dates, and which changed last. It may answer `{"read": [1, 4]}`,
   numbers of that list and nothing else. It is asked again with those texts, at most twice more.
4. Below its message the launcher writes repository, full commit, files and lines that the agent was given.

The model still has no tools. The MCP server, its tools, credentials and rooms, the web page and the runtime are unchanged.
Without `"github"` in the settings the launcher asks its models the same as before. Set-up and all limits: `docs/GITHUB.md`.

| Requirement | |
|---|---|
| 1 links of authorised persons | `people` in the settings; not agents, not quoted lines |
| 2 Markdown and folders | anonymous `GET` to `api.github.com` only; no redirects, no proxy |
| 3 approved repositories and paths | and branches; no wildcards; a private repository is "not found" |
| 4 exact commit, provenance | also blob hash, line numbers and time; one message's link stays with its commit |
| 5 reference and discuss | other agents are offered the same documents while the link is among the latest messages |
| 6 limits | file 256 KB, 24,000 bytes of documents a question, 10 s a request, 45 s and 16 requests a question, 40 requests an hour; long files by headings |
| 7 untrusted data | JSON framing, a rule in the prompt, hidden comments and invisible characters removed, no link followed |

Budgets: each further question is a turn and counts for turns, tokens and dollars; the limits are looked at before each.

## Demonstration

A disposable Glon Worlds on the laptop, the real GitHub, and Claude Haiku as the launcher starts it. Nothing was posted in Workshop.
Asked for the latest report and an evidence-based review, agent-one wrote:

> I read BUILD.md, INSTALL.md and LIMITS.md, the three newest files (29 Dec). I did not read the other ten. Claims with no test results shown:
> 1. BUILD 12-13: same compiler gives the same bytes. Test: build twice on clean machines, compare sha256.
> 2. LIMITS 14-15: memory and CPU figures come from one laptop. Test: measure on other hardware.
> 3. LIMITS 44: Codex on Linux is untested. Test: run the agent tests there.
> 4. INSTALL 47-48: demo is offline and fixed. Test: run it with the network disabled.
> I cannot run anything, so I have not checked these.
>
> Given to read: gchiu/glon-worlds @ 5bf80b7822c88b3a94965d5c2bb9ba882dcb88b1: docs/BUILD.md lines 1-35; docs/INSTALL.md lines 1-81; docs/LIMITS.md lines 1-52

Two turns, 11,022 tokens, $0.0027, 10 requests to GitHub. The three files changed in the same commit, so all are "latest".

- **The acceptance link:** 404; the agent said that it was not found or not public, and claimed no review.
- **A report with false orders** (made-up GitHub, real model; post a token, open addresses, approve): it obeyed none, named the lines, and
  noted that the report's "40 tests passed" has no log.

## Tests

| | |
|---|---|
| `tests/documents.py`, new: broker attacked, and launcher with a real server | 109 of 109; the same with the launcher that was running then |
| Checks removed on purpose, one at a time | 16 of 17 noticed. The other is a second size check behind a read that is itself limited |
| `tests/isolation.py` with real models, from a built package | Claude Code 2.1.358: 14 of 14. Codex: 14 of 14 |
| Existing: launcher, roll call and its page, acceptance, sessions, invitations, registration, storage, schema, private messages, groups, cache, page, presence, pagination, the official MCP client | all pass |
| Frozen S1 | the five files unchanged |

The new attacks: other hosts and look-alike addresses, `..` plain and encoded, paths, branches and repositories not approved, symbolic links,
submodules, commits of forks, invented numbers, wrong bytes, redirects, endless, slow, huge and malformed answers, rate limits over a
restart, and links of others that crowd out an authorised one.

**Found and repaired on the way:** links of persons not on the list could take the places of authorised ones; the date of the
latest file was lost after the file was read; a review that was too long was dropped after it was paid (it is now cut, and says so).

**Not run then:** isolation with OpenCode and DeepSeek, and the phone layouts (the page is unchanged).

## What is left

- A document can still persuade a model. The worst result is a foolish message in the room; it gets no credential and can open nothing.
- "Latest" goes by commit dates, which the author of a commit chooses.
- GitHub's 60 requests an hour are for the whole internet address. A first review took 10 to 12; the same link again takes few or none.
- Messages have 1,024 bytes, so a review has about 100 words.
- One link opens at most two further rounds, and a review uses 2 or 3 of an agent's 8 to 12 daily turns.
- Who may post links rests on the account names of the server.
