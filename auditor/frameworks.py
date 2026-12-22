"""Framework syntax only. Binding resolution and evidence stay in analysis."""

import ast
from typing import Protocol

from .detectors.operations import qualified


TOOL_BASES = {
    "langchain.tools.BaseTool", "langchain.tools.base.BaseTool",
    "langchain_core.tools.BaseTool", "langchain_core.tools.base.BaseTool",
    "crewai.tools.BaseTool", "crewai.tools.base_tool.BaseTool",
    "crewai_tools.BaseTool", "crewai_tools.tools.base_tool.BaseTool",
}


class Adapter(Protocol):
    def is_factory(self, symbol: str) -> bool: ...
    def registration(self, call: ast.Call) -> ast.expr | None: ...
    def is_tool_decorator(self, decorator: ast.expr, aliases: dict[str, str]) -> bool: ...
    def invocation(self, call: ast.Call, awaited: bool, symbol: str | None) -> tuple[str, ast.expr | None] | None: ...


class LangChain:
    methods = {
        "invoke", "ainvoke", "batch", "abatch", "batch_as_completed",
        "abatch_as_completed", "stream", "astream", "astream_events", "astream_log",
    }

    def is_factory(self, symbol):
        return symbol in {"create_agent", "langchain.agents.create_agent"}

    def registration(self, call):
        return next((kw.value for kw in call.keywords if kw.arg == "tools"),
                    call.args[1] if len(call.args) > 1 else None)

    def is_tool_decorator(self, decorator, aliases):
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        return qualified(target, aliases) in {
            "tool", "langchain.tools.tool", "langchain_core.tools.tool",
        }

    def invocation_name(self, call):
        method = call.func
        if (isinstance(method, ast.Attribute) and isinstance(method.value, ast.Name)
                and method.attr in self.methods):
            return method.value.id, method.attr
        return None

    def invocation(self, call, awaited, symbol):
        invocation = self.invocation_name(call)
        if not invocation or invocation[1] != ("ainvoke" if awaited else "invoke"):
            return None
        payload = call.args[0] if call.args else next(
            (kw.value for kw in call.keywords if kw.arg == "input"), None)
        return invocation[0], payload


LANGCHAIN = LangChain()


class OpenAI:
    def is_factory(self, symbol):
        return symbol == "agents.Agent"

    def registration(self, call):
        if call.args or any(keyword.arg is None for keyword in call.keywords):
            return None
        return next((kw.value for kw in call.keywords if kw.arg == "tools"), ast.List(elts=[]))

    def is_tool_decorator(self, decorator, aliases):
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        return qualified(target, aliases) in {
            "agents.function_tool", "agents.tool.function_tool", "agents.decorators.tool",
        }

    def invocation(self, call, awaited, symbol):
        if symbol != ("agents.Runner.run" if awaited else "agents.Runner.run_sync"):
            return None
        keywords = {kw.arg: kw.value for kw in call.keywords}
        agent = call.args[0] if call.args else keywords.get("starting_agent")
        if not isinstance(agent, ast.Name):
            return None
        payload = call.args[1] if len(call.args) > 1 else keywords.get("input")
        return agent.id, payload


OPENAI = OpenAI()


class PydanticAI:
    def dependencies(self, fn, deps_type, classes):
        """Resolve direct dependencies and one typed field on local dependency containers."""
        positional = fn.args.posonlyargs + fn.args.args
        if not positional:
            return {}
        annotation = positional[0].annotation
        if not deps_type and isinstance(annotation, ast.Subscript) and isinstance(annotation.slice, ast.Name):
            deps_type = annotation.slice.id
        container = classes.get(deps_type)
        if not container:
            return {}
        owners = {"@tool.deps": container}
        for stmt in container.body:
            if (isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name)
                    and isinstance(stmt.annotation, ast.Name) and stmt.annotation.id in classes):
                owners[f"@tool.deps.{stmt.target.id}"] = classes[stmt.annotation.id]
        return {f"{path}.{method.name}": method
                for path, owner in owners.items() for method in owner.body
                if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef))}


    def is_factory(self, symbol):
        return symbol == "pydantic_ai.Agent"

    def registration(self, call):
        if any(kw.arg is None or kw.arg == "toolsets" for kw in call.keywords):
            return None
        return next((kw.value for kw in call.keywords if kw.arg == "tools"), ast.List(elts=[]))

    def tool_method(self, decorator):
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)
                and target.attr in {"tool", "tool_plain"}):
            return target
        return None

    def is_tool_decorator(self, decorator, aliases):
        return self.tool_method(decorator) is not None

    def invocation(self, call, awaited, symbol):
        method = call.func
        if not isinstance(method, ast.Attribute) or not isinstance(method.value, ast.Name):
            return None
        if method.attr != ("run" if awaited else "run_sync"):
            return None
        prompt = call.args[0] if call.args else next(
            (kw.value for kw in call.keywords if kw.arg == "user_prompt"), None)
        return method.value.id, prompt


PYDANTIC = PydanticAI()
