#
# Aakaar - The services which can be chosen as a custom API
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
"""
Services with an OpenAI compatible interface, and which of their models can be used. The list of services is in
providers.json, tools/update_providers.py writes it.
"""

import functools
import json
import os
import re
from typing import NamedTuple
from urllib.parse import urlparse


# Chat completions, as OpenAI and most others have it, and the Messages interface of Anthropic
PROTOCOLS = ("chat", "messages")
# How much a model can think before it answers, from nothing to the most
EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")


class AakaarProvider(NamedTuple):
    name: str
    url: str
    # popular, local or more
    group: str = "more"
    # How to talk to it, see PROTOCOLS
    protocol: str = "chat"

    @property
    def host(self):
        return urlparse(self.url).netloc

    @property
    def is_local(self):
        return self.group == "local"

    @property
    def blank(self):
        """The part of the address only the user knows, such as YOUR_ACCOUNT_ID. None if it is complete"""
        return get_blank(self.url)


class AakaarModel(NamedTuple):
    # What the service calls it, and what people do
    id: str
    name: str
    # If it is not the one of the service
    protocol: str = ""
    # Where it is, if that is another address of the same server
    url: str = ""
    # Which of EFFORTS it knows. None if the service does not say it, and empty if it does not think
    efforts: tuple | None = None
    max_tokens: int = 0
    # If it can say what it thinks, with the Messages interface
    shows_thinking: bool = False


def get_blank(url):
    found = re.search(r"YOUR_[A-Z_]+", url)
    return found[0] if found else None


@functools.cache
def get_providers():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "providers.json"), encoding="utf-8") as fd:
        return [
            AakaarProvider(name, url, group, *protocol)
            for group, entries in json.load(fd).items() for name, url, *protocol in entries
        ]


def find_provider(url):
    return next((provider for provider in get_providers() if provider.url == url), None)


# Models for something else than answering, by what services call their type
OTHER_TYPES = re.compile(
    r"embed|image|video|audio|transcri|speech|tts|stt|rank|moderat|decision|realtime|safety|evaluat|optical|ocr"
)
# Where there is no type only the name tells
OTHER_NAMES = re.compile(
    r"embed|whisper|\btts|\bstt|dall-e|moderation|rerank|transcribe|gpt-image|gpt-audio|realtime|\bsora|\bveo-|\bimagen"
)


def _get_protocol(model):
    """One of PROTOCOLS, an empty text if the service does not say it, and None if it is one Aakaar does not know"""
    names = model.get("api") if isinstance(model.get("api"), dict) else model.get("supported_endpoints")
    names = [str(name) for name in names] if isinstance(names, (dict, list)) else []
    # Some offer models with the interface of whoever made them only
    found = [protocol for protocol in PROTOCOLS if any(protocol in name for name in names)]
    return found[0] if found else None if names else ""


def _get_model_url(model, protocol, url):
    """The key goes there, so it has to be the same server"""
    api = model.get("api")
    if not isinstance(api, dict):
        return ""
    entry = next((value for name, value in api.items() if protocol and protocol in name), None)
    found = entry.get("base_url") if isinstance(entry, dict) else None
    if not isinstance(found, str) or found.rstrip("/") == url or urlparse(found)[:2] != urlparse(url)[:2]:
        return ""
    return found.rstrip("/")


def _get_efforts(model):
    """Services say it in many ways"""
    capabilities = model.get("capabilities") if isinstance(model.get("capabilities"), dict) else {}
    options = model.get("reasoning_options")
    reasoning = capabilities.get("reasoning") if isinstance(capabilities.get("reasoning"), dict) else {}
    own = model.get("reasoning") if isinstance(model.get("reasoning"), dict) else {}
    effort = capabilities.get("effort") if isinstance(capabilities.get("effort"), dict) else {}
    lists = [
        *([option.get("values") for option in options if isinstance(option, dict)] if isinstance(options, list) else []),
        model.get("reasoning_efforts"), reasoning.get("effort"), own.get("supported_efforts"),
        [name for name, value in effort.items() if isinstance(value, dict) and value.get("supported")],
    ]
    for names in lists:
        if isinstance(names, list) and names:
            found = [name for name in EFFORTS if name in names]
            types = (capabilities.get("thinking") or {}).get("types") if effort else None
            if isinstance(types, dict) and _is_supported(types.get("disabled") or False):
                found = ["none", *found]
            return tuple(found)

    parameters = model.get("supported_parameters")
    if reasoning.get("supported") is False or (effort and effort.get("supported") is False) or (
        isinstance(parameters, list) and parameters and not any("reasoning" in str(name) for name in parameters)
    ):
        return ()
    return None


def _shows_thinking(model):
    try:
        return model["capabilities"]["thinking"]["types"]["adaptive"]["supported"] is True
    except (KeyError, TypeError):
        return False


def _is_supported(value):
    return value.get("supported") is not False if isinstance(value, dict) else value is not False


def _can_be_used(model):
    """If it can answer and use tools. Services say it in many ways, most do not say it at all"""
    kind = model.get("type")
    if isinstance(kind, str):
        # Some say in it how to talk to the model, and list it once for each way
        if OTHER_TYPES.search(kind) or ("/" in kind and "chat" not in kind):
            return False
    elif OTHER_NAMES.search(model["id"].lower()):
        return False
    if model["id"].endswith(":batch"):
        # Answers hours later
        return False

    if _get_protocol(model) is None:
        return False

    capabilities = model.get("capabilities")
    if isinstance(capabilities, dict):
        for name in ["tools", "function_calling", "supports_tool_calls", "completion_chat", "chat_completions"]:
            if not _is_supported(capabilities.get(name)):
                return False

    parameters = model.get("supported_parameters")
    return not (isinstance(parameters, list) and parameters and "tools" not in parameters)


def read_models(data, url=""):
    """The models in the answer of the service at url, sorted by name. ValueError if it is something else"""
    data = json.loads(data)
    if isinstance(data, dict):
        data = data.get("data")
    if not isinstance(data, list):
        raise ValueError("No list of models")

    models = [model for model in data if isinstance(model, dict) and isinstance(model.get("id"), str) and model["id"]]
    # Better too many than none
    models = [model for model in models if _can_be_used(model)] or models
    found = {}
    for model in models:
        name = model.get("name") or model.get("display_name")
        protocol = _get_protocol(model) or ""
        max_tokens = model.get("max_tokens")
        found.setdefault(model["id"], AakaarModel(
            model["id"], name if isinstance(name, str) else model["id"], protocol, _get_model_url(model, protocol, url),
            _get_efforts(model), max_tokens if isinstance(max_tokens, int) else 0, _shows_thinking(model),
        ))
    return sorted(found.values(), key=lambda model: (model.name.casefold(), model.id))
