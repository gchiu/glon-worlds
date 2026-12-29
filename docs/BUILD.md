# Build it

Not needed to use Glon Worlds. On Ubuntu 22.04:

```sh
sudo apt install build-essential git libssl-dev libsqlite3-dev
tools/build.sh
```

It gets [Glon](https://github.com/gchiu/rebol-substrate-experiment) at the commit in
`runtime/PIN`, applies `runtime/patches`, checks that Glon's frozen core (S1) is
unchanged (`runtime/S1.sha256`), and writes the archive to `build/dist`. The same
compiler and libraries give the same bytes: `BUILD-INFO` in the package names them.

| `runtime/patches` | |
|---|---|
| `0001-request-headers` | the HTTP server kept 16 headers of a request and dropped the rest silently; now 48, and an error beyond that |
| `0002-plain-loopback` | `--http-plain-loopback`: HTTP without a certificate, only on 127.0.0.1 or ::1 |
| `0003-idle-wait` | with nobody asking, the server looked for work 1,000 times a second; now 50 times, and a request wakes it at once |

## Tests

```sh
tests/run.sh            # all that this computer can run; it says what it skips
tests/run.sh core       # without the layouts on phones, which `tests/run.sh phones` tries
tests/package.py build/dist/*.tar.gz [--bare]    # install the archive and try everything
tests/clean_install.sh ARCHIVE here ubuntu:24.04 debian:12    # as docs/INSTALL.md says, in Docker, without a network
tests/package_caddy.py PROGRAM-FOLDER            # behind Caddy: CADDY_BIN, and the Python package mcp if it is there
tests/isolation.py PROGRAM-FOLDER codex          # attacks an agent, with a real model; also claude, opencode
```

`--bare` does it in a Linux root without Python, OpenSSL, SQLite, a compiler or this
source tree. `tools/audit.py . build/dist/*.tar.gz` looks for private material in the
whole history and the archive. `tools/extract-history.py` shows how the history before
December 28, 2026 was taken from the Glon repository.
