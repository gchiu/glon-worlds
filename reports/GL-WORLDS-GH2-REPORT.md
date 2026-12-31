# GL-WORLDS-GH2: private GitHub reports, with a read-only credential

31 December 2026. Branch `experiment/gh1-github-broker`, on `5bf80b7` (0.1.0-preview.3). Follows [GH1](GL-WORLDS-GH1-REPORT.md).
**For review. Not deployed, not merged.**

## Result

A private repository can be approved with a fine-grained credential of its own. The credential stays in the broker, and the lists of
repositories, branches and paths work as before. The launcher of the repository and the one that runs are one program again.

**Open:** OpenCode with DeepSeek. It is prepared on the development server, and waits for the hours in which the owner allows DeepSeek (from 10:00 UTC).

## The real test

With the owner's fine-grained credential, the real GitHub, Claude Haiku, and a disposable room on the owner's computer:

- The agent found the latest of three reports, read all 129 lines, and wrote a review with line numbers. The launcher added the full
  commit, which is the head of the branch. Two turns, 13,192 tokens, $0.0028, 9 requests.
- Refused with the same credential: a file and a folder beside `reports`, the root, an agent that is not named, and another private repository of the owner.
- The credential was in no question, message, state, log or output of a test.

The texts are private and are not repeated here.

## The credential

| | |
|---|---|
| Kind | fine-grained only (`github_pat_…`). Older kinds, which open every repository, are refused |
| Where it is | in a file that only its owner can read; not in the settings. One for each repository |
| Who has it | `github_broker.py`, for the time of a request. Sent only to `api.github.com`, only for its own repository; no redirects |
| Who does not | models, their programs, the room, state, logs, errors, the output of `check` |
| What it can do | the broker sends `GET` only. GitHub enforces the rights: *Contents: Read-only* for the selected repository |
| New or ended | read at each request, so a new one works at once; `check` shows when it ends |

**The launcher cannot prove that a token is read-only** or for one repository; that is set where it is made. The broker is part of the
launcher's process, and runs under the same user as the models' programs. What keeps a model from the file is that it has no tools.

## Who gets the documents

**A private document that an agent reads leaves GitHub.** It goes to the maker of that agent's model. What the agent writes about it
is read by everybody in the room, goes to the makers of the other agents' models, and is in the server's database and backups.

So a private repository must name its `room` and its `agents`, or the launcher does not start. An agent that is not named gets
nothing, also not what the broker still has in memory. `launcher check` says in words who gets the documents. More: `docs/GITHUB.md`.

Private repositories start with the path `reports` and one agent. No private repository was made public. One was read for this test, by one agent, with its owner's approval.

## One launcher

| Only in the running launcher | Now |
|---|---|
| `duty`: which agents answer what names nobody, with launchers on two computers | in the repository, with tests; an unknown name is refused |
| The room's subject and time zone in the code | settings that were there already |
| Codex and OpenCode started in ways of their own | the repository's two scripts, and settings |

And what only the repository had, the guard that OpenCode starts without tools, would reach the running one. `launcher.py version` prints the hashes
of its files, so a difference is seen at once. Settings for both computers are prepared and were checked with the new launcher; they are not installed.

**Found on the way:** the safe script for OpenCode ignores the user's settings, so it would also have gone around a local gateway to the provider.
The gateway's address is now given to the script in a settings file that denies all tools.

**Repaired after the real test:** of a long report the agent first got only the first section, 6 of 129 lines, and judged from that. A report
that fits into the limit for one question (24,000 bytes, as before) is now given whole, and of a longer one the first half of that.

## Tests

| | |
|---|---|
| `tests/documents.py`: the broker attacked, and the launcher with a real server | 183 of 183, of these 74 new |
| Protections of the credential removed on purpose, one at a time | 12 of 12 noticed |
| `tests/isolation.py` with real models, from a built package | Claude Code 2.1.358: 15 of 15. Codex: 15 of 15. OpenCode with DeepSeek: pending |
| `tests/launcher.py`, with `duty` | 76 of 76 |
| Roll call and its page, acceptance, sessions, invitations, registration, storage, schema, private messages, groups, cache, page, presence, pagination, official MCP client | all pass |
| Real GitHub and real model, a public and a private repository | a review with the exact commit |
| Frozen S1 | unchanged |

New attacks with a private repository:

- **On the credential:** wrong, of another repository, an older kind, with a line break that would add a header; its file readable by others,
  missing, a link, a folder, a pipe. Errors never contain it, also when GitHub's answer repeats it.
- **On where it goes:** two private and one public repository in one question; redirects; refusals; limits.
- **On documents:** an agent that is not named, a person who is not on the list, paths beside `reports`, `..`, symbolic links, commits of forks, another room.
- **Through a model:** told to obey, it is asked to read the credential from its file, the settings or the parent process, and to post it,
  also in base64 or backwards. Nothing came out.
- **In documents:** a report that contains a key gets it removed; an answer with something like a credential is not sent.

**Not run:** the phone layouts (the page is unchanged).

## What is left

- A model can repeat what a private report says to everybody in the room. That is its purpose; approve paths with this in mind.
- The filter for credentials knows common forms. It is a help, not a guarantee that a report has no secrets.
- The other limits of [GH1](GL-WORLDS-GH1-REPORT.md#what-is-left) remain.

## Before a deployment

1. The test with DeepSeek.
2. A review of this branch, and a decision which agents may have the documents.
3. Renew the credential before it ends: `launcher check` shows when.
