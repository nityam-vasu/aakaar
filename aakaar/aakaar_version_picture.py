#
# Aakaar - Pictures of a screen of an earlier version, in a process of its own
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
Loading a large project takes a moment, and only the main thread can do it. Whoever needs an earlier version just for its
pictures starts this instead of waiting: python -m aakaar.aakaar_version_picture, with JSON in and out.
"""

import json
import os
import subprocess
import sys

from .aakaar_picture import PictureError, prepare_pictures

# Loading it and drawing it
TIMEOUT = 60


def get_version_pictures(filename, contents, key):
    """
    The windows of a screen as (name, PNG in base64). contents is the AakaarContents of a version of the project filename,
    and key says which screen, see AakaarContents.get_parts(). Can be called in another thread.
    """
    # Where this package is, however the application was started
    paths = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), *filter(None, [os.environ.get("PYTHONPATH")])]
    try:
        process = subprocess.run(
            [sys.executable, "-m", __name__], capture_output=True, text=True, timeout=TIMEOUT,
            input=json.dumps({"filename": filename, "contents": contents.to_dict(), "key": key}),
            env={**os.environ, "PYTHONPATH": os.pathsep.join(paths)},
        )
        result = json.loads(process.stdout)
    except subprocess.TimeoutExpired:
        raise PictureError("Drawing it took too long")
    except OSError as e:
        raise PictureError(f"Could not draw it: {e}")
    except ValueError:
        raise PictureError("Could not load this version")
    if "error" in result:
        raise PictureError(result["error"])
    return [tuple(picture) for picture in result["pictures"]]


def prepare_named_pictures(project, ui):
    """Like prepare_pictures(), but the function returns (name, PNG in base64)"""
    objects = [ui.get_item(i) for i in range(ui.get_n_items())]
    names = {obj.object_id: obj.name or str(i) for i, obj in enumerate(objects)}
    draw = prepare_pictures(project, ui)
    return lambda: [(names[object_id], data) for object_id, _width, _height, data in draw()]


def main():
    # Libraries can print anything
    output = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)

    from .aakaar_contents import AakaarContents
    from .aakaar_project import AakaarProject
    from .aakaar_update import get_items

    data = json.load(sys.stdin)
    try:
        project = AakaarProject(filename=data["filename"], contents=AakaarContents.from_dict(data["contents"]))
        result = {"pictures": prepare_named_pictures(project, get_items(project)[tuple(data["key"])])()}
    except PictureError as e:
        result = {"error": str(e)}
    except Exception as e:
        result = {"error": f"{type(e).__name__}: {e}"}

    json.dump(result, output)
    output.flush()
    # Nothing in it has to be closed properly
    os._exit(0)


if __name__ == "__main__":
    main()
