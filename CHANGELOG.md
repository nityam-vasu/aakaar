# Changelog

## 0.1

First Aakaar version.

- Flatpak packaging
- MCP server and agent connection screen
- Wayland support
- Offers to reload when an agent saves the open project
- libAdapta support: design apps that follow the desktop theme outside GNOME
- Importing a file turns on the libraries it needs, such as libadwaita
- Saving a project with a new, empty stylesheet no longer fails
- Projects are saved as `.aakaar`. `.cmb` projects still open, and saving one offers to switch or to keep `.cmb`,
  which Cambalache can open again
- A simpler window layout. The previous one is still there, start with `CMB_UI_SHELL=classic` to use it.
  Elements with plain names which are added with one click, and the most used properties first
- Search with Ctrl+K opens at once in projects with thousands of elements
- Fields, menus and buttons have names for screen readers, also in the templates
- Start page in the new layout with templates (app window, settings, list and detail, dialog) for GTK 4 and GTK 3,
  a Notes demo to look around in and the recent projects
- The new project window warns before a screen file would be replaced
- "New to GTK?" explains the words Aakaar uses and how to use a screen in an application
- The first steps are shown over the canvas until closed, and what to do in an empty screen
- Settings of screens, styles and resource bundles have plain names in the new layout.
  Bundles are edited in one place and styles next to the screen they change
- New screens, styles and bundles get a file name in the new layout, so saving writes them
- Saving a project in another folder asks before replacing files which are already there
- Importing a folder no longer hides its errors, and undo takes back all of it
- A screen file deleted by something else is written again when the project is saved
- The canvas is no longer empty after opening or reloading a project over another one
- Windows have their own title in the canvas and the preview, instead of the name of their class
- A resource bundle without a file name no longer breaks the canvas
- Links: a button, switch or field can show, hide or open another element, or go to a page.
  The Links mode of the new layout draws them as arrows and the preview runs them.
  The `.ui` file has the name of the function your application runs for each one
- Opening another project no longer leaves a preview process behind
- Errors in the new layout say what to do, with the technical details on request
- F6 goes to the next part of the window in the new layout, and its icon buttons have names for screen readers
- A value can follow the one of another element, such as a label showing what is typed in a field
- The Advanced page of the new layout has style tags, reusable parts and the code of the element
- Ctrl+K searches for anything to do, add or go to in the new layout
- Removing an element in the new layout offers to undo it
- The Actions page of the new layout has plain names for what can happen to an element,
  and suggests a name for the function to run
- The code of screens, styles and resource bundles can be edited in the new layout,
  a mistake is shown with its line and leaves the design as it was
- A project with a new stylesheet which has no file yet can be saved
- Redo of an imported signal which refers to another object no longer fails
- A missing attribute in an imported file is reported instead of failing with an unrelated error
- Redo after wrapping and reordering an element no longer fails
- Undo of several changes to the same container no longer breaks the tree
- Empty image and video widgets show a "no image" icon in the preview
