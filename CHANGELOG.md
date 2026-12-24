# Changelog

## 0.1

First Aakaar version. It is based on Cambalache 1.3.

### New window

- Start page with templates (app window, settings, list and detail, dialog) for GTK 4 and GTK 3, a Notes demo to look
  around in and the recent projects
- Elements have plain names and are added with one click, the most used properties come first
- Links: a button, switch or field can show, hide or open another element, or go to a page. The Links mode draws them
  as arrows and the preview runs them. The `.ui` file has the name of the function your application runs for each one
- Actions have plain names for what can happen to an element, and suggest a name for the function to run
- The code of screens, styles and resource bundles can be edited, a mistake is shown with its line and leaves the design
  as it was
- A value can follow the one of another element, such as a label showing what is typed in a field
- The Advanced page has style tags, reusable parts and the code of the element
- Ctrl+K searches for anything to do, add or go to, also in projects with thousands of elements
- Settings of screens, styles and resource bundles have plain names. Bundles are edited in one place and styles next to
  the screen they change
- "New to GTK?" explains the words Aakaar uses and how to use a screen in an application. The first steps are shown over
  the canvas until closed
- Removing an element offers to undo it, and errors say what to do, with the technical details on request
- Fields, menus and buttons have names for screen readers, also in the templates. F6 goes to the next part of the window
- The previous window is still there, start with `AAKAAR_UI_SHELL=classic` to use it

### Projects and files

- Projects are saved as `.aakaar`. `.cmb` projects still open, and saving one offers to switch or to keep `.cmb`,
  which Cambalache can open again. It removes the links when it saves
- Catalogs made for Cambalache still work. The tool that makes them is now `aakaar-catalog-gen`
- New screens, styles and bundles get a file name, so saving writes them
- The new project window warns before a screen file would be replaced, and saving a project in another folder asks
  before replacing files which are already there
- Importing a file turns on the libraries it needs, such as libadwaita
- Importing a folder no longer hides its errors, and undo takes back all of it

### For AI agents

- MCP server for any agent which supports it, and a screen with the command to connect one, which also turns it off
- Offers to reload when an agent saves the open project
- Agents can start from the templates, link elements and make a value follow another one

### Packaging

- Flatpak packaging
- Wayland support
- libAdapta support: design apps that follow the desktop theme outside GNOME

### Fixed since Cambalache

- The canvas is no longer empty after opening or reloading a project over another one
- Opening another project no longer leaves a preview process behind
- Windows have their own title in the canvas and the preview, instead of the name of their class
- Empty image and video widgets show a "no image" icon in the preview
- Undo of several changes to the same container no longer breaks the tree
- Redo after wrapping and reordering an element no longer fails
- Redo of an imported signal which refers to another object no longer fails
- A screen file deleted by something else is written again when the project is saved
- A project with a new, empty stylesheet or one without a file can be saved
- A resource bundle without a file name no longer breaks the canvas
- A missing attribute in an imported file is reported instead of failing with an unrelated error
