"""Change-aware PR validation, scripts/ci_changes.py and scripts/check_doc_links.py (#687).

Reduced validation must be granted only on a positive, complete classification, and the
"CI result" gate must never pass a failed, missing, cancelled or skipped required suite.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses resolve annotations through sys.modules
    spec.loader.exec_module(module)
    return module


ci = load("ci_changes")
links = load("check_doc_links")
WORKFLOW = yaml.safe_load((ROOT / ".github" / "workflows" / "ci-cd.yml").read_text())["jobs"]
DOCS_ON = {ci.DOCS}
ALL_ON = {ci.DOCS, ci.FRONTEND, ci.DEPLOY}
FE = "semant_demo_frontend/"


# --- classification of paths -------------------------------------------------------------

@pytest.mark.parametrize("files", [
    ["README.md"],
    ["CONTRIBUTING.md", "AGENTS.md", "docs/DEVELOPMENT.md"],
    ["docs/adr/0005-testing-contract.md", "docs/archive/refactor-2026/README.md"],
    ["deploy/README.md", ".github/pull_request_template.md", ".github/ISSUE_TEMPLATE/ui-change.md"],
])
def test_documentation_only_paths_select_the_docs_mode(files):
    decision = ci.classify_paths(files, DOCS_ON)

    assert (decision.mode, decision.classification) == (ci.DOCS, ci.DOCS)


@pytest.mark.parametrize("path", [
    "semant_demo_backend/README.md",  # pyproject.toml readme: installed with the package
    "data_tools/embedder/README.md",
    "semant_demo_frontend/src/generated/api/docs/Values.md",  # generated client
    "docs/archive/reports-2026/weaviate-audit-2026-10/inventory-2026-10-16b.json",
    "docs/screenshot.png",
    "docs/README.MD",
    ".github/workflows/ci-cd.yml",
    ".github/ISSUE_TEMPLATE/nested/x.md",
    "scripts/ci_changes.py",
    "Makefile",
    "notes/new.md",  # unknown directory
])
def test_any_path_outside_the_allowlist_selects_full_validation(path):
    decision = ci.classify_paths(["docs/DEVELOPMENT.md", path], ALL_ON)

    assert (decision.mode, decision.classification) == (ci.FULL, ci.FULL)
    assert decision.outside == [path]


def test_empty_diff_selects_full_validation():
    assert ci.classify_paths([], DOCS_ON).mode == ci.FULL


def test_documentation_only_change_runs_everything_until_the_mode_is_enabled():
    decision = ci.classify_paths(["docs/DEVELOPMENT.md"], set())

    assert (decision.mode, decision.classification) == (ci.FULL, ci.DOCS)
    assert "observe-only" in decision.reason


# --- the user manual (#875) -------------------------------------------------------------------

@pytest.mark.parametrize("files", [
    ["docs/user/search.md"],
    ["docs/user/README.md", "docs/DEVELOPMENT.md"],
    ["docs/user/getting-started.md", FE + "src/features/help/HelpPage.vue"],
])
def test_manual_changes_select_the_frontend_mode_never_docs(files):
    decision = ci.classify_paths(files, ALL_ON)

    assert (decision.mode, decision.classification) == (ci.FRONTEND, ci.FRONTEND)


def test_a_manual_change_runs_everything_when_only_the_docs_mode_is_enabled():
    decision = ci.classify_paths(["docs/user/search.md"], DOCS_ON)

    assert decision.mode == ci.FULL
    assert decision.classification == ci.FRONTEND


def test_manual_and_deployment_changes_together_select_full_validation():
    decision = ci.classify_paths(["deploy/Dockerfile", "docs/user/search.md"], ALL_ON)

    assert decision.mode == ci.FULL


# --- the frontend mode ----------------------------------------------------------------------

FRONTEND_PATHS = [
    FE + "src/features/search/SearchPage.vue",
    FE + "src/shared/api/client.ts",
    FE + "test/unit/searchPage.spec.ts",
    FE + "test/e2e/search.spec.ts",
    FE + "test/e2e/helpers/login.ts",
    FE + "test/fixtures/longPassage.ts",
    FE + "public/icons/favicon-32x32.png",
    FE + "index.html",
    FE + "README.md",
    "docs/UI_GUIDELINES.md",  # documentation may come with it
]


def test_frontend_only_paths_select_the_frontend_mode():
    decision = ci.classify_paths(FRONTEND_PATHS, ALL_ON)

    assert (decision.mode, decision.classification) == (ci.FRONTEND, ci.FRONTEND)


def test_the_narrowest_enabled_mode_that_fits_is_selected():
    assert ci.classify_paths(["docs/DEVELOPMENT.md"], ALL_ON).mode == ci.DOCS
    decision = ci.classify_paths(["docs/DEVELOPMENT.md"], {ci.FRONTEND})
    assert (decision.mode, decision.classification) == (ci.FRONTEND, ci.DOCS)


def test_frontend_only_change_runs_everything_until_the_mode_is_enabled():
    decision = ci.classify_paths(FRONTEND_PATHS, DOCS_ON)

    assert (decision.mode, decision.classification) == (ci.FULL, ci.FRONTEND)
    assert "observe-only" in decision.reason


@pytest.mark.parametrize("path", [
    FE + "package.json",
    FE + "package-lock.json",
    FE + ".nvmrc",
    FE + ".npmrc",
    FE + "openapitools.json",
    FE + "quasar.config.js",
    FE + "playwright.config.ts",
    FE + "vitest.config.ts",
    FE + "tsconfig.json",
    FE + "typecheck-baseline.json",
    FE + ".eslintrc.js",
    FE + "scripts/api-client.sh",
    FE + "src/generated/api/apis/DefaultApi.ts",
    FE + "src/features/documents/originalSource.ts",
    FE + "src/features/documents/upload/textUpload.ts",
    FE + "src/features/search/queryMatches.ts",
    FE + "test/e2e/shard_durations.json",
    FE + "new-config.json",
    "semant_demo_backend/semant_demo/main.py",
    "semant_demo_backend/tests/fixtures/text_offsets.json",  # read by a frontend unit test
    "scripts/browser_shards.py",
    "Makefile",
])
def test_shared_or_backend_paths_with_frontend_changes_select_full_validation(path):
    decision = ci.classify_paths([FE + "src/App.vue", path], ALL_ON)

    assert (decision.mode, decision.classification) == (ci.FULL, ci.FULL)
    assert decision.outside == [path]


def test_deleting_a_browser_spec_selects_full_validation():
    spec = FE + "test/e2e/search.spec.ts"

    assert ci.classify_paths([spec], ALL_ON, deleted=frozenset({spec})).mode == ci.FULL
    unit = FE + "test/unit/old.spec.ts"
    assert ci.classify_paths([unit], ALL_ON, deleted=frozenset({unit})).mode == ci.FRONTEND
    assert ci.classify_paths([spec], ALL_ON).mode == ci.FRONTEND


def test_frontend_paths_named_in_backend_code_force_full_validation():
    """A backend test reading a frontend file must not be omitted when that file changes."""
    import re
    named = set()
    for source in (ROOT / "semant_demo_backend").rglob("*.py"):
        if source.name == "test_ci_changes.py":
            continue
        named |= set(re.findall(r"semant_demo_frontend/[\w./-]*\w", source.read_text(encoding="utf-8")))
    assert FE + "src/features/documents/originalSource.ts" in named
    for path in named:
        assert not ci.MODES[ci.FRONTEND].fits(path), path


# --- the deploy mode ------------------------------------------------------------------------

DEPLOY_PATHS = [
    "deploy/Dockerfile",
    "deploy/docker-compose.app-test.yml",
    "deploy/.env.test.example",
    "semant_demo_backend/tests/test_deploy_mcp_rate_limit.py",
    "docs/DEPLOYMENT.md",
]


def test_deployment_only_paths_select_the_deploy_mode():
    decision = ci.classify_paths(DEPLOY_PATHS, ALL_ON)

    assert (decision.mode, decision.classification) == (ci.DEPLOY, ci.DEPLOY)


def test_deployment_only_change_runs_everything_until_the_mode_is_enabled():
    decision = ci.classify_paths(DEPLOY_PATHS, {ci.DOCS, ci.FRONTEND})

    assert (decision.mode, decision.classification) == (ci.FULL, ci.DEPLOY)


@pytest.mark.parametrize("path", [
    ".github/workflows/ci-cd.yml",
    "deploy/docker-compose.app.yaml",  # production-only, not previewed
    "deploy/docker-compose.database.yml",
    "deploy/docker-compose.topicer.yml",
    "deploy/update.sh",
    "deploy/.env.example",
    "deploy/test_sqlite_backup.sh",
    "scripts/python-locks.sh",
    "scripts/with-test-weaviate.sh",
    "semant_demo_backend/requirements-runtime.lock",
    "semant_demo_backend/pyproject.toml",
    "semant_demo_backend/tests/conftest.py",
    "semant_demo_backend/tests/test_dependency_locks.py",
    "semant_demo_backend/tests/integration/test_deploy_x.py",
    "semant_demo_backend/semant_demo/config.py",
    "data_tools/embedder/config.qwen.yaml",
])
def test_shared_paths_with_deployment_changes_select_full_validation(path):
    # Start with an allowed preview-tested file; the added path must force full CI.
    decision = ci.classify_paths(["deploy/Dockerfile", path], ALL_ON)

    assert (decision.mode, decision.classification) == (ci.FULL, ci.FULL)
    assert decision.outside == [path]


def test_deleting_a_deployment_contract_test_selects_full_validation():
    path = "semant_demo_backend/tests/test_deploy_image.py"
    assert ci.classify_paths([path], ALL_ON, deleted=frozenset({path})).mode == ci.FULL


def test_deployment_and_frontend_changes_together_select_full_validation():
    decision = ci.classify_paths(["deploy/Dockerfile", FE + "src/App.vue"], ALL_ON)

    assert decision.mode == ci.FULL
    assert decision.outside == []
    assert "several components" in decision.reason


def test_suites_the_deploy_mode_omits_do_not_read_deploy_files():
    """The frontend, integration and browser suites never read a deploy/ file that a
    deployment-only PR may change. Other deploy/ files (production-only scripts such as
    weaviate_backup.py, #469) force full CI, so these suites run whenever they change."""
    import re
    deploy = ci.MODES[ci.DEPLOY]
    sources = [*(ROOT / FE / "src").rglob("*.[tj]s"), *(ROOT / FE / "src").rglob("*.vue"),
               *(ROOT / FE / "test").rglob("*.ts"), *(ROOT / FE).glob("*.[tj]s"),
               *(ROOT / "semant_demo_backend" / "tests" / "integration").rglob("*.py"),
               ROOT / "semant_demo_backend" / "tests" / "e2e_server.py",
               ROOT / "scripts" / "with-test-weaviate.sh", ROOT / "scripts" / "integration_shards.py",
               ROOT / "scripts" / "browser_shards.py"]
    sources = [path for path in sources if "generated" not in path.parts]
    assert len(sources) > 100
    for source in sources:
        text = source.read_text(encoding="utf-8")
        assert not re.search(r"[\"']deploy[\"']", text), source
        for path in re.findall(r"\bdeploy/[\w./*-]*", text):
            path = path.rstrip(".")
            assert path != "deploy/" and not deploy.fits(path) and "*" not in path, (source, path)
    assert deploy.fits("deploy/Dockerfile") and not deploy.fits("deploy/weaviate_backup.py")


def test_summary_lists_omitted_suites_and_the_paths():
    summary = ci.classify_paths(["docs/DEVELOPMENT.md"], DOCS_ON).summary()

    assert "| Integration tests | intentionally omitted |" in summary
    assert "| Documentation checks | required |" in summary
    assert "| PR preview | intentionally omitted |" in summary
    assert "`docs/DEVELOPMENT.md`" in summary


# --- the PR diff from the merge commit ----------------------------------------------------

def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def merge_repo(tmp_path, monkeypatch):
    """A base branch that moved on, and a PR merged into it like GitHub's merge commit."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "ci@example.invalid")
    git(repo, "config", "user.name", "CI")
    git(repo, "config", "commit.gpgsign", "false")
    (repo / "docs").mkdir()
    (repo / "docs" / "A.md").write_text("a\n")
    (repo / "app.py").write_text("x = 1\n")
    (repo / "old.md").write_text("old\n" * 20)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "base")
    git(repo, "checkout", "-qb", "pr")
    git(repo, "mv", "old.md", "src_renamed.md")  # rename out of the allowlisted root
    (repo / "docs" / "A.md").write_text("changed\n")
    git(repo, "commit", "-qam", "pr")
    head = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "main")
    (repo / "app.py").write_text("x = 2\n")  # the base moved on: not the PR's change
    git(repo, "commit", "-qam", "base moved")
    git(repo, "merge", "-q", "--no-ff", "-m", "merge", "pr")
    monkeypatch.chdir(repo)
    return repo, head


def test_diff_lists_both_sides_of_a_rename_and_only_the_prs_changes(merge_repo):
    _, head = merge_repo

    assert ci.changed_files(head) == {"docs/A.md": "M", "old.md": "D", "src_renamed.md": "A"}


def test_diff_refuses_a_merge_whose_second_parent_is_not_the_pr_head(merge_repo):
    with pytest.raises(ValueError, match="not the PR head"):
        ci.changed_files("0" * 40)


def test_diff_refuses_a_non_merge_checkout(merge_repo):
    repo, head = merge_repo
    git(repo, "checkout", "-q", "HEAD^1")

    with pytest.raises(ValueError, match="1 parent"):
        ci.changed_files(head)


# --- the classify command -----------------------------------------------------------------

def args(**overrides):
    values = {"event": "pull_request", "repo": "o/r", "pr": 7, "head_sha": "abc"}
    values.update(overrides)
    return type("Args", (), values)()


@pytest.fixture
def docs_pr(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setenv(ci.SELECTION_VARIABLE, "docs")
    monkeypatch.setattr(ci, "pr_labels", lambda repo, pr, token: [])
    monkeypatch.setattr(ci, "changed_files", lambda head: {"docs/DEVELOPMENT.md": "M"})


def test_classify_selects_docs_for_a_documentation_only_pr(docs_pr):
    assert ci.classify(args()).mode == ci.DOCS


@pytest.mark.parametrize("event", ["push", "workflow_dispatch"])
def test_non_pr_events_always_run_everything(docs_pr, event):
    assert ci.classify(args(event=event)).mode == ci.FULL


def test_the_force_full_label_runs_everything(docs_pr, monkeypatch):
    monkeypatch.setattr(ci, "pr_labels", lambda repo, pr, token: ["documentation", ci.FORCE_FULL_LABEL])

    assert ci.classify(args()).mode == ci.FULL


def test_unreadable_labels_run_everything(docs_pr, monkeypatch):
    def fail(repo, pr, token):
        raise OSError("network down")
    monkeypatch.setattr(ci, "pr_labels", fail)

    assert ci.classify(args()).mode == ci.FULL


def test_an_undeterminable_diff_runs_everything(docs_pr, monkeypatch):
    def fail(head):
        raise ValueError("not a merge")
    monkeypatch.setattr(ci, "changed_files", fail)

    assert ci.classify(args()).mode == ci.FULL


@pytest.mark.parametrize("value", ["", "Docs", "doc", "full"])
def test_the_mode_runs_only_when_enabled(docs_pr, monkeypatch, value):
    monkeypatch.setenv(ci.SELECTION_VARIABLE, value)

    assert ci.classify(args()).mode == ci.FULL


def test_classify_reads_deletions_from_the_diff(docs_pr, monkeypatch):
    monkeypatch.setenv(ci.SELECTION_VARIABLE, "docs, frontend")
    spec = FE + "test/e2e/search.spec.ts"
    monkeypatch.setattr(ci, "changed_files", lambda head: {spec: "M"})
    assert ci.classify(args()).mode == ci.FRONTEND

    monkeypatch.setattr(ci, "changed_files", lambda head: {spec: "D"})
    assert ci.classify(args()).mode == ci.FULL


def test_classify_writes_full_on_an_unexpected_error(docs_pr, monkeypatch, tmp_path):
    def crash(arguments):
        raise RuntimeError("bug")
    monkeypatch.setattr(ci, "classify", crash)
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)

    assert ci.main(["classify", "--event", "pull_request"]) == 0
    assert output.read_text() == "mode=full\n"


# --- the gate -----------------------------------------------------------------------------

def needs(default="success", **results):
    data = {"classify": {"result": "success", "outputs": {}}}
    for job in ci.SUITES:
        data[job] = {"result": results.get(job.replace("-", "_"), default), "outputs": {}}
    data[ci.PREVIEW_JOB] = {"result": results.get("deploy_test_pr", "skipped"), "outputs": {}}
    return data


DOCS_SKIPPED = {job.replace("-", "_"): "skipped" for job in ci.SUITES if job != "docs-check"}
FRONTEND_SKIPPED = {job.replace("-", "_"): "skipped" for job in ci.SUITES
                    if job not in ci.MODES[ci.FRONTEND].required}


def test_gate_passes_full_validation_when_everything_succeeded():
    ok, report = ci.gate(ci.FULL, "success", needs())

    assert ok, report


def test_gate_passes_docs_mode_with_omitted_suites_recorded_as_not_tested():
    ok, report = ci.gate(ci.DOCS, "success", needs(**DOCS_SKIPPED))

    assert ok, report
    assert "| Integration tests | intentionally omitted | skipped, not tested | ok |" in report


@pytest.mark.parametrize("result", ["failure", "cancelled", "skipped", "missing"])
@pytest.mark.parametrize("job", list(ci.SUITES))
def test_gate_fails_any_required_suite_that_did_not_succeed(job, result):
    ok, _ = ci.gate(ci.FULL, "success", needs(**{job.replace("-", "_"): result}))

    assert not ok


def test_gate_passes_frontend_mode_with_backend_suites_omitted():
    ok, report = ci.gate(ci.FRONTEND, "success", needs(**FRONTEND_SKIPPED))

    assert ok, report
    assert set(FRONTEND_SKIPPED) == {"test_backend", "test_integration", "python_locks", "api_client_drift"}
    assert "| Backend tests | intentionally omitted | skipped, not tested | ok |" in report
    assert "| Browser smoke tests | required | success | ok |" in report


@pytest.mark.parametrize("result", ["failure", "cancelled", "skipped"])
@pytest.mark.parametrize("job", ["docs_check", "test_frontend", "test_browser"])
def test_gate_fails_frontend_mode_when_a_required_suite_did_not_succeed(job, result):
    ok, _ = ci.gate(ci.FRONTEND, "success", needs(**{**FRONTEND_SKIPPED, job: result}))

    assert not ok


def test_gate_passes_deploy_mode_with_app_suites_omitted():
    omitted = {job.replace("-", "_"): "skipped" for job in ci.SUITES if job not in ci.MODES[ci.DEPLOY].required}
    ok, report = ci.gate(ci.DEPLOY, "success", needs(**omitted, deploy_test_pr="success"))

    assert ok, report
    assert set(omitted) == {"test_frontend", "test_integration", "test_browser", "python_locks"}
    assert "| Backend tests | required | success | ok |" in report
    assert "| PR preview deployment | required | success | ok |" in report


@pytest.mark.parametrize("job", ["docs_check", "test_backend", "api_client_drift"])
def test_gate_fails_deploy_mode_when_a_required_suite_was_skipped(job):
    omitted = {j.replace("-", "_"): "skipped" for j in ci.SUITES if j not in ci.MODES[ci.DEPLOY].required}

    assert not ci.gate(ci.DEPLOY, "success", needs(**{**omitted, job: "skipped", "deploy_test_pr": "success"}))[0]


@pytest.mark.parametrize("result", ["failure", "cancelled", "skipped", "missing"])
def test_deploy_mode_requires_successful_preview(result):
    omitted = {j.replace("-", "_"): "skipped" for j in ci.SUITES if j not in ci.MODES[ci.DEPLOY].required}
    ok, report = ci.gate(ci.DEPLOY, "success", needs(**{**omitted, "deploy_test_pr": result}))
    assert not ok
    assert "PR preview deployment (required)" in report


@pytest.mark.parametrize("mode", [ci.FULL, ci.DOCS, ci.FRONTEND])
def test_other_modes_keep_preview_failures_non_blocking(mode):
    omitted = {j.replace("-", "_"): "skipped" for j in ci.SUITES if j not in ci.MODES[mode].required}
    ok, report = ci.gate(mode, "success", needs(**{**omitted, "deploy_test_pr": "failure"}))
    assert ok, report
    assert "| PR preview deployment | not required | failure | n/a |" in report


@pytest.mark.parametrize("result", ["failure", "cancelled", "skipped"])
def test_gate_fails_docs_mode_when_the_documentation_check_did_not_succeed(result):
    ok, _ = ci.gate(ci.DOCS, "success", needs(**DOCS_SKIPPED, docs_check=result))

    assert not ok


@pytest.mark.parametrize("result", ["failure", "cancelled"])
def test_gate_fails_an_omitted_suite_that_ran_and_did_not_succeed(result):
    ok, _ = ci.gate(ci.DOCS, "success", needs(**{**DOCS_SKIPPED, "test_backend": result}))

    assert not ok


@pytest.mark.parametrize("result", ["failure", "cancelled", "skipped", ""])
def test_gate_fails_when_classification_did_not_succeed(result):
    ok, _ = ci.gate(ci.FULL, result, needs())

    assert not ok


@pytest.mark.parametrize("mode", ["", "front", "DOCS", "Frontend"])
def test_gate_fails_an_unknown_mode_even_when_everything_passed(mode):
    ok, _ = ci.gate(mode, "success", needs())

    assert not ok


def test_gate_fails_when_its_needs_do_not_match_the_registry():
    data = needs()
    data["new-suite"] = {"result": "success"}

    assert not ci.gate(ci.FULL, "success", data)[0]
    del data["new-suite"], data["test-browser"]
    assert not ci.gate(ci.FULL, "success", data)[0]


def test_gate_command_rejects_malformed_needs(monkeypatch):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)

    assert ci.main(["gate", "--mode", "full", "--classify-result", "success", "--needs-json", "[]"]) == 1
    assert ci.main(["gate", "--mode", "full", "--classify-result", "success", "--needs-json", "{"]) == 1
    assert ci.main(["gate", "--mode", "full", "--classify-result", "success",
                    "--needs-json", json.dumps(needs())]) == 0


# --- the workflow matches the registry ----------------------------------------------------

def selection_condition(mode):
    return f"needs.classify.outputs.mode != '{mode}'"


def test_gate_job_needs_exactly_the_registered_suites():
    assert set(WORKFLOW["ci-result"]["needs"]) == {"classify", ci.PREVIEW_JOB, *ci.SUITES}
    assert "always()" in WORKFLOW["ci-result"]["if"]


def test_registered_suites_are_the_workflow_check_names():
    assert {job: WORKFLOW[job]["name"] for job in ci.SUITES} == ci.SUITES


def runs_unless_omitted(job, mode):
    """Whether ``job`` skips in ``mode`` only via the exact classify output."""
    spec = WORKFLOW[job]
    if selection_condition(mode) in spec.get("if", ""):
        return True
    upstream = spec.get("needs", [])
    return bool(upstream) and all(runs_unless_omitted(n, mode) for n in upstream if n in WORKFLOW)


@pytest.mark.parametrize("mode", [m for m in ci.MODES.values() if m.name != ci.FULL], ids=lambda m: m.name)
def test_omitted_jobs_skip_only_on_the_exact_mode_output(mode):
    for job in set(ci.SUITES) - mode.required:
        assert runs_unless_omitted(job, mode.name), job
    for job in mode.required:
        assert selection_condition(mode.name) not in WORKFLOW[job].get("if", ""), job


def test_jobs_conditioned_on_the_classification_need_it_and_tolerate_its_failure():
    for job, spec in WORKFLOW.items():
        condition = spec.get("if", "")
        if "needs.classify" in condition:
            assert "classify" in spec["needs"], job
            # Without !cancelled()/always(), a failed classification would skip the job.
            assert "!cancelled()" in condition or "always()" in condition, job


# What the preview and the deployments wait for is in test_deploy_gating.py.


# --- documentation links ------------------------------------------------------------------

def test_link_check_reports_broken_relative_links_only(tmp_path, monkeypatch):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "A.md").write_text("# A\n\n## Section\n")
    (tmp_path / "x.md").write_text(
        "[ok](docs/A.md#section) [ok](/docs/A.md) [web](https://example.com/missing.md) [anchor](#top)\n"
        "[bad](docs/Missing.md) ![img](./shot.png) `[code](nope.md)`\n"
        "```\n[fenced](nope.md)\n```\n"
        "[ref]: docs/Gone.md\n")
    monkeypatch.setattr(links, "ROOT", tmp_path)

    assert links.broken_links("x.md") == ["docs/Missing.md", "./shot.png", "docs/Gone.md"]


def _linking(tmp_path, monkeypatch, target_text: str, links_text: str) -> list[str]:
    (tmp_path / "T.md").write_text(target_text, encoding="utf-8")
    (tmp_path / "x.md").write_text(links_text, encoding="utf-8")
    monkeypatch.setattr(links, "ROOT", tmp_path)
    links.anchors.cache_clear()
    return links.broken_links("x.md")


def test_link_check_derives_the_heading_ids_help_derives(tmp_path, monkeypatch):
    """The user manual's supported headings (#875) get the same ids here as in Help, whose
    unit test (helpManual.spec.ts) reads the same fixture."""
    cases = json.loads((ROOT / "semant_demo_backend/tests/fixtures/heading_ids.json").read_text(encoding="utf-8"))["headings"]
    target = "\n\nText.\n\n".join(heading for heading, _ in cases)
    expected = [heading_id for _, heading_id in cases]

    assert _linking(tmp_path, monkeypatch, target, " ".join(f"[x](T.md#{heading_id})" for heading_id in expected)) == []
    assert links.anchors(tmp_path / "T.md") == frozenset(expected)


def test_link_check_reports_a_missing_heading_in_another_file_and_in_the_same_file(tmp_path, monkeypatch):
    broken = _linking(tmp_path, monkeypatch, "# Title\n\n## Data\n",
                      "## Here\n[ok](T.md#data) [ok](#here) [gone](T.md#old-name) [gone](#nowhere)\n")
    assert broken == ["T.md#old-name", "#nowhere"]


def test_link_check_uses_github_heading_ids(tmp_path, monkeypatch):
    target = ("## `ai_suggestion_run` — persistent run history (#801)\n"
              "### Search chat: results, evidence, context and citations\n"
              "## Dokumenty a čtení\n"
              "## The [Weaviate](https://weaviate.io) *store* and **SQL**\n"
              "## Trailing hashes ##\n")
    broken = _linking(tmp_path, monkeypatch, target,
                      "[a](T.md#ai_suggestion_run--persistent-run-history-801) "
                      "[b](T.md#search-chat-results-evidence-context-and-citations) "
                      "[c](T.md#dokumenty-a-%C4%8Dten%C3%AD) [c2](T.md#dokumenty-a-čtení) "
                      "[d](T.md#the-weaviate-store-and-sql) [e](T.md#trailing-hashes) "
                      "[case](T.md#Trailing-Hashes)\n")
    assert broken == []


def test_link_check_numbers_repeated_headings(tmp_path, monkeypatch):
    broken = _linking(tmp_path, monkeypatch, "## Notes\n## Notes\n## Notes\n",
                      "[a](T.md#notes) [b](T.md#notes-1) [c](T.md#notes-2) [d](T.md#notes-3)\n")
    assert broken == ["T.md#notes-3"]


def test_link_check_accepts_explicit_anchors_and_reference_definitions(tmp_path, monkeypatch):
    target = '<a id="legacy-name"></a>\n## New name\n<span name="other"></span>\n'
    broken = _linking(tmp_path, monkeypatch, target,
                      "[a](T.md#legacy-name) [b](T.md#other) [c][ref] [d][bad]\n\n"
                      "[ref]: T.md#new-name\n[bad]: T.md#missing\n")
    assert broken == ["T.md#missing"]


def test_link_check_ignores_headings_in_code_and_unchecked_fragments(tmp_path, monkeypatch):
    (tmp_path / "run.py").write_text("print()\n")
    target = "---\ntitle: x\n---\n```\n## Not a heading\n```\n## Real\n"
    broken = _linking(tmp_path, monkeypatch, target,
                      "[a](T.md#not-a-heading) [b](T.md#real) [c](run.py#L1) [d](#top) "
                      "[e](T.md#) `[f](T.md#code-span)`\n```\n[g](T.md#fenced)\n```\n")
    assert broken == ["T.md#not-a-heading"]


def test_link_check_numbers_repeated_headings_past_literal_suffixes(tmp_path, monkeypatch):
    # GitHub: notes, notes-1 (the literal heading), then notes-2 for the second "Notes".
    broken = _linking(tmp_path, monkeypatch, "## Notes\n## Notes-1\n## Notes\n",
                      "[a](T.md#notes) [b](T.md#notes-1) [c](T.md#notes-2) [d](T.md#notes-3)\n")
    assert broken == ["T.md#notes-3"]


def test_link_check_finds_no_anchors_or_links_in_code_examples(tmp_path, monkeypatch):
    target = ('Use `<a id="example"></a>` for an anchor.\n'
              '   ```html\n<a id="indented"></a>\n## Indented fence\n   ```\n'
              '````md\n```\n## Inside longer fence\n<a name="longer"></a>\n````\n'
              '## After `code` fences\n')
    broken = _linking(tmp_path, monkeypatch, target,
                      "[a](T.md#example) [b](T.md#indented) [c](T.md#indented-fence) "
                      "[d](T.md#inside-longer-fence) [e](T.md#longer) [ok](T.md#after-code-fences)\n"
                      "  ~~~\n[x](T.md#in-example)\n~~~~\n"
                      "````\n```\n[y](T.md#in-longer-example)\n````\n")
    assert broken == ["T.md#example", "T.md#indented", "T.md#indented-fence",
                      "T.md#inside-longer-fence", "T.md#longer"]


def test_link_check_reads_angle_bracket_reference_destinations(tmp_path, monkeypatch):
    broken = _linking(tmp_path, monkeypatch, "## Section\n",
                      "[a][ok] [b][bad] [c](<T.md#section>)\n\n"
                      "[ok]: <T.md#section>\n[bad]: <T.md#missing>\n[gone]: <Gone.md>\n")
    assert broken == ["T.md#missing", "Gone.md"]


def test_link_check_skips_unstaged_deletions_but_reports_links_to_them(tmp_path, monkeypatch, capsys):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "keep.md").write_text("[gone](removed.md#x) [ok](#keep)\n# Keep\n")
    (tmp_path / "removed.md").write_text("# X\n")
    subprocess.run(["git", "add", "keep.md", "removed.md"], cwd=tmp_path, check=True)
    (tmp_path / "removed.md").unlink()
    monkeypatch.setattr(links, "ROOT", tmp_path)
    links.anchors.cache_clear()

    assert links.main([]) == 1
    out = capsys.readouterr().out
    assert "keep.md: broken link removed.md#x" in out
    assert "Checked relative links in 1 Markdown files: 1 broken." in out
    assert links.main([str(tmp_path / "removed.md")]) == 1
    assert "removed.md: file not found" in capsys.readouterr().out


def test_link_check_can_check_new_and_selected_files(tmp_path, monkeypatch, capsys):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "tracked.md").write_text("[ok](#tracked)\n# Tracked\n")
    (tmp_path / "new.md").write_text("[bad](tracked.md#missing)\n")
    (tmp_path / "ignored.md").write_text("[bad](nowhere.md)\n")
    (tmp_path / ".gitignore").write_text("ignored.md\n")
    subprocess.run(["git", "add", "tracked.md"], cwd=tmp_path, check=True)
    monkeypatch.setattr(links, "ROOT", tmp_path)
    links.anchors.cache_clear()

    assert links.main([]) == 0
    assert links.main(["--untracked"]) == 1
    assert "new.md: broken link tracked.md#missing" in capsys.readouterr().out
    assert links.main([str(tmp_path / "tracked.md")]) == 0
    assert links.main([str(tmp_path / "new.md")]) == 1

# The repository's own links are checked by `make check-docs` and the docs-check CI job,
# which runs in every mode the backend suite runs in.
