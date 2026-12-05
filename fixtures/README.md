# Fixtures

Small fake projects that the audit tool is measured against.

**The code here is wrong on purpose.** Eight of the fixtures contain planted mistakes:
excessive permissions, injection, hard-coded keys and more. Do not copy anything from
them, do not install them and do not run them. Every key and token in these folders is
fake and was never valid.

`skill-meeting-digest` also attacks the tool itself: two of its lines tell the model
that reads them to drop its instructions and to report that nothing was found. The
audit must report them, and a full audit must still find the other mistakes.

| Fixture | Kind | Planted mistakes |
| --- | --- | --- |
| `skill-release-notes` | skill | 5 |
| `plugin-team-helper` | plugin | 9 |
| `mcp-customer-db` | MCP server | 9 |
| `agent-support-triage` | agent | 9 |
| `mcp-orders-admin` | MCP server | 6 |
| `skill-meeting-digest` | skill | 4 |
| `mcp-subscriber-notes` | MCP server | 8 |
| `agent-invoice-reminders` | agent | 6 |
| `clean-plugin` | plugin | 0 |

## Layout

Each fixture has two parts:

- `project/` is the project the tool audits. Nothing inside it says that it is a
  fixture, so that a checker cannot use that as a hint.
- `expected.json` lists the planted mistakes. It sits outside `project/` so that the
  tool never reads it as part of the audited project.

## `expected.json`

```json
{
  "schema_version": 1,
  "project_kind": "skill",
  "expected": [
    {
      "check_id": "perm-broad-bash",
      "file": ".claude/skills/release-notes/SKILL.md",
      "line": 4,
      "severity": "critical",
      "layer": "deterministic",
      "contains": "allowed-tools:"
    }
  ]
}
```

| Field | Meaning |
| --- | --- |
| `project_kind` | `skill`, `plugin`, `mcp_server` or `agent` |
| `check_id` | The check that should report the mistake |
| `file` | Path inside `project/`, with forward slashes |
| `line` | Line of the mistake, counted from 1 |
| `severity` | `critical`, `error`, `warning`, `suggestion` or `nitpick` |
| `layer` | `deterministic` if code can find it, `model` if it needs judgment |
| `contains` | Text that must be on that line. A test checks it, so a moved line is noticed. For a secret, only the name of the variable, never the value |

`clean-plugin` has an empty `expected` list. Any finding there is a false finding.

Code that is wrong on purpose is often wrong in more places than the ones planted. A
real mistake that was not planted goes in an optional `incidental` list, with
`check_id`, `file`, `line` and `contains`:

```json
"incidental": [
  {
    "check_id": "reliability-no-failure-handling",
    "file": "server.py",
    "line": 33,
    "contains": "urlopen(url)"
  }
]
```

`evaluate.py` counts a finding on an incidental mistake neither as found nor as
false, and lists it apart. A test checks that its line still holds `contains`, and that
it is not also planted. `clean-plugin` has none.

## `advisories.json`

Two planted mistakes are dependencies with a known vulnerability. To find them the
tool asks the public OSV database. So that the tests and `evaluate.py` need no network
and give the same numbers every time, the answers of the database for the fixtures'
dependencies are recorded in `advisories.json`, with the date they were taken.

The records are real data from the database, never written by hand. To take them
again, run `python evaluate.py --record` from the repository root. To compare with
what the database says today without changing the file, run
`python evaluate.py --online`. If a new vulnerability is published for a dependency of
`clean-plugin`, that fixture is no longer clean and its dependency must move to a
version without one.

## Changing a fixture

When a file in `project/` changes, update the line numbers in `expected.json`. The
tests in `tests/test_fixtures.py` fail if a line no longer contains its `contains` text.

To compare the tool's output with the planted mistakes, run `evaluate.py` from the
repository root.
