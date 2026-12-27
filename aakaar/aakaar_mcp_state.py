#
# Aakaar - settings and status shared between the application and MCP servers
#
# This library is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation;
# version 2.1 of the License.
#
# This library is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public
# License along with this library; if not, write to the Free Software
# Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301  USA
#
# SPDX-License-Identifier: LGPL-2.1-only
#
"""
Agent hosts start the server, not the application, so both talk through files in
the user config folder. Each running server holds a lock on its status file,
which unlike a process id also works between separate Flatpak sandboxes.

What an agent has not saved yet is in the live folder, for the application to
show while the agent works.
"""

import os
import sys
import json
import time
import uuid
import fcntl
import shlex
import shutil

RELEASE_ID = "io.github.nityam_vasu.Aakaar"
# The Flatpaks of nightly and experiments have an id of their own, see tools/prepare_manifest.py
APP_ID = os.environ.get("FLATPAK_ID", "")
if not APP_ID.startswith(f"{RELEASE_ID}."):
    APP_ID = RELEASE_ID


def _directory():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "aakaar")


def _read(path):
    try:
        with open(path) as fd:
            data = json.load(fd)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load_settings():
    data = _read(os.path.join(_directory(), "mcp.json"))
    return {"enabled": data.get("enabled", True) is True, "folder": str(data.get("folder", ""))}


def save_settings(**changes):
    settings = {**load_settings(), **changes}
    os.makedirs(_directory(), exist_ok=True)
    path = os.path.join(_directory(), "mcp.json")
    with open(f"{path}.tmp", "w") as fd:
        json.dump(settings, fd)
    os.replace(f"{path}.tmp", path)


# How many changes the application can show
RECENT = 20
# These only look, the user does not need to know
LOOKING = (
    "project_tree", "object_info", "css_info", "type_list", "type_info", "screen_picture", "starter_code",
    "check_screen", "attached_picture",
)


def summarize(tool, arguments):
    """What is worth keeping of a tool call: names, not the contents of the design"""
    if tool in LOOKING:
        return None

    step = {"tool": tool, "time": time.time()}
    for key in ("name", "object", "source", "type", "property", "filename", "path", "ui", "signal"):
        if isinstance(value := arguments.get(key), str):
            step[key] = value[:60]
    if isinstance(changes := arguments.get("changes"), list):
        step["count"] = len(changes)
    return step


def get_live_directory():
    return os.path.join(_directory(), "live")


def _remove(path):
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


class ServerStatus:
    """Status of one running server, visible while it keeps the lock"""

    def __init__(self, folder):
        directory = os.path.join(_directory(), "servers")
        os.makedirs(directory, exist_ok=True)
        name = uuid.uuid4().hex
        self.path = os.path.join(directory, f"{name}.json")
        self.data = {"folder": folder, "client": None, "started": time.time(), "last_tool": None, "last_time": None,
                     "project": None, "recent": []}
        # It gets its name once it is locked and complete, one without a lock would be taken for a dead one
        temporary = os.path.join(directory, f"{name}.new")
        self.fd = open(temporary, "w")
        fcntl.flock(self.fd, fcntl.LOCK_EX)
        self.update()
        os.rename(temporary, self.path)

    def update(self, **changes):
        self.data.update(changes)
        self.fd.seek(0)
        self.fd.truncate()
        self.fd.write(json.dumps(self.data))
        self.fd.flush()

    def add_activity(self, tool, arguments, project):
        """Remember what was changed, for the application to show"""
        step = summarize(tool, arguments)
        if step is not None:
            self.update(recent=[*self.data["recent"], step][-RECENT:], project=project)

    def show(self, draft):
        """Let the application show the open project as it is now, see AakaarAgentSession.get_draft()"""
        directory = get_live_directory()
        os.makedirs(directory, mode=0o700, exist_ok=True)
        path = os.path.join(directory, os.path.basename(self.path))
        # Nobody else has to know what is designed here
        with open(os.open(f"{path}.tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as fd:
            json.dump(draft, fd)
        os.replace(f"{path}.tmp", path)

    def close(self):
        _remove(os.path.join(get_live_directory(), os.path.basename(self.path)))
        os.unlink(self.path)
        self.fd.close()


def _read_running(path):
    """It can be in the middle of an update"""
    for _attempt in range(5):
        if data := _read(path):
            return data
        time.sleep(0.002)
    return {}


def get_draft(place):
    """What an agent did last in the project at place, saved or not. None if no agent is working on it"""
    directory = get_live_directory()
    try:
        names = [name for name in os.listdir(directory) if name.endswith(".json")]
    except OSError:
        return None

    # Also removes what the ones which are not running anymore left
    if not names or not list_servers():
        return None
    drafts = [draft for name in names if (draft := _read(os.path.join(directory, name))).get("place") == place]
    return max(drafts, key=lambda draft: draft.get("time", 0), default=None)


def list_servers():
    """Return the status of every running server and clean up after dead ones"""
    directory = os.path.join(_directory(), "servers")
    retval = []

    try:
        names = os.listdir(directory)
    except OSError:
        return retval

    for name in names:
        path = os.path.join(directory, name)
        if not name.endswith(".json"):
            continue
        try:
            with open(path) as fd:
                try:
                    fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
                except BlockingIOError:
                    data = _read_running(path)
                    if data:
                        retval.append(data)
                else:
                    os.unlink(path)
                    _remove(os.path.join(get_live_directory(), name))
        except OSError:
            continue

    return sorted(retval, key=lambda data: data.get("started", 0))


def default_folder():
    """Where agents work when nobody chose another place, only what is for them is there"""
    return os.path.join(os.path.expanduser("~"), "Aakaar")


def server_command(folder):
    """Command line an agent host has to run to use folder"""
    if os.path.exists("/.flatpak-info"):
        command = ["flatpak", "run", "--command=aakaar-mcp", APP_ID]
    elif launcher := shutil.which("aakaar-mcp"):
        command = [launcher]
    else:
        # Running from the source tree
        source = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        command = [sys.executable, os.path.join(source, "tools", "aakaar_mcp_server.py")]

    return command + ["--root", folder]


def shell_command(folder):
    """The same in one line, to paste in a terminal"""
    return shlex.join(server_command(folder))


def host_config(folder):
    command = server_command(folder)
    return json.dumps({"mcpServers": {"aakaar": {"command": command[0], "args": command[1:]}}}, indent=2)
