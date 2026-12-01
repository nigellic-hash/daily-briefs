"""公共工具：aihot 抓取、联网搜索、LLM 调用、JSON 解析、时间处理。

所有外部凭证从环境变量读取（GitHub Actions Secrets 注入），代码里不落任何 key。
"""

import json
import os
import re
from datetime import datetime, timezone, timedelta

import requests

BEIJING_TZ = timezone(timedelta(hours=8))

AIHOT_BASE = "https://aihot.news"


def beijing_now():
    """返回北京时间的 datetime。"""
    return datetime.now(BEIJING_TZ)


def beijing_date_str():
    return beijing_now().strftime("%Y-%m-%d")


def beijing_date_cn():
    now = beijing_now()
    weekdays = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
    return f"{now.year}年{now.month}月{now.day}日 {weekdays[now.weekday()]}"


def get_env(name, required=True):
    val = os.environ.get(name, "").strip()
    if required and not val:
        raise RuntimeError(f"缺少环境变量 {name}，请在仓库 Settings → Secrets and variables → Actions 中配置")
    return val


# ---------- AI 资讯 ----------

def fetch_aihot(window="24h", limit=30, category=None, q=None):
    """调用 aihot v1 items 接口，匿名只读；站点只发压缩内容，必须带 Accept-Encoding。"""
    params = {"mode": "selected", "window": window, "limit": limit}
    if category:
        params["category"] = category
    if q:
        params["q"] = q
    resp = requests.get(
        f"{AIHOT_BASE}/api/v1/items",
        params=params,
        headers={"Accept": "application/json", "Accept-Encoding": "gzip, deflate", "User-Agent": "daily-briefs/1.0"},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    items = []
    for it in data.get("items", []):
        items.append({
            "title": it.get("title") or "",
            "summary": it.get("summary") or "",
            "source": (it.get("source") or {}).get("name") or "",
            "url": (it.get("links") or {}).get("original") or (it.get("links") or {}).get("aihot") or "",
            "category": it.get("category") or "",
            "published_at": it.get("publishedAt") or it.get("discoveredAt") or "",
        })
    return items


def fetch_aihot_hot_topics():
    resp = requests.get(
        f"{AIHOT_BASE}/api/v1/hot-topics",
        headers={"Accept": "application/json", "Accept-Encoding": "gzip, deflate", "User-Agent": "daily-briefs/1.0"},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json().get("items", [])


# ---------- 联网搜索（Tavily） ----------

def search(query, max_results=6, topic="news", days=3):
    """通过 Tavily 搜索。需要 TAVILY_API_KEY。"""
    key = get_env("TAVILY_API_KEY")
    payload = {
        "api_key": key,
        "query": query,
        "max_results": max_results,
        "topic": topic,
        "days": days,
        "search_depth": "basic",
        "include_answer": False,
    }
    resp = requests.post("https://api.tavily.com/search", json=payload, timeout=45)
    resp.raise_for_status()
    results = []
    for r in resp.json().get("results", []):
        results.append({
            "title": r.get("title") or "",
            "summary": r.get("content") or "",
            "source": _host_of(r.get("url") or ""),
            "url": r.get("url") or "",
        })
    return results


def _host_of(url):
    m = re.match(r"https?://([^/]+)", url or "")
    return m.group(1) if m else ""


# ---------- LLM（OpenAI 兼容接口） ----------

def llm_json(system_prompt, user_prompt, temperature=0.3, max_tokens=6000):
    """调用 OpenAI 兼容的 chat completions，要求返回 JSON。"""
    base = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1").strip().rstrip("/")
    key = get_env("LLM_API_KEY")
    model = os.environ.get("LLM_MODEL", "deepseek-chat").strip()

    resp = requests.post(
        f"{base}/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        },
        timeout=180,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    return parse_json(content)


def parse_json(text):
    """从可能带 ```json 包裹或前后缀的文本里提取 JSON。"""
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start:end + 1])
        raise


def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
