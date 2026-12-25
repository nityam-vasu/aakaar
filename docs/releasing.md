# Builds and releases

GitHub Actions does the work, the workflows are in `.github/workflows`.

| When | What happens |
|---|---|
| Pull request | Order of the branches, lint, tests, Flatpak build for x86_64 and aarch64, tests inside the Flatpak |
| Push or merge to `experiments` | The same, then the pre-release `experiments-build` gets the new build |
| Push or merge to `nightly` | The same, then the pre-release `nightly-build` gets the new build |
| Push or merge to `main` | The same, then the release of the version in `meson.build`, such as `v0.4` |

Every release has the Flatpak bundles, a source archive and checksums. After it the website and the Flatpak remote are
published again.

## Set up the Flatpak remote (once)

The remote is a signed repository on GitHub Pages, at <https://nityam-vasu.github.io/aakaar/>.
Nothing is published until the last step is done.

1. Create a signing key without a passphrase, and keep a backup of `private.asc` somewhere safe.
   Installed copies stop updating if the key is lost.

   ```bash
   export GNUPGHOME=$(mktemp -d)
   gpg --batch --passphrase '' --quick-gen-key 'Aakaar Flatpak' rsa4096 sign never
   gpg --armor --export-secret-keys > private.asc
   ```

2. Settings → Pages → Source: **GitHub Actions**. This creates the `github-pages` environment.
3. Settings → Environments → `github-pages` → add the secret `FLATPAK_GPG_KEY` with the content
   of `private.asc`. Do not commit that file.
4. Settings → Secrets and variables → Actions → Variables: add `PUBLISH_FLATPAK` = `true`.
5. Actions → Pages → Run workflow, on `main`.

Users then install with:

```bash
flatpak install --user https://nityam-vasu.github.io/aakaar/aakaar-stable.flatpakref
```

or `aakaar-nightly.flatpakref` or `aakaar-experiments.flatpakref`, see the channels below.

## Website

`website/` is the page at <https://nityam-vasu.github.io/aakaar/>. It is published with the remote, from `main`.
The guides there are made from the files in `docs/`. To see a change before pushing it:

```bash
tools/build_website.py /tmp/site && xdg-open /tmp/site/index.html
```

## Channels

Work moves from left to right, a pull request can not skip a branch:

```
experiments  →  nightly  →  main (stable)
new ideas       next release
```

| Branch | Pull requests from | Who can push |
|---|---|---|
| `experiments` | Everybody | Owner |
| `nightly` | `experiments` | Owner |
| `main` | `nightly` | Owner |

The rules are on GitHub under Settings → Rules, and `branches.yml` checks where a pull request comes from.

```bash
# From experiments to nightly, and from there to main
gh pr create --base nightly --head experiments --fill
gh pr create --base main --head nightly --fill
```

## Make a release

1. Set the version in `meson.build`.
2. In `CHANGELOG.md`, name the section after the version, `## 0.4` and not `## 0.4 Dev`.
3. In the metainfo, add the release at the top, without `type="development"`.
4. Check that they match: `tools/release_notes.py`
5. Merge `nightly` to `main`.

Pushing to `main` again with the same version replaces the files of that release. Use a new version for a new release.

## Flathub

Aakaar is distributed from its own remote, not from Flathub. The runtime still comes from
Flathub, and `flatpak install` adds it when needed.

Before submitting there one day, read the
[policy](https://docs.flathub.org/docs/for-app-authors/requirements#generative-ai-policy): the
manifest must be written without AI help, the submission must be made by a person, and AI-generated
code in the application must be disclosed.
