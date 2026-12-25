# Builds and releases

GitHub Actions does the work, the workflows are in `.github/workflows`.

| When | What happens |
|---|---|
| Pull request | Lint, tests, Flatpak build for x86_64 and aarch64, tests inside the Flatpak |
| Push to `experiments` or `nightly` | The same, then that branch of the Flatpak remote is updated |
| Push to `main` | The same, then the website and the remote are published again |
| Tag `v0.1` | The same, then a GitHub release with bundles, source archive and checksums, and the `stable` branch of the remote |

The bundles of every run can be downloaded from its page under Actions.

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
5. Actions → CI → Run workflow, on `main`.

Users then install with:

```bash
flatpak install --user https://nityam-vasu.github.io/aakaar/aakaar-stable.flatpakref
```

or `aakaar-nightly.flatpakref` or `aakaar-experiments.flatpakref`, see the channels below.

## Website

`website/` is the page at <https://nityam-vasu.github.io/aakaar/>. It is published with the remote, on every run on
`main`. The guides there are made from the files in `docs/`. To see a change before pushing it:

```bash
tools/build_website.py /tmp/site && xdg-open /tmp/site/index.html
```

## Channels

Work moves from left to right:

```
experiments  →  nightly  →  main (stable)
new ideas       next release    tagged releases
```

```bash
# Something new is tried on experiments
git switch experiments
git push origin experiments

# When it works, it goes on to nightly
git switch nightly && git merge experiments && git push origin nightly

# When nightly is good, it goes to main and is released from there
git switch main && git merge nightly && git push origin main
```

A channel is published when its tests pass. GitHub keeps the builds for 90 days, after that a channel which had no
push is left out of the remote until the next one.

## Make a release

1. Set the version in `meson.build`.
2. In `CHANGELOG.md`, name the section after the version, `## 0.1` instead of `## 0.1 Dev`.
3. In the metainfo, add the release at the top, without `type="development"`.
4. Check that they match: `tools/release_notes.py v0.1`
5. Merge to `main`, then `git tag v0.1` and `git push origin v0.1`.

## Flathub

Aakaar is distributed from its own remote, not from Flathub. The runtime still comes from
Flathub, and `flatpak install` adds it when needed.

Before submitting there one day, read the
[policy](https://docs.flathub.org/docs/for-app-authors/requirements#generative-ai-policy): the
manifest must be written without AI help, the submission must be made by a person, and AI-generated
code in the application must be disclosed.
