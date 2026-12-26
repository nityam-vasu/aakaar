#!/bin/sh
#
# Publish the files of a directory as the GitHub release of a branch.
#
#   GH_TOKEN=... GITHUB_REPOSITORY=... GITHUB_SHA=... tools/publish_release.sh BRANCH DIRECTORY
#
# main makes the release of its version, such as v0.4. nightly and experiments have one release each, marked as
# a pre-release. A release which is already there gets the new files, and its tag moves to the new commit.
#
# SPDX-License-Identifier: LGPL-2.1-only
#
set -eu

branch=$1
dist=$2
root=$(dirname "$(dirname "$(readlink -f "$0")")")
version=$(sed -n "s/^ *version: '\(.*\)',\$/\1/p" "$root/meson.build" | head -n 1)
notes=$(mktemp)
trap 'rm -f "$notes"' EXIT

case "$branch" in
main)
    tag=v$version
    name=aakaar-$version
    title="Aakaar $version"
    set -- --latest
    "$root/tools/release_notes.py" "$tag" > "$notes"
    ;;
nightly | experiments)
    # Not the name of the branch, git would not know which of them is meant
    tag=$branch-build
    name=aakaar-$branch
    title="Aakaar $branch"
    set -- --prerelease --latest=false
    owner=${GITHUB_REPOSITORY%%/*}
    cat > "$notes" <<TEXT
The latest build of the $branch branch, replaced on every push. It can have faults, use the
[latest release](https://github.com/$GITHUB_REPOSITORY/releases/latest) for your work.

Install it with updates:

\`\`\`bash
flatpak install --user https://$owner.github.io/${GITHUB_REPOSITORY#*/}/aakaar-$branch.flatpakref
\`\`\`

Version $version, commit $GITHUB_SHA
TEXT
    ;;
*)
    echo "$branch has no releases" >&2
    exit 1
    ;;
esac

git -C "$root" archive --format=tar.gz --prefix="$name/" HEAD > "$dist/$name.tar.gz"
(cd "$dist" && rm -f SHA256SUMS && sha256sum -- * > "$notes.sums" && mv "$notes.sums" SHA256SUMS)

refs=repos/$GITHUB_REPOSITORY/git/refs
if ! gh api --silent -X PATCH "$refs/tags/$tag" -f "sha=$GITHUB_SHA" -F force=true 2> /dev/null &&
    ! gh api --silent -X POST "$refs" -f "ref=refs/tags/$tag" -f "sha=$GITHUB_SHA"; then
    # GitHub refuses it for a commit with other workflows than main. The notes have the commit
    [ "$branch" != main ] || exit 1
    echo "::warning::The tag $tag could not be moved to $GITHUB_SHA"
fi

if gh release view "$tag" --repo "$GITHUB_REPOSITORY" > /dev/null 2>&1; then
    gh release upload "$tag" "$dist"/* --clobber --repo "$GITHUB_REPOSITORY"
    gh release edit "$tag" --title "$title" --notes-file "$notes" --repo "$GITHUB_REPOSITORY" "$@"
else
    gh release create "$tag" "$dist"/* --title "$title" --notes-file "$notes" --repo "$GITHUB_REPOSITORY" "$@"
fi
