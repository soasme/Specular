# Build and release Specular

The distribution is `specular-cli`. The public interface is the `specular` command.
The wheel keeps its implementation under `specular_cli/_runtime` so it does not replace another project's `specular` module.
The source tree still supports developer imports from `src/specular`.

## Build and test a candidate

Use a clean clone without submodules. Start with a new virtual environment and an empty `dist/` directory.
Use the [runtime prerequisites](Usage.md#requirements) for the setup test.

```bash
python -m pip install build twine check-wheel-contents
python -m build
python -m twine check --strict dist/*
check-wheel-contents --ignore W002,W004 --toplevel specular_cli dist/*.whl
python scripts/packaging/check_archives.py dist
test_env=$(mktemp -d)
python -m venv "$test_env"
"$test_env/bin/python" -m pip install dist/*.whl
"$test_env/bin/python" -I scripts/packaging/smoke.py --setup
```

The build creates the wheel from the source archive. The archive check compares runtime files with Git.
Two MCP tools share three helpers (W002). Skill examples contain scripts that run by path (W004).
Review new files, executable permissions, licenses, and the contents of the Lite ZIP before release.
Do not ship development environments, credentials, study data, or generated tool binaries.

The smoke test uses a temporary home and project. It does not call an AI provider.
The setup test needs network access. It runs setup twice, starts five MCP servers, and checks a two-state model.
For a real agent check, use an approved test account and a small trusted project.
Check the response, the usage report, and the run directory. Do not put login files in CI.

## Configure publication once

1. Check ownership of `specular-cli` on TestPyPI and PyPI. A missing project page does not reserve the name.
2. Create separate GitHub environments named `testpypi` and `pypi`. Restrict deployments to `main`.
3. Require reviewers for both environments. Disable self-approval and administrator bypass where available.
   Set the environment variable `SPECULAR_RELEASE_INDEX` to the matching name, `testpypi` or `pypi`, in GitHub's environment settings.
   Do not set it at repository level. Without this configuration, the upload jobs stop.
4. Configure [Trusted Publishing](https://docs.pypi.org/trusted-publishers/using-a-publisher/) on each index.
   Use owner `specular-org`, repository `Specular`, workflow `package.yml`, and the matching environment.
   For a new project, use a [pending publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/).
5. Restrict changes to release tags and the workflow to maintainers. Do not add a PyPI password or API token.

## Release checklist

1. Choose an unused version. Update the project, CLI, Codex plugin, version tests, lockfile, and release notes together.
2. Review the changes on `main`. Check the source tests, Linux and macOS package tests, and dependency audit.
3. Check that a new release tag matches the reviewed commit and version. Do not reuse a tag from before packaging support.
4. Run **Python package** from `main`. Enter the existing tag, for example `vX.Y.Z`. A push alone cannot publish.
5. Download the workflow's `distributions` artifact. Compare its SHA-256 hashes with the job summary.
6. In WSL2, install that wheel in a fresh environment. Run the setup test from this tag and record the results.
   Test an upgrade, a resumed run, and removal. Keep the run files. Check the UI of each configured agent for stale paths.
7. Before approval, record the commit, hashes, WSL2 results, and live agent check in the release review.
   If a check fails, reject the deployment. Approve only the TestPyPI job first.
8. The workflow compares both TestPyPI files with the local build and tests the downloaded wheel.
   Review this result before you approve PyPI. The upload jobs use the same artifact and request attestations.
9. Check the hashes and attestations on PyPI. Install the exact version from PyPI in a new environment.
   Check `specular --version`, `specular setup`, and a dry run before you announce the release.

If a download checksum changes, stop. Review the upstream release before you change the expected hash.
If a published version is defective, yank that version, notify users, and publish a new version.
For a rollback, install the last known good version and run setup again. Never replace a published file.
