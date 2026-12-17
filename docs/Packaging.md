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
The setup test needs network access. It checks a missing runtime, repeat setup, read-only diagnostics, and tool reuse.
It also starts five MCP servers and checks a two-state model.
For a real agent check, use an approved test account and a small trusted project.
Check the response, the usage report, and the run directory. Do not put login files in CI.

## Configure TestPyPI once

Pull requests and pushes to `main` only build and test the package.
The manual workflow uploads to TestPyPI, verifies the files, and stops.
The release maintainer handles production PyPI separately.

1. Use a [TestPyPI account](https://packaging.python.org/en/latest/guides/using-testpypi/). TestPyPI and PyPI have separate accounts and project names.
2. Create the GitHub environment `testpypi`. Restrict deployments to `main` and require a reviewer.
3. Set `SPECULAR_RELEASE_INDEX=testpypi` in that environment only. Without this variable, the upload job stops.
4. Configure [Trusted Publishing](https://docs.pypi.org/trusted-publishers/using-a-publisher/) for `specular-cli` on TestPyPI.
   Use owner `specular-org`, repository `Specular`, workflow `package.yml`, and environment `testpypi`.
   For a new project, use a [pending publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/).
5. Restrict changes to release tags and the workflow to maintainers. Do not put account credentials in GitHub.

## Release checklist

1. Choose an unused version. Update the project, CLI, Codex plugin, version tests, lockfile, and release notes together.
2. Review the changes on `main`. Check the source tests and the Linux and macOS package tests.
3. Check that a new release tag matches the reviewed commit and version. Do not reuse a tag from before packaging support.
4. Run **Python package** from `main`. Enter the existing tag, for example `vX.Y.Z`. A push alone cannot publish.
5. Check the dependency audit. Download the `distributions` artifact. Compare its SHA-256 hashes with the job summary.
6. In WSL2, install that wheel in a fresh environment. Run the setup test from this tag and record the results.
   Test an upgrade, a resumed run, and removal. Keep the run files. Check the UI of each configured agent for stale paths.
7. Before approval, record the commit, hashes, WSL2 results, and live agent check in the release review.
   If a check fails, reject the deployment. Otherwise, approve the TestPyPI upload.
8. Check that `verify-testpypi` passes. It compares both downloads with the build and tests the downloaded wheel.
9. Give the release maintainer the workflow link, tag, commit, and SHA-256 hashes.
   For production, use the verified wheel and source archive from that run. Do not rebuild them.

### Tool compatibility

Keep tool requirements and JAR release tags in the shared runtime code and tool requirement files.
A CLI version change alone must not force a tool rebuild.
Change the runtime compatibility version only when checks for individual components cannot detect an incompatible change.
Test an existing checkout without setup metadata, an installed upgrade, and a downgrade.

Setup downloads JARs from specific upstream releases over HTTPS. It checks the archive contents and runs a small model.
These checks test compatibility. They do not authenticate a download against a pinned checksum.
The local hashes detect changes after setup. They are separate from the distribution hashes in the release checklist.

### Rollback

If a published version is defective, yank that version, notify users, and publish a new version.
For a rollback, install the last known good version and run setup again. Never replace a published file.
