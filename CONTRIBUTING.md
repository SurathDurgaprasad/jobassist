# Contributing to JobAssist

Thanks for helping. Bug reports, fixes, new skills for the taxonomy and clearer wording are all welcome.

## Before you start

- Open an issue first for anything bigger than a small fix, so we can agree on the approach.
- Never paste a real resume, personal details or an API key into an issue, a pull request or a test.
  Use the fictional samples in `samples/` or make up new ones (`example.com` emails, `+91 90000 000XX` phones).

## Set up and test

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

Tests make no network calls (`tests/conftest.py` blocks them). The Claude rewrite is always a fake
in tests. Please add or update a test with every change, and keep the suite green.

## Rules the code keeps

- The fact guard is the point of the product: no change may let a draft include a claim the source
  resume does not support.
- A visitor's API key is used for their own request only. It must never be stored, logged, returned
  or put in a URL.
- Everything stays free: no accounts, payments or feature gates.
- The web page keeps working without a key (template mode) and without a browser build step.

## Pull requests

Keep them small and focused, describe what changed and how you tested it, and update README.md,
HOSTING.md or TESTING.md when behaviour changes. By contributing you agree that your work is
released under the MIT licence of this project.
