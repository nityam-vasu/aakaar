# Problems

**A GTK 4 window looks like GTK 3.** Plain GTK 4 looks much the same. Switch on libadwaita in **Main menu → Project
settings** for the current GNOME look.

**A libadapta project does not use my theme.** The Flatpak can not see the themes of the system. See
[themes](libraries-and-templates.md).

**The agent does not show up.** Restart it after adding Aakaar. Check that the switch at the bottom of
**Connect your agent** is on.

**The agent can not open my project.** It only reaches the folder after `--root`. Change it with the gear button of
**Connect your agent**, and add the server to your agent again.

**The custom API does not answer.** **Test & Save** says why. The address usually ends in `/v1`, and the model has to
support tool calls.

**Aakaar stopped before I saved.** Start it again. **Not saved when Aakaar stopped** on the start page has your work, and
opening the project offers it too.

**My change is not in the `.ui` file.** It is written when you save.

Something else? [Open an issue](https://github.com/nityam-vasu/aakaar/issues).
