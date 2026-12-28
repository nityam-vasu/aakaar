#!/usr/bin/env python3
"""
Writes aakaar/providers.json, the services which can be chosen in "Connect your agent". Names and addresses come from the
catalog of https://models.dev. Run it before a release and look at what is different:

  tools/update_providers.py [api.json]

Only services with the interface of OpenAI or the Messages interface of Anthropic are in it, and only those which answer.
Asking them needs no key.
"""

# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only

import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

CATALOG = "https://models.dev/api.json"
OUTPUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "aakaar", "providers.json")

# Servers on the own computer, with the port they have if nobody changed it
LOCAL = {
    "Ollama": "http://localhost:11434/v1",
    "LM Studio": "http://localhost:1234/v1",
    "llama.cpp": "http://localhost:8080/v1",
    "Jan": "http://localhost:1337/v1",
    "vLLM": "http://localhost:8000/v1",
}

# At the top of the list, in this order
POPULAR = [
    "opencode-go", "opencode", "openai", "anthropic", "google", "deepseek", "openrouter", "mistral", "groq", "xai",
    "moonshotai", "zai", "alibaba", "minimax", "amazon-bedrock", "azure", "google-vertex", "cohere", "fireworks-ai",
    "togetherai", "huggingface",
]

# What the catalog does not say, or says about another interface of the same service. Words in capital letters are for
# the user to fill in
ADDRESSES = {
    "aihubmix": "https://aihubmix.com/v1",
    "amazon-bedrock": "https://bedrock-mantle.YOUR_REGION.api.aws/v1",
    "anthropic": "https://api.anthropic.com/v1",
    "azure": "https://YOUR_RESOURCE.openai.azure.com/openai/v1",
    "cerebras": "https://api.cerebras.ai/v1",
    "cohere": "https://api.cohere.ai/compatibility/v1",
    "concentrate": "https://api.concentrate.ai/v1",
    "deepinfra": "https://api.deepinfra.com/v1/openai",
    "google": "https://generativelanguage.googleapis.com/v1beta/openai",
    "google-vertex": "https://aiplatform.googleapis.com/v1/projects/YOUR_PROJECT/locations/global/endpoints/openapi",
    "groq": "https://api.groq.com/openai/v1",
    "infer": "https://infer.flow7.org/v1",
    "merge-gateway": "https://api-gateway.merge.dev/v1/openai",
    "meta": "https://api.meta.ai/v1",
    "minimax": "https://api.minimax.io/v1",
    "minimax-cn": "https://api.minimax.cn/v1",
    "mistral": "https://api.mistral.ai/v1",
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "perplexity": "https://api.perplexity.ai",
    "salad-cloud": "https://ai.salad.cloud/v1",
    "togetherai": "https://api.together.ai/v1",
    "venice": "https://api.venice.ai/api/v1",
    "vercel": "https://ai-gateway.vercel.sh/v1",
    "vivgrid": "https://api.vivgrid.com/v1",
    "xai": "https://api.x.ai/v1",
}

# Those with the Messages interface although the address is one from above
MESSAGES = ["anthropic"]

# So that they are found by the name of their models too
NAMES = {
    "alibaba": "Alibaba Cloud (Qwen)",
    "azure": "Microsoft Azure",
    "google": "Google Gemini",
    "google-vertex": "Google Vertex AI",
    "moonshotai": "Moonshot AI (Kimi)",
    "opencode": "OpenCode Zen",
    "xai": "xAI (Grok)",
    "zai": "Z.AI (GLM)",
}


def download(url, seconds):
    return subprocess.run(["curl", "-sSfL", "-m", str(seconds), url], capture_output=True, check=True).stdout


def is_answering(url):
    """Any answer will do, most want a key"""
    for path, seconds in [("/models", 15), ("", 15)]:
        code = subprocess.run(
            ["curl", "-s", "-m", str(seconds), "-A", "Aakaar", "-o", os.devnull, "-w", "%{http_code}", url + path],
            capture_output=True, text=True,
        ).stdout
        if code != "000":
            return True
    return False


def get_address(key, provider):
    if key in ADDRESSES:
        return ADDRESSES[key]
    url = (provider.get("api") or "").rstrip("/")
    if provider.get("npm") not in ["@ai-sdk/openai-compatible", "@ai-sdk/anthropic"] or not url.startswith("https://"):
        return None
    # ${CLOUDFLARE_ACCOUNT_ID} is for the user to fill in
    return re.sub(r"\$\{(?:[A-Z]+_)?([A-Z]+(?:_ID)?)\}", r"YOUR_\1", url)


def main():
    if len(sys.argv) > 1:
        with open(sys.argv[1], encoding="utf-8") as fd:
            catalog = json.load(fd)
    else:
        catalog = json.loads(download(CATALOG, 180))

    found = {}
    for key, provider in catalog.items():
        if url := get_address(key, provider):
            found[key] = [NAMES.get(key, " ".join(provider["name"].split())), url]
            if key in MESSAGES or (key not in ADDRESSES and provider.get("npm") == "@ai-sdk/anthropic"):
                found[key].append("messages")

    silent = [key for key, entry in found.items() if "YOUR_" not in entry[1]]
    # Many at the same time are too much for some connections, so those without an answer get another chance
    for n_threads in [32, 6, 3]:
        with ThreadPoolExecutor(n_threads) as pool:
            answers = list(pool.map(lambda key: is_answering(found[key][1]), silent))
        silent = [key for key, is_there in zip(silent, answers) if not is_there]
    for key in silent:
        print("No answer, left out:", *found.pop(key), file=sys.stderr)

    others = sorted((key for key in found if key not in POPULAR), key=lambda key: found[key][0].casefold())
    providers = {
        "popular": [found[key] for key in POPULAR],
        "local": [list(entry) for entry in LOCAL.items()],
        "more": [found[key] for key in others],
    }
    with open(OUTPUT, "w", encoding="utf-8") as fd:
        groups = [
            f' "{name}": [\n' + ",\n".join(f"  {json.dumps(entry, ensure_ascii=False)}" for entry in entries) + "\n ]"
            for name, entries in providers.items()
        ]
        fd.write("{\n" + ",\n".join(groups) + "\n}\n")
    print(", ".join(f"{len(entries)} {name}" for name, entries in providers.items()))


if __name__ == "__main__":
    main()
