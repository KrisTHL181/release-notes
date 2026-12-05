"""Offline tests for the release-notes generator.

Nothing here touches the network, subprocesses, or the real API: the git and
``gh`` helpers are out of scope, and the model is only reached through the pure
functions under test.
"""

import json

import pytest

import release_notes

VALID_BODY = """## What's new in v1.2.3

This release makes the tool easier to use in long pipelines and fixes several rough edges around configuration.

### Highlights

- **Settings survive a crash.** The configuration file is now written through a temporary file and moved into place.
- **Faster startup.** Importing the module no longer loads the optional integrations until they are first used.

### Fixes

- **Clearer errors.** A missing configuration file now reports the path that was looked for.
"""


def _write_product(tmp_path, **overrides):
    """Write a complete product file, applying *overrides*."""
    data = {
        "name": "widget",
        "kind": "command-line tool",
        "description": "A tool for widgets.",
        "example": "`--fast` is now the default.",
    }
    data.update(overrides)
    path = tmp_path / "product.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _commit(subject, body="", sha="a" * 40, pr=None):
    """Build a :class:`release_notes.Commit` directly."""
    return release_notes.Commit(sha=sha, short=sha[:7], subject=subject, body=body, pr=pr)


def _product():
    """Return the product used by the prompt tests."""
    return release_notes.Product(
        name="widget",
        kind="command-line tool",
        description="A tool for widgets.",
        example="`--fast` is now the default.",
    )


# ---------------------------------------------------------------------------
# _load_product
# ---------------------------------------------------------------------------


def test_load_product_valid(tmp_path):
    product = release_notes._load_product(_write_product(tmp_path))
    assert product == _product()


def test_load_product_missing_file(tmp_path):
    with pytest.raises(ValueError, match="cannot read the product file"):
        release_notes._load_product(tmp_path / "absent.json")


def test_load_product_invalid_json(tmp_path):
    path = tmp_path / "product.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid JSON"):
        release_notes._load_product(path)


def test_load_product_not_an_object(tmp_path):
    path = tmp_path / "product.json"
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="expected a JSON object"):
        release_notes._load_product(path)


def test_load_product_missing_field(tmp_path):
    path = _write_product(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["example"]
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="example"):
        release_notes._load_product(path)


def test_load_product_empty_field(tmp_path):
    with pytest.raises(ValueError, match="kind"):
        release_notes._load_product(_write_product(tmp_path, kind="   "))


# ---------------------------------------------------------------------------
# _system_prompt
# ---------------------------------------------------------------------------


def test_system_prompt_includes_all_product_values():
    product = _product()
    prompt = release_notes._system_prompt(product)
    for value in (product.name, product.kind, product.description, product.example):
        assert value in prompt


def test_system_prompt_leaves_no_placeholders():
    prompt = release_notes._system_prompt(_product())
    for placeholder in ("{name}", "{kind}", "{description}", "{example}"):
        assert placeholder not in prompt


# ---------------------------------------------------------------------------
# _group_of
# ---------------------------------------------------------------------------


def test_group_of_conventional_prefixes():
    expected = {
        "feat: add": "Features",
        "fix: correct": "Fixes",
        "docs: explain": "Documentation",
        "perf: speed": "Performance",
        "refactor: split": "Refactoring",
        "test: cover": "Tests",
        "ci: run": "Build and CI",
        "build: bump": "Build and CI",
        "chore: tidy": "Chores",
    }
    for subject, title in expected.items():
        assert release_notes._group_of(subject) == title
    assert release_notes._group_of("feat(api): add endpoint") == "Features"
    assert release_notes._group_of("misc: no idea") == "Other"
    assert release_notes._group_of("a plain subject") == "Other"


# ---------------------------------------------------------------------------
# _strip_fence
# ---------------------------------------------------------------------------


def test_strip_fence():
    assert release_notes._strip_fence("  ## notes\n") == "## notes"
    assert release_notes._strip_fence("```markdown\n## notes\n```") == "## notes"
    assert release_notes._strip_fence("```\n## notes\n```") == "## notes"
    assert release_notes._strip_fence("```\n## notes") == "## notes"


# ---------------------------------------------------------------------------
# _validate
# ---------------------------------------------------------------------------


def test_validate_accepts_a_valid_body():
    assert release_notes._validate(VALID_BODY, "v1.2.3", "stop", []) is None


def test_validate_rejects_truncated_reply():
    reason = release_notes._validate(VALID_BODY, "v1.2.3", "length", [])
    assert reason is not None and "cut off" in reason


def test_validate_rejects_wrong_heading():
    body = VALID_BODY.replace("v1.2.3", "v9.9.9", 1)
    reason = release_notes._validate(body, "v1.2.3", "stop", [])
    assert reason is not None and "does not start" in reason


def test_validate_rejects_missing_section():
    body = "## What's new in v1.2.3\n\n" + "A long sentence that keeps the reply over the length floor. " * 5
    assert "###" not in body
    reason = release_notes._validate(body, "v1.2.3", "stop", [])
    assert reason is not None and "'###' section" in reason


def test_validate_rejects_too_short():
    body = "## What's new in v1.2.3\n\n### Fixes\n\n- Short."
    reason = release_notes._validate(body, "v1.2.3", "stop", [])
    assert reason is not None and "characters long" in reason


def test_validate_rejects_code_fence_and_cjk():
    fence_reason = release_notes._validate(VALID_BODY + "\n```\n", "v1.2.3", "stop", [])
    assert fence_reason is not None and "code fence" in fence_reason
    cjk_reason = release_notes._validate(VALID_BODY + "\n中文\n", "v1.2.3", "stop", [])
    assert cjk_reason is not None and "non-English" in cjk_reason


def test_validate_rejects_echoed_labels():
    reason = release_notes._validate(VALID_BODY + "\nsubject: add a thing\n", "v1.2.3", "stop", [])
    assert reason is not None and "input labels" in reason


def test_validate_rejects_leaked_commit_hash():
    commit = _commit("feat: add thing", sha="deadbeef" + "0" * 32)
    full_reason = release_notes._validate(VALID_BODY + "\nSee deadbeef for details.\n", "v1.2.3", "stop", [commit])
    assert full_reason is not None and "leaks the commit hash" in full_reason
    short_reason = release_notes._validate(VALID_BODY + "\nSee deadbee for details.\n", "v1.2.3", "stop", [commit])
    assert short_reason is not None and "deadbee" in short_reason


# ---------------------------------------------------------------------------
# _build_user_message
# ---------------------------------------------------------------------------


def test_build_user_message_contains_version_previous_tag_and_commits():
    commits = [_commit("feat: add a widget", body="the widget used to be missing")]
    message = release_notes._build_user_message(tag="v1.2.3", prev="v1.0.0", hint="", commits=commits, pulls={})
    assert "VERSION: v1.2.3" in message
    assert "The previous release is v1.0.0" in message
    assert "subject: feat: add a widget" in message
    assert "the widget used to be missing" in message


def test_build_user_message_trims_to_the_limit(monkeypatch, capsys):
    commits = [_commit(f"feat: change {index}", body="detail " * 500) for index in range(61)]
    monkeypatch.setattr(release_notes, "PROMPT_LIMIT", 30_000)
    message = release_notes._build_user_message(tag="v2.0.0", prev="v1.9.0", hint="hint", commits=commits, pulls={})
    assert len(message) <= 30_000
    assert "prompt trimmed" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# _render_list
# ---------------------------------------------------------------------------


def test_render_list_groups_prefixes_and_lists_pr_once():
    commits = [
        _commit("feat: add a widget"),
        _commit("fix: correct a widget"),
        _commit("docs: describe a widget"),
        _commit("add a thing (#7)", sha="b" * 40, pr=7),
    ]
    pulls = {7: {"author": {"login": "octocat"}}}
    body = release_notes._render_list(tag="v1.2.3", prev="v1.0.0", commits=commits, pulls=pulls, slug="owner/repo")
    assert "### Features" in body and "- feat: add a widget" in body
    assert "### Fixes" in body and "- fix: correct a widget" in body
    assert "### Documentation" in body and "- docs: describe a widget" in body
    assert "### Pull requests" in body
    assert body.count("add a thing (#7)") == 1
    assert "— @octocat" in body
    assert "https://github.com/owner/repo/compare/v1.0.0...v1.2.3" in body


def test_render_list_omits_compare_link_for_first_release():
    commits = [_commit("feat: add a widget")]
    body = release_notes._render_list(tag="v0.1.0", prev=None, commits=commits, pulls={}, slug="owner/repo")
    assert "Full Changelog" not in body
