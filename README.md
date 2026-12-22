# hermes-openshell-placeholder-scrub

A [Hermes](https://hermes-agent.nousresearch.com/) plugin that stops an
OpenShell credential-placeholder marker in tool output from permanently
poisoning a sandboxed agent session.

## The problem

Inside an OpenShell sandbox, provider credentials reach the workload as
placeholder handles (`openshell-resolve-env:<KEY>` — hyphenated in this
README on purpose). The egress proxy swaps a handle for the real credential
in request *headers* on credentialed endpoints, but refuses any request
whose *body* contains the contiguous handle prefix
(`403 credential_placeholder_in_request_body`) when body credential
rewriting is off.

Hermes replays the full conversation history on every turn, so one tool
result that prints an env value — or greps a repo file that mentions the
format — puts the marker in history, and **every** later model request
fails the same way. This is the class tracked upstream in
[ai-openshell/openshell#5832](https://github.com/ai-openshell/openshell/issues/5832);
the fix proposed there (forward/redact reserved markers on non-rewriting
endpoints) is [PR #6516](https://github.com/ai-openshell/openshell/pull/6516),
not yet in a release. Instructions to the agent ("never print env values")
don't fix it: agents print env exactly when diagnosing placeholder
problems, and tool output from untrusted repos is attacker-controlled
input to the same path.

## What this plugin does

Two transform hooks, both documented in the
[Hermes Event Hooks](https://hermesagent.com/docs/user-guide/features/hooks#transform_tool_result)
reference:

- `transform_tool_result` — fires after every tool returns, *before* the
  result is appended to the conversation. A returned string replaces the
  result; the plugin returns the scrubbed text only when a marker matched,
  `None` otherwise (clean turns stay byte-identical).
- `transform_llm_output` — replaces final assistant text before delivery
  and storage, so the model quoting the marker format in its reply can't
  store it either.

Markers matched: full handles (prefix + key suffix), the bare prefix, and
the percent-encoded form. Replacement is the neutral
`openshell-resolve-env:REDACTED`. Env values are never touched — this only
rewrites model-bound text, so `gh`/`git` header auth keeps swapping
normally. The needle is built by concatenation in the source so the plugin
file itself never contains the contiguous prefix.

## Install

This repository is public, so install it directly — no manual folder copy
(the plugin is named `hermes-openshell-placeholder-scrub`; the repository
slug is being renamed to match, and GitHub redirects the old slug):

```bash
hermes plugins install NextGenContributions/openshell-placeholder-scrub --enable
```

For a specific profile, prefix with `--profile` (or use that profile's
wrapper):

```bash
hermes --profile <name> plugins install NextGenContributions/openshell-placeholder-scrub --enable
```

Installing this way creates a **tracked git install**: the gateway re-checks
GitHub every 24h (`plugins.auto_update_check_hours`) and applies updates
unattended (`plugins.auto_apply`, on by default) through the same security
scan, loading new code in new sessions. Verify anytime:

```bash
hermes plugins check-updates          # want: class git at the latest SHA
hermes plugins doctor hermes-openshell-placeholder-scrub
```

No configuration is required; there are no settings. To disable, use
`hermes plugins disable hermes-openshell-placeholder-scrub`.

## Sandboxed Hermes (OpenShell fleet shape)

Install into every profile that runs a gateway, then restart the gateway
process so plugin discovery picks it up:

```bash
hermes plugins install NextGenContributions/openshell-placeholder-scrub --enable
hermes --profile hebe plugins install NextGenContributions/openshell-placeholder-scrub --enable
hermes --profile peitho plugins install NextGenContributions/openshell-placeholder-scrub --enable
hermes --profile zeus plugins install NextGenContributions/openshell-placeholder-scrub --enable
```

To survive a fresh sandbox volume, bake the install into the image's
first-boot seeding (e.g. the `hermes-docker` persistent-sync seed) instead
of relying on a hand-installed plugin in the volume.

## Limitations (honest list)

- **Hidden reasoning/commentary** does not pass through
  `transform_llm_output`, so a model quoting the bare prefix in interim
  reasoning can still store it. Closing that last mile needs an outbound
  scrub in Hermes' request builder or upstream PR #6516.
- **Already-poisoned sessions stay poisoned**: rows already stored replay
  on the next request. Scrub the session DB once (replace the contiguous
  prefix in `messages` text columns and admission payloads, recount to
  zero, delete the session's `request_dump_*.json`, restart the gateway
  process) or start a fresh session.
- This plugin does not change OpenShell policy and adds no egress: it runs
  entirely in-process on text Hermes already has.

## Development

```bash
python3 -m unittest discover -s tests -v
python3 scripts/bump_version.py patch --dry-run   # SemVer across plugin.yaml + plugin.json
```

Version bumps follow the same policy as `hermes-response-gate`:
patch = small fixes/docs/CI, minor = small features, major = breaking
changes. The `bump-version` workflow (manual dispatch) bumps, commits, and
tags.
