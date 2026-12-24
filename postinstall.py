#!/usr/bin/env python3
# SPDX-FileCopyrightText: Juan Pablo Ugarte, Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only

import compileall
from os import environ

destdir = environ.get("DESTDIR", "")

# Pre compile all .py files
compileall.compile_dir(destdir, force=True)
