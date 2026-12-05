# release-notes

One shared, stdlib-only implementation of the LLM release-notes generator, plus
the GitHub Actions workflow that creates the GitHub Release. Product repositories
call the workflow instead of keeping their own copy of the script.

## Caller contract

The calling repository's tag-push workflow must:

1. Build the distributions and upload them as an artifact named `dist`:

   ```yaml
   - uses: actions/upload-artifact@v4
     with:
       name: dist
       path: dist/*
       if-no-files-found: error
   ```

2. Add a `release` job that calls this repository's workflow:

   ```yaml
   release:
     needs: publish
     uses: KrisTHL181/release-notes/.github/workflows/release.yml@v1
     secrets:
       LLM_API_KEY: ${{ secrets.LLM_API_KEY }}
   ```

   The model endpoint and name default to DeepSeek's
   (`https://api.deepseek.com/` and `deepseek-flash`). Override them with the
   `api-base` and `api-model` inputs only if you need a different provider.

The caller checks out its own repository with full history; the workflow then
checks out this tooling repository at `ref: v1` into `.release-notes`. The notes
step is allowed to fail, and the release step writes a placeholder body if the
script produced nothing, so a notes failure never fails the release.

## Product file

Each caller supplies `.github/release-notes.json` (overridable with the
`product-file` input). All four fields are required non-empty strings:

```json
{
  "name": "curl",
  "kind": "command-line tool",
  "description": "A tool for transferring data with URLs.",
  "example": "`--retry` now defaults to three attempts"
}
```

- `name` — the product name, shown in backticks in the prompt.
- `kind` — a noun phrase that follows an article, e.g. `command-line tool`.
- `description` — one or more sentences describing what the product does.
- `example` — the example sentence used by writing rule 9 to show the tone.

A missing, malformed, or incomplete product file exits with code 2 before any
model call is made.

## Versioning

Callers pin `@v1` in the `uses:` line, and the workflow checks out `ref: v1`.
Both places must be updated together when cutting a new major version. The
floating `v1` tag can move forward for compatible changes.

## Local preview

Render the prompt without calling the model:

```sh
python release_notes.py --tag v1.2.3 --product ../my-repo/.github/release-notes.json --print-prompt
```

Write the deterministic grouped commit list with no LLM:

```sh
python release_notes.py --tag v1.2.3 --product ../my-repo/.github/release-notes.json --no-llm --output /tmp/notes.md
```

Run from inside the repository whose history you want to summarize, or pass
`--repo`.

## Repository setup

This repository must be public so other repositories can call its reusable
workflow. The `v1` tag must exist; it is the ref both the callers and the
workflow's own checkout use.

## Secrets and variables

The script reads `LLM_API_KEY`, `LLM_API_BASE`, and `LLM_MODEL` from the
environment. `GH_TOKEN` is used only to read merged pull request descriptions.
Without `LLM_API_KEY`, or with `--no-llm`, the script writes the grouped commit
list instead of prose.

`LLM_API_KEY` stays a **repository secret in each caller** and is passed to this
workflow by name. A called workflow cannot read the secrets of the repository
that contains it, and GitHub only supports `secrets: inherit` across
repositories in the same organization or enterprise, so `inherit` is not used
here (these repositories belong to a personal account).

`LLM_API_BASE` and `LLM_MODEL` default to DeepSeek's endpoint and model
(`https://api.deepseek.com/` and `deepseek-flash`), both in the workflow and in
the script's own fallback. A caller can override them with the `api-base` and
`api-model` inputs.

To keep one copy of the key instead of one per repository, either move the
repositories into a GitHub organization and use an organization secret, or have
this workflow fetch the key from an external secret manager authenticated with
OIDC. A sync script that runs `gh secret set LLM_API_KEY -R ...` for every
caller also works and keeps rotation to one command.
