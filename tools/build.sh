#!/bin/sh
# Build the package:  tools/build.sh [OUTPUT-FOLDER]
# Needs git, make, a C compiler, and libssl-dev and libsqlite3-dev with their static
# libraries (Ubuntu 22.04: apt install build-essential git libssl-dev libsqlite3-dev).
# The same compiler and libraries give the same bytes; BUILD-INFO names them.
set -eu
cd "$(dirname "$0")/.."
runtime/build.sh
VERSION=$(cat VERSION)
NAME=glon-worlds-$VERSION-linux-x86_64
OUT=${1:-build/dist}; mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
export LC_ALL=C TZ=UTC
: "${SOURCE_DATE_EPOCH:=$(git log -1 --format=%ct)}"; export SOURCE_DATE_EPOCH
COMMIT=$(git rev-parse HEAD)
[ -z "$(git status --porcelain --untracked-files=no)" ] || COMMIT="$COMMIT, with changes that are not committed"

# The server cannot send a longer answer: the page would be a 503.
for f in web/*; do [ "$(wc -c < "$f")" -le 65536 ] || { echo "$f is longer than 65536 bytes" >&2; exit 1; }; done

P=$OUT/$NAME
[ ! -e "$P" ] || { echo "$P exists; move it away" >&2; exit 1; }
mkdir -p "$P/bin/glon-lib" "$P/app" "$P/web" "$P/clients" "$P/launcher" "$P/deploy" "$P/docs" "$P/licences"
strip --remove-section=.note.gnu.build-id -o "$P/bin/glon" build/bin/glon
cp build/bin/glon-lib/*.glon "$P/bin/glon-lib/"
# Only files that Git knows: nothing that lies about by chance gets into a package.
for folder in app web clients launcher deploy docs licences; do git ls-files "$folder" | while read -r f; do mkdir -p "$P/$(dirname "$f")"; cp "$f" "$P/$f"; done; done
cp build/runtime/modules/web.glon build/runtime/modules/json.glon "$P/app/"
cp glon-worlds README.md VERSION LICENSE NOTICE AUTHORS.md "$P/"
cp build/runtime/third_party/civetweb/LICENSE.md "$P/licences/CIVETWEB.md"
cp build/runtime/LICENSE "$P/licences/GLON-APACHE-2.0.txt"; cp build/runtime/NOTICE "$P/licences/GLON-NOTICE.txt"
cp build/runtime/release/OPENSSL-APACHE-2.0.txt "$P/licences/"
{ echo "version    $VERSION"; echo "source     $COMMIT"; echo "runtime    $(sed -n 's/^commit //p' runtime/PIN), with runtime/patches"
  echo "compiler   $(cc --version | head -1)"
  echo "libssl     $(dpkg-query -W -f '${Version}' libssl-dev 2>/dev/null || echo unknown)"
  echo "libsqlite3 $(dpkg-query -W -f '${Version}' libsqlite3-dev 2>/dev/null || echo unknown)"
  echo "needs      $(objdump -T build/bin/glon | grep -o 'GLIBC_[0-9.]*' | sort -uV | tail -1) or newer"; } > "$P/BUILD-INFO"
find "$P" -type d -exec chmod 755 {} +; find "$P" -type f -exec chmod 644 {} +
chmod 755 "$P/glon-worlds" "$P/bin/glon" "$P/launcher/codex-turn.sh" "$P/launcher/opencode-turn.sh"
( cd "$P" && find . -type f ! -name MANIFEST | sed 's#^\./##' | sort | xargs sha256sum > MANIFEST && chmod 644 MANIFEST )
tar -C "$OUT" --sort=name --owner=0 --group=0 --numeric-owner --mtime="@$SOURCE_DATE_EPOCH" -cf - "$NAME" | gzip -9n > "$OUT/$NAME.tar.gz"
( cd "$OUT" && sha256sum "$NAME.tar.gz" > "$NAME.tar.gz.sha256" && cat "$NAME.tar.gz.sha256" )
