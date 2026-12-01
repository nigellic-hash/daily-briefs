"""每日新闻要点（综合版）——采集 + LLM 筛选 + 渲染 HTML。"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (fetch_aihot, search, llm_json, beijing_date_str,
                    beijing_date_cn, write_json)
from render import render_news, save_html

OUT_DIR = os.environ.get("OUT_DIR", "output")

SYSTEM_PROMPT = """你是一位为金融机构数字化转型产品经理李楚服务的简报编辑。他把控客户中心系统、反洗钱合规、监管汇报。

你能拿到两类原始素材：AI 资讯条目（来自 aihot）和联网搜索到的新闻条目（每条含标题、来源、摘要、链接、维度标签）。你的任务是从中筛选出真正有信息量的事实性新闻，生成一份综合日报。

硬性规则：
1. 只能使用素材里实际出现的事实。禁止虚构任何事件、数字、机构、链接。摘要必须能在素材中找到依据，不得夸大。
2. 卡片总数不超过 12 条，且按四个区块组织：AI 资讯、金融与合规、宏观财经、生活与科技。区块内条目数：AI 资讯 3-5 条，其余区块合计 5-9 条；某区块确无重要新闻可留空。
3. 每条卡片的 summary 不超过 60 个中文字，只陈述事实，不加评论。
4. 来源、链接必须原样取自素材，不得改写或编造。
5. 禁用模糊、色情、暴力内容。
6. 全局连续编号由渲染器负责，你不用输出编号。

输出严格的 JSON（不要任何解释文字），结构如下：
{
  "sections": [
    {"key":"ai","name":"AI 资讯","accent":"#5b4bd6","items":[
       {"tag":"模型发布|产品发布|行业新闻|论文观点","source":"媒体名","url":"原文链接","title":"一句话标题","summary":"不超过60字事实摘要"}
    ]},
    {"key":"fin","name":"金融与合规","accent":"#8c1d2b","items":[
       {"tag":"信托资管|监管合规|数据信创","source":"...","url":"...","title":"...","summary":"..."}
    ]},
    {"key":"macro","name":"宏观财经","accent":"#1f6f5c","items":[
       {"tag":"宏观经济|货币政策|个人理财","source":"...","url":"...","title":"...","summary":"..."}
    ]},
    {"key":"life","name":"生活与科技","accent":"#b06a12","items":[
       {"tag":"深圳民生|科技数码","source":"...","url":"...","title":"...","summary":"..."}
    ]}
  ],
  "meta": {"time_window":"过去24小时","queries":"本次使用的查询词，用顿号分隔"}
}"""

SEARCH_QUERIES = [
    ("信托资管", "信托业 政策 同业创新 行业数据 2026"),
    ("金融监管", "金融监管总局 人民银行 证监会 新规 处罚 反洗钱 受益所有人"),
    ("数据信创", "数据安全法 个人信息保护法 执行 信创 国产化替代"),
    ("宏观财经", "LPR CPI 社融 最新数据 定存利率 储蓄险"),
    ("深圳民生", "深圳 天气预警 交通 政务便民 最新"),
    ("科技数码", "NAS AI应用 消费电子 大新闻 最新"),
]


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    date_iso = beijing_date_str()
    date_cn = beijing_date_cn()

    print("[1/3] 抓取 AI 资讯…")
    ai_items = fetch_aihot(window="24h", limit=30)
    print(f"  aihot 返回 {len(ai_items)} 条")

    print("[2/3] 抓取其他维度新闻…")
    searched = []
    queries_used = []
    for tag, q in SEARCH_QUERIES:
        try:
            rows = search(q, max_results=5, topic="news", days=2)
            for r in rows:
                r["tag"] = tag
            searched.extend(rows)
            queries_used.append(q)
            print(f"  [{tag}] {len(rows)} 条")
        except Exception as e:
            print(f"  [{tag}] 搜索失败：{e}")

    # 喂给 LLM 的原始素材（压缩：限制每条摘要长度，控制 token）
    def slim(items):
        return [{
            "title": it["title"][:120],
            "source": it["source"],
            "url": it["url"],
            "summary": it["summary"][:280],
        } for it in items]

    material = {
        "ai_items": slim(ai_items),
        "searched_items": slim(searched),
    }
    write_json(os.path.join(OUT_DIR, f"_material_{date_iso}.json"), material)

    print("[3/3] LLM 筛选并生成简报…")
    user_prompt = (
        f"今天是 {date_cn}（北京时间）。以下是采集到的原始素材，请按系统指令筛选生成 JSON：\n\n"
        + json.dumps(material, ensure_ascii=False)[:60000]
    )
    data = llm_json(SYSTEM_PROMPT, user_prompt, max_tokens=7000)
    if "meta" not in data:
        data["meta"] = {}
    data["meta"]["queries"] = "、".join(queries_used)
    data["meta"].setdefault("time_window", "过去24小时（AI 资讯取 aihot 24h 精选，其余新闻取近2天）")

    write_json(os.path.join(OUT_DIR, f"_report_{date_iso}.json"), data)
    html = render_news(data, date_cn, date_iso)
    target = os.path.join(OUT_DIR, f"每日新闻要点_{date_iso}.html")
    save_html(target, html)
    print(f"完成：{target}（{len(html)} 字节）")


if __name__ == "__main__":
    main()
