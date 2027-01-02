# Releasing BD Civic MCP (PyPI-ready)

> Status: **packaging is PyPI-ready, but nothing has been published yet.**
> The package name on PyPI must be checked/claimed by the maintainer at
> release time. Do not claim `uvx bd-civic-mcp` works until a release is
> actually uploaded and verified.

## One-command usage (after publishing)

```bash
uvx bd-civic-mcp          # run the MCP stdio server, zero install
uvx --from bd-civic-mcp bd-civic weather Dhaka --lang banglish
pip install bd-civic-mcp  # or classic install
```

MCP client config (Claude Desktop / Cursor / VS Code):

```json
{
  "mcpServers": {
    "bd-civic": {
      "command": "uvx",
      "args": ["bd-civic-mcp"]
    }
  }
}
```

## Release checklist

1. Bump `version` in `pyproject.toml` **and** `src/bd_civic_mcp/__init__.py`
   (keep them identical), update `CHANGELOG.md`.
2. Run the full test suite and linter:
   ```bash
   pip install -e ".[all]"
   python -m pytest -q
   ruff check src tests
   ```
3. Build distributions and check metadata/rendering:
   ```bash
   python -m pip install build twine
   python -m build
   twine check dist/*
   ```
4. Smoke-test the built wheel in a clean venv:
   ```bash
   python -m venv /tmp/bd-civic-test
   /tmp/bd-civic-test/bin/pip install dist/*.whl
   /tmp/bd-civic-test/bin/bd-civic tools
   printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n' \
     | /tmp/bd-civic-test/bin/bd-civic-mcp
   ```
5. Upload to TestPyPI first, verify `uvx --index-url https://test.pypi.org/simple/ bd-civic-mcp`,
   then upload to PyPI with `twine upload dist/*` (use a scoped API token,
   never commit it).
6. Tag the release on GitHub (`vX.Y.Z`), create a GitHub Release with the
   changelog section, and verify the PyPI page renders the README.
7. Announce honestly: which data is live, estimate, simulated or sample.

## GitHub Actions workflow (add manually)

The Muse GitHub App used for this repo cannot push files under
`.github/workflows/` (no `workflows` permission), so add this file manually
via the GitHub UI: **Actions → New workflow → set up a workflow yourself**,
name it `ci.yml`, paste, and commit.

```yaml
name: CI
on:
  push:
    branches: [main]
  pull_request:
jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.10", "3.11", "3.12"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
      - run: pip install -e ".[all]"
      - run: ruff check src tests
      - run: python -m pytest -q
        env:
          BD_CIVIC_OFFLINE: "1"
```

Optional release workflow (`.github/workflows/release.yml`, also manual):
build on tag push and publish with PyPI Trusted Publishing (OIDC) — configure
the trusted publisher on PyPI first; no long-lived token in the repo.
