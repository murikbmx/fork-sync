#!/usr/bin/env python3
"""Generate our manifest from a GrapheneOS release manifest and repos.xml.

Usage: manifest.py <GrapheneOS default.xml> > default.xml
"""
import os
import re
import sys
import xml.etree.ElementTree as ET

OWNER = "murikbmx"
REPOS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "repos.xml")


def load(path=REPOS_FILE):
    root = ET.parse(path).getroot()
    projects = []
    for p in root.findall("project"):
        missing = [a for a in ("name", "path", "revision", "sync") if not p.get(a)]
        if missing:
            sys.exit(f"{path}: {p.get('name')}: missing {', '.join(missing)}")
        projects.append(dict(p.attrib, name=p.get("name").split("/", 1)[1]))
    return root.attrib, projects


def attr(line, name):
    m = re.search(rf'\s{name}="([^"]*)"', line)
    return m.group(1) if m else None


def generate(upstream_xml, conf, projects):
    branch = conf["revision"]
    todo = {p["path"]: p for p in projects}
    out = []
    for line in upstream_xml.splitlines():
        if line.lstrip().startswith("<project "):
            p = todo.pop(attr(line, "path") or attr(line, "name"), None)
            if p:
                for a in ("upstream", "dest-branch"):
                    line = re.sub(rf'\s{a}="[^"]*"', "", line)
                for a, v in (("name", p["name"]), ("remote", OWNER),
                             ("revision", f"refs/heads/{p['revision']}")):
                    line = re.sub(rf'(\s{a}=")[^"]*"', rf"\g<1>{v}\"".replace('\\"', '"'), line, count=1)
        elif '<remote name="grapheneos"' in line:
            out.append(line)
            line = (f'  <remote name="{OWNER}" fetch="https://github.com/{OWNER}/" '
                    f'revision="refs/heads/{branch}"/>')
        elif line.strip() == "</manifest>":
            if todo:
                out.append("")
            for p in sorted(todo.values(), key=lambda x: x["path"]):
                out.append(f'  <project name="{p["name"]}" path="{p["path"]}" remote="{OWNER}" '
                           f'revision="refs/heads/{p["revision"]}"/>')
        out.append(line)
    text = "\n".join(out) + "\n"
    root = ET.fromstring(text)
    have = {p.get("path") or p.get("name") for p in root.findall("project")
            if p.get("remote") == OWNER}
    if have != {p["path"] for p in projects}:
        raise ValueError("generated manifest doesn't match repos.xml")
    return text


if __name__ == "__main__":
    conf, projects = load()
    with open(sys.argv[1]) as f:
        sys.stdout.write(generate(f.read(), conf, projects))
