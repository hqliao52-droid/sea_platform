# app/utils/fetch_full_text.py
"""网页正文抓取工具。

策略：
1. 优先用 httpx.AsyncClient 异步抓取（带连接/读取超时、跟随重定向）；
2. 失败后使用 async_playwright 异步渲染兜底（带加载超时）；
3. 对外只暴露 fetch_full_text(url)，约定**永不向上抛异常**，统一返回
   {"status": "success" | "fail", "content": str}，由调用方决定失败时是否继续。

这样 RSS worker 抓正文失败时不会阻断 news_detail 入库，in_full_page 留空，
后续可按 in_full_page IS NULL 补抓。
"""

import re
from contextlib import suppress
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from app.utils.log import logger

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

# 抓取超时：连接 5s、读 12s、写 5s、连接池 5s；整体由 httpx 各阶段超时控制
HTTP_TIMEOUT = httpx.Timeout(connect=5.0, read=12.0, write=5.0, pool=5.0)
# Playwright 页面加载超时
PLAYWRIGHT_TIMEOUT_MS = 30_000
# networkidle 只是尽力等待，等不到不算失败
NETWORK_IDLE_TIMEOUT_MS = 5_000

DEFAULT_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

# 注意：统一按小写匹配
ANTI_BOT_MARKERS = ("百度安全验证", "安全验证", "captcha")


def _fail(reason: str) -> dict:
    return {"status": "fail", "content": reason}


def _is_valid_url(url) -> bool:
    if not isinstance(url, str) or not url.strip():
        return False
    parsed = urlparse(url.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _looks_like_antibot(text: str) -> bool:
    if not text:
        return False
    low = text.lower()
    return any(marker in low for marker in ANTI_BOT_MARKERS)


def _decode_for_check(raw: bytes) -> str:
    """用于反爬关键字检查：依次按 utf-8 / gb18030 宽松解码，避免编码误判。"""
    parts = []
    for encoding in ("utf-8", "gb18030"):
        with suppress(LookupError):
            parts.append(raw.decode(encoding, errors="ignore"))
    return "\n".join(parts)


async def fetch_full_text(url: str) -> dict:
    """抓取网页正文：httpx 优先，失败后 Playwright 兜底。

    无论网络、超时、反爬、解析还是浏览器异常，都返回 status=fail，
    不向上抛出异常，保证调用方（RSS worker 写 news_detail）不被阻断。
    """
    if not _is_valid_url(url):
        return _fail("无效的 URL")

    url = url.strip()

    # 1. 先尝试 httpx（异步 + 超时）
    result = await fetch_by_httpx(url)
    if result.get("status") == "success":
        return result

    # 2. httpx 失败，异步 Playwright 兜底
    logger.warning(f"httpx 抓取失败，切换 Playwright：{url} | {result.get('content')}")
    result = await fetch_by_playwright(url)
    if result.get("status") == "success":
        return result

    logger.warning(f"Playwright 抓取失败：{url} | {result.get('content')}")
    return result


async def fetch_by_httpx(url: str) -> dict:
    """使用 httpx.AsyncClient 抓取，带超时并跟随重定向。"""
    try:
        async with httpx.AsyncClient(
            timeout=HTTP_TIMEOUT,
            follow_redirects=True,
            headers=DEFAULT_HEADERS,
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()

            raw = resp.content
            if _looks_like_antibot(_decode_for_check(raw)):
                return _fail("触发反爬")

            # 传入 bytes，让 BeautifulSoup 根据 meta/BOM 自动识别编码（避免 GBK 页面乱码）
            return extract_content(raw)
    except httpx.TimeoutException as e:
        return _fail(f"httpx 请求超时: {e}")
    except httpx.HTTPStatusError as e:
        return _fail(f"httpx HTTP 状态异常: {e.response.status_code}")
    except httpx.HTTPError as e:
        return _fail(f"httpx 请求失败: {e}")
    except Exception as e:
        return _fail(f"httpx 抓取失败: {e}")


async def fetch_by_playwright(url: str) -> dict:
    """使用 async_playwright 渲染页面后取 HTML。"""
    try:
        from playwright.async_api import async_playwright
    except Exception as e:  # 未安装 / 导入失败
        return _fail(f"Playwright 不可用: {e}")

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=["--disable-blink-features=AutomationControlled"],
            )
            try:
                context = await browser.new_context(
                    user_agent=USER_AGENT,
                    locale="zh-CN",
                )
                try:
                    page = await context.new_page()
                    try:
                        await page.goto(
                            url,
                            wait_until="domcontentloaded",
                            timeout=PLAYWRIGHT_TIMEOUT_MS,
                        )
                        # 长连接页面可能永远到不了 networkidle，超时忽略即可
                        with suppress(Exception):
                            await page.wait_for_load_state(
                                "networkidle", timeout=NETWORK_IDLE_TIMEOUT_MS
                            )
                        html = await page.content()
                    finally:
                        with suppress(Exception):
                            await page.close()
                finally:
                    with suppress(Exception):
                        await context.close()
            finally:
                with suppress(Exception):
                    await browser.close()

        if _looks_like_antibot(html):
            return _fail("Playwright 仍触发安全验证")

        return extract_content(html)
    except Exception as e:
        return _fail(f"Playwright 抓取失败: {e}")


def extract_content(html):
    """从 HTML（str 或 bytes）中提取正文纯文本。"""
    if not html:
        return _fail("页面内容为空")

    soup = BeautifulSoup(html, "html.parser")

    # 清理无用标签
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "iframe"]):
        tag.decompose()

    common_selectors = [
        "article",
        ".article",
        "#article",
        ".content",
        "#content",
        ".post",
        ".entry",
        ".story",
        ".main-content",
        ".article-content",
        ".text",
        ".detail",
        ".news-content",
        ".pages_content",
        ".TRS_Editor",
        ".main",
        "#main",
        ".box-content",
        ".article-body",
        ".bjh-content",  # 百家号常见选择器
        ".mainContent",
    ]

    content = None

    for sel in common_selectors:
        tag = soup.select_one(sel)
        if tag and len(tag.get_text(strip=True)) > 20:
            content = tag.get_text("\n", strip=True)
            break

    # 自动识别最大正文块
    if not content:
        max_len = 0
        best_div = None
        for div in soup.find_all("div"):
            text = div.get_text(strip=True)
            if len(text) > 800 and len(text) > max_len:
                max_len = len(text)
                best_div = div
        if best_div:
            content = best_div.get_text("\n", strip=True)

    # 提取 p 标签兜底
    if not content:
        paragraphs = [
            p.get_text(strip=True)
            for p in soup.find_all("p")
            if len(p.get_text(strip=True)) > 10
        ]
        content = "\n".join(paragraphs)

    if not content:
        return _fail("未提取到正文")

    # 清理文本
    content = re.sub(r"\n+", "\n", content)
    content = re.sub(r"[ \t]+", " ", content).strip()

    if len(content) < 50:
        return _fail("文本长度过短")

    return {"status": "success", "content": content}


def clean_baijiahao_text(text: str) -> str:
    lines = text.split("\n")

    bad_keywords = [
        "百度首页",
        "登录",
        "搜索",
        "复制",
        "相关搜索",
        "评论",
        "发表",
        "作者最新文章",
        "换一换",
        "举报/反馈",
        "收藏",
        "分享",
        "微信好友",
        "新浪微博",
        "扫码",
        "设为首页",
        "©",
        "Baidu",
        "热",
        "新",
        "阅读",
        "分钟前",
        "关注",
    ]

    cleaned = []
    for line in lines:
        line = line.strip()

        # 过滤空行
        if not line:
            continue

        # 过滤短垃圾行
        if len(line) < 4:
            continue

        # 过滤关键词行
        if any(k in line for k in bad_keywords):
            continue

        # 过滤纯时间 / 数字
        if re.match(r"^\d+(:\d+)?$", line):
            continue

        cleaned.append(line)

    # 合并
    result = "\n".join(cleaned)

    # 再压缩多余换行
    result = re.sub(r"\n+", "\n", result).strip()

    return result
