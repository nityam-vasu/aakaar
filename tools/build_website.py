#!/usr/bin/env python3
#
# Make the website: the pages of website/ plus one page for every guide, from the Markdown files of the
# project. Needs the "markdown" module.
#
#   tools/build_website.py [DIRECTORY]
#
# Without a directory it goes in build/website, to look at it before it is published. The files in website/ can not be
# opened by themselves, the guides are not there.
#
# SPDX-License-Identifier: LGPL-2.1-only
#
import ast
import html
import os
import pathlib
import re
import shutil
import sys

import markdown

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GITHUB = "https://github.com/nityam-vasu/aakaar"
WEBSITE = "https://nityam-vasu.github.io/aakaar"

# Page name, source file and name in the side bar. The ones without a name are only linked from others
PAGES = [
    ("getting-started", "docs/getting-started.md", "Your first window"),
    ("designing", "docs/designing.md", "Design faster"),
    ("how-elements-fit", "docs/how-elements-fit.md", "How elements fit together"),
    ("ui-files", "docs/ui-files.md", "Get the UI code"),
    ("connect-ai", "docs/connect-ai.md", "Connect your agent"),
    ("libraries-and-templates", "docs/libraries-and-templates.md", "Libraries and templates"),
    ("from-cambalache", "docs/from-cambalache.md", "Coming from Cambalache"),
    ("install", "docs/install.md", "Install and update"),
    ("privacy", "docs/privacy.md", "Privacy"),
    ("changelog", "CHANGELOG.md", "What is new"),
    ("templates", "templates/README.md", None),
    ("mcp-server", "docs/mcp-server.md", None),
    ("building", "docs/building.md", None),
    ("releasing", "docs/releasing.md", None),
]

# Pictures of the guides which the website has newer ones of
PICTURES = {
    "data/screenshots/main.png": "images/design.png",
    "data/screenshots/links.png": "images/links.png",
    "data/screenshots/start.png": "images/start.png",
    "data/screenshots/review.png": "images/review.png",
    "data/screenshots/changes.png": "images/changes.png",
    "data/screenshots/suggestions.png": "images/suggestions.png",
    "data/screenshots/screens.png": "images/screens.png",
}

# In website/index.html, for whoever opens that one instead of the built website
SOURCE_SCRIPT = re.compile(r'<!-- The guides are only .*?-->\n<script src="\.\./build/website/source\.js"></script>\n')
SOURCE_JS = """location.replace(new URL("index.html", document.currentScript.src).href + location.hash);
"""

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark light">
<title>{title} · Aakaar</title>
<link rel="icon" href="images/icon.svg" type="image/svg+xml">
<link rel="stylesheet" href="style.css">
<script src="theme.js"></script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
{header}
<div class="wrap docs">
<nav class="side" aria-label="Guides">
{side}
</nav>
<main id="main" class="page">
{body}
</main>
</div>
{footer}
<script src="copy.js"></script>
</body>
</html>
"""


def link(target, source):
    """Where a link of the Markdown file source goes on the website"""
    if re.match(r"[a-z]+:|#", target):
        return target

    path, mark, anchor = target.partition("#")
    path = os.path.normpath(os.path.join(os.path.dirname(source), path))

    if path == "docs/troubleshooting.md":
        return f"{GITHUB}/issues"
    if path in ["docs/README.md", "README.md"]:
        return "index.html#install" if anchor == "install" else "index.html#guides"
    if path in PICTURES:
        return PICTURES[path]

    pages = {file: name for name, file, title in PAGES}
    if path in pages:
        return f"{pages[path]}.html{mark}{anchor}"

    # Source files and pictures of the sources are not part of the website
    return f"{GITHUB}/blob/main/{path}{mark}{anchor}"


def copy_picture(target, source, site):
    """Pictures of the sources, GitHub would answer with a page about them instead of the picture"""
    path = os.path.normpath(os.path.join(os.path.dirname(source), target))
    if re.match(r"[a-z]+:", target) or path in PICTURES:
        return link(target, source)
    os.makedirs(os.path.join(site, "images"), exist_ok=True)
    shutil.copy(os.path.join(ROOT, path), os.path.join(site, "images"))
    return f"images/{os.path.basename(path)}"


def body(source, site):
    with open(os.path.join(ROOT, source)) as fd:
        text = markdown.markdown(fd.read(), extensions=["tables", "fenced_code", "toc"])

    def get_target(attribute, target):
        return copy_picture(target, source, site) if attribute == "src" else link(target, source)

    text = re.sub(
        r'(href|src)="([^"]*)"',
        lambda m: f'{m[1]}="{html.escape(get_target(m[1], html.unescape(m[2])))}"',
        text,
    )
    return re.sub(
        r"<pre>(.*?)</pre>",
        r'<div class="command"><pre>\1</pre><button type="button" class="copy" hidden>Copy</button></div>',
        text,
        flags=re.S,
    )


def get_elements():
    """
    {category: [(name, purpose, picture)]} of the elements panel. Read from the source, the application can not be
    imported without GTK
    """
    with open(os.path.join(ROOT, "aakaar", "aakaar_plain_names.py")) as fd:
        tree = ast.parse(fd.read())
    function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "get_elements")

    def get_text(node):
        # _("Text")
        return node.args[0].value

    names, groups = {}, {}
    for node in ast.walk(function):
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Tuple):
            names.update((name.id, get_text(value)) for name, value in zip(node.targets[0].elts, node.value.elts))

    for node in next(node for node in function.body if isinstance(node, ast.Return)).value.elts:
        category, name, purpose, types = node.args[:4]
        name, type_id = get_text(name), types.elts[0].value
        # The same as AakaarElement.key
        key = name.lower() if type_id == "GtkBox" else re.sub("^(Gtk|Adw)", "", type_id).lower()
        groups.setdefault(names[category.id], []).append((name, get_text(purpose), f"{key}.svg"))
    return groups


def get_elements_section(site):
    groups = get_elements()
    pictures = os.path.join(site, "images", "elements")
    os.makedirs(pictures, exist_ok=True)

    parts = []
    for title, elements in groups.items():
        items = []
        for name, purpose, picture in elements:
            shutil.copy(os.path.join(ROOT, "aakaar", "app", "images", "elements", picture), pictures)
            items.append(
                f'<li title="{html.escape(purpose)}"><img src="images/elements/{picture}" width="96" height="56" alt="" '
                f'loading="lazy">{html.escape(name)}</li>'
            )
        parts.append(f'<div class="group"><h3>{html.escape(title)}</h3><ul>\n' + "\n".join(items) + "\n</ul></div>")

    count = sum(len(elements) for elements in groups.values())
    return (
        f'<section class="elements" id="elements"><h2>{count} elements, all with plain names</h2>\n'
        "<p>You add a Button or a Text field, not a GtkButton or a GtkEntry. Aakaar finds the right place for each one, "
        "and everything else GTK has is one click further.</p>\n"
        '<div class="groups">\n' + "\n".join(parts) + "\n</div></section>"
    )


def main(site):
    shutil.copytree(os.path.join(ROOT, "website"), site, dirs_exist_ok=True)

    path = os.path.join(site, "index.html")
    with open(path) as fd:
        home = fd.read()
    assert "<!-- elements -->" in home
    home = home.replace("<!-- elements -->", get_elements_section(site))
    home, n = SOURCE_SCRIPT.subn("", home)
    assert n == 1
    # Made by flatpak_remote.sh, it knows which channels there are. Without it the published one is as good
    channels = os.path.join(os.path.abspath(site), "channels.md")
    has_channels = os.path.exists(channels)
    if not has_channels:
        home = home.replace('"channels.html"', f'"{WEBSITE}/channels.html"')
    with open(path, "w") as fd:
        fd.write(home)

    # The release cycle is a part of the page of the channels
    path = os.path.join(site, "cycle.html")
    with open(path) as fd:
        cycle = fd.read()
    os.unlink(path)

    # One header and footer for the whole website
    header = re.search(r'<header class="bar">.*?</header>', home, re.S)[0].replace('href="#', 'href="index.html#')
    footer = re.search(r"<footer>.*?</footer>", home, re.S)[0]

    for name, source, title in PAGES + ([("channels", channels, None)] if has_channels else []):
        side = [
            f'<a href="{other}.html"{" aria-current=page" if other == name else ""}>{label}</a>'
            for other, file, label in PAGES if label
        ]
        side.append(f'<a href="{GITHUB}/issues">Problems ↗</a>')
        text = body(source, site).replace("<!-- cycle -->", cycle)
        heading = re.search(r"<h1[^>]*>(.*?)</h1>", text)

        with open(os.path.join(site, f"{name}.html"), "w") as fd:
            fd.write(PAGE.format(
                title=title or (re.sub("<.*?>", "", heading[1]) if heading else name),
                header=header,
                side="\n".join(side),
                body=text,
                footer=footer,
            ))

    if has_channels:
        os.unlink(channels)


if __name__ == "__main__":
    if len(sys.argv) > 2:
        sys.exit("Usage: build_website.py [DIRECTORY]")
    if len(sys.argv) == 2:
        main(sys.argv[1])
    else:
        directory = os.path.join(ROOT, "build", "website")
        main(directory)
        with open(os.path.join(directory, "source.js"), "w") as fd:
            fd.write(SOURCE_JS)
        print(f"Open {pathlib.Path(directory, 'index.html').as_uri()}")
