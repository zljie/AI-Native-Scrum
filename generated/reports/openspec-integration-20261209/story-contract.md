---
id: STORY-001
type: work_item
work_type: story
title: Bind the existing report request behavior
status: refining
goal_success_criteria: [GOAL-001#GSC-01]
depends_on: []
---

# OpenSpec integration fixture

The specification referenced below is the only behavioral prose. This Story owns ANS traceability, not a duplicate specification.

```json requirement-contract
{
  "contract": "requirement-contract/v1",
  "revision": 1,
  "change_type": "integration",
  "views": {
    "architecture": {
      "applicable": false,
      "reason": "This fixture binds an existing service; it changes no UI, architecture or business implementation."
    },
    "acceptance": {
      "applicable": true,
      "items": [
        "AC-01"
      ]
    },
    "user_story": {
      "applicable": false,
      "reason": "This fixture binds an existing service; it changes no UI, architecture or business implementation."
    },
    "description": {
      "applicable": false,
      "reason": "This fixture binds an existing service; it changes no UI, architecture or business implementation."
    },
    "prototype": {
      "applicable": false,
      "reason": "This fixture binds an existing service; it changes no UI, architecture or business implementation."
    },
    "business_logic": {
      "applicable": false,
      "reason": "This fixture binds an existing service; it changes no UI, architecture or business implementation."
    }
  },
  "links": {
    "AC-01": {
      "goal": [
        "GOAL-001#GSC-01"
      ],
      "rules": [],
      "tests": [
        "TC-P-01",
        "TC-N-01"
      ],
      "verification": "automated"
    }
  },
  "open_questions": [],
  "openspec": {
    "schema": "openspec-binding/v1",
    "change": "bind-report-request",
    "context_refs": [
      "openspec/changes/archive/2026-12-09-bind-report-request/proposal.md",
      "openspec/changes/archive/2026-12-09-bind-report-request/design.md"
    ],
    "items": {
      "AC-01": {
        "ref": "openspec/changes/archive/2026-12-09-bind-report-request/specs/report-requests/spec.md",
        "requirement": "Submit a report request"
      },
      "TC-P-01": {
        "ref": "openspec/changes/archive/2026-12-09-bind-report-request/specs/report-requests/spec.md",
        "requirement": "Submit a report request",
        "scenario": "Valid submission"
      },
      "TC-N-01": {
        "ref": "openspec/changes/archive/2026-12-09-bind-report-request/specs/report-requests/spec.md",
        "requirement": "Submit a report request",
        "scenario": "Rejected submission"
      }
    },
    "change_ref": "openspec/changes/archive/2026-12-09-bind-report-request"
  }
}
```
