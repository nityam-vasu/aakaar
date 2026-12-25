# Install

Aakaar is a Flatpak for x86_64 and ARM (aarch64) computers. If you do not have Flatpak yet,
[set it up](https://flathub.org/setup) first.

## The released version

```bash
flatpak install --user https://nityam-vasu.github.io/aakaar/aakaar-stable.flatpakref
```

Start it from your applications, or with:

```bash
flatpak run io.github.nityam_vasu.Aakaar
```

Update and remove it like any other Flatpak:

```bash
flatpak update
flatpak uninstall io.github.nityam_vasu.Aakaar
```

Your projects are ordinary files in your folders, removing Aakaar does not touch them.

The [releases page](https://github.com/nityam-vasu/aakaar/releases) has the same version as a file. That one does not
update by itself.

## Try what is coming

| Channel | What is in it | Install |
|---|---|---|
| Stable | Released versions | `aakaar-stable.flatpakref` |
| Nightly | What goes into the next release | `aakaar-nightly.flatpakref` |
| Experiments | New ideas, expect breakage | `aakaar-experiments.flatpakref` |

```bash
flatpak install --user https://nityam-vasu.github.io/aakaar/aakaar-nightly.flatpakref
flatpak run io.github.nityam_vasu.Aakaar//nightly
```

The channels can be installed side by side. They share your settings and projects, so keep a copy of projects you care
about before trying experiments.

## The newest sources

This has what is not released yet. See [Building Aakaar](building.md).
