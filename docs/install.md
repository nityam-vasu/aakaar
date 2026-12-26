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
flatpak run io.github.nityam_vasu.Aakaar.Nightly
```

Each channel is an application of its own, with its own settings: **Aakaar**, **Aakaar (Nightly)** and
**Aakaar (Experiments)**. You can have all of them installed and open at the same time, stripes in the title bar tell them
apart from the released one. All of them open the same project files, so keep a copy of the ones you care about.

## The newest sources

This has what is not released yet. See [Building Aakaar](building.md).
