# Libraries, themes and templates

## GTK 3 or GTK 4

Choose it when you make a project. The canvas draws each with its own GTK.

## libadwaita and libadapta

**Main menu → Project settings → Libraries** switches on more elements and their look.

- **libadwaita** gives the look of current GNOME applications. New GTK 4 projects start with it.
- **libadapta** has the same kind of elements and follows the desktop theme, as used by Linux Mint.
- Both style the whole application, so turning one on turns the other off, unless the project already uses it.

The Flatpak can not see the themes of your system, so a libadapta project is drawn in the default look on the canvas.
Your own app follows the theme as usual.

## Your own templates

Right-click an element or a window in Aakaar → **Save as template…**. Screens are on the start page then, elements under
**My parts**. See [Design faster](designing.md#use-it-again).

To have a template in the application itself, for everyone who builds it: every `.ui` file in [`templates/`](../templates/README.md) is a card on the start page. Add yours and build Aakaar again.
