# Third-party software in the package

`bin/glon` is Glon, one program. These libraries are linked into it; BUILD-INFO names their
exact versions.

| | Licence | Text |
|---|---|---|
| Glon, with `runtime/patches` | Apache 2.0, Copyright 2026 Graham Chiu | `GLON-APACHE-2.0.txt`, `GLON-NOTICE.txt` |
| CivetWeb 1.16, unmodified | MIT | `CIVETWEB.md` |
| OpenSSL 3 (libssl, libcrypto), as packaged by Ubuntu | Apache 2.0 | `OPENSSL-APACHE-2.0.txt` |
| SQLite 3, as packaged by Ubuntu | public domain | https://www.sqlite.org/copyright.html |

The C library is your system's own. No agent program and no model is included.
