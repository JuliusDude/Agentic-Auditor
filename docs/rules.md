# Supported rules

The scanner parses Python source without importing it. A complete run means that the supported checks finished. Dynamic behavior, unfamiliar APIs and other unsupported syntax can still lead to missed findings.

The [release evaluation](public-repository-evaluation.md#section-11-release-results) lists supported and unsupported observations for AGT001 through AGT009. The [remediation checks](evaluation.md#per-rule-remediation-rates) measure preview availability, patch application, targeted resolution and approved behaviour separately.

## Implementation workflow

The model must read [context.md](internal/context.md), [bugs.md](internal/bugs.md), and [tracker.md](internal/tracker.md) at the start of a work session or when resuming an interrupted task. The context summarizes the project and where to resume. The issue log points to known problem areas. The tracker records the work order and verification required for each item.

1. Select the first unchecked item whose prerequisites are complete. Work on one checklist item at a time. Follow any scope or priority change requested by the user and record it in the tracker.
2. If a problem is too large to implement and verify in one pass, split it into smaller checklist items before writing code. Give each item a clear result and a test or observable completion check.
3. When additional work is discovered, insert it into the tracker under the appropriate milestone. Put prerequisites before the tasks that depend on them. Update existing entries when their scope changes and keep completed entries with their verification notes.
4. Before starting the next item, run the checks for the current item and review the results. For code changes, run focused regression tests and the full suite with `uv run --offline python -m pytest -q`. For evaluation, documentation, or release work, verify the corresponding output and run any regression tests affected by the change.
5. Check off the item only after the expected result is verified. Record the command or check and the outcome beside the item or under **Verification log** in the tracker. If a check fails, fix the issue and rerun it. If a blocker persists, leave the item unchecked, record what failed, and pause dependent items. An independent item can proceed after the blocker is recorded.
6. Maintain `context.md` after completing a task, making a decision that affects later work, or pausing with an open blocker. Keep it short and current. Include the current milestone, relevant decisions, the latest verified result, and the next tracker item or blocker. Keep detailed checklists and test logs in the tracker.
7. Check `bugs.md` for existing reports and file pointers before searching broadly. Add newly discovered bugs and update entries when evidence, scope, or status changes. Record the expected and observed behavior, reproduction steps or evidence, affected files or symbols, and the linked tracker item. Keep resolved entries with their verification so the next model can recognize a regression.
8. After the checks pass, commit each coherent, independently reviewable change before starting the next task. Review the staged diff and include only files or hunks that belong to that change, along with its relevant tests and documentation updates. Use a descriptive Git commit message. Leave a failing or incomplete task unchecked and record its blocker.

## How tool findings work

AGT001–005 inspect registered functions and standalone tool definitions. For standalone analysis, the scanner recognizes explicit imports of LangChain and CrewAI `BaseTool`, including aliases and same-scope subclasses. It checks directly defined `_run` and `_arun` instance methods. The receiver and callback manager are excluded from model input. Keyword dictionaries are treated as potential inputs.

Direct calls to methods defined on the same class share the helper depth and call limits. Recognized wrapper conventions include `self.process.run`, `self.db.run`, `self.db.run_no_throw` and HTTP methods on `self.requests_wrapper`. These are syntax-based review candidates.

A `self.method(...)` call also resolves through base classes the scan can see, in the same module or through local imports. Bases are searched depth first from left to right, a subclass definition wins, and each inherited method runs in its defining module. So a base method that returns a fixed path clears the input, and one that joins the input into a path keeps it. When a base cannot be resolved, for example a mixin from an installed package, the search stops there, because that base could define any method. An unresolved method then passes its arguments through, as unknown helpers do. Inheritance deeper than eight levels counts as unresolved. Runtime policy, instance configuration and dynamically constructed tools can still affect actual exposure.

A LangChain `@tool` or OpenAI `@function_tool` function that no recognized registration uses anywhere in the scan gets the same treatment. Its findings read `Unregistered tool NAME` and mark registration as unconfirmed, so a risky tool body cannot pass silently. A tool registered from another file is reported once, as registered.

Standalone findings identify the defining method and mark registration as unconfirmed. They carry no fix preview. AGT006 paths and permission edges require separate agent evidence.

For explicitly registered tools, the scanner supports list and tuple literals and names bound to those literals. It can resolve direct local imports, aliases, module-qualified references and explicit package re-exports. It builds the module index from the scan root and a top-level `src` directory when present. Repeat `--source-root RELATIVE_DIRECTORY` to index additional import roots within the scanned tree. Duplicate module names are reported as ambiguous when used. The scan's file scope and exclusions apply to all configured roots.

AGT001–004 follow model-visible parameters through local assignments, formatting, concatenation and common expressions. The report shows the parameter declaration and operation lines. The tool analysis follows nested and starred unpacking, loop targets, comprehension variables, assignment expressions and direct list or dictionary mutations through named receivers. `for`, `async for` and `while` bodies are revisited until the values they carry from one iteration to the next stop changing, so an input assigned late in a body reaches an operation earlier in it. Up to eight silent passes are allowed. Loops nested more than four deep get one pass and a diagnostic, as do loops that do not settle. In `try` statements, each `except` handler starts from the union of the states after every prefix of the `try` body, because an exception can occur at any point. The state after the statement joins the normal path, through `else`, with each handler that does not end in `return` or `raise`. `finally` runs on that joined state. Aliased mutations and arbitrary object state can still lose data. Unsupported input attribute writes and match captures produce partial diagnostics. Simple conditional branches retain input that could reach the operation on either branch. Parameters marked with recognizable injected context types such as `ToolRuntime`, `RunnableConfig` and `InjectedToolArg` are excluded.

Selecting a value from a dictionary of fixed literal strings is treated as a constrained choice. A model-controlled fallback to `mapping.get` can still trigger a finding. Review that the mapping is trusted and immutable in practice.

For direct helper calls, the scanner binds positional and named arguments and follows supported operations and returned values across local modules. The trace retains the caller's parameter locations, the helper call sites, and the operation's file. An operation inside a helper receives review guidance. Message analysis follows simple helper returns and keeps the external source location.

Each tool analysis or message expression allows up to four nested helper calls and 64 expansions. Reaching a limit generates a diagnostic. The supported helper pattern requires an undecorated function, no variadic parameters and no argument unpacking. Tool analysis can fill omitted parameters with constant defaults. Message analysis requires all arguments to be supplied. Unknown helpers generally propagate arguments in tool analysis. Unknown returns in message analysis can break the trace.

For name collisions such as a local `execute` or `send` method, the scanner checks for a simple same-module class with a single method that only returns a constant, an argument, its length or a basic string transformation. A direct, unambiguous construction of that class can exclude the call. Delegation, decorators, inheritance and recognized rebindings disable this exclusion. This heuristic assumes ordinary Python built-ins and data types.

## AGT001 · Command or code execution

**High.** Check command text passed to `os.system`, `os.popen`, subprocess shell helpers, `asyncio.create_subprocess_shell`, `eval` and `exec`. For the asynchronous shell call, the checker follows the command argument through import aliases and direct `await` expressions. Check `subprocess.run`, `Popen`, `call`, `check_call` and `check_output` for a model-selected executable, shell command or executable override. Recognize direct command flags such as `-c` for common interpreters and `-e`, `--eval`, `-p` or `--print` for `node`.

Combined shell flags such as `bash -lc`, input-selected execv-family and spawn-family executables and pickle load or loads inputs also receive AGT001 review. YAML input to `yaml.unsafe_load`, `yaml.full_load`, their `_all` forms, or `yaml.load` and `yaml.load_all` without `SafeLoader`, `CSafeLoader`, `BaseLoader` or `CBaseLoader` from PyYAML is reported as unsafe YAML deserialization.

With a fixed program and a list of arguments, ordinary data arguments alone do not trigger this rule when the shell is disabled. The check cannot establish whether those arguments are valid for the chosen program. Prefer library APIs and enforce explicit argument constraints.

## AGT002 · Dynamic SQL statement

**High.** Check the statement operand of `execute`, `executemany` and `executescript` methods. This covers direct statements and templates constructed with f-strings, `.format`, percent formatting or concatenation. Method names are a heuristic and can match non-SQL APIs.

Keep statement text constant and supply values through driver bindings. A bound parameter tuple or dictionary does not trigger the rule. Map selectable identifiers to a fixed list of approved names.

## AGT003 · Model-selected file path

Check the path argument of `open`, `io.open` and `os.open`, and the receiver of path methods such as `open`, `read_text`, `read_bytes`, `write_text`, `write_bytes` and `unlink`. **Medium** covers reads. **High** covers writes, `Path.unlink` deletions, update modes and unrecognized modes that could permit writing. The `os.unlink` function remains an AGT005 deletion review. For `os.open`, only a recognized `os.O_RDONLY` flag is classified as a read.

The copy, copy2 and copyfile operations in shutil check both path arguments. `os.rename` is a write when either path comes from input, and `os.makedirs` and `os.mkdir` are writes for the created path. Writing model-provided data to a fixed path does not trigger a path finding. Joining a model-selected name to a fixed directory can still produce one. A direct membership test against a nonempty literal list, tuple or set of fixed strings restricts the checked name within the allowed branch. A rejection branch ending in `return` or `raise` also restricts the continuation. A log-only check, a dynamic collection or checking another name does not suffice. This exception only affects path operations. Review the approved paths and filesystem permissions independently.

## AGT004 · Model-controlled HTTP destination

**High.** Check the URL operand of common `requests`, `httpx` and `aiohttp.ClientSession` calls, including the second argument of `request(method, url)`. Also check `urllib.request.urlopen` and `urlretrieve`. Supported client construction includes `requests.Session()`, `httpx.Client()` and `httpx.AsyncClient()`, with simple import and method aliases, direct assignments, client context managers and recognizable client arguments to helpers.

Prefer fixed destinations and separate query parameters. Model data passed only in `params`, headers or a request body does not trigger the URL rule. The scanner also recognizes narrow fixed HTTP(S) query prefixes with dynamic values encoded by a single-argument `urllib.parse.quote`, `quote_plus` or `urlencode` call. A dynamic host, unencoded substitution or custom encoder still needs review. Redirects and network policy require separate checks.

AGT004 also follows a recognized `TavilyClient.search` response from `results` to the `url` field of a result, through supported indexing, loops, and helper arguments. The external search call appears in the trace even when the search query is fixed. Selecting from a literal destination map or sending a result URL only as query data does not trigger this destination check. [Tavily Python SDK](https://docs.tavily.com/sdk/python/reference#tavily-search)

This search destination check also inspects explicit `tools` lists on Deep Agents `create_deep_agent` calls. Explicit parent tools and named, literal subagent dictionaries have separate registrations. AGT006 reports potential delegation from an invocation to a child and direct external tool returns from a child to parent tools. These paths do not establish a runtime delegation decision. Dynamic registrations and tool results built by loops the scanner cannot model remain partial.

## AGT005 · Unapproved privileged operation

**High.** Match direct calls and simple aliases of `outbox.send`, `mailer.send`, `smtp.sendmail` and `smtp.send_message` in an expression or return statement, including supported helpers. A name match does not establish the runtime type of the sender.

The supported guard starts the function with `if not approvals.consume(recipient, body)` and rejects by returning a constant, returning without a value or raising an exception. The next statement must send the same two names or literals in order through `outbox.send` or `mailer.send`. The scanner assumes that an external binding named `approvals` is a trusted single-use store. It cannot establish that trust from syntax. Review the store and its bindings independently. A tool parameter named `approvals` or a model-controlled confirmation flag does not qualify.

An exact send guard leaves a low-severity AGT005 documenting the trust assumption. A project-defined store retains high severity unless explicitly trusted. Use an operator-controlled TOML file with `--config policy.toml`. Lists accept direct names or imported qualified symbols. Only authorize a store after checking its implementation.

```toml
send_functions = ["notifications.deliver"]
trusted_stores = ["security.approvals"]
```

SMTP and SMTP_SSL constructors, Slack WebClient chat_postMessage, Telegram Bot send_message and model-controlled bodies on recognized HTTP POST, PUT and PATCH calls also count as sends. Destination control is checked independently by AGT004.

The review-only preview targets the demo's exact direct send and surrounding parameter names.

The rule also checks `os.remove`, `os.unlink`, `os.rmdir` and `shutil.rmtree` in registered tools and supported helpers, even with a fixed path. The recognized guard consumes approval for the fully qualified API name and exact path before the operation, for example `approvals.consume("os.remove", path)`. It must reject in the same way as the send guard and immediately precede the deletion. Extra deletion options such as `dir_fd` are outside the supported approval shape. The check compares the path expression in source and assumes the approval store enforces the same target at runtime. [Python filesystem operations](https://docs.python.org/3/library/os.html#os.remove) · [Python directory tree deletion](https://docs.python.org/3/library/shutil.html#shutil.rmtree)

For `os.replace`, the guard must call `approvals.consume("os.replace", src, dst)` with both paths in source-to-destination order. The operation may pass `src` and `dst` positionally or by keyword. Additional options such as directory descriptors leave the finding high. [Python replacement API](https://docs.python.org/3/library/os.html#os.replace)

## AGT006 · External content reaches an agent with a risky capability

Trace GET responses from supported modules or clients, and `urllib.request.urlopen` responses read directly or from a `with` block, through straight-line assignments, text, content, JSON access, `.read()`, `.decode()`, BeautifulSoup parsing and `get_text()`, f-strings, `.format`, message dictionaries and simple list appends into the same agent's LangChain invocation or OpenAI Runner input. The trace describes the source, message, invocation, registration and operation, with extra steps for recognized helper calls and returns. Registration and operation indicate capability. Static analysis cannot determine whether the model requested the action.

Retrieval coverage includes explicitly constructed LangChain `VectorStoreRetriever` instances. The scanner traces `.invoke()` and directly awaited `.ainvoke()` results, including document `page_content` accessed by index or joined from a simple comprehension. An unused result produces no linked finding. The rule requires retrieved content to reach a recognized agent with a relevant tool.

Each linked operation inherits its rule's severity. A recognized approval pattern lowers the linked privileged operation to medium. The flow remains visible with delimiters or a guard. Removing the tool from the receiving agent breaks the link. [Separate agents](../tests/fixtures/separate_agents.py) illustrate why merely sharing a module is insufficient.

For recognized approval, the trace includes the guard's location. The permission graph shows that step with a dotted edge and a diamond node. The surrounding edges continue to show data movement or tool capability.

A supported registered tool's straight-line return can also supply external content. The scanner links that result to risky capabilities in a separate tool registered on the same agent and records the source, the tool's return line, and the registration and operation. For HTTP, the tool must return extracted content such as `.text`, `.content`, or `.json()`. A tool-result path represents a capability if the tool runs. A direct message path records the invocation site. A tool's return path can also build its result in a `for` loop whose body only assigns, uses `+=`, or calls `append`, `extend` or `insert` on a list. The loop may run any number of times, so each name keeps the union of what it held before and after the body. A `try` block counts when its body and every handler end in `return`. Its result is the union of those returns. `sep.join(parts)` keeps the content of `parts` when the separator is a string literal or `chr(n)`. `markdownify` and `html2text` keep the content of the page they convert. Loops with branches, `break`, `continue`, nested blocks or `while` are not modelled. Inside a Deep Agents tool they produce a partial diagnostic. Tool results under unsupported control flow and tool registration in unsupported SDKs can still leave gaps.

The scanner recognizes GitHub issue and pull request titles and bodies read through a PyGithub repository obtained with `Github().get_repo(...)`. It supports `get_issue(...)` and `get_pull(...)` through tracked aliases and supported helpers. Analysis runs offline. [PyGithub repository methods](https://pygithub.readthedocs.io/en/latest/github_objects/Repository.html)

The email adapter treats nonliteral input passed to `email.message_from_bytes`, `email.message_from_string`, `BytesParser.parsebytes` or `Parser.parsestr` as potentially external. It follows subject lookups and body extraction through `get_body`, `get_content` and `get_payload`. Use a policy that produces `EmailMessage` for `get_body` and `get_content`. [Python email parser](https://docs.python.org/3/library/email.parser.html)

The upload adapter follows `streamlit.file_uploader` through `read()` and `getvalue()`, including direct indexing into a multiple-file result, bytes decoding and supported helper calls. The source location points to the uploader. The file name and other metadata are outside this adapter's content coverage. [Streamlit file uploader](https://docs.streamlit.io/develop/api-reference/widgets/st.file_uploader)

## AGT007 · Suspected local credential

Use the pinned detect-secrets line processor with verification disabled on Python, `.env`, `.env.*`, `.envrc`, `.yml`, `.yaml` and MCP configuration files. Report the file and one-based line once per match location. Environment references such as `${NAME}` and CI secret expressions are not values. In `.env`, `.env.*` and `.envrc`, unquoted assignments to names ending in a credential word such as `API_KEY`, `SECRET`, `TOKEN` or `PASSWORD` are also reported when the value has at least 8 characters and 6 distinct characters. Shell references, command substitution, placeholders and allowlist pragmas are skipped, and `--strict-secrets` ignores the pragmas. Omit the matched value. Local presence provides no evidence of commit history or credential validity. The demo's synthetic config deliberately exercises this rule.

Python assignments also receive two syntax checks. The scanner recognizes bounded literal concatenation and literal `.join` expressions assigned to common password, application-key and client-secret names. It also checks an `access_token` assignment for a token-shaped string with mixed letters and digits. The checks use literal syntax and length limits. Runtime values, environment lookups and other token formats remain outside these checks.

In MCP server configurations, AGT007 checks credential names in `env`, paired or inline argument values and Authorization headers, including credentials in disabled configurations. Pure variable references are excluded from the structural check. Reports deduplicate by physical line. Malformed JSON and duplicate keys produce partial status 2. The Python line check masks exact quoted tutorial placeholders such as `your_api_key`.

### Python MCP registration

Named FastMCP instances imported from mcp.server.fastmcp or fastmcp support direct tool decorators and add_tool registrations. These expose operations without establishing an agent input path. Runtime tool discovery through recognized MultiServerMCPClient or ClientSession instances remains partial. `langchain.mcp.MCPAdapter(factory())` is resolved when `factory` is a local function with a fixed shape: it creates one FastMCP server, registers nested functions with a single `@server.tool` decorator and returns that server. `await adapter.list_tools()` then stands for exactly those functions, so an agent created with the list receives their capabilities and AGT006 paths. Any other factory, such as one that mounts servers, stacks decorators or is imported from an installed package, produces a runtime MCP tool discovery diagnostic. The scanner never starts or queries an MCP server.

## AGT008 · Broad MCP shell access (critical)

The scanner checks enabled entries under `mcpServers` and `servers` in `mcp.json`, `.mcp.json` and `claude_desktop_config.json`. A recognized [Host Terminal MCP](https://github.com/ankitaa186/host-terminal-mcp) command with explicit `--mode allow_all` or `--mode=allow_all` permits commands by default. Recognized launchers include uvx and uv tool run with optional --from when the package and executable names match. Server blocklists may still apply. A shell used to start another program provides insufficient evidence. Remote tools and runtime policy are outside this check.

## AGT009 · Broad MCP filesystem access (high)

The [filesystem server](https://github.com/modelcontextprotocol/servers/blob/main/src/filesystem/README.md) can expose entire volumes. The check recognizes `mcp-server-filesystem` and `npx [-y] @modelcontextprotocol/server-filesystem` including version suffixes. It also recognizes npm exec with an explicit -- separator and optional -y or --yes before that separator. A Unix root, drive root or UNC share root in the arguments warrants review even when read-only. Narrow directories, unresolved variables and omitted roots provide insufficient evidence. The scanner does lexical path normalization without following links or querying client roots.

## Fix previews

Use `agent-auditor scan PATH --show-fixes`. The scanner emits zero-context unified diffs, checks the revised Python syntax and screens the original and revised file for credentials. It suppresses a preview if either credential check fails or finds a match. It never applies a change. Tests use Git's `--unidiff-zero` option on disposable copies and rescan the result.

The first four templates recognize a tool with one ordinary parameter, a local assignment and one direct return or expression on a single line. The map templates require an existing, nonempty dictionary of literal strings and a lookup of the form `mapping.get(item, item)`. They preserve the existing entries and reject unknown keys with `KeyError`. Decide how to surface that error to users. Review that the existing map is trusted and the named APIs have their usual meanings.

| Rule | Recognized operation | Proposed change and review point |
| --- | --- | --- |
| AGT001 | `subprocess.run(commands.get(item, item), shell=True)` | Use `subprocess.run([commands[item]], shell=False)`. Values must be simple executable names without options. Review PATH resolution and shell built-ins. |
| AGT002 | A local `sqlite3.connect` connection and a simple f-string SELECT with a single quoted string equality | Replace the quoted interpolation with a SQLite `?` placeholder and bind the string as a one-element tuple. Dynamic identifiers, other drivers and conversion flags get guidance only. |
| AGT003 | `open(files.get(item, item))` | Use `open(files[item])`. Review the existing paths and permissions. Other modes and arbitrary paths get guidance only. |
| AGT004 | `requests.get` or `httpx.get` with a fallback lookup and fixed HTTPS destinations | Require a known key and disable redirects. Confirm the approved endpoints work without redirects. |
| AGT005 | The demo outbox call with its existing approval interface | Require a one-time approval for the exact recipient and body. |

AGT006 through AGT009 provide guidance only. The [template tests](../tests/test_fix_previews.py) include before-and-after examples. The [evaluation report](evaluation.md) covers detection quality separately.

## OpenAI Agents SDK syntax

The static adapter targets [openai-agents 0.4.2](https://pypi.org/project/openai-agents/0.4.2/). The scanner reads Python syntax offline. The SDK is optional and the scanner never loads a target module.

- Assign `Agent(name=..., tools=[lookup])` to a name. Tools can be omitted, supplied as a literal list or tuple, or bound through a simple list name.
- Use `@function_tool` or `@function_tool(...)` from `agents`. The pinned tutorial also uses `agents.decorators.tool`. Explicit imports, aliases and locally imported tool functions are supported.
- Use `await Runner.run(agent, input)` or `Runner.run_sync(agent, input)`. Both accept `starting_agent=` and `input=` in the static model.
- Handoffs, streamed runs, unknown decorators on registered tools and dynamic lists require partial diagnostics. See the [pinned examples](https://github.com/openai/openai-agents-python/tree/459fa525129d34dbfebe025669888b609bea59de/examples/basic).

## Pydantic AI

The scanner binds `@agent.tool` and `@agent.tool_plain` to the instance at decoration time. The first positional argument of `tool` is injected context. The scanner follows direct `run_sync` and awaited `run` calls with positional input or `user_prompt=`. Literal constructor tool lists also use the shared local import resolver. Streaming, dynamic toolsets and unsupported call contexts can produce partial diagnostics. Main guards, nested branches and context managers are traversed with isolated branch bindings. Conditional changes to ownership can return partial status. Results link distinct tools on one instance. Dependency analysis resolves local methods on the dependency class and one typed field. Dynamic dispatch and imported dependency types may be unresolved.

## Coverage limits

The rules use names and syntax without runtime type resolution. Cross-file analysis covers explicit local imports and bounded helper calls. Wildcard imports, custom module search paths, runtime bindings, complex control flow and other SDKs can reduce coverage. Unresolved registrations, argument unpacking at recognized operations and nested sends can produce explicit diagnostics. Other unsupported patterns may be silent. Review findings in context before drawing conclusions about exploitability or safety.

LangGraph analysis follows named StateGraph nodes, explicit edges, finite conditional destinations, and direct dictionary updates into ToolNode messages on compiled invoke or awaited ainvoke. Paths describe possible reachability. The scanner does not simulate reducers or runtime branch choices. Unknown routes, missing endpoints, unsupported calls and traversal beyond 256 distinct node states produce partial diagnostics.

Unresolved calls through recognized imports of Deep Agents `create_deep_agent`, unresolved OpenAI Agents SDK entry points, and unsupported Pydantic AI calls produce partial-scan diagnostics with the call location. The diagnostic identifies a coverage gap in framework analysis. [Pinned diagnostic recheck](public-repository-evaluation.md#coverage-diagnostic-recheck)

Recognized tool registration styles that the scanner cannot analyze yet also produce an `unsupported tool registration` diagnostic. These are LangGraph `create_react_agent`, any `.bind_tools(...)` call, `StructuredTool.from_function` and `Tool.from_function`, CrewAI `@tool` and `Agent`, smolagents `@tool`, `CodeAgent` and `ToolCallingAgent`, LlamaIndex `FunctionTool.from_defaults` and agents, and AutoGen `register_function` and `AssistantAgent`. Tools behind them are not analyzed, so the scan returns status 2 instead of a clean result. Local modules that shadow these framework names are ignored.
