#
# Aakaar - The Messages interface, which some services have in place of chat completions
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
The rest of Aakaar only knows the chat completions interface. This turns its messages and tools into the ones of the
Messages interface of Anthropic, and the answer back.
"""

import json
import re

from .aakaar_stream import IncompleteError

# How long an answer can be with what was thought, if the service does not say what the model can do. Longer ones would
# take minutes
MAX_TOKENS = 20000


def _get_content(content):
    if isinstance(content, str):
        return [{"type": "text", "text": content}] if content else []
    blocks = []
    for part in content or []:
        if part["type"] == "text":
            blocks.append({"type": "text", "text": part["text"]})
        elif found := re.match(r"data:([\w/+.-]+);base64,(.*)", part["image_url"]["url"], re.DOTALL):
            source = {"type": "base64", "media_type": found[1], "data": found[2]}
            blocks.append({"type": "image", "source": source})
    return blocks


def _get_assistant_content(message):
    # What the model thought has to come back as it was
    if "blocks" in message:
        return message["blocks"]
    blocks = _get_content(message.get("content"))
    for call in message.get("tool_calls") or []:
        function = call["function"]
        blocks.append({"type": "tool_use", "id": call["id"], "name": function["name"],
                       "input": json.loads(function["arguments"] or "{}")})
    return blocks


def get_body(model, messages, tools=None, effort="", max_tokens=0, shows_thinking=False):
    """What to send for messages and tools of chat completions"""
    system, found = [], []
    for message in messages:
        role = message["role"]
        if role == "system":
            system.append(message["content"])
            continue
        if role == "tool":
            role = "user"
            content = [{"type": "tool_result", "tool_use_id": message["tool_call_id"], "content": message["content"]}]
        elif role == "assistant":
            content = _get_assistant_content(message)
        else:
            content = _get_content(message["content"])
        if found and found[-1]["role"] == role:
            # The results of all calls have to be in one message
            found[-1]["content"] = [*found[-1]["content"], *content]
        elif content:
            found.append({"role": role, "content": content})

    body = {"model": model, "max_tokens": min(max_tokens or MAX_TOKENS, MAX_TOKENS), "messages": found}
    if system:
        body["system"] = "\n\n".join(system)
    if tools:
        body["tools"] = [
            {"name": tool["function"]["name"], "description": tool["function"]["description"],
             "input_schema": tool["function"]["parameters"]}
            for tool in tools
        ]
    if effort == "none":
        body["thinking"] = {"type": "disabled"}
    else:
        if effort:
            body["output_config"] = {"effort": effort}
        if shows_thinking:
            # Without it there is no text of it
            body["thinking"] = {"type": "adaptive", "display": "summarized"}
    return body


def _get_message(blocks, stop_reason):
    texts = {kind: "\n\n".join(block[kind] for block in blocks if block["type"] == kind and block.get(kind))
             for kind in ["text", "thinking"]}
    calls = [
        {"id": block["id"], "type": "function",
         "function": {"name": block["name"], "arguments": json.dumps(block["input"])}}
        for block in blocks if block["type"] == "tool_use"
    ]
    message = {"role": "assistant", "content": texts["text"], "blocks": blocks}
    if calls:
        message["tool_calls"] = calls
    if texts["thinking"]:
        message["reasoning"] = texts["thinking"]
    if stop_reason == "max_tokens":
        message["is_cut"] = True
    return message


def read_answer(data):
    """The answer as a message of chat completions. ValueError, KeyError or TypeError if it is something else"""
    data = json.loads(data)
    return _get_message(data["content"], data.get("stop_reason"))


def read_stream(events, on_part):
    """The same for an answer which arrives bit by bit, on_part is the one of read_chat()"""
    blocks, inputs, stop_reason, is_done = {}, {}, None, False
    for event in events:
        # Others can be added at any time, and are not needed
        kind = event.get("type")
        if kind == "content_block_start":
            block = blocks[event["index"]] = dict(event["content_block"])
            if block["type"] == "tool_use":
                on_part("call", block["name"])
            elif block["type"] in ("text", "thinking"):
                on_part(block["type"], block.get(block["type"]) or "")
        elif kind == "content_block_delta":
            block, delta = blocks[event["index"]], event["delta"]
            if delta["type"] == "input_json_delta":
                inputs[event["index"]] = inputs.get(event["index"], "") + delta["partial_json"]
                on_part("call", "")
            elif delta["type"] == "signature_delta":
                block["signature"] = delta["signature"]
            elif delta["type"] in ("text_delta", "thinking_delta"):
                name = delta["type"].removesuffix("_delta")
                block[name] = (block.get(name) or "") + delta[name]
                on_part(name, delta[name])
        elif kind == "message_delta":
            stop_reason = event["delta"].get("stop_reason") or stop_reason
        elif kind == "message_stop":
            is_done = True
            break
    if not is_done and not stop_reason:
        raise IncompleteError

    if stop_reason != "max_tokens":
        # The last one is not complete if the answer was cut
        for index, text in inputs.items():
            if text.strip():
                blocks[index]["input"] = json.loads(text)
    # A text with nothing in it can not be sent back
    found = [block for _index, block in sorted(blocks.items()) if block["type"] != "text" or block.get("text")]
    return _get_message(found, stop_reason)
