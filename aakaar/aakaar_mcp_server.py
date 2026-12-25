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

from .aakaar_mcp_state import ServerStatus, load_settings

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

    def _call_tool(self, params):
        try:
            if not load_settings()["enabled"]:
                raise self.tool_error("The user turned off the agent connection in Aakaar")
            self._update_status(last_tool=str(params.get("name")), last_time=time.time())
            data = self.session.call(params.get("name"), params.get("arguments") or {})
            is_error = False
            self._add_activity(params.get("name"), params.get("arguments") or {})
        except self.tool_error as e:
            data, is_error = str(e), True
        except Exception as e:
            data, is_error = f"Internal error: {type(e).__name__}: {e}", True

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

        if method == "initialize":
            client = params.get("clientInfo")
            if isinstance(client, dict):
                self._update_status(client=str(client.get("title") or client.get("name")))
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
            try:
                response = self.handle(json.loads(line))
            except json.JSONDecodeError:
                response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            if response is not None:
                output_stream.write(json.dumps(response) + "\n")
                output_stream.flush()


def main(output=None):
    output = output or claim_stdout()

    parser = argparse.ArgumentParser(prog="aakaar-mcp", description="Let AI agents build user interfaces")
    parser.add_argument("--root", required=True, help="Only folder the agent may read and write")
    args = parser.parse_args()

    from . import config
    from .aakaar_mcp_tools import TOOLS, AakaarAgentSession, ToolError

    try:
        session = AakaarAgentSession(os.path.expanduser(args.root))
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
