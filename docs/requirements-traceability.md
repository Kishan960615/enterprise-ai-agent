# Requirements Traceability

| Requirement | Implementation | Test/evidence |
|---|---|---|
| FR-AUTH-001–004 | `api/auth.py`, `security.py` | security unit tests, API smoke |
| FR-TENANT-001–002 | models and workspace dependencies | cross-workspace agent, run, and artifact integration assertions |
| FR-AGENT-001–004 | `api/agents.py` | OpenAPI contract |
| FR-RUN-001–007 | `api/runs.py`, `runtime/service.py` | full queue-to-approval-to-resume integration lifecycle |
| FR-PLAN-001–005 | `planning/domain.py` | planning unit tests |
| FR-TOOL-001–009 | `tools/` | tool/policy tests |
| FR-APR-001–007 | `api/approvals.py`, runtime interrupt | member denial, operator approval, duplicate-resume integration tests |
| FR-MEM-001–007 | checkpoints/messages/memory API | scoped endpoints |
| FR-EVT-001–004 | run events and SSE replay | API implementation |
| FR-ART-001–002 | `artifacts/service.py`, resource API | creation plus cross-workspace authorization test |
| FR-CITE-001 | knowledge tool and synthesizer | seeded workflow |
| FR-AUD-001–002 | approval audit records | audit endpoints |

The public portfolio release now covers the complete supervised lifecycle, duplicate worker delivery, side-effect idempotency, endpoint-level tenant isolation, and provider contract tests. A production release should still add process-kill recovery tests against deployed infrastructure.
