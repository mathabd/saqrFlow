# Changelog

## Unreleased

- Test results per step and per level (unit, integration, functional, end to end), full list of tests, history over time.
- Code coverage from LCOV, Cobertura and JaCoCo reports, with a minimum rate and its history.
- A step can be limited to some branches or to some kinds of run (on demand, new commit, scheduled).
- A step can have its own Docker image on a Docker agent; the project's files are shared between steps.
- Detection of test tools, subfolders included: JUnit, Failsafe, pytest, Behave, Robot Framework, Vitest, Jest, Node.js, Playwright, Cypress, Espresso, Cargo. You choose which to keep.
- A new test tool is added with a small description file, without changing the code.
- `.saqrflow.toml`: new keys `niveau`, `rapports`, `tests_exiges` and `preuves`; a guide and tutorial in English, French and Arabic.
- A step can fail when a test failed or none was run, even if its command succeeded; screenshots and traces of a failure can be kept.
- Fixed: two steps writing the same report file no longer hide each other's results.

The database is upgraded on first start, after a copy. An older SaqrFlow refuses the upgraded database and the new keys.

## 0.1.0 (2026-12-19)

First public version: projects, tasks, CI/CD pipelines on local, SSH and Docker agents, environments, logs, GitHub issues, Docker page; in English, French and Arabic.
