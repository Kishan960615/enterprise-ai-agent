# Requirements Traceability

| Requirement | Implementation | Test/evidence |
|---|---|---|
| FR-AUTH-001–004 | `api/auth.py`, `security.py` | security unit tests, API smoke |
| FR-TENANT-001–002 | models and workspace dependencies | scoped route queries |
| FR-AGENT-001–004 | `api/agents.py` | OpenAPI contract |
| FR-RUN-001–007 | `api/runs.py`, `runtime/service.py` | deterministic demo |
| FR-PLAN-001–005 | `planning/domain.py` | planning unit tests |
| FR-TOOL-001–009 | `tools/` | tool/policy tests |
| FR-APR-001–007 | `api/approvals.py`, runtime interrupt | approval demo |
| FR-MEM-001–007 | checkpoints/messages/memory API | scoped endpoints |
| FR-EVT-001–004 | run events and SSE replay | API implementation |
| FR-ART-001–002 | `artifacts/service.py`, resource API | path authorization |
| FR-CITE-001 | knowledge tool and synthesizer | seeded workflow |
| FR-AUD-001–002 | approval audit records | audit endpoints |

The release checklist should add endpoint-level isolation and restart tests before a production deployment. This public portfolio release provides the complete local supervised workflow and its extension contracts.
