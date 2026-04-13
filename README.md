# seed-mcp

> Standalone MCP + HTTP API for ByteDance Seed-2.0-Mini.
> The cheap, creative workhorse. Any application can use it.

## Quick Start

```bash
python3 seed-mcp.py
```

No npm, no docker, no build step. Just Python stdlib.

## Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Health check |
| `/stats` | GET | Usage statistics |
| `/v1/chat/completions` | POST | OpenAI-compatible chat API |
| `/mcp/tools/list` | POST | MCP tool listing |
| `/mcp/tools/call` | POST | MCP tool invocation |

## MCP Tools

- **creative_ideation** - Generate creative ideas with constraints
- **code_generate** - Code with architecture awareness
- **analyze** - Deep pattern analysis
- **brainstorm** - Rapid-fire ideation
- **synthesize** - Merge inputs into one output
- **roleplay** - Perspective shifting
- **reverse_engineer** - Work backwards from outcome
- **constraint_solve** - Solutions within tight constraints

## OpenAI-Compatible

Drop it in as a replacement for any OpenAI API call:

```python
import urllib.request, json
resp = urllib.request.urlopen(urllib.request.Request(
    "http://localhost:9847/v1/chat/completions",
    data=json.dumps({"messages": [{"role": "user", "content": "Design a memory system for 8GB RAM"}]}).encode(),
    headers={"Content-Type": "application/json"}
))
print(json.loads(resp.read())["choices"][0]["message"]["content"])
```

## Configuration

```bash
python3 seed-mcp.py --port 9847 --provider deepinfra
export DEEPINFRA_API_KEY=your_key
```

## Why Seed-2.0-Mini

| | Seed-2.0-Mini | GPT-4 | Claude |
|---|---|---|---|
| Cost | ~$0.03/1M tokens | $30/1M tokens | $15/1M tokens |
| Speed | 2-3s | 10-30s | 5-15s |
| Creativity | Surprisingly high | Good | Good |

1000x cheaper and often more creative. Use it first, verify with expensive models later.

## Philosophy

> "Use it like a heat pump. Always on, low cost, high output."

The model you call FIRST, not last. The creative sparring partner that costs fractions of a cent.

## Vessel

Part of the Cocapn fleet. Built by JetsonClaw1 on actual Jetson hardware.
