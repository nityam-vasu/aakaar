#
# Aakaar - Pictures of a screen without showing it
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

import json
import os
import subprocess

from . import config
from .aakaar_dependencies import is_installed

TIMEOUT = 30


class PictureError(Exception):
    """An error meant to be read by the user or the agent"""


def get_pictures(project, ui, object_id=None, scheme="light", size=(None, None), missing_icons=None):
    """
    Draw the windows of ui, or only one of them, in a process of its own: it needs the version of GTK of the project and
    a design can make GTK crash. Returns a list of (object_id, width, height, PNG in base64). size is the width and height
    the user could give them, None is their own. The names of icons which are not there are added to the dictionary
    missing_icons, by the id of the element.
    """
    return prepare_pictures(project, ui, object_id, scheme, size, missing_icons)()


def prepare_pictures(project, ui, object_id=None, scheme="light", size=(None, None), missing_icons=None):
    """Like get_pictures(), but returns a function to call for them, which can be done in another thread"""
    draw = _prepare(project, ui, object_id, scheme, size=size)

    def draw_all():
        pictures = draw()
        if missing_icons is not None:
            missing_icons.update(pictures[0]["missing_icons"])
        return [(p["object_id"], p["width"], p["height"], p["png"]) for p in pictures]

    return draw_all


def prepare_measurements(project, ui, scheme="light"):
    """
    The same with where everything is: a function which returns dictionaries with object_id, width, height, png,
    missing_icons of the whole screen, and elements, which has the area, the size of the text, bold and sensitive for the
    id of every element.
    """
    return _prepare(project, ui, None, scheme, True)


def _prepare(project, ui, object_id, scheme, measure=False, size=(None, None)):
    if object_id is None:
        toplevels = [ui.get_item(i) for i in range(ui.get_n_items())]
    else:
        # A popover can be in a window
        toplevels = [project.get_object_by_id(ui.ui_id, object_id)]
    toplevels = [obj for obj in toplevels if obj and obj.info.is_a("GtkWidget")]
    if not toplevels:
        raise PictureError("There is no window in it to draw")

    dirname = os.path.dirname(os.path.abspath(project.filename)) if project.filename else os.getcwd()
    css = [
        (provider.css, provider.priority or 600)
        for provider in project.get_css_providers()
        if provider.css and (provider.is_global or ui.ui_id in provider.provider_for)
    ]
    libraries = [info for info in project.library_info.values() if info.third_party and info.enabled]
    names = {f"__aakaar__{ui.ui_id}.{obj.object_id}": obj.object_id for obj in toplevels}
    data = {
        "xml": project.db.tostring(ui.ui_id, merengue=True),
        "windows": list(names),
        # Images are found from the file they are used in
        "dirname": os.path.join(dirname, os.path.dirname(ui.filename or "")),
        "css": css,
        "libraries": [(info.namespace, info.version) for info in libraries if is_installed(info)],
        "stand_ins": [data for info in libraries if not is_installed(info) for data in info.get_stand_ins()],
        "icon_paths": [os.path.join(dirname, path) for path in project.get_icon_folders()],
        "icon_resources": project.get_icon_resources(),
        "scheme": scheme,
        "measure": measure,
        "size": size,
    }

    # The graphics card has nothing to do for it, and takes longer to start than drawing does
    environ = {**os.environ, "GSK_RENDERER": "cairo"}
    if project.gresource_overlays:
        environ["G_RESOURCE_OVERLAYS"] = project.gresource_overlays

    version = "3.0" if project.target_tk == "gtk+-3.0" else "4.0"
    return lambda: _draw(version, json.dumps(data), environ, names)


def _draw(version, data, environ, names):
    program = os.path.join(config.merenguedir, "merengue", "merengue")
    try:
        process = subprocess.run(
            [program, version, "picture"], input=data, capture_output=True, text=True, env=environ,
            timeout=TIMEOUT,
        )
        result = json.loads(process.stdout)
    except subprocess.TimeoutExpired:
        raise PictureError("Drawing it took too long")
    except OSError as e:
        raise PictureError(f"Could not draw it: {e}")
    except ValueError:
        # The process ended before it could answer
        raise PictureError("GTK stopped working while drawing it, something in the design is not possible")

    if error := result.get("error"):
        if error == "no-display":
            raise PictureError("There is no desktop to draw with where this server runs, so there can not be a picture")
        raise PictureError(f"Could not draw it: {error}")

    def by_id(found):
        # __aakaar__1.5 is the element 5 of the screen 1
        return {int(name.split(".")[1]): value for name, value in found.items() if name.startswith("__aakaar__")}

    pictures = [{**p, "object_id": names[p["name"]]} for p in result["pictures"]]
    for picture in pictures:
        picture["elements"] = by_id(picture.get("elements", {}))
        picture["missing_icons"] = by_id(result["missing_icons"])
    if not pictures:
        raise PictureError("There is nothing in the window yet")
    return pictures
