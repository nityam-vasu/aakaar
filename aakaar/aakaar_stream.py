#
# Aakaar - Answers of a service which arrive bit by bit
#
# Copyright (C) 2026  Aakaar developers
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
Puts an answer of chat completions together from its parts, so that it can be read while the model still writes it.
"""

import json
import re

# Comes whole. Some services repeat it in every part
WHOLE = ("id", "type", "role", "name", "index", "format", "signature", "thought_signature")
# Lists with parts of the same thing. In others each one is something else
IN_PARTS = ("content", "thinking", "reasoning_details")
# The end of chat completions
DONE = object()


class StreamError(Exception):
    """The service said in the middle of an answer that something went wrong. code can be a word"""

    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code


class IncompleteError(Exception):
    """The connection ended before the answer did"""


def _parse(lines):
    text = "\n".join(lines)
    if text.strip() == "[DONE]":
        return DONE
    event = json.loads(text)
    if not isinstance(event, dict):
        raise ValueError("Not an event")
    if error := event.get("error"):
        if not isinstance(error, dict):
            error = {"message": error}
        raise StreamError(error.get("code") or error.get("type") or "error", str(error.get("message") or error)[:300])
    return event


def read_events(lines):
    """The data of server-sent events, from the lines of an answer. ValueError if it is something else"""
    data = []
    for line in lines:
        line = line.decode(errors="replace").rstrip("\r\n")
        if line.startswith("data:"):
            data.append(line[5:].removeprefix(" "))
        elif not line and data:
            yield _parse(data)
            data = []
    if data:
        yield _parse(data)


def split_content(content):
    """What the model thought and what it says, from the content of a message"""
    if isinstance(content, list):
        # Some services have both in there
        found = {"thinking": [], "text": []}
        for part in content:
            if isinstance(part, dict) and part.get("type") in found:
                value = part.get(part["type"])
                found[part["type"]].append(value if isinstance(value, str) else split_content(value)[1])
        return "".join(found["thinking"]), "".join(found["text"])
    if not isinstance(content, str):
        return "", ""
    # Others have it between marks, mostly the ones for models on this computer. The second mark is not there yet as long
    # as the model thinks
    if match := re.match(r"\s*<think>(.*?)(?:</think>\s*(.*)|$)", content, re.DOTALL):
        return match[1], match[2] or ""
    return "", content


def get_thinking(message):
    """What the model says it thought, if the service tells"""
    text = message.get("reasoning") or message.get("reasoning_content")
    return text if isinstance(text, str) and text else split_content(message.get("content"))[0]


def _merge_calls(calls, parts):
    for part in parts:
        index, call_id, name = part.get("index"), part.get("id"), (part.get("function") or {}).get("name")
        call = next((call for call in reversed(calls) if index is None or call.get("index") == index), None)
        # Some services give all calls the same index, or none
        if call is None or (call_id and name and call.get("id") not in (None, "", call_id)):
            call = {}
            calls.append(call)
        _merge(call, part)


def _merge_parts(known, parts):
    for part in parts:
        last = known[-1] if known else None
        if isinstance(part, dict) and isinstance(last, dict) and all(
            part.get(name) in (None, last.get(name)) for name in ["type", "index"]
        ):
            _merge(last, part)
        else:
            known.append(part)


def _merge(known, part):
    for name, value in part.items():
        before = known.get(name)
        if value is None:
            continue
        if name == "tool_calls":
            _merge_calls(known.setdefault(name, []), value)
        elif name in WHOLE:
            known[name] = value if value != "" else before or ""
        elif name == "content" and before and isinstance(before, list) != isinstance(value, list):
            # From words only to a list with what kind they are, or back
            as_lists = [[{"type": "text", "text": text}] if isinstance(text, str) else text for text in (before, value)]
            known[name] = as_lists[0]
            _merge_parts(known[name], as_lists[1] if value else [])
        elif isinstance(value, list):
            known[name] = before or []
            if name in IN_PARTS:
                _merge_parts(known[name], value)
            else:
                known[name].extend(value)
        elif isinstance(value, dict) and isinstance(before, dict):
            _merge(before, value)
        elif isinstance(value, str) and isinstance(before, str):
            known[name] = before + value
        else:
            known[name] = value


def read_chat(events, on_part):
    """
    The message of chat completions. on_part gets "thinking", "text" or "call" and what is new of it, the name of the tool
    for a call. Everything the service sends is kept, some want it back with the next request
    """
    message, is_done = {"role": "assistant", "content": None}, False
    for event in events:
        if event is DONE:
            is_done = True
            break
        for choice in (event.get("choices") or [])[:1]:
            is_done = is_done or bool(choice.get("finish_reason"))
            delta = choice.get("delta") or {}
            if thinking := delta.get("reasoning") or delta.get("reasoning_content"):
                on_part("thinking", thinking)
            content = delta.get("content")
            if isinstance(content, str):
                if content:
                    on_part("text", content)
            else:
                for kind, text in zip(["thinking", "text"], split_content(content)):
                    if text:
                        on_part(kind, text)
            for call in delta.get("tool_calls") or []:
                on_part("call", (call.get("function") or {}).get("name") or "")
            _merge(message, delta)
    if not is_done:
        raise IncompleteError

    for i, call in enumerate(message.get("tool_calls") or []):
        call.pop("index", None)
        call["type"] = call.get("type") or "function"
        call["id"] = call.get("id") or f"call_{i}"
        call["function"]["arguments"] = call["function"].get("arguments") or "{}"
    return message
