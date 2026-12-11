"""Starts the three MCP servers (stdio) and calls their tools with retry. Agents never import the servers directly."""
import asyncio, json, os, sys
from contextlib import AsyncExitStack
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
SERVERS = {"helpdesk_kb": "mcp_servers.helpdesk_kb", "crm_db": "mcp_servers.crm_db", "refund_policy": "mcp_servers.refund_policy"}
HIDDEN_ARGS = {"as_of"}  # injected from the request time; the LLM must not invent it


def schema_of(tool):
    """mcp 2.x uses input_schema, 1.x inputSchema."""
    return getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None) or {}


class ToolFailure(Exception):
    pass


class Hub:
    def __init__(self):
        self.sessions, self.stacks, self.tools = {}, {}, {}  # tools: server -> [mcp Tool]
        self.owner = {}  # tool name -> server

    async def _open(self, name):
        env = dict(os.environ)
        env.setdefault("DATA_DB", str(ROOT / "data" / "saathi.db"))
        env.setdefault("DOCS_DIR", str(ROOT / "data" / "docs"))
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        params = StdioServerParameters(command=sys.executable, args=["-m", SERVERS[name]], env=env, cwd=str(ROOT))
        stack = AsyncExitStack()
        read, write = await stack.enter_async_context(stdio_client(params))
        sess = await stack.enter_async_context(ClientSession(read, write))
        await sess.initialize()
        self.stacks[name], self.sessions[name] = stack, sess
        return sess

    async def start(self):
        for name in SERVERS:
            sess = await self._open(name)
            self.tools[name] = (await sess.list_tools()).tools
            for t in self.tools[name]:
                self.owner[t.name] = name

    async def close(self):
        for st in self.stacks.values():
            try:
                await st.aclose()
            except BaseException:
                pass

    def openai_tools(self, servers):
        out = []
        for s in servers:
            for t in self.tools[s]:
                schema = json.loads(json.dumps(schema_of(t)))
                for a in HIDDEN_ARGS:
                    schema.get("properties", {}).pop(a, None)
                    if a in schema.get("required", []):
                        schema["required"].remove(a)
                out.append({"type": "function", "function": {"name": t.name, "description": t.description or "", "parameters": schema}})
        return out

    async def call(self, tool, args, as_of, retries=2):
        """Call a tool; retry on failure; raise ToolFailure if it still fails. Returns (result_dict, attempts)."""
        server = self.owner.get(tool)
        if not server:
            raise ToolFailure(f"unknown tool {tool}")
        props = schema_of(next(t for t in self.tools[server] if t.name == tool)).get("properties", {})
        args = {k: v for k, v in (args or {}).items() if k in props}
        if "as_of" in props:
            args["as_of"] = as_of
        last = None
        for attempt in range(1, retries + 2):
            try:
                res = await asyncio.wait_for(self.sessions[server].call_tool(tool, args), timeout=30)
                text = "".join(getattr(c, "text", "") for c in res.content)
                if (getattr(res, "is_error", None) or getattr(res, "isError", False)):
                    raise RuntimeError(text or "tool error")
                try:
                    data = (getattr(res, "structured_content", None) or getattr(res, "structuredContent", None)) if (getattr(res, "structured_content", None) or getattr(res, "structuredContent", None)) else json.loads(text)
                except ValueError:
                    data = {"text": text}
                if isinstance(data, dict) and set(data) == {"result"} and isinstance(data["result"], dict):
                    data = data["result"]
                return data, attempt
            except Exception as e:
                last = e
                await asyncio.sleep(0.3 * attempt)
                if attempt <= retries and not isinstance(e, RuntimeError):  # connection problem -> restart that server
                    try:
                        await self._open(server)
                    except Exception:
                        pass
        raise ToolFailure(f"{tool} failed after {retries + 1} attempts: {last}")
