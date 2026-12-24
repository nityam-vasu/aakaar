#!/usr/bin/env python3
#
# Run the Aakaar MCP server from the source tree
#
#   python3 tools/aakaar_mcp_server.py --root ~/projects
#
# SPDX-License-Identifier: LGPL-2.1-only
#

import os
import sys

# stdout carries the protocol, the dev environment build must not write to it
output = os.fdopen(os.dup(1), "w", encoding="utf-8")
os.dup2(2, 1)
sys.stdout = sys.stderr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aakaar_init_dev import aakaar_init_dev  # noqa: E402

aakaar_init_dev()

from aakaar.aakaar_mcp_server import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(output))
