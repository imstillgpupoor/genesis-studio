# Contributing

The contribution guide lives in `CONTRIBUTING.md` at the repository root (developer setup, DCO sign-off, what reviewers look for). The project follows the [Contributor Covenant 2.1](https://www.contributor-covenant.org/version/2/1/code_of_conduct/). Report security issues privately as described in `SECURITY.md`.

Quick checks before a pull request:

```bash
.venv/bin/python -m pytest
.venv/bin/ruff check python tests examples
(cd web && npx tsc --noEmit)
.venv/bin/mkdocs build
```
