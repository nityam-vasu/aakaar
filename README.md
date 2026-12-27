![Aakaar](aakaar/app/images/banner.gif)

<div align="center">

[![Version](https://img.shields.io/github/v/release/nityam-vasu/aakaar?label=version)](https://github.com/nityam-vasu/aakaar/releases/latest)
[![CI](https://github.com/nityam-vasu/aakaar/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/nityam-vasu/aakaar/actions/workflows/ci.yml)
[![Website](https://img.shields.io/website?url=https%3A%2F%2Fnityam-vasu.github.io%2Faakaar%2F&label=website)](https://nityam-vasu.github.io/aakaar/)
[![License](https://img.shields.io/github/license/nityam-vasu/aakaar)](COPYING)

</div>

**Draw the windows of your Linux app instead of typing them, alone or together with an AI assistant.**

Aakaar is a free visual designer for GTK, the toolkit behind GNOME and many other Linux apps. Pick an element, change
how it looks, and see the real result right away.

![Designing a notes application](data/screenshots/main.png)

<div align="center">

**[Website](https://nityam-vasu.github.io/aakaar/)** · [Download](https://github.com/nityam-vasu/aakaar/releases/latest)

</div>

**Guides:** [Install](docs/install.md) · [Your first window](docs/getting-started.md) ·
[Design faster](docs/designing.md) · [How elements fit](docs/how-elements-fit.md) · [Get the UI code](docs/ui-files.md) · [Connect your agent](docs/connect-ai.md) ·
[Libraries and templates](docs/libraries-and-templates.md) · [From Cambalache](docs/from-cambalache.md) · [Problems](docs/troubleshooting.md) ·
[All guides](docs/README.md)

## Why Aakaar?

[Cambalache](https://gitlab.gnome.org/jpu/cambalache) can design almost anything GTK can do. But it speaks the language
of GTK, so you have to know GTK before you can make your first window.

Aakaar is built on Cambalache and has two aims:

1. **Make it simple.** You add a *Button* or a *Text field*, not a `GtkButton` or a `GtkEntry`. What you need most
   comes first, and everything Cambalache can do is still there when you want it.
2. **Keep pace with AI-assisted coding.** Many people now write code together with an assistant. With Aakaar the
   assistant can build the window too. You see it, change it by hand, and let the assistant go on from there.

## What you can do

| | |
|---|---|
| **Start quickly** | Choose a template, open the Notes demo, or bring a `.ui` file you already have |
| **Add with one click** | Aakaar finds the right place for each element |
| **Link things** | "When clicked → Open this window". Try it in the preview |
| **Fit every screen** | See your window as on a phone, with large text or from right to left, and check it for mistakes |
| **Make it yours** | Choose colors, a font and round corners, and save your own templates |
| **See the code** | Design and code are two views of the same screen, and you can edit both |
| **Undo any change** | Try things, nothing you do in a project is final. If your computer stops, Aakaar brings back what was not saved |
| **Start your app** | Get the Python program which shows your screen and does what its links say |
| **Use it anywhere** | You get standard `.ui` files, for Python, C, Rust, Vala and every other language with GTK |

It works for GTK 4 and GTK 3, and with libadwaita, libAdapta and libhandy.

## Your first window

1. Press **New project**, choose **App window** and give it a name.
2. Click **Text** or **Button** on the left to add it.
3. Select it and change its text and look on the right.
4. Press **▶** to try it, and **Esc** to come back.
5. Press **Ctrl+S**. Your app can load the `.ui` file now.

Never used GTK? **Main menu → New to GTK?** explains it in a few lines, with an example in Python.

## Work with an AI assistant

Aakaar has an [MCP](https://modelcontextprotocol.io) server. MCP is the common way for AI assistants to use other tools,
so any assistant which supports it works: in the terminal, in an editor or as an application.

1. In Aakaar, open **Main menu → Connect your agent**.
2. Choose where your AI is: **Terminal CLI**, **Editor / Desktop** or **Custom API**, and copy what it shows.
3. Ask for what you want:

   > Make a settings window with a switch for notifications and a field for my name.

Or give it a sketch, let it make three suggestions to choose from, or leave notes on elements for it to work through.

Open the project in Aakaar and watch: elements and links appear while the agent works. If you prefer to decide first, Aakaar
shows what changed each time the agent saves, before and after next to each other, and you keep or reject it. **Agent
changes** remembers what they did, and takes back only what you do not want.

Nothing is connected until you set it up yourself. An agent can only open and save files in one folder, which you can
change, and **Allow agents** turns it off at any time. What you ask, and what the AI reads, go to the service behind it.
More in [Connect your agent](docs/connect-ai.md) and [privacy](docs/privacy.md).

## Install

Aakaar is a Flatpak for x86_64 and ARM (aarch64) computers. If you do not have Flatpak yet,
[set it up](https://flathub.org/setup) first.

```bash
flatpak install --user https://nityam-vasu.github.io/aakaar/aakaar-stable.flatpakref
```

Then start Aakaar from your applications, or with `flatpak run io.github.nityam_vasu.Aakaar`. New versions come with
`flatpak update` or your software center.

[Releases](https://github.com/nityam-vasu/aakaar/releases) has the same version as a file. That one does not update by
itself. To build it from the sources, see [Building Aakaar](docs/building.md).

## Coming from Cambalache?

- Your `.cmb` projects open. When you save, Aakaar asks whether to switch to its own `.aakaar` format or to keep `.cmb`,
  which Cambalache can open again.
- Links between elements are only in Aakaar, Cambalache removes them when it saves the project.
- The window you know is still there: start Aakaar with `AAKAAR_UI_SHELL=classic`.

## Help and ideas

Something broke, or was hard to understand? Both are worth an [issue](https://github.com/nityam-vasu/aakaar/issues).
[Pull requests](https://github.com/nityam-vasu/aakaar/pulls) are welcome too.

## Thanks and license

Aakaar exists because of [Cambalache](https://gitlab.gnome.org/jpu/cambalache) by Juan Pablo Ugarte.
The contributors list includes the authors of Cambalache, whose history is part of this repository.

The application is under the [LGPL 2.1](COPYING), the tools in `tools/` are under the [GPL 2](COPYING.GPL).
[NOTICE](NOTICE) lists everything Aakaar uses.

---

<div align="center">

*"Good morning, oh and in case I don't see ya, good afternoon, good evening, and good night!"*

~ [@nityam-vasu](https://github.com/nityam-vasu)

</div>
