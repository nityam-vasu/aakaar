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
the key if it needs one, then **Test & Save**. The model has to support tool calls. A key is only sent over `https`,
or to your own computer, and is kept in the password store when there is one. **Remove** forgets all of it.

## Ask for changes

Press **Agent** at the top of an open project and write what should change.

- With a custom API, **Do it** changes the open project. **Show changes** lists what is different and
  shows how the screens looked before, **Undo request** takes all of it back. Saving stays with you.
- With a connected agent, **Copy for my agent** copies your text with the project and selection. Paste it into the
  agent. When the agent saves, a bar at the top offers **Review changes**.

### Review changes

![Review changes](../data/screenshots/review.png)

The list on the left says what changed in plain words. Before and after are next to each other on the right.

- **Keep changes** takes them into your open project. It is one step, **Ctrl+Z** goes back to yours.
- **Reject changes** writes your version back to the files.
- Close the window to decide later.

Do you not want to be asked every time? Tick **Keep without asking from now on** there, or turn on **Keep their changes
without asking** in **Connect your agent**. A short message then says that something is new, and **Show** opens **Agent
changes**. Aakaar asks anyway while you have changes which are not saved.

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
