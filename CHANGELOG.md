# Changelog

## 0.8

- Terminal and Map are two of the elements. On the canvas and in pictures they are a box with their name, your app shows
  the real ones. Nothing has to be downloaded or switched on
- A project with an element of a library which Aakaar does not have shows a box for it, and not an error
- Agents can add both, and are told that a picture shows a box
- Fixed: the Python code to start with stopped with an error if a screen had an element of a library, such as the code editor
- “Check this screen” does not call a text hard to read which is only shown under the pointer

## 0.7.1

- “Check this screen” finds icons which are not there, and says in which folder of your project the file is
- Agents can use the icons of your app: they add a folder with icons to the project, and a picture of a screen says which
  icon is missing. Icons in a resource bundle are found by themselves, as in the finished app
- An icon folder which you add in the project settings is shown on the canvas right away, can be saved, is part of
  “Export UI…”, and is in the Python code to start with
- Fixed: the check of a screen called one pale text hard to read and others with the same look not. It depended on how the
  text got its style. “Copy look” and the looks in the Design tab also know both ways now
- Agents are told how many texts are pale on purpose, and which ones could not be checked because they are on another page
- Fixed: a project file which is written in another layout, such as everything in one line, could not be opened

## 0.7

- “Custom API” has a list of more than 300 providers with a search, such as OpenCode Go, OpenAI, Anthropic, Google Gemini,
  Amazon Bedrock, DeepSeek and OpenRouter. Enter your key, and choose one of the models the provider has
- Models on your own computer are found by themselves: Ollama, LM Studio, vLLM, llama.cpp and Jan
- “Custom” is for every other address, with an OpenAI-compatible or an Anthropic-compatible interface
- Set up several models and change between them in the Agent panel, also in the middle of a conversation
- Choose how much a model thinks, and read what it thought if the service tells it
- Watch the answer while it is written: what the model thinks, what it says, and what it does right now. “Stop” also ends
  the answer at the service
- “Agent changes” does not flicker any more, and the pictures of before and after appear much faster in large projects.
  Large projects also open faster

## 0.6

- GtkSourceView: a code editor with line numbers is one of the elements, once it is switched on in the project settings
- The project settings show the versions of the libraries, and what your app needs
- “Export UI…” has everything in one zip file: also the project, and `DEPENDENCIES.txt` with what your app needs. The zip
  file can be opened again
- Fixed: `.ui` files asked for a newer GTK than they needed, so they did not open on older systems. Projects of older
  versions are repaired when they are opened and saved
- The answers of a question (an alert dialog) are entries like others: you can edit them, and the canvas and pictures
  show them. Its heading and text can be translated
- Pictures of a screen show alert dialogs, are large enough for what scrolls, and look like the real dialog
- Agents can set the answers of a question and what is different on small screens, and see a screen in any size
- Agents can read one file again which was changed on disk, also a CSS file, without losing changes in the others
- The menu and the search of your desktop show what Aakaar is for, below its name
- Agents can use GtkSourceView and other libraries which are not switched on yet, set many properties at once, and are
  told which element of a group is wrong
- “Check this screen” says when colors and sizes could not be checked, and does not take the pale bars of a window which is
  not the active one for a weak contrast
- Agents can see what is in a popover of a window, and add a row together with the check button it switches
- Agents can give an element its name for screen readers while adding it, and get a short overview of large projects

## 0.5

- Watch your agent work: what it does appears in the open project right away, elements and links, before it is saved.
  You can turn it off, then Aakaar asks each time the agent saves
- Names, descriptions and other accessible properties are saved again, and the accessibility page shows all of them
- “Check this screen” knows names which are only for screen readers, and finds pictures whose file is not there
- A project outside of your home folder notices when another application changes its files (Flatpak)
- Pictures of a screen have the images of a project outside of your home folder (Flatpak), show what is in a popover,
  and use the dark part of your styles, as the canvas and the Python code for your app do now
- Agents can say where an element goes, such as the top of a window or the end of a title bar, and add the entries of a
  drop-down to it directly
- Agents can add an element with everything in it at once, and copy elements
- Agents get shorter answers about elements, find out about menus, and are told when a font is not installed
- “Check this screen” says the same about texts which look the same
- Agents can save after they read a file again which was changed on disk
- The website works on phones

## 0.4

- On the canvas: drag elements to another place, drag an edge to change the size, double-click a text to change it, select
  several, see the space around them, and put them in a row, column or card with the context menu
- Real content without code: options of a drop-down, entries of a menu, picture files, and examples in lists
- The Design page has a search, one control for the space around, and a list of what you changed. A look can be copied
- “Look of the app” sets the main color, font, text size and round corners, or takes a ready-made look
- “Screen” shows a window as on a phone, tablet or desktop, with large text, long translations or from right to left
- “Small screens” hides things or puts them below each other when the window is narrow
- “Check this screen” finds missing names, weak contrast and buttons which are too small
- Templates for a login, a chat, a music player, a dashboard and a first start. Save your own screens and parts as well
- “Earlier versions” has what you saved, and the arrow next to Undo lists your steps
- “Save as picture…” saves or copies a picture of a screen
- Layers can be searched, and hidden on the canvas
- Agents remember the last request, take a sketch or a screenshot, and make three suggestions to choose from
- “Make it nicer”, “Check for mistakes” and “Fill with examples” are requests with one click
- Notes on elements, which agents work through
- The canvas can be light, dark or both next to each other, whatever the system has
- Boards in the Links view show only some of the windows of a big project. Drag a window there to move it
- The preview starts in the middle. ✕ ends it, and − puts the window in a dock which brings it back
- “Review changes” shows what an agent changed, in plain words and with pictures of before and after, to keep or reject it
- “Keep their changes without asking” takes what an agent saves right away
- “Agent changes” remembers what agents did, and takes back single changes. Everything else stays as it is
- After a request in the Agent panel “Show changes” does the same
- Taking the changes of an agent keeps your place, your selection and your undo history
- Agents can look at a picture of the screen they made
- Work which was not saved when Aakaar or the computer stopped can be brought back
- The canvas can be made smaller and larger, with −, +, 0 or Ctrl and the mouse wheel
- Duplicate (Ctrl+D). Copy, cut and paste find a place by themselves and keep links and names in order
- “Python code for your app” is a program which shows the screen and does what its links say
- 60 elements have a card now, in groups. The ones you use often come first, and the complete list has plain names
- Elements are shown as cards with a picture, or as a list, and can be dragged onto the canvas
- “Connect your agent” says at the top if something is connected, has one tab for each kind of AI, and the folder agents
  can use is behind the gear button
- “Export UI…” in the main menu makes a .zip with all the UI files, styles and resources
- Windows of GTK 3 have no frame around their shadow in the Links view
- No square corners over the round text boxes of the Agent panel and the Advanced page
- “Save changes before closing?” looks like the other dialogs, and closing it keeps your changes
- The website is dark, with a button for light colors
- Nightly and experiments are applications of their own, to have them next to the released one
- Software centers show which Aakaar is nightly or experiments, and the icon and description of where it comes from
- Every push to a branch makes a release: main the one of its version, nightly and experiments the latest build
- Selecting, changing and adding elements in large designs, and moving the pointer on the canvas, take a fraction of the time
- Fixed: saving, undoing and saving again left the older version in the file
- Fixed: saving no longer replaces a file which was missing when the project was opened with an empty one
- Fixed: a project with a resource bundle inside of it can be opened again
- Fixed: the canvas starts again by itself after something GTK can not draw
- Fixed: a picture of the canvas is not lost when it starts again
- Fixed: agents can not overwrite changes you saved in the meantime without saying so

## 0.3

- A website at <https://nityam-vasu.github.io/aakaar/>, with a page for every guide
- Next to the stable download there are now the nightly and experiments channels, to try what is coming
- Windows in the Links view have round corners and a shadow, without stray arcs around them
- Selecting tabs in the Links view says that they switch their pages by themselves
- A release has only the source archive, the Flatpak files and their checksums

## 0.2

- Connecting an agent is three steps, or one message to copy. Once connected the screen shows what the agent changed
- A new Agent panel beside the canvas: type what should change
- Own AI service: any OpenAI compatible address, the key is kept in the password store
- The groups in the list of elements open and close, rows are shorter
- "Contact" in the main menu is now "Report a problem"
- Templates are the `.ui` files of the `templates` folder
- New GTK 4 projects use libadwaita. GTK 3 windows on the canvas are not drawn faded
- Help opens the manual, "New to GTK?" the page for beginners. Links and Code show only what they need
- A link which closes its own window is a mark on the button and a line below the window, not an arrow
- The elements panel says where a new element goes and greys out what can not be added there
- A header bar goes to the top of its window, whatever is selected in it
- “Convert a .cmb project…” on the start page makes a .aakaar project next to a Cambalache one
- Choosing libadapta switches libadwaita off and the other way around, unless it is in use
- Opening a project while the manual is in front does not fail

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
