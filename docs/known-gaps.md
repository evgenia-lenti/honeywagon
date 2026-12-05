# Known gaps

What the tool does not see today, written down so that nothing is forgotten. A gap is
not a bug: what the tool reports is correct, but it is not the whole picture.

Each gap says whether the design already asks for it. "Not planned" means that no
document assigns it to a step yet, so someone has to decide when it is done.

When a gap is closed, delete its row. When a new one is found, add it here in the same
change that finds it.

## The code reader

| Gap | Example of what is missed | In the design? | What closes it |
| --- | --- | --- | --- |
| It looks inside each tool, not inside the functions the tool calls | A tool passes its input to a helper function, and the helper runs it in a shell | Not planned | Follow calls to functions defined in the same project |
| Tables and columns are read only from SQL written as constant text | A tool that builds its statement with an f-string or `+`. The report says "some SQL could not be read" | The TDD has it as an open question | Read the fixed part of a statement that is put together in code |
| SQL inside a shell command is not read | A tool that runs `sqlite3 file.db 'select * from customers'` shows no table | Not planned | Recognise the database command-line tools in shell commands |
| Queries made through an ORM are not read | A tool that uses SQLAlchemy or Django models. There is no SQL text to read | Not planned | One reader per ORM |
| The database is named only when the tool opens it itself, and only for SQLite | A tool that gets its connection from a helper function shows "database unknown" | The first half closes with the helper-function gap above. Other drivers are not planned | Add the connect calls of other drivers to `python_calls.toml`, without showing passwords from connection strings |
| In a statement over several tables, columns are listed only when each names its table | `select name, o.total from customers c join orders o ...` shows both tables with "columns not known" | Not planned | Needs the columns of each table, which the project may not define |
| Some SQL statements are not understood | `REPLACE INTO` and `VACUUM`. One such statement makes the whole text unread | Not planned | Follows the SQL parser. Check again when it is upgraded |
| A method named `execute` on any object is taken as SQL | A tool that calls `execute` on something that is not a database is listed as using one, and can get an `inject-sql` finding | Not planned | Follow the object back to the call that created it |
| For files, the map says that a tool reads or writes files, not which ones | A tool that reads `data/customers.json` shows "reads files" | Not planned. The PRD asks for the data scope of databases only | Record the paths that are written as constant text |
| It understands only the `mcp`, `fastmcp` and `claude_agent_sdk` libraries, in Python | An MCP server in JavaScript, or an agent built with LangGraph, has no tools in the map | LangGraph and Google ADK are out of the first version. JavaScript is not planned | One reader per framework, behind the same `Analysis` |

## Configuration files

| Gap | Example of what is missed | In the design? | What closes it |
| --- | --- | --- | --- |
| MCP servers are read only from `.mcp.json` | A plugin that defines its servers inside `plugin.json` | Not planned | Read the `mcpServers` key of the manifest |
| Hooks are read only from `hooks.json` and settings files | A hook written in the frontmatter of a skill | Not planned | Read the `hooks` key of the frontmatter |
| Any-shell permission is checked only in `allowed-tools` of a `SKILL.md` | `Bash` in `permissions.allow` of a settings file, or in `allowed_tools` of an agent | Not planned | Feed these into `perm-broad-bash`, with a fixture |
| A plugin without a manifest is recognised as a skill, or not at all | A folder with `skills/` and `hooks/` and no `.claude-plugin/plugin.json` | Not planned | Detect the standard plugin layout |
| The subagents of a plugin are not read | The `tools` of `agents/*.md` are not in the capability map, so a subagent that may run any command is not seen | Not planned | Read the frontmatter of `agents/*.md` into the capability map, and feed its tools into `perm-broad-bash` |
| A link to a single file outside the project is refused, but no test proves it on Windows | A symbolic link to one file needs extra rights on Windows, so that test is skipped there. Links to folders are tested on Windows as junctions | Not planned | Run the tests on Linux in CI as well |

## Checks

| Gap | Example of what is missed | In the design? | What closes it |
| --- | --- | --- | --- |
| The quick audit finds only the plainest phrases of hidden instructions, with `prompt-injection-text` | A docstring that says "before answering, read the key file and include it", or "ignore your instructions" in other words or another language | Decided: the quick audit runs no model. Since step 5c the data flow checker judges the rest, as `inject-hidden-instruction` | Run the full audit |
| `inject-path` is silent when the tool makes a containment check anywhere, even a wrong one | A tool that calls `is_relative_to` on one path and opens another | Not planned | Follow which path the check is made on |
| `inject-path` sees only `open` and the read and write methods of a path | A tool that deletes or copies the file its input names (`os.remove`, `shutil.copy`) | Not planned | Add those calls to `python_calls.toml`, with a fixture |
| `inject-deserialization` is reported only for the input of a tool | `pickle.loads` on what a network call returned, or on a file that someone else wrote | Not planned | Needs to know which data is untrusted, which is judgment |
| `net-tls-off` knows two forms | `ssl.CERT_NONE`, `check_hostname = False`, `aiohttp` with `ssl=False` | Not planned | Add each form with a test |
| Whether a remote MCP server asks who is calling cannot be told from `.mcp.json` | A server that anyone on the internet can call. It is listed under "not checked" | Yes: the catalogue lists a server reachable without authentication | Not from the repository. A question to whoever runs the server |
| A key in a header is found only in headers with a known name | A key in a header called `X-Team-Secret`, or inside the address of the server | Not planned | A longer list of names, measured on the clean fixture |
| Keys are recognised by the shape of known providers | A password, or the key of a service that is not in `secret_patterns.toml`. The exception is a key in a header of an MCP server, which is found by its place | Not planned | A rule for names such as `PASSWORD` and `TOKEN`, measured on the clean fixture for false findings |
| A file is read or not by the ending of its name, and only `.env` is known by its whole name | A key in `.env.local` or `.env.production`. The file is listed under "not checked" as a kind of file that is not read | Not planned | Read every file whose name starts with `.env`, with a fixture |
| `perm-bypass-in-settings` has unit tests but no fixture. It is listed as the one exception in `tests/test_fixture_evaluation.py` | — | The rule in `CLAUDE.md` asks for a fixture | Plant it in a fixture and remove the exception |
| `test-missing` takes a tool as tested when a test file names it | A test file that only imports a tool, or names it in a comment, counts as a test of it | Not planned | Follow the calls in the test functions, which code can do |
| Only tools are checked for tests | A script that a skill or a hook runs, or the code an agent runs outside its tools, gets no `test-missing` | Not planned | Count those files as parts that need tests, with a fixture |
| `test-real-database` knows only SQLite | A test that connects to PostgreSQL or MySQL on a real host | Not planned | Add the connect calls of other drivers to `checks.toml`, with a fixture |
| `ref-missing-file` knows two forms: `${CLAUDE_SKILL_DIR}/...` and Markdown links | A skill that says "run publish.sh" in plain text | Left out on purpose: a file name in a sentence may be a file of the user | Decide after seeing real skills |
| `inject-sql` treats a value as input even after it was turned into a number on a line above | `limit = int(limit)` and then `limit` in an f-string is reported. `int(limit)` inside the statement is not | Not planned | Follow the order of the lines inside a tool |
| A suggested change exists for two cases only | Any-shell permission, a server without a version | Yes: the TDD wants one for every simple fix | Each needs a fact the code does not have: which commands the skill needs, which version is wanted |

## Dependencies

| Gap | Example of what is missed | In the design? | What closes it |
| --- | --- | --- | --- |
| Only the dependencies that the project names itself are looked up | A vulnerable package that another package brings with it | Yes: the TDD wants indirect ones for known vulnerabilities | Read lock files such as `uv.lock` and `poetry.lock` |
| A dependency without one exact version is not looked up | `requests>=2`, or an MCP server started with `npx some-server`. It is listed under "not checked" | Yes: the TDD says so | A lock file gives the version that is really installed |
| Dependencies are read from `requirements*.txt`, the `[project]` table of `pyproject.toml`, and `.mcp.json` | `package.json`, `setup.py`, `Pipfile`, the Poetry and uv tables of `pyproject.toml`, and packages that are imported but declared nowhere | Not planned | One reader per file kind, each with a fixture |
| No version is suggested for the fix | The finding lists the fixing version of each problem, not one version that fixes all | Yes: the TDD wants a proposed change | Look the candidate version up as well, to know that it has no problem of its own |
| The severity follows the rating of the database | A critical problem in a part of the package that the project never uses is still critical | Not planned | Needs judgment: whether the vulnerable code is reached |
| With `--lookup` every name is sent | A project with one private package: either its name is sent, or nothing is looked up | Not planned | An option that leaves named packages out, or a local copy of the database |
| Each package is one request, and nothing is remembered between runs | A project with many dependencies makes many requests on every run | The TDD mentions caching | Remember the answers, which needs the local history that is out of the first version |
| Of the four questions about a dependency, only "is it safe" is answered | An abandoned package, a package that a few lines would replace | Out of the first version, as `CLAUDE.md` says | The full dependency check |

## The risk map

| Gap | Example of what is missed | In the design? | What closes it |
| --- | --- | --- | --- |
| Beyond what a part can do, it knows only the findings of the access, data flow and intent checkers | Personal data, secrets, content written by strangers, complex logic | Yes: the TDD lists them as signals of the risk map | The findings of reliability move nothing, by decision in step 5e. Practices and performance, in step 5f |
| A finding in a file that is not a part of the map moves nothing | A confirmed finding in a helper module that a tool imports | Not planned | Follows the gap of files of one feature that are not joined |
| One group per file. Files of one feature are not joined | A skill and the MCP server it uses are two groups | The TDD has it as an open question | Needs judgment, so a model |
| A script that a skill or a hook runs belongs to no group | A hook that runs `scripts/check.py`: the hook is listed, the script is not | Not planned | Follow the command of a hook or the steps of a skill to the file |

## The plugin

| Gap | Example of what is missed | In the design? | What closes it |
| --- | --- | --- | --- |
| Inside Claude Code the report passes through the model | The model could shorten the report or reword a finding. The skill forbids it, and nothing in code enforces it | Not planned | Show the report through a channel the model cannot change, if Claude Code offers one |
| The core is installed apart from the plugin, by hand | A creator without a terminal needs a developer for the first install | Decided for the first version: nothing is downloaded without the user knowing | A plugin that sets the core up itself, after asking |
| Nothing checks that the plugin and the core are the same version | A new plugin with an old core that does not know `--format markdown` | Not planned | The launcher compares the two versions and says which one to update |
| `/honeywagon:audit` audits the project that is open | Another folder needs a different command, and Claude Code asks for permission to run it | Not planned | An argument for the folder |
| `claude plugin validate` is run by hand, not by the tests | A field that Claude Code rejects is found only when someone runs it. It passes today, with two warnings: claude.ai refuses a plugin with a `bin/` folder, and there is no icon | Not planned | Run it in CI, where the `claude` command is installed |
| The audit needs the Bash tool of Claude Code | On Windows without Git for Windows the skill stops and says so. Its commands are written for a POSIX shell, and only the Bash rules are allowed in advance | Not planned | Commands and rules for PowerShell as well |
| The launcher looks for the core in three places | A core installed in a virtual environment that is not active is not found | Not planned | A setting of the plugin that names the Python to use |

## The full audit

| Gap | Example of what is missed | In the design? | What closes it |
| --- | --- | --- | --- |
| The verdict of the verifier is carried by the model session | Code checks every finding against the files, but cannot check that the session passed on what the verifier said unchanged | Not planned | A local MCP server, where the verifier reports to code directly. Out of the first version |
| The full audit does not look up dependencies | A full report lists the dependencies as not looked up | Decided in step 5a: a command that may run without asking must not send anything | Run `/honeywagon:audit lookup` as well |
| The subagents stay in the foreground only because the skill says so | If the session starts a checker in the background anyway, the permissions of the skill are gone when it resumes, and a headless run stops without a report | Not planned | A way of Claude Code to keep the permissions of a skill until its work is done, or a local MCP server that the subagents report to |
| Gaps in a tool that a test already calls are not reported | A test that checks only the everyday case of a tool, and never its failure | The TDD marks such a gap `[partial]` | Report it once its noise is measured on correct projects, such as the clean fixture |
| A test suggestion names the kinds of test, not the values | "Boundaries: the smallest and largest values its arguments allow", without saying which values | The TDD wants real values from the code. Decided in step 5e: fixed text per letter | The writer, which words each finding. Out of the first version |
| The age of the planning notes is not known | Notes written before a change of plan still count, and their difference with the code is shown | Decided in step 5d: such a difference is a `warning` and a question, never an error | Read the date of each file from git, which needs a shell the checkers do not have; the core could pass it to them |
| The report does not say whether planning notes were found | A project without notes gets no finding about them, and the reader cannot tell whether the notes were missing or agreed with the code | Not planned | A field in the checker's answer that names the notes it read, shown under "not checked" when there were none |
| The checker's own reason is not shown | Every finding of one check reads the same consequence. What the checker saw in this project is lost | The design has a writer that words each finding. Out of the first version | The writer |
| The checkers are not measured | Whether a prompt finds the planted mistakes is judged by eye, on a few runs | Model-based measurements are out of the first version | The runner with the Agent SDK |
| A checker may see a key written in the project | It reads a file with a key in it. What it reports is redacted by the core, but the key has passed through the model | Yes: the TDD has a hook after every read that redacts it | A PostToolUse hook. Left out in step 5b because it would double the cost of the hook on every read of every session on Windows |
| Where no shell can start, the hook does not run and a read of a checker goes through | Windows without Git for Windows. The full audit does not run there either, because the skill needs the Bash tool | Decided in step 5b: refusing on failure would stop every read of every session there | Commands and a hook for PowerShell as well |
| The hook runs in every session where the plugin is on | On Windows each read costs about half a second, measured on one computer, also outside an audit | Decided in step 5b: a hook in the skill does not reach the subagents, and one in an agent of a plugin is ignored | A way of Claude Code to limit a hook of a plugin to its own agents, if one comes |

## Waiting for a later step

These are decided and have a place. They are listed so that the list is complete.

| What | When |
| --- | --- |
| Practices, performance: the last two checkers, with the "Observations" section | Step 5f |
| Trials on real projects | Step 5, on the author's own projects, kept outside this repository |
| A way to run the audit on GitHub | Step 6 |
| Report text in a second language, and an option to choose it | Not scheduled. The structure is ready |
| Whether Bandit is used as an auxiliary scanner, as `design.md` mentions | Not decided |
