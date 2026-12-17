"""Use the tool environment's MCP SDK to wait for both protocol replies."""

import asyncio
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    server = StdioServerParameters(
        command=sys.executable, args=[sys.argv[1]], env={"SPECULAR_ROOT": os.environ["SPECULAR_ROOT"]}
    )
    async with stdio_client(server) as streams, ClientSession(*streams) as session:
        await session.initialize()
        assert (await session.list_tools()).tools


if __name__ == "__main__":
    asyncio.run(main())
