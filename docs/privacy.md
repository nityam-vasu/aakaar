# Privacy

Aakaar has no account, analytics or telemetry.

## Network

- **Aakaar sends nothing by default.** It has no notification server. The inherited
  notification code contacts a server only when `AAKAAR_NOTIFICATION_URL` is set to an HTTPS
  address. It then sends a random ID and a description of the system (distribution, kernel,
  library versions), and any vote on a poll.
- **A custom API, if you add one.** Choosing a provider sends nothing. When you choose a model, that service is asked which
  ones it has, with your key, and **Test & Save** asks it for a short answer. While **Connect your agent** or the **Agent**
  panel is open, Aakaar checks if the service you use answers. When you ask for a change, your request, the ones before it
  in the same conversation, a picture if you added one, and the parts of the project the model looks at (names, texts,
  properties, styles and your notes), go to that address, under its terms. If you change to another model in the middle of a
  conversation, its service gets the conversation so far. The service also sees the name and version of Aakaar, and
  OpenCode a random number for each conversation, which it asks for. The key is kept in the password store of your system,
  never in a file.
- **Models on your own computer:** **Connect your agent** looks if Ollama, LM Studio, vLLM, llama.cpp or Jan run, at their
  usual addresses on `localhost`. This does not leave your computer.
- **The preview can use the network.** A web view in your design loads what you set it to.
- **Links** open in your browser only when you click them.
- **The MCP server** talks to the agent app over stdin and stdout and opens no network
  port. What that agent app sends to its own service is governed by its own terms.

The Flatpak has network permission, so these limits are a property of the code, not of the sandbox.

## Files

- **Your projects:** the Flatpak can read and write your whole home folder.
- **Preferences:** window state, tutorial progress and notification settings, in GSettings.
- **Recent projects:** file paths, in the recent files list.
- **Connect your agent:** the on/off switch and folder in `mcp.json`, and one status file per
  running server (folder, client name, the last changes by name), in the `aakaar` config folder.
- **What an agent is working on:** a copy of its project with what it did not save yet, for the open window to show, in the
  `live` folder there, which only you can read. It is deleted when the agent stops.
- **Custom API:** the addresses, names and settings of the models you set up in `ai.json`, in the `aakaar` config folder.
- **What you did not save:** a copy of the project while it has changes which are not saved, in the `aakaar/backups` data
  folder, which only you can read. It is deleted when you save or close the project.
- **Agent changes:** the project before and after each time an agent changed it, in the `aakaar/versions` data folder,
  which only you can read. The last 50 of each project. What is older than 90 days is deleted the next time an agent
  changes something.
- **Earlier versions:** the same for the last 50 times you saved a project, for as long.
- **Suggestions and pictures for an agent:** the last three suggestions of a project until you choose one, in the
  `aakaar/versions` data folder, and pictures you added for a connected agent for 7 days, in the `aakaar` cache folder.
- **Templates of your own:** in the `aakaar/templates` data folder, until you remove them.
- **Debugging:** "Inspect database" writes a copy of the project next to it (`.db`).

An agent connected through MCP can read and change files under the folder you choose, and
their content reaches whatever service that agent uses.
