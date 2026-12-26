#
# Aakaar - Texts as long as they can be in another language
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

import re

from lxml import etree

# Short texts grow the most, "Save" is "Enregistrer" in French
GROWTH = [(10, 2.0), (20, 1.7), (50, 1.4)]
MORE = 1.3

TAGS = re.compile(r"<[^>]*>|&[#\w]+;")


def make_longer(text):
    """Still readable: it says its own words again until it is as long as a translation can be"""
    words = TAGS.sub(" ", text).replace("_", "").split()
    if not words:
        return text

    length = sum(map(len, words)) + len(words) - 1
    growth = next((growth for size, growth in GROWTH if length <= size), MORE)
    missing = round(length * (growth - 1))
    added = []
    i = 0
    while missing > 0:
        word = words[i % len(words)].lower()
        added.append(word)
        missing -= len(word) + 1
        i += 1
    # The last line stays the last one
    return f"{text.rstrip()} {' '.join(added)}"


def make_texts_longer(xml):
    """Everything which can be translated in the XML of a screen, the rest stays as long as it is in every language"""
    root = etree.fromstring(xml.encode())
    for node in root.iter():
        if isinstance(node.tag, str) and node.get("translatable", "").lower() in ["yes", "true", "1"] and node.text:
            node.text = make_longer(node.text)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8").decode()
