"""Versioned prompt files. Each holds a system part and a user part."""

import secrets
from functools import lru_cache
from importlib.resources import files
from string import Template

from app.services.llm.base import Prompt

_SEPARATOR = "\n=== USER ===\n"


@lru_cache
def _load(name: str) -> tuple[Template, Template]:
    text = files(__name__).joinpath(f"{name}.md").read_text(encoding="utf-8")
    system, user = text.replace("\r\n", "\n").split(_SEPARATOR)
    return Template(system.strip()), Template(user.strip())


def render(name: str, **values: str) -> Prompt:
    """Fill a prompt. Values are inserted once, so `$x` inside an article stays as it is.

    `$boundary` is random per call: an article cannot guess it to close its own block.
    """
    system, user = _load(name)
    values["boundary"] = f"untrusted-{secrets.token_hex(6)}"
    return Prompt(system=system.substitute(values), user=user.substitute(values))
