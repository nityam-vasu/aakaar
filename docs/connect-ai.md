# Connect an AI

Open **Main menu → Agent connection** and answer **Where is your AI?**

| Your AI | Choose |
|---|---|
| An agent you use in a terminal | **Terminal** |
| An agent in an editor or an application | **Editor or app** |
| A model behind an address, with or without a key | **Service and key** |

## Terminal

Add Aakaar with your agent's "add MCP server" command. The screen shows what goes at its end, for the Flatpak:

```bash
<agent> mcp add aakaar -- flatpak run --command=aakaar-mcp io.github.nityam_vasu.Aakaar --root ~/Aakaar
```

`<agent>` and the words before `--` differ between agents. You can also press **Or copy one message and let the agent do
it**. Restart the agent afterwards.

## Editor or app

Paste this into its MCP settings (the screen shows it with your folder filled in):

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

## Service and key

Enter the address of a service with an OpenAI compatible interface, such as `http://localhost:11434/v1`, the model and
the key if it needs one, then **Test and save**. The model has to support tool calls. A key is only sent over `https`,
or to your own computer, and is kept in the password store when there is one.

## Ask for changes

Press **Agent** at the top of an open project and write what should change.

- With a service, **Do it** changes the open project. **Undo request** takes all of it back. Saving stays with you.
- With a connected agent, **Copy for my agent** copies your text with the project and selection. Paste it into the
  agent. When the agent saves, Aakaar offers to reload the project.

## What the AI can reach

- An agent can only open and save files in the folder after `--root`. **Advanced** changes it.
- Turn off **Allow agents** to stop connected agents at any time.
- What you ask, and the parts of the design the AI reads, go to the service behind it. See [privacy](privacy.md).

All tools are listed in the [MCP server notes](mcp-server.md#11-connecting-an-agent).
