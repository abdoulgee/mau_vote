# MAU VOTE testing and traceability

This document maps each testing requirement in the project specification (§43) to the tests
that cover it, and lists the other checks the approved design (ARCHITECTURE.md §19) calls for.
Backend tests live in `backend/tests/`, browser tests in `frontend/e2e/`.

## How to run

| Suite | Command | Needs |
|---|---|---|
| Backend (unit, integration, concurrency, property) | `cd backend && .venv/bin/pytest` | Dev PostgreSQL container (`python3 run.py` starts it). Wipes `mauvote_test` |
| Browser end-to-end | `cd frontend && npm run test:e2e` | Same container, Google Chrome. Recreates `mauvote_e2e` on every run |
| Dependency audit | `make audit` | Network access |
| ZAP passive baseline | `make zap` while `python3 run.py` is running | Podman or Docker; pulls the ZAP image (about 1.7 GB) on first use |
| Load test | `backend/scripts/load_test.py` (see README) | A seeded demo election |

All of these except the load test also run in CI (`.github/workflows/ci.yml`).

## Specification §43 → tests

| Requirement | Tests |
|---|---|
| Authentication | `test_auth.py`: login and cookies, identical errors for wrong password and unknown user, lockout, idle and absolute session expiry, logout, password change revoking other sessions, password policy, login rate limit. `test_hardening.py`: TOTP flow, TOTP required for the admin. E2E `05-security-headers`: cookie is HttpOnly and SameSite=Strict |
| Authorization | `test_authz.py`, generated from the OpenAPI route table: anonymous → 401 on every route, ELCOM → 403 on every admin route, admin → 403 on every ELCOM route. `test_auth.py`: CSRF token required and bound to the session, cross-origin POST refused. E2E `01-department`: ELCOM cannot open admin pages |
| Department isolation | `test_authz.py::test_elcom_cannot_touch_another_departments_election` calls **every** ELCOM route with another department's real IDs; also `test_elcom_sees_only_its_own_department` and `test_elcom_cannot_choose_department_via_query`. `test_elections.py::test_client_cannot_choose_department` and `test_list_is_scoped_to_own_department` |
| Election creation | `test_elections.py`: `test_create_election_takes_department_from_session`, `test_update_draft_configuration`, `test_update_validation`, `test_if_match_detects_concurrent_edit`, `test_readiness_lists_problems`, `test_delete_draft_election` |
| Election lifecycle | `test_lifecycle.py`: `test_full_happy_path`, `test_illegal_transitions_are_refused`, `test_schedule_requires_readiness`, `test_extend_must_move_closing_time_later`, `test_unschedule_refused_once_start_time_passed`, `test_cancel_by_elcom_and_admin`, `test_scheduler_opens_and_closes_on_time`, `test_scheduler_catches_up_after_downtime`, `test_concurrent_transitions_serialize` |
| Candidate creation | `test_ballot_setup.py`: `test_candidate_matric_rules`, `test_photo_is_reencoded_resized_and_stripped`, `test_photo_rejects_non_images_and_oversize`, `test_ballot_is_frozen_once_scheduled` |
| Position assignment | `test_ballot_setup.py`: `test_candidate_must_use_a_position_of_the_same_election`, `test_database_rejects_cross_election_candidate`, `test_move_candidate_between_positions`, `test_position_crud_and_order`, `test_cannot_delete_position_with_candidates`, `test_copy_positions_from_previous_election`. `test_lifecycle.py::test_seats_rule` |
| Registry submission | `test_registry.py`: `test_register_and_check_status`, `test_registration_validation`, `test_registration_requires_open_form_and_registry_mode`, `test_approval_creates_entitlement_and_rejection_revokes_it`, `test_bulk_approve_reports_skips`, `test_schema_locks_after_first_registration`, `test_registry_freezes_when_voting_opens`, `test_reissue_code` |
| Duplicate registry submission | `test_registry.py::test_duplicate_registration_and_reregistration_after_rejection` (spellings that normalise to the same matric are one person). `test_registry.py::test_registration_rate_limited_per_matric` |
| Matric validation | `test_matric.py`: the four real samples, separator, case and full-width variants, malformed numbers, custom patterns. `test_matric_properties.py` (Hypothesis): normalisation is idempotent, every spelling collapses to one key, arbitrary input never crashes. `test_settings_reports.py`: the platform default format applies everywhere and is frozen while an election uses it |
| Department-code validation | `test_matric.py::test_wrong_department_is_rejected` and `test_department_alias_is_accepted`. `test_matric_properties.py::test_other_departments_are_refused`. `test_elections.py::test_department_code_change_does_not_affect_existing_election` |
| Open voting | `test_voting.py::test_open_mode_vote`, `test_concurrent_open_mode_votes_for_one_matric`. `test_lifecycle.py::test_open_mode_needs_acknowledgement` |
| Registry voting | `test_voting.py::test_registry_vote_happy_path`, `test_pending_or_revoked_voters_cannot_vote`, `test_check_in_failures_are_counted_without_identity`. E2E `02-vote` |
| Duplicate voting | `test_voting.py::test_registry_vote_happy_path` (second attempt refused). E2E `02-vote::voters vote in the booth, and nobody can vote twice` |
| Invalid candidate | `test_voting.py::test_invalid_ballots_change_nothing`: cases `candidate_of_other_election`, `duplicate_candidate`, `too_many`, `decision_on_contested`, `empty_choice`. No ballot is stored and no entitlement is consumed |
| Wrong position | `test_voting.py::test_invalid_ballots_change_nothing`: cases `candidate_of_other_position`, `unknown_position`, `missing_position`, `position_twice` |
| Closed election | `test_voting.py::test_voting_only_while_open` (ballot and check-in after closing are refused) |
| Early voting | `test_voting.py::test_no_voting_before_the_opening_time` (scheduled election, valid code) and `test_voting_only_while_open` (draft) |
| Results calculation | `test_results.py`: `test_full_pipeline`, `test_tie_declares_no_winner`, `test_unopposed_tie_and_rejection`, `test_decide_rule`, `test_integrity_failure_blocks_tally`, `test_seal_scrubs_transaction_ids_and_keeps_ballots`. `test_voting.py::test_turnout_without_tally` (no counts while open) |
| Result publication | `test_results.py`: `test_verify_detects_changed_ballots`, `test_publish_detects_changed_ballots`, `test_published_results_are_immutable`, `test_cancelled_election_has_no_results`, `test_recheck_all_finds_tampering_after_publication`. E2E `03-results` |
| Admin password reset | `test_departments.py`: `test_admin_password_reset_invalidates_old_password_and_sessions`, `test_new_reset_link_replaces_previous`, `test_setup_link_is_single_use`. `test_hardening.py::test_elcom_can_disable_and_admin_reset_clears_totp`. E2E `01-department` (one-time link) |
| Audit logging | `test_audit.py`: `test_chain_verifies`, `test_tampering_is_detected`, `test_audit_rows_cannot_be_updated_or_deleted`, `test_runtime_role_has_insert_only_on_audit_logs`. Audit rows are asserted in the department, registry, results and settings tests. `test_voting.py::test_logs_never_contain_identity_or_choices` checks that check-in and vote logs, including refusals, carry no matric number, name, code or choice |
| Concurrent voting attempts | `test_voting.py`: `test_concurrent_votes_with_one_registry_entitlement` (50 parallel casts, exactly one ballot), `test_concurrent_open_mode_votes_for_one_matric`, `test_close_racing_with_votes_keeps_invariant`. Load test: 398 voters, each recorded exactly once |

## Design §19 layers

| Layer | Status |
|---|---|
| Unit and property | Done. Hypothesis covers matric normalisation (it found and fixed an idempotence bug, see below) |
| Integration on real PostgreSQL | Done. No SQLite: triggers, partial indexes, grants and locks are exercised for real (`test_migrations.py` also checks models against migrations) |
| Authorization matrix | Done, generated from the route table, so a new route is covered automatically |
| Concurrency | Done (see above) |
| Privacy | `test_voting.py::test_ballots_are_unlinkable_and_immutable` (no timestamps or identity on ballots), `test_turnout_without_tally`, `test_logs_never_contain_identity_or_choices` |
| E2E | Done. Five specs on the production build (plus seeding), failing on any CSP violation or page error |
| Load | `scripts/load_test.py`, run locally (about 27 votes/s on a laptop, zero duplicates). Not in CI |
| Security | `pip-audit`, `npm audit`, header and cookie E2E checks, ZAP baseline in CI. Ruff's `S` rules cover bandit's checks |

## Bugs the tests found

- **Matric normalisation was not idempotent** (Hypothesis, 2026-10-14). Input such as `A´`
  became `A` plus a combining accent, and normalising that again gave `Á`. The canonical key
  must not depend on how many times it is computed, so `normalize_matric` now repeats its steps
  until the value is stable. The default format rejects accented letters, so no real matric
  number was affected.

## Not covered by automation

- **Real students on real phones.** Run the pilot described in ARCHITECTURE.md §20 (one
  department, a mock election) before the first real election.
- **Load at full scale.** The design target is 2,000 voters in 10 minutes on the staging server,
  but the load test has only been run on a laptop.
- **Encryption in the restore drill.** `backup.sh` and `restore-drill.sh` ran end to end against
  the production compose stack, but with `age` stubbed out. Decrypting a real `age` backup is
  first exercised on the server (RUNBOOK.md §5).
- **The production stack itself** was rehearsed once, locally under Podman (ARCHITECTURE.md
  §23). Repeat it on the real staging server before the pilot.
