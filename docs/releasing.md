# Builds and releases

GitHub Actions does the work, the workflows are in `.github/workflows`.

| When | What happens |
|---|---|
| Pull request | Lint, tests, Flatpak build for x86_64 and aarch64, tests inside the Flatpak |
| Push to `main` | The same, then the `devel` branch of the Flatpak remote is updated |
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

or `aakaar-devel.flatpakref` for the latest state of `main`.

## Make a release

1. Set the version in `meson.build`.
2. In `CHANGELOG.md`, name the section after the version, `## 0.1` instead of `## 0.1 Dev`.
3. In the metainfo, add the release at the top, without `type="development"`.
4. Check that they match: `tools/release_notes.py v0.1`
5. Merge to `main`, then `git tag v0.1` and `git push origin v0.1`.

## Flathub

Submitting to Flathub is done by hand on purpose. Its
[policy](https://docs.flathub.org/docs/for-app-authors/requirements#generative-ai-policy) does not
accept manifests written with AI help, does not allow AI tools to open or automate submissions, and
asks to disclose AI-generated code in the application. After an app is accepted, Flathub builds it on
its own servers from its own repository and offers updates when a new tag appears there.
