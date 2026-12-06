"""Checks that every platform class, method and field the shrunk app references exists in an API 8 android.jar.

BouncyCastle targets Java 5, but Android 2.2's library is not a full Java 5/6 one: a call to a method it lacks
would only fail on the device, at run time. This catches that at build time.

    python3 check_api.py shrunk.jar android.jar
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import zipfile

REF = re.compile(r"=\s+(Methodref|InterfaceMethodref|Fieldref|Class)\s+\S+\s+//\s+(.+)$")


def javap(classpath: str, classes: list[str], *flags: str) -> str:
    out = []
    for i in range(0, len(classes), 200):
        r = subprocess.run(["javap", *flags, "-cp", classpath, *classes[i:i + 200]], capture_output=True, text=True)
        out.append(r.stdout)
        out.append(r.stderr)
    return "\n".join(out)


def strip_generics(s: str) -> str:
    prev = None
    while prev != s:
        prev, s = s, re.sub(r"<[^<>]*>", "", s)
    return s


class Platform:
    """Members of the classes in android.jar, loaded on demand with javap."""

    def __init__(self, jar: str):
        self.jar = jar
        self.names = {n[:-6] for n in zipfile.ZipFile(jar).namelist() if n.endswith(".class")}
        self.members: dict[str, set[tuple[str, str]]] = {}
        self.supers: dict[str, list[str]] = {}

    def load(self, classes: set[str]) -> None:
        todo = sorted(c for c in classes if c not in self.members and c in self.names)
        while todo:
            # jar: URLs, not class names: javap would resolve java.* from the running JDK instead of android.jar
            url = "jar:file://" + os.path.abspath(self.jar) + "!/"
            text = javap(self.jar, [url + c + ".class" for c in todo], "-p", "-s")
            self._parse(text)
            todo = sorted({s for c in todo for s in self.supers.get(c, []) if s not in self.members and s in self.names})

    def _parse(self, text: str) -> None:
        current = None
        last_name = None
        for line in text.splitlines():
            if not line.startswith(" ") and ("class " in line or "interface " in line) and line.rstrip().endswith("{"):
                header = strip_generics(line)
                m = re.search(r"(?:class|interface)\s+(\S+)", header)
                current = m.group(1).replace(".", "/")
                supers: list[str] = []
                ext = re.search(r"\bextends\s+(.+?)(?:\s+implements\s+|\s*\{)", header)
                if ext:
                    supers += [s.strip() for s in ext.group(1).split(",")]
                imp = re.search(r"\bimplements\s+(.+?)\s*\{", header)
                if imp:
                    supers += [s.strip() for s in imp.group(1).split(",")]
                if "interface " not in header.split("{")[0] and not supers and current != "java/lang/Object":
                    supers = ["java.lang.Object"]
                if "interface " in header.split("{")[0]:
                    supers.append("java.lang.Object")
                self.supers[current] = [s.replace(".", "/") for s in supers if s]
                self.members[current] = set()
                continue
            stripped = line.strip()
            if current is None or not stripped:
                continue
            if stripped.startswith("descriptor:"):
                if last_name:
                    self.members[current].add((last_name, stripped.split(":", 1)[1].strip()))
                last_name = None
                continue
            decl = strip_generics(stripped.split(" throws ")[0])
            if "(" in decl:
                name = decl.split("(")[0].split()[-1]
                last_name = "<init>" if name.replace(".", "/") == current else name
            elif decl.startswith("static {}"):
                last_name = "<clinit>"
            elif decl.endswith(";"):
                last_name = decl.rstrip(";").split("=")[0].split()[-1]
            else:
                last_name = None

    def has(self, owner: str, name: str, desc: str, field: bool) -> bool:
        seen = set()
        stack = [owner]
        while stack:
            c = stack.pop()
            if c in seen or c not in self.members:
                continue
            seen.add(c)
            if (name, desc) in self.members[c]:
                return True
            if name in ("<init>", "<clinit>"):
                return False  # constructors are not inherited
            stack.extend(self.supers.get(c, []))
        return False


def main(shrunk: str, android_jar: str) -> int:
    own = {n[:-6] for n in zipfile.ZipFile(shrunk).namelist() if n.endswith(".class")}
    text = javap(shrunk, sorted(c.replace("/", ".") for c in own), "-v", "-p")
    refs: set[tuple[str, str, str, str]] = set()
    for line in text.splitlines():
        m = REF.search(line)
        if not m:
            continue
        kind, target = m.groups()
        if kind == "Class":
            cls = target.strip('"')
            if cls.startswith("["):
                cls = cls.lstrip("[")
                if not (cls.startswith("L") and cls.endswith(";")):
                    continue
                cls = cls[1:-1]
            if cls not in own:
                refs.add(("Class", cls, "", ""))
            continue
        owner_member, desc = target.rsplit(":", 1)
        owner, name = owner_member.rsplit(".", 1) if "." in owner_member else ("", owner_member)
        owner = owner.strip('"')
        if owner.startswith("[") or owner in own or not owner:
            continue
        refs.add((kind, owner, name.strip('"'), desc))

    platform = Platform(android_jar)
    platform.load({r[1] for r in refs})
    missing = []
    for kind, owner, name, desc in sorted(refs):
        if owner not in platform.names:
            missing.append(f"class   {owner}" + ("" if kind == "Class" else f" (for {name}{desc})"))
        elif kind != "Class" and not platform.has(owner, name, desc, kind == "Fieldref"):
            missing.append(f"{'field ' if kind == 'Fieldref' else 'method'}  {owner}.{name}{desc}")
    missing = sorted(set(missing))
    print(f"check_api: {len(own)} classes, {len(refs)} platform references, {len(missing)} missing in API 8")
    for m in missing:
        print("  MISSING " + m)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
