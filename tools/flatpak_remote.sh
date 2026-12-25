#!/bin/sh
#
# Create a static website with a signed Flatpak remote from Flatpak bundles.
#
#   FLATPAK_GPG_KEY="$(cat private.asc)" tools/flatpak_remote.sh DIRECTORY URL BUNDLE...
#
# The key must not have a passphrase.
#
# SPDX-License-Identifier: LGPL-2.1-only
#
set -eu

app=io.github.nityam_vasu.Aakaar
site=$1
url=${2%/}
shift 2

if [ -z "${FLATPAK_GPG_KEY:-}" ]; then
    echo "FLATPAK_GPG_KEY is not set" >&2
    exit 1
fi

if [ -e "$site" ]; then
    echo "$site already exists" >&2
    exit 1
fi

home=$(mktemp -d)
trap 'gpgconf --homedir "$home" --kill all; rm -rf "$home"' EXIT
printf '%s\n' "$FLATPAK_GPG_KEY" | gpg --homedir "$home" --batch --quiet --import
key=$(gpg --homedir "$home" --batch --with-colons --list-secret-keys | awk -F: '$1 == "fpr" { print $10; exit }')
public=$(gpg --homedir "$home" --batch --export "$key" | base64 -w0)

mkdir -p "$site"
ostree init --mode=archive --repo="$site/repo"

for bundle in "$@"; do
    # Without a release yet the pattern of the caller matches nothing
    [ -e "$bundle" ] || continue
    flatpak build-import-bundle --no-update-summary --gpg-sign="$key" --gpg-homedir="$home" "$site/repo" "$bundle"
done

flatpak build-update-repo --title=Aakaar --default-branch=stable --generate-static-deltas \
    --gpg-sign="$key" --gpg-homedir="$home" "$site/repo"

cat > "$site/aakaar.flatpakrepo" <<EOF
[Flatpak Repo]
Title=Aakaar
Url=$url/repo/
Homepage=https://github.com/nityam-vasu/aakaar
Comment=Visual designer for GTK user interfaces
GPGKey=$public
EOF

links=""
for branch in stable nightly experiments; do
    if ostree --repo="$site/repo" refs --list | grep -q "^app/$app/[^/]*/$branch\$"; then
        cat > "$site/aakaar-$branch.flatpakref" <<EOF
[Flatpak Ref]
Name=$app
Branch=$branch
Title=Aakaar ($branch)
IsRuntime=false
Url=$url/repo/
SuggestRemoteName=aakaar
RuntimeRepo=https://dl.flathub.org/repo/flathub.flatpakrepo
GPGKey=$public
EOF
        links="$links
<h2>$branch</h2>
<pre>flatpak install --user $url/aakaar-$branch.flatpakref</pre>"
    fi
done

cat > "$site/channels.html" <<EOF
<!DOCTYPE html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<meta name="color-scheme" content="light dark">
<title>Aakaar channels</title>
<style>body { font-family: sans-serif; max-width: 45rem; margin: 2rem auto; padding: 0 1rem } pre { overflow-x: auto }</style>
<h1>Aakaar</h1>
<p>Visual designer for GTK user interfaces. <a href="https://github.com/nityam-vasu/aakaar">Source code</a></p>$links
<p>Signing key: <code>$key</code></p>
</html>
EOF

# The website of the project
python3 "$(dirname "$0")/build_website.py" "$site"

# Pages would hide files starting with an underscore otherwise
touch "$site/.nojekyll"
