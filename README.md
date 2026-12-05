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
     with:
       api-base: ${{ vars.LLM_API_BASE }}
       api-model: ${{ vars.LLM_MODEL }}
     secrets: inherit
   ```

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

## Environment

The script reads `LLM_API_KEY`, `LLM_API_BASE`, and `LLM_MODEL` from the
environment (the first is a secret, the other two come from repository
variables in the workflow). `GH_TOKEN` is used only to read merged pull request
descriptions. Without `LLM_API_KEY`, or with `--no-llm`, the script writes the
grouped commit list instead of prose.
