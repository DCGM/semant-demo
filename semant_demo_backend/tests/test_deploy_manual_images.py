"""Every deployment packages the manual's screenshots of the commit it builds (#877).

CI captures them once per run (job manual-images) for the commit the run deploys: the PR head
for previews, not the merge commit the pull_request checks test, and the pushed commit for
test-main and production. Each deployment replaces its build context's bundle with that run's,
and the image build refuses a bundle that is incomplete, changed or of another commit, before
and after packaging it. What the bundle must hold is tested by the frontend unit tests
(manualImages.spec.ts).
"""
import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
JOBS = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "ci-cd.yml").read_text())["jobs"]
DOCKERFILE = (REPO_ROOT / "deploy" / "Dockerfile").read_text()
DEPLOY_JOBS = ["deploy-production", "deploy-test-main", "deploy-test-pr"]


def _step_names(job):
    return [step.get("name") for step in JOBS[job]["steps"]]


def _step(job, name):
    return next(step for step in JOBS[job]["steps"] if step.get("name") == name)


def test_the_capture_is_of_the_commit_the_deployments_build():
    job = JOBS["manual-images"]
    commit = job["env"]["DEPLOY_COMMIT"]
    assert commit == "${{ github.event.pull_request.head.sha || github.sha }}"
    # The deployments' own pinned commits (test_deploy_commit.py): the same per event.
    assert JOBS["deploy-test-pr"]["env"]["DEPLOY_COMMIT"] == "${{ github.event.pull_request.head.sha }}"
    for name in ("deploy-production", "deploy-test-main"):
        assert JOBS[name]["env"]["DEPLOY_COMMIT"] == "${{ github.sha }}"

    [checkout] = [s for s in job["steps"] if s.get("uses", "").startswith("actions/checkout@")]
    assert checkout["with"]["ref"] == "${{ env.DEPLOY_COMMIT }}"
    assert 'if [ "$HEAD" != "$DEPLOY_COMMIT" ]' in _step("manual-images", "Check the deploy commit")["run"]

    capture = _step("manual-images", "Capture the manual's screenshots")
    assert capture["env"]["E2E_MANUAL"] == "1"
    lines = [line.strip() for line in capture["run"].splitlines() if line.strip()]
    # Emptied first, so nothing of an earlier capture remains; the manifest only after success.
    assert lines.index("node scripts/manualImages.mjs clean public/help/images") \
        < lines.index("env -u DISPLAY npx playwright test") \
        < lines.index('node scripts/manualImages.mjs manifest public/help/images "$DEPLOY_COMMIT"') \
        < lines.index('node scripts/manualImages.mjs verify public/help/images "$DEPLOY_COMMIT"')

    upload = _step("manual-images", "Upload the screenshot bundle")["with"]
    assert upload["name"] == "manual-images"
    assert upload["path"] == "semant_demo_frontend/public/help/images/"
    assert upload["if-no-files-found"] == "error"
    # A re-run (e.g. a deployment retried after the bundle expired) replaces the bundle.
    assert upload["overwrite"] is True


def test_the_capture_runs_whenever_a_deployment_can():
    # Previews skip documentation-only PRs; pushes (test-main, production) classify as full.
    condition = JOBS["manual-images"]["if"]
    assert "needs.classify.outputs.mode != 'docs'" in condition
    assert "!cancelled()" in condition


@pytest.mark.parametrize("name", DEPLOY_JOBS)
def test_each_deployment_builds_with_this_runs_bundle(name):
    job = JOBS[name]
    assert "manual-images" in job["needs"]
    steps = _step_names(name)
    remove = steps.index("Remove an earlier deployment's manual screenshots")
    download = steps.index("Download the manual's screenshots")
    assert remove + 1 == download < steps.index("Build and start")

    removal = _step(name, "Remove an earlier deployment's manual screenshots")["run"]
    deploy_path = re.search(r'DEPLOY_PATH="([^"]+)"', removal).group(1)
    assert 'rm -rf -- "${DEPLOY_PATH:?}/manual-images"' in removal
    fetched = _step(name, "Download the manual's screenshots")["with"]
    assert fetched["name"] == "manual-images"
    # Into the directory Build and start builds from (the Compose build context is ".").
    assert fetched["path"] == deploy_path.replace("${PR_NUMBER}", "${{ env.PR_NUMBER }}") + "/manual-images"
    build = _step(name, "Build and start")
    build_dir = build.get("working-directory") or re.search(r'DEPLOY_PATH="([^"]+)"', build["run"]).group(1)
    assert build_dir == deploy_path


@pytest.mark.parametrize("compose", ["docker-compose.app.yaml", "docker-compose.app-test.yml"])
def test_the_build_context_is_the_deploy_directory(compose):
    service = yaml.safe_load((REPO_ROOT / "deploy" / compose).read_text())["services"]["app"]
    assert service["build"]["context"] == "."


def test_the_image_build_refuses_a_bundle_of_another_commit_or_incomplete():
    assert "RUN git -C /tmp/repo rev-parse HEAD > /tmp/source-commit" in DOCKERFILE
    node_stage = DOCKERFILE[DOCKERFILE.index("AS node-build"):DOCKERFILE.index("AS python-builder")]
    copy = node_stage.index("COPY manual-images/ /tmp/manual-images/")
    verify = node_stage.index('node scripts/manualImages.mjs verify /tmp/manual-images "$(cat /tmp/source-commit)" && \\')
    package = node_stage.index("cp -R /tmp/manual-images public/help/images")
    build = node_stage.index("npx quasar build && \\")
    packaged = node_stage.index('node scripts/manualImages.mjs verify dist/spa/help/images "$(cat /tmp/source-commit)"')
    assert copy < verify < package < build < packaged
    # The served directory the backend image takes over holds them.
    assert "COPY --from=node-build /repo/semant_demo_frontend/dist/spa /app/static" in DOCKERFILE
