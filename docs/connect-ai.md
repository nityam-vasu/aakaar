# Connect your agent

Open **Main menu → Connect your agent** and choose the tab for your AI:

| Your AI | Tab |
|---|---|
| An agent you use in a terminal | **Terminal CLI** |
| An agent in an editor or an application | **Editor / Desktop** |
| A model behind an address, with or without a key | **Custom API** |

The line below the title says how it is going, such as **No agent connected**, **Connected to** with the name of the agent
or model, or **Agents paused**.

## Terminal CLI

Add Aakaar with your agent's "add MCP server" command. **Copy command** has what goes at its end, for the Flatpak:

```bash
<agent> mcp add aakaar -- flatpak run --command=aakaar-mcp io.github.nityam_vasu.Aakaar --root ~/Aakaar
```

`<agent>` and the words before `--` differ between agents. You can also press **Copy prompt** and paste that message into
the agent, which then does it by itself. Restart the agent afterwards.

## Editor / Desktop

Press **Copy JSON** and paste it into the MCP settings (it has your folder filled in):

```json
{
  "mcpServers": {
    "aakaar": {
      "command": "flatpak",
      "args": ["run", "--command=aakaar-mcp", "io.github.nityam_vasu.Aakaar", "--root", "/home/you/Aakaar"]
    }
  }
}
```

## Custom API

Enter the base URL of a service with an OpenAI compatible interface, such as `http://localhost:11434/v1`, the model and
the key if it needs one, then **Test & Save**. The model has to support tool calls, and pictures if you want to send some. A key is only sent over `https`,
or to your own computer, and is kept in the password store when there is one. **Remove** forgets all of it.

## Ask for changes

Press **Agent** at the top of an open project and write what should change.

- With a custom API, **Do it** changes the open project. **Show changes** lists what is different and
  shows how the screens looked before, **Undo request** takes all of it back. Saving stays with you.
- With a connected agent, **Copy for my agent** copies your text with the project and selection. Paste it into the
  agent. When the agent saves, a bar at the top offers **Review changes**.

The next request can be about the last one: "make it bigger" works. The button at the top right starts a new
conversation, the design stays as it is.

- **Make it nicer**, **Check for mistakes** and **Fill with examples** are requests which need no words. They are about what
  is selected, or the screen.
- **Picture** adds a sketch or a screenshot of what you want. You can also paste it or drop it on the panel.
- **Make 3 to choose from** does the same request in three ways and changes nothing until you choose one.

![Three suggestions](../data/screenshots/suggestions.png)

### Leave notes

Right-click an element → **Add a note…**, and write what should change. Notes are listed in the **Agent** panel, and a pen
marks the element in **Layers**. **Work on the notes** lets the agent do them one after the other. What is done disappears.
Notes are saved in the project file, not in the `.ui` file.

### Watch it work

Open the project in Aakaar while the agent works on it. What it does shows up on the canvas right away, and links under
**Links**, before the agent saves anything. A note at the top says what it did last.

- The selection follows the agent, until you select something yourself.
- Each step is one in your history, **Ctrl+Z** takes it back.
- If you change something too, Aakaar stops showing what the agent does, so that nothing of yours gets lost. You decide
  once the agent saves. The same goes for a step you took back.
- Nothing changes while you try the windows in the preview.

Would you rather look at the changes first? Turn off **Show their changes while they work** in **Connect your agent**.

### Review changes

![Review changes](../data/screenshots/review.png)

The list on the left says what changed in plain words. Before and after are next to each other on the right.

- **Keep changes** takes them into your open project. It is one step, **Ctrl+Z** goes back to yours.
- **Reject changes** writes your version back to the files.
- Close the window to decide later.

Aakaar asks while you have changes which are not saved, or each time if you turned off **Show their changes while they
work**. Tick **Keep without asking from now on** to turn it on again. A short message then says that something is new, and
**Show** opens **Agent changes**.

### Take back some of it later

![Agent changes](../data/screenshots/changes.png)

**Agent changes**, at the bottom of the **Agent** panel, has every time an agent saved the project or did a request.
Select one to see what it changed, and press **Take back** next to what you do not want.

- Everything else stays, also what the agent and you did afterwards.
- What the agent moved into something new goes back to where it was. A label in a new box is not lost with the box.
- If the same thing was changed again since then, Aakaar asks first. If it is not possible anymore, the button is off and
  says why.
- It is one step, **Ctrl+Z** brings it back. Save the project to have it in the files.

The last 50 are kept for 90 days, on your computer and not in the project. You do not need version control for it, and it
does nothing with yours.

Agents can also look at a picture of what they made, to find mistakes by themselves.

## What the AI can reach

- An agent can only open and save files in the folder after `--root`. The gear button changes it, copy the command or the
  JSON into your agent again afterwards.
- Turn off **Allow agents to read and edit project files** to stop connected agents at any time. A custom API only works
  when you press **Do it**, so the switch is not for it.
- What you ask, and the parts of the design the AI reads, go to the service behind it. See [privacy](privacy.md).

All tools are listed in the [MCP server notes](mcp-server.md#11-connecting-an-agent).
