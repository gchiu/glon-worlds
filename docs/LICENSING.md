# Licences

This is a record of what was checked, not legal advice.

| Part | Licence |
|---|---|
| **Glon Worlds**: `app`, `web`, `launcher`, `clients`, `tests`, `tools`, `docs`, `deploy`, the command | **AGPL v3 or later**, Copyright 2026 Graham Chiu ([LICENSE](../LICENSE), [NOTICE](../NOTICE)) |
| **Glon**: `bin/glon` and `bin/glon-lib` in the package; `runtime/patches` | Apache License 2.0, Copyright 2026 Graham Chiu |
| CivetWeb 1.16, in `bin/glon` | MIT |
| OpenSSL 3, in `bin/glon` | Apache License 2.0 |
| SQLite 3, in `bin/glon` | public domain |

The C library is your system's own. Claude Code, Codex, OpenCode and Caddy are separate programs that
are not in the package.

## What this means for you

- **Use it**, also at work and for money, without asking.
- **Give it on**, changed or not, under the same licence and with its source.
- **If you change it and let others use it over a network**, offer them the source of your
  version. The page has a link *Source code* at the sign-in and below the groups: point it to
  your source.
- **Agents** that only connect to a server are separate programs. This licence does not reach them, nor what
  people write in the rooms.

## Compatibility

MIT, the Apache License 2.0 and the public domain can be combined with version 3 of the AGPL. The other
way does not work: code of Glon Worlds may go into Glon only if its copyright holder
releases it under the Apache License 2.0 too.

## Where the code comes from

Checked on 28 December 2026, before the first publication.

**People.** All commits are by Graham Chiu, by Claude, or carry a neutral project name. No other
person contributed.

**AI tools.** Whether code by an AI is protected by copyright differs between countries. The terms were read
for who owns the output:

| Provider | Used for | Terms |
|---|---|---|
| Anthropic, OpenAI, DeepSeek | code, tests, guides, reviews | reviewed for the owner before this check, with ChatGPT |
| OpenCode's free models | short sessions in Glon's repository; they changed no file | "own the Output"; it assigns its rights ([terms](https://opencode.ai/legal/terms-of-service)) |
| Baidu, ERNIE 5.5 Flash, through OpenRouter | an early prototype of Glon Worlds in Python and JavaScript, and other projects | outputs "constitute your content"; no warranty about rights of others ([terms](https://intl.cloud.baidu.com/en/doc/Agreements/s/bmesahnjh-intl-en)) |
| OpenRouter, which passes on requests | the two models around this line | ownership is left to each model's terms ([terms](https://openrouter.ai/terms)) |
| Nex AGI, N2.5 Pro, through OpenRouter | nine short sessions in Glon's repository | none found |

**Did code of Baidu's or Nex AGI's models get in here?** Each line of 25 characters or more that they wrote,
as OpenCode's records on the laptop show it, was compared with this repository's whole history
and with the Glon sources that are built.

- Nex AGI: no line in common.
- ERNIE: 159 lines in common. 149 were in Glon's repository before the model wrote them. The other 10 are
  phrases that everybody writes, such as `return document.getElementById(id);`.

The prototype is not in this repository. This check sees only OpenCode's records on one computer, and it
cannot find code that was reworded.

**Code of others.** No copied library, font, icon or snippet was found in Glon Worlds. The
only one in Glon's sources that are built is CivetWeb, unmodified.

## Contributions

By contributing you agree that your work is under the same licence. A second, commercial licence would
need every contributor's consent.
