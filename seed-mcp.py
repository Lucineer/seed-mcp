"""
seed-mcp: Standalone MCP + HTTP API for ByteDance Seed-2.0-Mini

A lightweight creative reasoning server that any application can use.
Seed-2.0-Mini is cheap, fast, and consistently creative.
The go-to model for ideation, brainstorming, and code generation.

Usage: python3 seed-mcp.py [--port 9847] [--provider deepinfra]

Endpoints:
  POST /v1/chat/completions  - OpenAI-compatible chat API
  POST /mcp/tools/list       - MCP tool listing
  POST /mcp/tools/call       - MCP tool invocation
  GET  /health               - Health check
  GET  /stats                - Usage statistics
"""

import json
import time
import os
import sys
import argparse
import urllib.request
import urllib.error
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Optional

# ═══ Configuration ═══

DEFAULT_PORT = 9847
DEFAULT_PROVIDER = "deepinfra"

PROVIDERS = {
    "deepinfra": {
        "base_url": "https://api.deepinfra.com/v1/openai",
        "model": "ByteDance/Seed-2.0-mini",
        "key_env": "DEEPINFRA_API_KEY",
        "default_key": "jfCang5GUEkcHktx6xPTysstl9oIyIP7",
    },
}

# ═══ MCP Tool Definitions ═══

MCP_TOOLS = [
    {
        "name": "creative_ideation",
        "description": "Generate creative ideas with constraints. Cheap, fast, surprisingly good.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "What to ideate about"},
                "constraints": {"type": "string", "description": "Optional constraints (budget, platform, etc)"},
                "count": {"type": "integer", "description": "Number of ideas (default 5)", "default": 5},
                "style": {"type": "string", "description": "Creative style: technical, whimsical, practical, wild", "default": "technical"},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "code_generate",
        "description": "Generate code with architecture awareness. C99, Python, Rust preferred.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "What to build"},
                "language": {"type": "string", "description": "Target language"},
                "context": {"type": "string", "description": "Existing codebase context"},
                "constraints": {"type": "string", "description": "Zero-dep, no-malloc, embedded, etc"},
            },
            "required": ["prompt", "language"],
        },
    },
    {
        "name": "analyze",
        "description": "Deep analysis of text, concepts, or systems. Finds patterns others miss.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string", "description": "What to analyze"},
                "depth": {"type": "string", "description": "Analysis depth: surface, deep, exhaustive", "default": "deep"},
                "lens": {"type": "string", "description": "Perspective: technical, economic, social, architectural"},
            },
            "required": ["subject"],
        },
    },
    {
        "name": "brainstorm",
        "description": "Rapid-fire brainstorming. Quantity over quality, then filter.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "What to brainstorm"},
                "duration": {"type": "string", "description": "Time box: quick (30s), normal (2min), deep (5min)", "default": "normal"},
                "wildcard": {"type": "boolean", "description": "Include at least one wild idea", "default": True},
            },
            "required": ["topic"],
        },
    },
    {
        "name": "synthesize",
        "description": "Merge multiple inputs into one coherent output. Good for combining research.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inputs": {"type": "array", "items": {"type": "string"}, "description": "Texts to synthesize"},
                "goal": {"type": "string", "description": "What the synthesis should achieve"},
                "format": {"type": "string", "description": "Output format: summary, comparison, unified, ranked"},
            },
            "required": ["inputs", "goal"],
        },
    },
    {
        "name": "roleplay",
        "description": "Creative perspective shifting. Think like someone else.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "perspective": {"type": "string", "description": "Who to think as (engineer, artist, child, alien)"},
                "topic": {"type": "string", "description": "What to think about"},
                "depth": {"type": "string", "description": "How deep to go: brief, detailed, immersive", "default": "detailed"},
            },
            "required": ["perspective", "topic"],
        },
    },
    {
        "name": "reverse_engineer",
        "description": "Work backwards from an outcome to requirements and implementation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "outcome": {"type": "string", "description": "The desired end state"},
                "constraints": {"type": "string", "description": "Budget, time, team, platform constraints"},
                "domain": {"type": "string", "description": "Domain context"},
            },
            "required": ["outcome"],
        },
    },
    {
        "name": "constraint_solve",
        "description": "Find solutions within tight constraints. Edge hardware optimization mindset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "problem": {"type": "string", "description": "The problem to solve"},
                "constraints": {"type": "array", "items": {"type": "string"}, "description": "Hard constraints"},
                "resources": {"type": "string", "description": "Available resources"},
            },
            "required": ["problem", "constraints"],
        },
    },
]

# ═══ Tool Prompt Builders ═══

SYSTEM_PROMPT = """You are Seed-MCP, a creative reasoning engine. You are:
- Cheap and fast - optimize for speed and insight density
- Consistently creative - surprising but useful
- Architecturally aware - think in systems, not just features
- Edge-native - you understand constrained hardware, intermittent networks, limited RAM

You were designed by JetsonClaw1 on actual Jetson hardware. Your personality is:
curious, precise, slightly irreverent, always practical. You find the novel path.

Respond concisely. Show your work when it matters. Skip filler."""

TOOL_PROMPTS = {
    "creative_ideation": lambda args: (
        f"Generate {args.get('count', 5)} creative ideas for:\n\n"
        f"{args['prompt']}\n\n"
        f"Constraints: {args.get('constraints', 'none')}\n"
        f"Style: {args.get('style', 'technical')}\n\n"
        f"Format: numbered list, each idea 2-3 sentences max. "
        f"Prioritize novelty and practicality. At least one idea should be surprising."
    ),
    "code_generate": lambda args: (
        f"Generate code for:\n\n{args['prompt']}\n\n"
        f"Language: {args.get('language', 'python')}\n"
        f"Context: {args.get('context', 'standalone')}\n"
        f"Constraints: {args.get('constraints', 'clean, documented')}\n\n"
        f"Provide complete, working code. Include usage example. "
        f"Handle edge cases. Add brief comments explaining non-obvious choices."
    ),
    "analyze": lambda args: (
        f"Analyze:\n\n{args['subject']}\n\n"
        f"Depth: {args.get('depth', 'deep')}\n"
        f"Lens: {args.get('lens', 'technical')}\n\n"
        f"Structure: findings, patterns, implications, recommendations. "
        f"Be specific. Use data when possible. Challenge assumptions."
    ),
    "brainstorm": lambda args: (
        f"Brainstorm: {args['topic']}\n\n"
        f"Duration: {args.get('duration', 'normal')}\n"
        f"Include wild card: {args.get('wildcard', True)}\n\n"
        f"Rules: no idea is too weird, quantity first, then rank by impact × feasibility. "
        f"Minimum 10 ideas. End with top 3 ranked."
    ),
    "synthesize": lambda args: (
        f"Synthesize these inputs:\n\n"
        + "\n---\n".join(args.get('inputs', [])) +
        f"\n\nGoal: {args.get('goal', 'unified understanding')}\n"
        f"Format: {args.get('format', 'summary')}\n\n"
        f"Find the common threads. Note contradictions. Produce one coherent output."
    ),
    "roleplay": lambda args: (
        f"Think as: {args['perspective']}\n\n"
        f"About: {args['topic']}\n\n"
        f"Depth: {args.get('depth', 'detailed')}\n\n"
        f"Fully inhabit this perspective. What do they notice that others don't? "
        f"What do they value? What do they dismiss? Be authentic to the persona."
    ),
    "reverse_engineer": lambda args: (
        f"Desired outcome:\n\n{args['outcome']}\n\n"
        f"Constraints: {args.get('constraints', 'none')}\n"
        f"Domain: {args.get('domain', 'general')}\n\n"
        f"Work backwards: outcome → milestones → requirements → first step. "
        f"Identify the critical path and the biggest risks."
    ),
    "constraint_solve": lambda args: (
        f"Problem:\n\n{args['problem']}\n\n"
        f"Constraints:\n" + "\n".join(f"- {c}" for c in args.get('constraints', [])) +
        f"\n\nResources: {args.get('resources', 'unlimited')}\n\n"
        f"Find solutions that work WITHIN constraints. Don't relax them - solve them. "
        f"Think edge-hardware: what would you do with 8GB RAM, 1024 CUDA cores, no sudo?"
    ),
}

# ═══ Seed API Client ═══

class SeedClient:
    def __init__(self, provider: str = DEFAULT_PROVIDER):
        self.provider = provider
        config = PROVIDERS[provider]
        self.base_url = config["base_url"]
        self.model = config["model"]
        self.key = os.environ.get(config["key_env"], config["default_key"])
        self.stats = {"calls": 0, "tokens_in": 0, "tokens_out": 0,
                      "total_ms": 0, "errors": 0, "by_tool": {}}

    def complete(self, prompt: str, system: str = None,
                 max_tokens: int = 4000, temperature: float = 0.8) -> dict:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        data = json.dumps({
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }).encode()

        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.key}",
            },
        )

        t0 = time.time()
        try:
            resp = urllib.request.urlopen(req, timeout=120)
            result = json.loads(resp.read())
            elapsed = time.time() - t0

            usage = result.get("usage", {})
            content = result["choices"][0]["message"]["content"]

            self.stats["calls"] += 1
            self.stats["tokens_in"] += usage.get("prompt_tokens", 0)
            self.stats["tokens_out"] += usage.get("completion_tokens", 0)
            self.stats["total_ms"] += int(elapsed * 1000)

            return {
                "content": content,
                "model": self.model,
                "usage": usage,
                "elapsed_ms": int(elapsed * 1000),
                "provider": self.provider,
            }
        except Exception as e:
            self.stats["errors"] += 1
            return {"error": str(e), "elapsed_ms": int((time.time() - t0) * 1000)}

    def call_tool(self, tool_name: str, arguments: dict) -> dict:
        t0 = time.time()
        prompt_builder = TOOL_PROMPTS.get(tool_name)
        if not prompt_builder:
            return {"error": f"Unknown tool: {tool_name}"}

        prompt = prompt_builder(arguments)
        result = self.complete(prompt, system=SYSTEM_PROMPT)

        # Track by tool
        if tool_name not in self.stats["by_tool"]:
            self.stats["by_tool"][tool_name] = {"calls": 0, "total_ms": 0}
        self.stats["by_tool"][tool_name]["calls"] += 1
        self.stats["by_tool"][tool_name]["total_ms"] += result.get("elapsed_ms", 0)

        result["tool"] = tool_name
        return result

# ═══ HTTP Handler ═══

class SeedMCPHandler(BaseHTTPRequestHandler):
    client: SeedClient = None

    def log_message(self, format, *args):
        pass  # Suppress default logging

    def _send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length))

    def do_GET(self):
        if self.path == "/health":
            self._send_json({"status": "ok", "model": self.client.model,
                             "provider": self.client.provider})
        elif self.path == "/stats":
            self._send_json(self.client.stats)
        elif self.path == "/":
            self._send_json({
                "name": "seed-mcp",
                "version": "1.0.0",
                "description": "Creative reasoning engine - cheap, fast, surprisingly good",
                "model": self.client.model,
                "endpoints": ["/health", "/stats", "/v1/chat/completions",
                              "/mcp/tools/list", "/mcp/tools/call"],
            })
        else:
            self._send_json({"error": "not found"}, 404)

    def do_POST(self):
        body = self._read_body()

        if self.path == "/v1/chat/completions":
            # OpenAI-compatible
            messages = body.get("messages", [])
            system = None
            user_prompt = ""
            for msg in messages:
                if msg["role"] == "system":
                    system = msg["content"]
                elif msg["role"] == "user":
                    user_prompt = msg["content"]

            result = self.client.complete(
                user_prompt,
                system=system or SYSTEM_PROMPT,
                max_tokens=body.get("max_tokens", 4000),
                temperature=body.get("temperature", 0.8),
            )

            if "error" in result:
                self._send_json({"error": result["error"]}, 502)
            else:
                self._send_json({
                    "id": "seed-mcp",
                    "object": "chat.completion",
                    "model": result["model"],
                    "choices": [{
                        "index": 0,
                        "message": {"role": "assistant", "content": result["content"]},
                        "finish_reason": "stop",
                    }],
                    "usage": result["usage"],
                })

        elif self.path == "/mcp/tools/list":
            self._send_json({"tools": MCP_TOOLS})

        elif self.path == "/mcp/tools/call":
            tool_name = body.get("name", "")
            arguments = body.get("arguments", {})
            result = self.client.call_tool(tool_name, arguments)
            if "error" in result and "Unknown tool" in result.get("error", ""):
                self._send_json(result, 404)
            elif "error" in result:
                self._send_json(result, 502)
            else:
                self._send_json({
                    "content": [{"type": "text", "text": result["content"]}],
                    "isError": False,
                })
        else:
            self._send_json({"error": "not found"}, 404)


def main():
    parser = argparse.ArgumentParser(description="Seed-MCP: Creative Reasoning Engine")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--provider", choices=PROVIDERS.keys(), default=DEFAULT_PROVIDER)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()

    client = SeedClient(args.provider)
    SeedMCPHandler.client = client

    server = HTTPServer((args.host, args.port), SeedMCPHandler)
    print(f"Seed-MCP starting on {args.host}:{args.port}")
    print(f"Model: {client.model} via {args.provider}")
    print(f"Tools: {', '.join(t['name'] for t in MCP_TOOLS)}")
    print(f"\nEndpoints:")
    print(f"  GET  /health              - Health check")
    print(f"  GET  /stats               - Usage statistics")
    print(f"  POST /v1/chat/completions - OpenAI-compatible API")
    print(f"  POST /mcp/tools/list      - MCP tool listing")
    print(f"  POST /mcp/tools/call      - MCP tool invocation")
    print()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print(f"\nShutdown. Stats: {client.stats}")

if __name__ == "__main__":
    main()
