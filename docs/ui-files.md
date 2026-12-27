# Get the UI code

## Where the files are

**Save** (**Ctrl+S**, or the save button at the top) writes, in the folder of the project:

| File | What it is |
|---|---|
| `name.aakaar` | The project, only Aakaar needs it |
| `name.ui` | One for each screen, this is what your app loads |
| `.css`, `.gresource.xml` | Only if you added styles or a resource bundle |

To open the project again, double-click `name.aakaar`. It says which files belong to the project, the screens stay normal
GTK files next to it.

## Everything in one file

To send everything to somebody, or to keep it, choose **Main menu → Export UI…** and a place for it. It makes one `.zip`
with the project, the screens, styles, resource bundles and the pictures in them, as they are on screen, saved or not.
Pictures outside of the folder of the project are left out, Aakaar lists them.

`DEPENDENCIES.txt` in it has what your app needs, with the oldest version which has everything you use:

```
gtk4 >= 4.14
gtksourceview >= 5.0
libadwaita >= 1.5
```

The same list is in **Main menu → Project settings**.

To go on with it, open the `.zip` like a project and choose a folder. Aakaar puts it in a new folder there.

## Copy the code

To copy the code instead, open **Code** at the top. You can edit there too, design and code are the same screen.

## Blueprint

For GTK 4, select the screen and change **Format** from **GTK Builder (.ui)** to Blueprint. Saving then writes a `.blp`
file. GTK can not load that directly, compile it with
[`blueprint-compiler`](https://gnome.pages.gitlab.gnome.org/blueprint-compiler/) as part of your build.

## Load it in your app (Python, GTK 4)

Aakaar writes this for you: select an element, open **Actions** and press **Python code for your app**. The program shows
the screen, does what its links say and has an empty function for each of your actions. Save it as `main.py` next to the
`.ui` file and run `python3 main.py`.

The short version expects a screen saved as `main.ui` with a window named `window`, and a button linked to
`on_start_button_clicked`. Use your own names, they are shown in Aakaar.

```python
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk

class Functions:
    def on_start_button_clicked(self, button):
        print("Clicked")

def on_activate(app):
    builder = Gtk.Builder(Functions())
    builder.add_from_file("main.ui")
    window = builder.get_object("window")
    window.set_application(app)
    window.present()

app = Gtk.Application(application_id="org.example.app")
app.connect("activate", on_activate)
app.run()
```

If the screen uses libadwaita elements, use `Adw.Application` in place of `Gtk.Application` (and `Adap.Application`
for libadapta), so the library is ready before the file is loaded.

C, Rust, Vala and other languages with GTK load the same file with their `GtkBuilder`.
