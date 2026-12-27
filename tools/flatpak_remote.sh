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

# What software centers show about the remote. The icon and the page are part of the website
comment="Visual designer for GTK user interfaces"
description="Draw the windows of your GTK app, link them and try them, alone or together with an AI assistant."
icon=$url/images/icon.svg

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

flatpak build-update-repo --title=Aakaar --comment="$comment" --description="$description" \
    --homepage="$url/" --icon="$icon" --default-branch=stable --generate-static-deltas \
    --gpg-sign="$key" --gpg-homedir="$home" "$site/repo"

cat > "$site/aakaar.flatpakrepo" <<EOF
[Flatpak Repo]
Title=Aakaar
Url=$url/repo/
Homepage=$url/
Comment=$comment
Description=$description
Icon=$icon
GPGKey=$public
EOF

source=https://github.com/nityam-vasu/aakaar
links=""
for branch in stable nightly experiments; do
    # Only stable has the plain id, the others are applications of their own
    name=$(ostree --repo="$site/repo" refs --list | sed -n "s#^app/\(${app}[^/]*\)/[^/]*/$branch\$#\1#p" | head -n 1)
    if [ -n "$name" ]; then
        case "$branch" in
        stable) label="Stable" title="Aakaar" about="" ;;
        nightly) label="Nightly" title="Aakaar (Nightly)" about=" This is the next release, to try it early." ;;
        *) label="Experiments" title="Aakaar (Experiments)" about=" This has what is being tried, expect breakage." ;;
        esac
        cat > "$site/aakaar-$branch.flatpakref" <<EOF
[Flatpak Ref]
Name=$name
Branch=$branch
Title=$title
Comment=$comment
Description=$description$about
Icon=$icon
Homepage=$url/
IsRuntime=false
Url=$url/repo/
SuggestRemoteName=aakaar
RuntimeRepo=https://dl.flathub.org/repo/flathub.flatpakrepo
GPGKey=$public
EOF
        links="$links
## $label

\`\`\`bash
flatpak install --user $url/aakaar-$branch.flatpakref
\`\`\`

[Source code of $label]($source/tree/$(test $branch = stable && echo main || echo $branch))
"
    fi
done

# build_website.py makes a page of it, like the ones of the guides
cat > "$site/channels.md" <<EOF
# Source and channels

Stable is for your work. Nightly is the next release, experiments has what is being tried. They are separate applications,
you can have all of them.
$links
<!-- cycle -->
EOF

# The website of the project
python3 "$(dirname "$0")/build_website.py" "$site"

# Pages would hide files starting with an underscore otherwise
touch "$site/.nojekyll"
