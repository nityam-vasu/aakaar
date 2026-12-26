#
# Boards of the Links mode: which windows are on each one and where
#
# Copyright (C) 2026  Aakaar developers
#
# This library is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation;
# version 2.1 of the License.
#
# library is distributed in the hope that it will be useful,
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

import hashlib
import json
import os

from gi.repository import GLib

from aakaar import getLogger, _

logger = getLogger(__name__)


class AakaarBoard:
    """Some windows of a screen, placed by hand or one next to the other"""

    def __init__(self, name, windows=None, positions=None):
        self.name = name
        # Object ids of what is on it, None for every window
        self.windows = windows
        # Place by object id of what was moved by hand
        self.positions = positions or {}

    def has(self, object_id):
        return self.windows is None or object_id in self.windows

    def set_visible(self, object_id, visible):
        if self.windows is None or visible == (object_id in self.windows):
            return
        if visible:
            self.windows.append(object_id)
        else:
            self.windows.remove(object_id)


class AakaarBoards:
    """
    The boards of every screen of a project. This is how somebody looks at the project and not a part of it, so it is
    kept next to the settings of the application and not in the project file. Nothing here can be undone or saved.
    """

    def __init__(self, project, dirname=None):
        self.project = project
        self.__dirname = dirname or os.path.join(GLib.get_user_data_dir(), "aakaar", "boards")
        # Boards by UI id, the first one always has everything
        self.__boards = {}
        # Position in the list of the one on screen, by UI id
        self.__current = {}
        self.__saved = None
        self.__load()

    # Object ids are given again when a project is opened, only names and order stay the same

    def __get_windows(self, ui):
        return [obj for obj in (ui.get_item(i) for i in range(ui.get_n_items())) if obj.info.is_a("GtkWidget")]

    def __get_keys(self, ui):
        """Object id by what a window is called in the file"""
        keys = {}
        for obj in self.__get_windows(ui):
            i = 0
            while (key := obj.name or f"{obj.type_id}#{i}") in keys:
                i += 1
            keys[key] = obj.object_id
        return keys

    def __get_path(self):
        filename = self.project.filename
        if not filename:
            return None
        name = hashlib.sha256(os.path.abspath(filename).encode()).hexdigest()[:32]
        return os.path.join(self.__dirname, f"{name}.json")

    def __get_ui_key(self, ui):
        return ui.filename or f"#{ui.ui_id}"

    def __load(self):
        path = self.__get_path()
        if path is None or not os.path.exists(path):
            return

        try:
            with open(path, encoding="utf-8") as fd:
                self.__saved = fd.read()
            data = json.loads(self.__saved)["screens"]

            for ui in self.project.get_ui_list():
                screen = data.get(self.__get_ui_key(ui), None)
                if screen is None:
                    continue

                ids = self.__get_keys(ui)
                boards = []
                for board in screen["boards"]:
                    names = board["windows"]
                    boards.append(AakaarBoard(
                        str(board["name"]),
                        None if names is None else [ids[name] for name in names if name in ids],
                        {ids[name]: (float(x), float(y)) for name, (x, y) in board["positions"].items() if name in ids},
                    ))
                if boards and boards[0].windows is None:
                    self.__boards[ui.ui_id] = boards
                    self.__current[ui.ui_id] = min(max(int(screen["current"]), 0), len(boards) - 1)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            # Nobody loses work without it
            logger.warning(f"Can not read the boards of {self.project.filename}: {e}")

    def save(self):
        path = self.__get_path()
        if path is None:
            return

        screens = {}
        for ui in self.project.get_ui_list():
            boards = self.__boards.get(ui.ui_id, None)
            # Nothing was changed in this one
            if boards is None or (len(boards) == 1 and not boards[0].positions):
                continue

            names = {object_id: name for name, object_id in self.__get_keys(ui).items()}
            screens[self.__get_ui_key(ui)] = {
                "current": self.__current.get(ui.ui_id, 0),
                "boards": [
                    {
                        "name": board.name,
                        "windows": None if board.windows is None else [names[i] for i in board.windows if i in names],
                        "positions": {names[i]: place for i, place in board.positions.items() if i in names},
                    }
                    for board in boards
                ],
            }

        text = json.dumps({"project": self.project.filename, "screens": screens}, indent=1)
        if text == self.__saved or (not screens and self.__saved is None):
            return

        try:
            os.makedirs(self.__dirname, exist_ok=True)
            GLib.file_set_contents(path, text.encode())
            self.__saved = text
        except (OSError, GLib.Error) as e:
            logger.warning(f"Can not save the boards of {self.project.filename}: {e}")

    # Boards of a screen

    def get_boards(self, ui_id):
        return self.__boards.setdefault(ui_id, [AakaarBoard(_("All windows"))])

    def get_current(self, ui_id):
        return self.get_boards(ui_id)[self.__current.get(ui_id, 0)]

    def set_current(self, ui_id, board):
        self.__current[ui_id] = self.get_boards(ui_id).index(board)
        self.save()

    def add(self, ui_id, windows):
        """A new board with these windows, which is the current one from now on"""
        boards = self.get_boards(ui_id)
        names = [board.name for board in boards]
        n = len(boards)
        while (name := _("Board {n}").format(n=n)) in names:
            n += 1
        board = AakaarBoard(name, list(windows))
        boards.append(board)
        self.set_current(ui_id, board)
        return board

    def remove(self, ui_id, board):
        """The one with everything stays"""
        if board.windows is None:
            return
        self.__current[ui_id] = 0
        self.get_boards(ui_id).remove(board)
        self.save()
