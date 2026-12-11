from __future__ import annotations

import asyncio

from langchain_core.tools import BaseTool, tool

from app.utils.log import logger

_BACKENDS = ("tavily", "duckduckgo")

def _make_tavily_tool(api_key: str) -> BaseTool:
    """创建基于 Tavily 的 web_search 工具。"""

    @tool("web_search")
    async def web_search(query: str, n: int = 5) -> list[dict]:
        """搜索互联网，适合查询最新信息、新闻、价格、文档和时效性事实。

        Args:
            query: A search-ready query that emphasises recency. Include
                terms like "latest", "news", dates, or time ranges.
            n: Number of results to return. Increase for complex topics.
        """
        try:
            from tavily import AsyncTavilyClient
        except ImportError as exc:
            raise ImportError(
                "tavily-python is required. Install with: uv add tavily-python"
            ) from exc

        logger.debug('Tavily search: "{}" (n={})', query, n)
        # 直连 tavily-python SDK（原生 async），不再经过已停止维护的
        # langchain-community 封装；api_key 显式传入，无需环境变量兜底。
        async with AsyncTavilyClient(api_key=api_key) as client:
            response = await client.search(
                query, max_results=n, search_depth="basic"
            )

        results = [
            {
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "content": item.get("content", ""),
            }
            for item in response.get("results", [])
        ]
        logger.debug("Tavily search returned {} results", len(results))
        return results

    return web_search


def _make_duckduckgo_tool() -> BaseTool:
    """创建基于 DuckDuckGo 的 web_search 工具。"""

    @tool("web_search")
    async def web_search(query: str, n: int = 5) -> list[dict]:
        """搜索互联网，适合查询最新信息、新闻、价格、文档和时效性事实。

        Args:
            query: A search-ready query that emphasises recency. Include
                terms like "latest", "news", dates, or time ranges.
            n: Number of results to return. Increase for complex topics.
        """
        try:
            from ddgs import DDGS
        except ImportError as exc:
            raise ImportError(
                "ddgs is required. Install with: uv add ddgs"
            ) from exc

        logger.debug('DuckDuckGo search: "{}" (n={})', query, n)

        # ddgs 9.x 只有同步接口，放到线程池里执行
        def _search() -> list[dict]:
            with DDGS() as ddgs:
                return ddgs.text(query, max_results=n)

        loop = asyncio.get_running_loop()
        raw = await loop.run_in_executor(None, _search)

        # ddgs 返回 list[dict]，键为 title / href / body
        results = [
            {
                "title": item.get("title", ""),
                "url": item.get("href", ""),
                "content": item.get("body", ""),
            }
            for item in raw
        ]
        logger.debug("DuckDuckGo search returned {} results", len(results))
        return results

    return web_search


def make_web_search_tool(
    provider: str,
    *,
    api_key: str = "",
) -> BaseTool:
    """按配置创建 web_search LangChain 工具。"""

    if provider == "tavily":
        try:
            if not api_key:
                raise ValueError(
                    "tavily search backend requires app.tools.web_search.tavily_api_key "
                    "or TAVILY_API_KEY to be set."
                )
            return _make_tavily_tool(api_key)
        except Exception as e:
            logger.error("Tavily search failed: {}", e)
            return _make_duckduckgo_tool()

    if provider == "duckduckgo":
        return _make_duckduckgo_tool()

    raise ValueError(
        f"Unknown search backend: {provider!r}. Choose one of: {', '.join(_BACKENDS)}."
    )
