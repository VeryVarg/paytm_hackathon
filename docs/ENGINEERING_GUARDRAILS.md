# Engineering guardrails

Rules for building the live-payments system. Every rule below is enforced by a test or a hook, not by
good intentions. Run them any time with `./.venv/bin/python -m pytest tests/guardrails`.
The pre-commit hook (`.githooks/pre-commit`) runs them and `ruff` before every commit.

## 1. Secrets
| Rule | Enforced by |
|---|---|
| No OpenAI key, DB password or service-role key in the repo | `tests/guardrails/test_secrets.py` |
| The only JWT in the repo is the public anon key, only in `app/config.js` | `test_only_the_public_anon_key_is_committed` |
| Browser code (`app/`) never names a server secret | `test_browser_code_has_no_server_secrets` |
| `.env` is ignored, `.env.example` is committable and holds no secret values | `test_env_*` |
| Secrets never appear in logs: log lines go through `worker/guards.redact` | `tests/test_guards.py` |

## 2. Database safety
| Rule | Enforced by |
|---|---|
| Row level security on every table | `tests/guardrails/test_sql_security.py` |
| The API roles get no INSERT, UPDATE or DELETE policy | same |
| `payments` has no policy, no API privileges, and is not in the realtime publication | same |
| The worker connects only to the expected Supabase project (`SUPABASE_PROJECT_REF`) | `worker/guards.require_project` |
| DROP, TRUNCATE and DELETE live only in an allow-list of files | `test_destructive_ops.py` |
| Cleanup is a dry run unless `--execute` plus a typed phrase is given, and shows exact counts first | `db/cleanup.py`, `test_cleanup_script_is_dry_run_by_default` |
| `stores.featured_label` is never written by the publisher | `tests/test_publish.py` |

## 3. Correctness of what the owner sees
| Rule | Enforced by |
|---|---|
| Every number in card text must match a real value (`check_card`) | `pipeline/cards.py`, `tests/test_llm_text.py` |
| An LLM failure of any kind falls back to template text, never to a blank card | `tests/test_llm_text.py` |
| `KIRANA_LLM=off` gives byte-identical template output (eval stays deterministic) | `tests/test_llm_text.py` |
| The page never goes blank: live data, then last good copy, then embedded copy, then empty state | `tests/js/` |
| Worker output must reproduce the saved `dataset-A.json` for the 3 shops | `tests/test_parity.py` |

## 4. Code quality (new modules only)
Typed signatures, functions of at most 50 lines, files of at most 800 lines, no `print` (use `logging`),
no bare or silent `except`, no `eval`/`exec`/`shell=True`, and SQL is never built with f-strings, `+` or `%`
(use parameters or `psycopg.sql`). Enforced by `tests/guardrails/test_code_quality.py` and `ruff`.

## 5. Process
- Tests are written first (red), then the code (green), then cleaned up. Coverage floor: 80% on new Python.
- Anything that changes Supabase data (`delete`, `drop`) needs the owner's explicit yes on the exact counts.
- Conventional commits (`feat|fix|test|docs|refactor|chore: ...`). No secrets, no `.env`, no `data/cache/`.
