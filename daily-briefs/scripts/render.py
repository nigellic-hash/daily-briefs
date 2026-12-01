"""把结构化 JSON 渲染成单文件 HTML（内联 CSS/JS，无外部依赖，响应式浅色主题）。"""

import html
import json
import os

CSS = """
:root{--bg:#f4f6f9;--card:#fff;--ink:#1c2430;--muted:#5b6675;--line:#e3e8ef;
--ai:#5b4bd6;--fin:#8c1d2b;--macro:#1f6f5c;--life:#b06a12;--risk:#8c1d2b;}
*{box-sizing:border-box;}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;line-height:1.6;-webkit-font-smoothing:antialiased;}
.wrap{max-width:1180px;margin:0 auto;padding:32px 20px 56px;}
header.top{background:#fff;border:1px solid var(--line);border-radius:16px;padding:26px 30px 22px;box-shadow:0 4px 18px rgba(30,42,60,.05);}
.eyebrow{font-size:12px;letter-spacing:.16em;color:var(--muted);text-transform:uppercase;font-weight:600;margin-bottom:8px;}
h1{font-size:30px;line-height:1.3;margin:0 0 8px;letter-spacing:.01em;}
.date{font-size:15px;color:var(--muted);margin:0;}
.date strong{color:var(--ink);}
section.block{margin-top:32px;}
.sec-head{display:flex;align-items:center;gap:10px;margin:0 0 14px;}
.sec-bar{width:4px;height:20px;border-radius:2px;background:var(--accent,#5b4bd6);}
.sec-head h2{font-size:19px;margin:0;font-weight:700;}
.sec-count{font-size:12px;color:var(--muted);margin-left:auto;}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:14px;}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px;display:flex;flex-direction:column;gap:10px;box-shadow:0 2px 8px rgba(30,42,60,.03);}
.card-top{display:flex;align-items:center;gap:8px;flex-wrap:wrap;}
.num{width:24px;height:24px;flex:none;border-radius:7px;background:var(--ink);color:#fff;font-size:12px;font-weight:700;display:flex;align-items:center;justify-content:center;}
.tag{font-size:11px;padding:3px 9px;border-radius:999px;border:1px solid var(--line);color:var(--muted);background:#fafbfd;}
.tag.outline{background:transparent;border-style:dashed;border-color:var(--risk);color:var(--risk);}
.src{font-size:11px;color:var(--muted);margin-left:auto;}
.card h3{font-size:16px;line-height:1.45;margin:0;font-weight:600;}
.field{font-size:13px;color:#374151;}
.field b{color:var(--muted);font-weight:600;margin-right:4px;}
.act{font-size:12px;font-weight:600;padding:3px 10px;border-radius:6px;display:inline-block;align-self:flex-start;}
.act-0{background:#eef1f5;color:#5b6675;}
.act-1{background:#e8f1fb;color:#1f5f9c;}
.act-2{background:#fdf1e3;color:#a85d10;}
.act-3{background:#fbe9ec;color:#8c1d2b;}
a.link{font-size:12px;color:#2b6cb0;text-decoration:none;border-top:1px solid var(--line);padding-top:10px;margin-top:auto;}
a.link:hover{text-decoration:underline;}
footer{margin-top:36px;padding-top:18px;border-top:1px solid var(--line);font-size:12px;color:var(--muted);line-height:1.8;}
footer h4{font-size:13px;color:var(--ink);margin:0 0 6px;}
@media(max-width:640px){.wrap{padding:20px 12px 40px;}h1{font-size:24px;}header.top{padding:20px;}.grid{grid-template-columns:1fr;}}
"""

JS = """
document.querySelectorAll('.filters button').forEach(function(b){
  b.addEventListener('click',function(){
    var f=b.dataset.filter;
    document.querySelectorAll('.filters button').forEach(function(x){x.classList.toggle('active',x===b);});
    document.querySelectorAll('.card').forEach(function(c){
      c.style.display=(f==='all'||c.dataset.group===f)?'flex':'none';
    });
  });
});
"""

ACTION_LABEL = ["无（仅知悉）", "关注（留意后续）", "核实（需查证我司现状）", "建议评估（需启动评估或改造）"]
ACTION_CLASS = ["act-0", "act-1", "act-2", "act-3"]


def _esc(s):
    return html.escape(str(s or ""))


def _card(item, idx, group=None, mode="news"):
    tag = _esc(item.get("tag", ""))
    outline = " outline" if tag == "框架外" else ""
    src = _esc(item.get("source", ""))
    url = _esc(item.get("url", ""))
    title = _esc(item.get("title", ""))
    data_group = f' data-group="{_esc(group)}"' if group else ""

    extra = ""
    if mode == "risk":
        what = _esc(item.get("what", ""))
        impact = _esc(item.get("impact", ""))
        act = item.get("action", 0)
        try:
            act = int(act)
        except (ValueError, TypeError):
            act = 0
        act = max(0, min(3, act))
        extra = (
            f'<div class="field"><b>发生了什么：</b>{what}</div>'
            f'<div class="field"><b>影响判断：</b>{impact}</div>'
            f'<span class="act {ACTION_CLASS[act]}">建议动作：{ACTION_LABEL[act]}</span>'
        )
    else:
        summary = _esc(item.get("summary", ""))
        extra = f'<div class="field">{summary}</div>'

    return (
        f'<article class="card"{data_group}>'
        f'<div class="card-top"><span class="num">{idx}</span>'
        f'<span class="tag{outline}">{tag}</span>'
        f'<span class="src">{src}</span></div>'
        f'<h3>{title}</h3>{extra}'
        f'<a class="link" href="{url}" target="_blank" rel="noopener">阅读原文 →</a>'
        f'</article>'
    )


def render_news(data, date_cn, date_iso):
    """data: {sections:[{name,accent,items:[...] }], meta:{time_window,queries}}"""
    sections = data.get("sections", [])
    total = sum(len(s.get("items", [])) for s in sections)
    parts = [
        "<!DOCTYPE html><html lang='zh-CN'><head><meta charset='UTF-8'>",
        "<meta name='viewport' content='width=device-width, initial-scale=1.0'>",
        f"<title>每日新闻要点（综合版）· {date_cn}</title>",
        f"<style>{CSS}</style></head><body><div class='wrap'>",
        "<header class='top'><div class='eyebrow'>DAILY BRIEF · 综合版</div>",
        "<h1>每日新闻要点（综合版）</h1>",
        f"<p class='date'><strong>{date_cn}</strong> · 本期 {total} 条</p></header>",
    ]
    idx = 1
    for sec in sections:
        name = _esc(sec.get("name", ""))
        accent = _esc(sec.get("accent", "#5b4bd6"))
        items = sec.get("items", [])
        if not items:
            continue
        parts.append(f"<section class='block' style='--accent:{accent}'>")
        parts.append(f"<div class='sec-head'><span class='sec-bar'></span><h2>{name}</h2><span class='sec-count'>{len(items)} 条</span></div>")
        parts.append("<div class='grid'>")
        for it in items:
            parts.append(_card(it, idx, group=sec.get("key", "")))
            idx += 1
        parts.append("</div></section>")
    meta = data.get("meta", {})
    parts.append("<footer><h4>检索与核验</h4>")
    parts.append(f"<div>检索时间窗：{_esc(meta.get('time_window', '过去24小时'))}</div>")
    parts.append(f"<div>所用查询：{_esc(meta.get('queries', '—'))}</div></footer>")
    parts.append(f"<script>{JS}</script></div></body></html>")
    return "\n".join(parts)


def render_risk(data, date_cn, date_iso):
    """data: {items:[...], meta:{time_window, framework_check, queries}}"""
    items = data.get("items", [])
    parts = [
        "<!DOCTYPE html><html lang='zh-CN'><head><meta charset='UTF-8'>",
        "<meta name='viewport' content='width=device-width, initial-scale=1.0'>",
        f"<title>业务风险情报 · {date_cn}</title>",
        f"<style>{CSS}</style></head><body><div class='wrap'>",
        "<header class='top'><div class='eyebrow'>RISK INTELLIGENCE · 司法 / 监管 / 攻击手法</div>",
        "<h1>业务风险情报</h1>",
        f"<p class='date'><strong>{date_cn}</strong> · 本期 {len(items)} 条</p></header>",
    ]
    if items:
        parts.append("<section class='block' style='--accent:#8c1d2b'>")
        parts.append("<div class='sec-head'><span class='sec-bar'></span><h2>本期情报</h2></div>")
        parts.append("<div class='grid'>")
        for i, it in enumerate(items, 1):
            parts.append(_card(it, i, mode="risk"))
        parts.append("</div></section>")
    else:
        parts.append("<section class='block'><div class='sec-head'><h2>本期无新增需关注事项</h2></div></section>")
    meta = data.get("meta", {})
    parts.append("<footer><h4>检索与核验</h4>")
    parts.append(f"<div>检索时间窗：{_esc(meta.get('time_window', '—'))}</div>")
    parts.append(f"<div>框架外检查结论：{_esc(meta.get('framework_check', '—'))}</div>")
    parts.append(f"<div>所用查询词：{_esc(meta.get('queries', '—'))}</div>")
    parts.append("<div style='margin-top:8px'>本简报依据公开报道整理，涉及法律判断的表述系公开报道口径，不构成法律意见。</div></footer>")
    parts.append("</div></body></html>")
    return "\n".join(parts)


def save_html(path, content):
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
