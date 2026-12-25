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

## The newest sources

This has what is not released yet. See [Building Aakaar](building.md).
