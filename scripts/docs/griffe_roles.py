"""Griffe extension: render the Sphinx roles of Simulatte's docstrings as cross-references of the API pages.

The docstrings are written with two forms of reStructuredText that Markdown does not have. They name other objects
with roles (``:class:`~simulatte.x.Y```, ``:meth:`assign```), which
mkdocstrings would print as they are written. Once the package is loaded, this extension rewrites each role:
a target that has an entry on an API page becomes a link to it (``[`Y`][simulatte.x.Y]``), any other target its
name in code style. A target has an entry when it is a public name with a docstring under one of the ``:::``
directives of the pages in ``docs/``. They also announce an indented code block with ``::``, which is rendered as one
colon. The extension is named in ``zensical.toml`` and changes nothing outside the built site.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

import griffe

_DIRECTIVE = re.compile(r"^::: +(\S+)", re.MULTILINE)
# A reStructuredText literal block is announced by "::" at the end of a paragraph; Markdown needs only the indent.
_LITERAL = re.compile(r"::(?=\n\s*\n[ \t]+\S)")
_ROLE = re.compile(r":(?:py:)?(?:class|meth|func|attr|mod|data|exc|obj|const):`(~?)([^`<>]+?)(?:\s*<([^`<>]+)>)?`")


def _lookup(scope: griffe.Object | griffe.Alias, dotted: str) -> griffe.Object | griffe.Alias | None:
    """The object `dotted` names from `scope`, or None."""
    found = scope
    for part in dotted.split("."):
        try:
            found = found.members[part] if part in found.members else found.inherited_members[part]
        except (KeyError, AttributeError, griffe.AliasResolutionError, griffe.CyclicAliasError):
            return None
    return found


def _resolve(target: str, obj: griffe.Object, package: griffe.Module) -> griffe.Object | griffe.Alias | None:
    """The object a role's `target` names, looked up from `obj` outwards and then from the package."""
    target = target.rstrip("()")
    if target.startswith(package.name + "."):
        return _lookup(package, target[len(package.name) + 1 :])
    scope: griffe.Object | griffe.Alias | None = obj
    while scope is not None:
        if (found := _lookup(scope, target)) is not None and found is not scope:
            return found
        scope = scope.parent
    return None


def _rendered_roots(package: griffe.Module, docs: Path) -> set[str]:
    """The canonical paths of the objects that the ``:::`` directives of the pages under `docs` render."""
    roots: set[str] = set()
    for page in docs.rglob("*.md"):
        for path in _DIRECTIVE.findall(page.read_text(encoding="utf-8")):
            if path == package.name:
                roots.add(path)
            elif path.startswith(package.name + "."):
                found = _lookup(package, path[len(package.name) + 1 :])
                if found is not None:
                    roots.add(_canonical(found) or path)
    return roots


def _canonical(found: griffe.Object | griffe.Alias) -> str | None:
    try:
        return found.canonical_path
    except (griffe.AliasResolutionError, griffe.CyclicAliasError):
        return None


def _linkable(found: griffe.Object | griffe.Alias, roots: set[str]) -> bool:
    """Whether an API page has an entry for `found`: a public name with a docstring under a rendered object."""
    path = _canonical(found)
    if path is None or not found.docstring:
        return False
    parts = path.split(".")
    under = any(".".join(parts[:n]) in roots for n in range(1, len(parts) + 1))
    # Below its rendered object every name must be public; the object itself is rendered whatever its name.
    root = max((n for n in range(1, len(parts) + 1) if ".".join(parts[:n]) in roots), default=len(parts))
    return under and not any(part.startswith("_") for part in parts[root:])


class RolesExtension(griffe.Extension):
    """Rewrite Sphinx roles into Markdown cross-references after a package is loaded."""

    def __init__(self, docs: str = "docs") -> None:
        self.docs = docs

    def on_package(self, *, pkg: griffe.Module, loader: griffe.GriffeLoader, **kwargs: Any) -> None:
        seen: set[int] = set()
        roots = _rendered_roots(pkg, Path(self.docs))

        def visit(obj: griffe.Object) -> None:
            if id(obj) in seen:
                return
            seen.add(id(obj))
            if obj.docstring and ":" in obj.docstring.value:
                value = _ROLE.sub(lambda match: replace(match, obj), obj.docstring.value)
                obj.docstring.value = _LITERAL.sub(":", value)
            for member in obj.members.values():
                if not member.is_alias:
                    visit(member)  # type: ignore[arg-type]

        def replace(match: re.Match[str], obj: griffe.Object) -> str:
            short, first, explicit = match.groups()
            target = (explicit or first).strip()
            label = first.strip() if explicit else target
            if short and not explicit:
                label = label.rsplit(".", 1)[-1]
            found = _resolve(target, obj, pkg)
            if found is not None and _linkable(found, roots):
                return f"[`{label}`][{found.canonical_path}]"
            return f"`{label}`"

        visit(pkg)
