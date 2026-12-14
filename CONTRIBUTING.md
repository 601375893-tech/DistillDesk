# Contributing · 参与开发

Use small, fictional examples that another person can reproduce. Issues and pull requests in Chinese and English are welcome. 请勿提交业务资料、实际对话、登录信息或原始任务包。

## Local checks

Use a local checkout on macOS or Linux with Python 3.11+ and Node 22. No package installation is necessary to run the core.

```sh
python3 -S scripts/demo.py
python3 -m unittest discover -s tests
node --test tests/test_library_ui.js tests/test_upload_ui.js
```

To rebuild the bundled UI styles and run the whole suite, use:

```sh
npm ci --offline --ignore-scripts --no-audit --no-fund
npm run build
npm test
git diff --exit-code -- web/galaxy.css
```

The build uses a local, attributed package in `vendor/galaxy-ui/`. Edit its source CSS, then regenerate the browser copy. Tests start temporary loopback servers. Network extractors use fixtures.

Optional browser checks run against synthetic data at desktop and phone widths. Install Playwright in an isolated Python environment and run `python -m playwright install chromium`, then `python scripts/check_ui.py`. To use an installed Chrome, add `--channel chrome`. Pass `--images docs/images` only when deliberately refreshing the screenshots.

## Where to start

| Files | Responsibility |
| --- | --- |
| `server.py`, `web/` | Loopback HTTP contracts, views and user review |
| `distill/core.py`, `library.py`, `task_library.py` | SQLite records, pinned evidence, review transitions, exports |
| `distill/projects.py`, `project_export.py` | Project schemas, evidence and requirement references, Markdown |
| `distill/capabilities.py`, `quality.py`, `registry.py` | Business templates, checks and trial records |
| `distill/links.py`, `public_http.py`, `web_content.py` | Public URL previews and explicit import |
| `distill/uploads.py`, `jobs.py`, `media.py` | Chunked uploads, extraction and manual fallback |
| `examples/`, `scripts/demo.py` | Fictional inputs, hand-written responses and offline walkthrough |

For a new parser, include a positive fixture, a missing-content fixture and an exact quote test. For a UI change, include a narrow-screen check. For storage changes, show that older approved tasks retain their original passages after another import.

Good first contributions include an English glossary for the business templates, a small reproducible document parsing example, or a keyboard navigation improvement. Explain what the user can now do, how you tested it and any limitations. See [SECURITY.md](SECURITY.md) for private reports.
