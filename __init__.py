"""Replace OpenShell credential-placeholder markers in model-bound text.

Why this exists
---------------
Inside an OpenShell sandbox, provider credentials reach the workload as
placeholder handles. The supervisor proxy swaps a handle for the real
credential in *headers* on credentialed endpoints, but it refuses any
request whose *body* contains the contiguous handle prefix
(``credential_placeholder_in_request_body``) when body credential rewriting
is off. Because Hermes replays the whole conversation history on every
turn, one tool result that prints an env value (or a repo file that gets
grepped) permanently poisons the session: every later model request 403s.

This plugin breaks that loop at the harness layer, the workaround
documented upstream in ai-openshell/openshell#5832: rewrite the marker to a
neutral, hyphenated form in tool results *before* they are appended to the
conversation, and in final assistant output before it is stored/delivered.
Env values themselves are never touched, so header auth for ``gh``/``git``
keeps swapping normally.

The needle is built by concatenation so this file never contains the
contiguous prefix — an agent reading this plugin could otherwise re-poison
itself. Keep it that way in docs/comments too (hyphenate there).

Known gap: interim commentary/reasoning text does not pass through
``transform_llm_output``, so a model quoting the bare prefix in hidden
reasoning can still enter history. Closing that last mile needs an outbound
scrub in the request builder or upstream PR ai-openshell/openshell#6516.
Already-poisoned sessions need their stored rows scrubbed once (or a fresh
session); this plugin prevents new poison from being stored.
"""

from __future__ import annotations

import re

NEEDLE = "openshell:" + "resolve:" + "env:"
REPLACEMENT = "openshell-resolve-env:REDACTED"

# Full handle (prefix + key suffix), bare prefix, and the percent-encoded
# form all collapse to the same neutral replacement.
_PATTERNS = (
    re.compile(re.escape(NEEDLE) + r"[A-Za-z0-9_\-]*"),
    re.compile(re.escape(NEEDLE.replace(":", "%3A")) + r"[A-Za-z0-9_\-]*", re.I),
)


def scrub(text):
    """Return ``text`` with placeholder markers replaced, or None if clean.

    Returning None (not the unchanged string) leaves the result untouched,
    so clean turns stay byte-identical.
    """
    if not isinstance(text, str) or not text:
        return None
    out = text
    for pat in _PATTERNS:
        out = pat.sub(REPLACEMENT, out)
    return out if out != text else None


def on_tool_result(tool_name, args=None, result="", **kwargs):
    return scrub(result)


def on_llm_output(response_text="", **kwargs):
    return scrub(response_text)


def register(ctx):
    ctx.register_hook("transform_tool_result", on_tool_result)
    ctx.register_hook("transform_llm_output", on_llm_output)
