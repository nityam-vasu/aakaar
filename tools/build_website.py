#!/usr/bin/env python3
#
# Make the website: the pages of website/ plus one page for every guide, from the Markdown files of the
# project. Needs the "markdown" module.
#
#   tools/build_website.py DIRECTORY
#
# SPDX-License-Identifier: LGPL-2.1-only
#
import html
import os
import re
import shutil
import sys

import markdown

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GITHUB = "https://github.com/nityam-vasu/aakaar"

# Page name, source file and name in the side bar. The ones without a name are only linked from others
PAGES = [
    ("getting-started", "docs/getting-started.md", "Your first window"),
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
}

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


def body(source):
    with open(os.path.join(ROOT, source)) as fd:
        text = markdown.markdown(fd.read(), extensions=["tables", "fenced_code", "toc"])

    text = re.sub(
        r'(href|src)="([^"]*)"',
        lambda m: f'{m[1]}="{html.escape(link(html.unescape(m[2]), source))}"',
        text,
    )
    return re.sub(
        r"<pre>(.*?)</pre>",
        r'<div class="command"><pre>\1</pre><button type="button" class="copy" hidden>Copy</button></div>',
        text,
        flags=re.S,
    )


def main(site):
    shutil.copytree(os.path.join(ROOT, "website"), site, dirs_exist_ok=True)

    with open(os.path.join(site, "index.html")) as fd:
        home = fd.read()

    # One header and footer for the whole website
    header = re.search(r'<header class="bar">.*?</header>', home, re.S)[0].replace('href="#', 'href="index.html#')
    footer = re.search(r"<footer>.*?</footer>", home, re.S)[0]

    # Made by flatpak_remote.sh, it knows which channels there are
    channels = os.path.join(site, "channels.html")
    if os.path.exists(channels):
        with open(channels) as fd:
            text = fd.read()
        with open(channels, "w") as fd:
            fd.write(text.replace("<!-- header -->", header).replace("<!-- footer -->", footer))

    for name, source, title in PAGES:
        side = [
            f'<a href="{other}.html"{" aria-current=page" if other == name else ""}>{label}</a>'
            for other, file, label in PAGES if label
        ]
        side.append(f'<a href="{GITHUB}/issues">Problems ↗</a>')
        text = body(source)
        heading = re.search(r"<h1[^>]*>(.*?)</h1>", text)

        with open(os.path.join(site, f"{name}.html"), "w") as fd:
            fd.write(PAGE.format(
                title=title or (re.sub("<.*?>", "", heading[1]) if heading else name),
                header=header,
                side="\n".join(side),
                body=text,
                footer=footer,
            ))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: build_website.py DIRECTORY")
    main(sys.argv[1])
