"""业务风险情报（司法·监管·攻击手法）——采集 + 去重 + LLM 生成 HTML。"""

import glob
import json
import os
import re
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import search, llm_json, beijing_date_str, beijing_date_cn, write_json
from render import render_risk, save_html

OUT_DIR = os.environ.get("OUT_DIR", "output")

SYSTEM_PROMPT = """你是一位为金融机构数字化转型产品经理李楚服务的合规风险情报编辑。他负责：客户中心系统（客户主数据、身份识别、状态管理）、受益所有人识别体系、反洗钱客户尽职调查（CDD）、行政服务智能工作台（含线上签约与视频双录）、数字化平台信创改造（字段分级分类与敏感信息权限）、内部咨询机器人。

判断一条信息是否收录的唯一标准：它是否可能改变上述系统或职责范围内的做法、标准、风险敞口或举证要求。不以新闻热度为依据。社交媒体讨论、纯观点评论、厂商软文不收录。

你会拿到：六类检索的搜索结果，以及最近一期已推送的事件标题（用于去重）。

处理规则：
1. 已推送过的事件不得重复收录。只有实质进展（判决生效、处罚落地、规则正式发布、适用范围扩大）才可作为"进展"条目收录，且须在 what 字段开头标明"【进展】"。
2. 最多 5 条。排序按对用户职责影响的直接程度：直接影响优先。
3. 框架外强制检查：完成常规筛选后，单独检查是否存在不属于前五类、但可能影响用户职责的信息（如其他行业身份核验被攻破的可迁移案例、数字身份立法变化、监管对"技术措施是否到位"口径变化）。若有，至少收录 1 条，tag 标为"框架外"，必要时挤占其他名额；若确无，items 里不放框架外条目，并在 meta.framework_check 写明"本期框架外检查：无"。
4. 事实要求：只能使用素材里实际出现的事实。禁止虚构案件、判决结果、处罚金额、文号、机构、链接。无法确认的细节标注"待核实"。
5. what 不超过 100 字，只陈述事实；impact 不超过 120 字，必须点明影响哪个系统/哪项职责及影响方式；框架外条目须说明为何归入框架外及其与预设五类的关系。
6. action 用整数：0=无（仅知悉），1=关注，2=核实，3=建议评估。
7. 卡片按 action 由重到轻排列（3>2>1>0）。

输出严格 JSON（不要解释文字）：
{
  "items": [
    {"tag":"司法判例|监管规则|攻击手法|同业事件|标准更新|框架外","source":"媒体名","url":"原文链接","title":"一句话标题","what":"发生了什么，不超过100字","impact":"影响判断，不超过120字","action":0}
  ],
  "meta": {
    "time_window":"检索时间窗说明",
    "framework_check":"框架外检查结论",
    "queries":"本次查询词，顿号分隔"
  }
}"""

# 六类检索，每类 2 组查询
CATEGORIES = [
    ("司法与执法", [
        "法院 判决 人脸识别 个人信息保护 案例",
        "检察院 公益诉讼 个人信息保护 AI换脸 刑事",
    ]),
    ("监管规则与处罚", [
        "金融监管总局 人民银行 处罚 客户身份识别 受益所有人",
        "反洗钱 罚单 未按规定识别 客户尽职调查 信托公司",
    ]),
    ("攻击手法演进", [
        "AI换脸 绕过 活体检测 虚拟相机注入 深度伪造 金融欺诈",
        "deepfake identity verification bypass account takeover synthetic fraud",
    ]),
    ("同业与行业事件", [
        "银行 信托 券商 客户信息 数据泄露 身份核验 被攻破",
        "金融App 账户冒用 监管通报 案例",
    ]),
    ("标准与技术规范", [
        "金融标准 JR/T 身份识别 生物特征 活体检测 征求意见 发布",
        "个人信息保护 国家标准 GB/T ISO 30107 更新",
    ]),
    ("框架外", [
        "数字身份 立法 电子签名 实名制 政策变化",
        "身份认证 新型诉讼 远程开户 监管新要求 政务医疗身份核验攻破",
    ]),
]


def load_last_titles():
    """从 output/ 里最近一份业务风险情报 HTML 提取已推送标题，作为去重基线。"""
    pattern = os.path.join(OUT_DIR, "业务风险情报_*.html")
    files = sorted(glob.glob(pattern))
    if not files:
        return []
    latest = files[-1]
    with open(latest, encoding="utf-8") as f:
        content = f.read()
    titles = re.findall(r"<h3>(.*?)</h3>", content, flags=re.S)
    return [re.sub(r"<[^>]+>", "", t).strip() for t in titles[:30]]


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    date_iso = beijing_date_str()
    date_cn = beijing_date_cn()

    last_titles = load_last_titles()
    print(f"[1/3] 去重基线：{len(last_titles)} 条历史标题（{'无历史文件' if not last_titles else '已加载'}）")

    print("[2/3] 六类检索…")
    searched = []
    queries_used = []
    for cat, qs in CATEGORIES:
        for q in qs:
            try:
                rows = search(q, max_results=6, topic="news", days=4)
                for r in rows:
                    r["category"] = cat
                searched.extend(rows)
                queries_used.append(q)
                print(f"  [{cat}] {len(rows)} 条")
            except Exception as e:
                print(f"  [{cat}] 搜索失败：{e}")

    def slim(items):
        return [{
            "title": it["title"][:140],
            "source": it["source"],
            "url": it["url"],
            "summary": it["summary"][:320],
            "category": it["category"],
        } for it in items]

    material = {"searched_items": slim(searched), "already_pushed_titles": last_titles}
    write_json(os.path.join(OUT_DIR, f"_risk_material_{date_iso}.json"), material)

    print("[3/3] LLM 筛选并生成简报…")
    user_prompt = (
        f"今天是 {date_cn}（北京时间）。以下是六类检索结果与历史推送标题，请按系统指令筛选生成 JSON：\n\n"
        + json.dumps(material, ensure_ascii=False)[:60000]
    )
    data = llm_json(SYSTEM_PROMPT, user_prompt, max_tokens=7000)
    if "meta" not in data:
        data["meta"] = {}
    data["meta"]["queries"] = "、".join(queries_used)
    data["meta"].setdefault("time_window", "近4天（以当天为基准）")
    data["meta"].setdefault("framework_check", "见正文")

    write_json(os.path.join(OUT_DIR, f"_risk_report_{date_iso}.json"), data)
    html = render_risk(data, date_cn, date_iso)
    target = os.path.join(OUT_DIR, f"业务风险情报_{date_iso}.html")
    save_html(target, html)
    print(f"完成：{target}（{len(html)} 字节，{len(data.get('items', []))} 条）")


if __name__ == "__main__":
    main()
