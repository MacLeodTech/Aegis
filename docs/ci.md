# CI pipelines

Generated from `.github/workflows/` on `main`; the workflow files are the source of truth. Standards: `~/projects/docs/standards/ci-pipelines.md` and `runners.md`.

## Workflows

| File | Triggers | Notes |
|---|---|---|
| `ci.yml` | workflow_dispatch | Temporarily disabled (non-security pipeline) — re-enable by uncommenting |
| `codeql.yml` | push (main), pull_request (main), schedule, workflow_dispatch |  |
| `nightly-eval.yml` | workflow_dispatch | Runs the live-model eval tier (internal/eval's live_eval-tagged scenarios) |
| `release.yml` | push (main), workflow_dispatch | Every push to main (other than docs-only, or with [skip release] in a commit |

## Jobs

| Workflow | Job | Runner | Timeout (min) |
|---|---|---|---|
| `ci.yml` | build+test (${{ matrix.os }}) | matrix (hosted) | 45 |
| `codeql.yml` | Analyze (go) | hosted (`ubuntu-latest`) | 30 |
| `codeql.yml` | govulncheck | hosted (`ubuntu-latest`) | 15 |
| `nightly-eval.yml` | live-eval | hosted (`ubuntu-latest`) | 50 |
| `release.yml` | version | hosted (`ubuntu-latest`) | 5 |
| `release.yml` | build (${{ matrix.goos }}/${{ matrix.goarch }}) | hosted (`ubuntu-latest`) | 45 |
| `release.yml` | Publish GitHub Release | hosted (`ubuntu-latest`) | 45 |

## Runners

This repository is public: every job runs on GitHub-hosted runners. The homelab pools never run public repositories.

## Rules

- Every action is pinned by commit SHA (version in a comment); Dependabot keeps them current.
- Token permissions are restricted (workflow-level or per job).
- Every job has `timeout-minutes`.
- Every workflow has a `concurrency` group (PR runs cancel when superseded; publishing is never cancelled).

## Release

Merging to `main` (other than docs-only changes) runs `release.yml`. `[skip release]` in a commit message skips it.
