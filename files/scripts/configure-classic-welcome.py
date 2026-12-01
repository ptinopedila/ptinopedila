#!/usr/bin/env python3
"""Point the Classic terminal greeting at the Ptinopedila project."""

import sys
from pathlib import Path

welcome = Path(sys.argv[1])
project = "https://github.com/ptinopedila/ptinopedila"
substitutions = {
    "[Issues](https://issues.projectbluefin.io)": f"[Issues]({project}/issues)",
    "[Ask Bluefin](https://ask.projectbluefin.io)": f"[Source]({project})",
    "[Documentation](https://docs.projectbluefin.io)":
        f"[Documentation]({project}/tree/main/docs)",
}
template = welcome.read_text()
for old, new in substitutions.items():
    if old not in template and new not in template:
        raise ValueError(f"Missing welcome link in {welcome}: {old}")
    template = template.replace(old, new)
template = template.replace("󱍢 Welcome to Bluefin", "Welcome to ptinopedila")
welcome.write_text("".join(line for line in template.splitlines(True) if "ujust bluefin-cli" not in line))
