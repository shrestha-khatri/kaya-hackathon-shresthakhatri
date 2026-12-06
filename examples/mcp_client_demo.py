"""Call BidProof the way Amber would: as an MCP server over stdio.

    python examples/mcp_client_demo.py
"""
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "samples" / "project_alpha"


async def main():
    params = StdioServerParameters(command=sys.executable, args=["-m", "bidproof.mcp_server"], cwd=str(ROOT))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("tools:", [t.name for t in tools.tools])
            res = await session.call_tool("evaluate_package", {
                "spec_path": str(PKG / "spec_26_24_13_switchboards.pdf"),
                "bid_paths": sorted(str(p) for p in PKG.glob("bid_*.pdf")),
                "datasheet_paths": sorted(str(p) for p in PKG.glob("datasheet_*.pdf")),
                "award_date": "2026-12-15",
            })
            data = json.loads(res.content[0].text)
            a = data["award"]
            print("decision:", a["decision"], "| vendor:", a["recommended_vendor"], "| confidence:", a["confidence"])
            for r in a["reasons"]:
                print(" -", r)


if __name__ == "__main__":
    asyncio.run(main())
