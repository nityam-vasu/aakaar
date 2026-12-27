#
# Aakaar - MCP (Model Context Protocol) server over stdio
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
Only the tools part of MCP is needed, which is newline delimited JSON-RPC 2.0,
so it is implemented here instead of adding dependencies to the application.
"""

import os
import sys
import json
import time
import argparse

from .aakaar_mcp_state import ServerStatus, load_settings, summarize

PROTOCOL_VERSIONS = ["2025-06-18", "2025-03-26", "2024-11-05"]


def claim_stdout():
    """
    Reserve stdout for the protocol: return a stream writing to it and send
    anything else printed by libraries or child processes to stderr.
    """
    output = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    return output


class McpServer:
    def __init__(self, session, tools, tool_error, version, status=None):
        self.status = status
        self.session = session
        self.tools = tools
        self.tool_error = tool_error
        self.version = version

    def _update_status(self, **changes):
        if self.status is None:
            return
        try:
            self.status.update(**changes)
        except OSError as e:
            print(f"Could not write status: {e}", file=sys.stderr)

    def _add_activity(self, tool, arguments):
        if self.status is None:
            return
        project = getattr(self.session, "project", None)
        try:
            self.status.add_activity(tool, arguments, project.filename if project else None)
        except OSError as e:
            print(f"Could not write status: {e}", file=sys.stderr)

    def _show(self, tool, arguments):
        """Let the user see it now, and not only once it is saved"""
        if self.status is None or (step := summarize(tool, arguments)) is None:
            return
        try:
            if draft := self.session.get_draft():
                self.status.show({**draft, "step": step})
        except Exception as e:
            # Nothing the agent has to know about
            print(f"Could not show the change: {type(e).__name__}: {e}", file=sys.stderr)

    def _call_tool(self, params):
        name, arguments = params.get("name"), params.get("arguments") or {}
        try:
            if not isinstance(name, str) or not isinstance(arguments, dict):
                raise self.tool_error("A tool needs its name, and an object with the arguments")
            if not load_settings()["enabled"]:
                raise self.tool_error("The user turned agents off in Aakaar")
            self._update_status(last_tool=name, last_time=time.time())
            data = self.session.call(name, arguments)
            is_error = False
            self._add_activity(name, arguments)
            self._show(name, arguments)
        except self.tool_error as e:
            data, is_error = str(e), True
        except Exception as e:
            data, is_error = f"Internal error: {type(e).__name__}: {e}", True

        if parts := getattr(data, "parts", None):
            return {"content": parts, "isError": False}
        text = data if isinstance(data, str) else json.dumps(data)
        return {"content": [{"type": "text", "text": text}], "isError": is_error}

    def handle(self, message):
        """Return the response for message or None if it needs no answer"""
        if not isinstance(message, dict) or not isinstance(message.get("method"), str):
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}

        # Notifications have no id
        if "id" not in message:
            return None

        method = message["method"]
        params = message.get("params") or {}
        response = {"jsonrpc": "2.0", "id": message["id"]}

        if not isinstance(params, dict):
            response["error"] = {"code": -32602, "message": "The parameters must be an object"}
        elif method == "initialize":
            client = params.get("clientInfo")
            if isinstance(client, dict):
                name = str(client.get("title") or client.get("name"))
                self.session.client = name
                self._update_status(client=name)
            requested = params.get("protocolVersion")
            response["result"] = {
                "protocolVersion": requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "aakaar", "version": self.version},
                "instructions": "Build GTK user interfaces. Start with project_create or project_open, "
                                "use type_list and type_info to discover elements, then project_save.",
            }
        elif method == "ping":
            response["result"] = {}
        elif method == "tools/list":
            response["result"] = {
                "tools": [
                    {"name": name, "description": description, "inputSchema": schema}
                    for name, (_function, description, schema) in self.tools.items()
                ]
            }
        elif method == "tools/call":
            response["result"] = self._call_tool(params)
        else:
            response["error"] = {"code": -32601, "message": f"Method not found: {method}"}

        return response

    def run(self, input_stream, output_stream):
        for line in input_stream:
            if not line.strip():
                continue
            message = None
            try:
                message = json.loads(line)
                response = self.handle(message)
            except (json.JSONDecodeError, RecursionError):
                response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            except Exception as e:
                # One bad request must not end the work of the agent
                error = {"code": -32603, "message": f"Internal error: {type(e).__name__}: {e}"}
                response = {"jsonrpc": "2.0", "id": message.get("id") if isinstance(message, dict) else None, "error": error}
            if response is not None:
                output_stream.write(json.dumps(response) + "\n")
                output_stream.flush()


def prepare_root(root):
    """The folder the agent works in. One in the home folder is made if it is missing, it could have been removed"""
    root, home = os.path.abspath(os.path.expanduser(root)), os.path.expanduser("~")
    if not os.path.exists(root) and os.path.commonpath([home, root]) == home:
        try:
            os.makedirs(root)
        except OSError as e:
            sys.exit(f"Can not create the folder {root}: {e.strerror}")
    return root


def main(output=None):
    output = output or claim_stdout()

    parser = argparse.ArgumentParser(prog="aakaar-mcp", description="Let AI agents build user interfaces")
    parser.add_argument("--root", required=True, help="Only folder the agent may read and write")
    args = parser.parse_args()

    from . import config
    from .aakaar_mcp_tools import TOOLS, AakaarAgentSession, ToolError

    try:
        session = AakaarAgentSession(prepare_root(args.root))
    except ToolError as e:
        sys.exit(str(e))

    try:
        status = ServerStatus(session.root)
    except OSError as e:
        print(f"Could not write status: {e}", file=sys.stderr)
        status = None

    try:
        McpServer(session, TOOLS, ToolError, config.VERSION, status).run(sys.stdin, output)
    finally:
        if status:
            status.close()
    return 0
