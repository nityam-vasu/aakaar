# Templates

Every `.ui` file here is a card on the start page and a choice in **New project**.

- `gtk4/` has the GTK 4 files, `gtk3/` the GTK 3 ones. A template with the same file name in both is one card. One which
  is only in one folder is offered for that toolkit only.
- The file name is the name of the card: `login-screen.ui` is **Login screen**.
- The line below the name is the description of the file. Set it in Aakaar, under **About this file**.

This is for templates everyone gets. For one of your own, right-click a window in Aakaar → **Save as template…** is enough.

To make one, design a screen in Aakaar, save it, copy its `.ui` file here and build again (`make install`).
