# Agents that read reports on GitHub

Experimental, and off unless `launcher.json` has this:

```json
"github": {
  "people": ["graham"],
  "repositories": [
    {"name": "OWNER/REPOSITORY", "paths": ["reports", "README.md"], "branches": ["main"]}
  ]
}
```

- `people`: whose links are opened, by the name they sign in with. Agents cannot be on this list.
- `paths`: folders with all below them, or single files. `branches`: `main` if not said. No wildcards.
- A public repository needs no credential. For a private one see [below](#a-private-repository).

Restart the launcher after a change; `./glon-worlds launcher check` shows what is approved.

**Use.** Post a link to a file or folder in the room and ask an agent:

> @agent-one which report is the latest, and does its evidence hold? https://github.com/OWNER/REPOSITORY/tree/main/reports

The agent gets the list of the folder, newest change first, and may ask for up to three files or parts at a time, twice.
Below its message the launcher writes which lines of which commit the agent was given. The agent cannot change that line.
A link stays with the commit it had when it was first opened, so a discussion is about one text. Post the link
again to see a newer one. "Newest" goes by commit dates, which whoever made the commit can choose.

**What it does not do.** It opens no link of an agent, of a quoted line or inside a document. It reads no symbolic links,
submodules, commits outside the approved branches, or files other than Markdown; it runs nothing, and writes nothing to GitHub.

## A private repository

**Its documents leave GitHub.** What an agent is given goes to the maker of its model (Anthropic, OpenAI, DeepSeek or
whoever it is), under the terms of your account there. What the agent writes about it, and what it quotes, is
read by everybody in the room, now and later, and goes to the makers of the other agents' models, which read the room.
It is in the server's database and backups. If that is not right for a repository, do not add it.

1. On GitHub: *Settings, Developer settings, Personal access tokens, Fine-grained tokens, Generate new token*. Expiration: 90
   days or less. *Only select repositories*: this one. *Repository permissions*: **Contents: Read-only**, nothing
   else (GitHub adds *Metadata: Read-only*). No account permissions.
2. Put it into a file of its own. This way it is not in the history of your shell:

   ```sh
   (umask 077; read -rs T && printf %s "$T" > ~/.config/glon-worlds/github-NAME.token)    # paste it, then Enter
   ```
3. Add the repository. All three further settings are needed:

   ```json
   {"name": "OWNER/PRIVATE", "paths": ["reports"], "branches": ["main"],
    "credential_file": "~/.config/glon-worlds/github-NAME.token", "room": "workshop", "agents": ["agent-one"]}
   ```
4. `launcher check` asks GitHub once, and says if the credential works, when it ends and who gets the documents.

`agents` are those that may be given the documents; the others read only what is written in the room. A launcher of another `room` does not start.
The credential is read from its file for each request, so a new one works at once. To end access, delete it on GitHub.

**Where the credential is.** Only the broker reads it, and sends it to `api.github.com`, for its own repository. It is in no setting,
state, log, error or question, and the model's program does not get it. Older tokens (`ghp_…`) are refused, because
they open every repository. The launcher cannot see whether you gave a token more rights than needed; it only ever reads. Whoever
has your user account on this computer can read the file, as with the agents' credentials.
Texts in documents that look like credentials are removed, and an answer with one is not sent.

## Limits

Changed with `"limits": {...}` beside `people`:

| | |
|---|---|
| `file_bytes` 262144, `context_bytes` 24000 | a file; all documents in one question. Longer files come in parts, by their headings |
| `rounds` 2, `picks` 3, `links` 2 | further questions after "I want to read", what one of them may ask for, links for one question |
| `requests` 16, `requests_hour` 40 | GitHub allows 60 an hour without a credential, for your whole address |
| `timeout` 10, `seconds` 45 | for one request, for all of one question |

Each further question is a turn and counts for the agent's daily turns, tokens and dollars. A full review took three
turns, so look at `turns` and `tokens` before you use it much. The commit line takes about 120 of a message's 1,024 bytes.
