# daily-briefs · 每日简报自动化

两份定期简报的 GitHub Actions 自动化（从 WorkBuddy 定时任务迁移而来）。**在线阅读：**

> ## [点此打开简报归档首页](https://nigellic-hash.github.io/daily-briefs/)
>
> 归档首页自动列出 `output/` 里所有报告，按日期倒序，点标题即可阅读渲染后的完整简报。

| 简报 | 频率（北京时间） | cron（UTC） | 脚本 |
|---|---|---|---|
| 每日新闻要点（综合版） | 每天 09:00 | `0 1 * * *` | `daily-briefs/scripts/daily_news.py` |
| 业务风险情报（司法·监管·攻击手法） | 周一/三/五 08:30 | `30 0 * * 1,3,5` | `daily-briefs/scripts/risk_intel.py` |

产物为单文件 HTML（内联 CSS/JS、无外部依赖、响应式浅色主题），提交到 `output/`，由 GitHub Pages 发布。

## 数据流

```
aihot API（AI 资讯，匿名无需 key）
Tavily API（六类/多维度新闻检索，需 key）
        ↓ 原始素材落盘 output/_material_*.json（留痕、便于复核）
LLM API（OpenAI 兼容接口，需 key）→ 筛选、写卡片、输出严格 JSON
        ↓
render.py → 单文件 HTML → git commit → output/ → GitHub Pages
```

- 业务风险情报会自动读取 `output/` 里最近一份同类 HTML，提取标题作为去重基线。
- 中间素材与报告 JSON 一并保留，方便核对事实来源。

## 配置说明

仓库 Secrets 已配置 `TAVILY_API_KEY` 与 `LLM_API_KEY`（Settings → Secrets and variables → Actions）。

Variables（非敏感，可选）：

| 名称 | 默认值 | 说明 |
|---|---|---|
| `LLM_BASE_URL` | `https://api.deepseek.com/v1` | OpenAI 兼容接口地址 |
| `LLM_MODEL` | `deepseek-chat` | 模型名 |

不填 Variables 就用默认值（DeepSeek）。要换模型（通义、OpenAI、Moonshot 等）改这两个变量即可，只要对方提供 OpenAI 兼容的 `/chat/completions`：

- **DeepSeek**（默认）：便宜、中文好，`deepseek-chat` 足够。
- **通义千问**：`LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1`，`LLM_MODEL=qwen-plus`。
- **OpenAI**：`LLM_BASE_URL=https://api.openai.com/v1`，`LLM_MODEL=gpt-4o-mini`。

## 手动触发与验证

1. 进入 **Actions** 标签页，选中对应工作流。
2. 点 **Run workflow → Run workflow**（两个工作流都带 `workflow_dispatch`）。
3. 等运行结束，归档首页会出现当天报告；或直接看 `output/` 目录。

> 注意：两个工作流同时手动触发时并发 push 可能冲突，workflow 已内置 `git pull --rebase` 处理；定时任务时间错开（08:30 / 09:00），正常不会撞车。

## 时区说明

GitHub Actions 的 `cron` 一律按 **UTC** 解析：北京 09:00 = UTC `01:00`；北京 08:30 = UTC `00:30`。

## 目录结构

```
.github/workflows/   定时任务定义（daily-news.yml / risk-intel.yml）
daily-briefs/
  scripts/           common.py（抓取/搜索/LLM）· render.py（HTML 模板）
                     daily_news.py · risk_intel.py（两个主编排）
output/              产物（HTML + 素材 JSON），由 Actions 自动提交
index.html           归档首页（JS 动态读取 output/ 目录）
```

## 与 WorkBuddy 原任务的差异

| 能力 | WorkBuddy 版 | 本版 |
|---|---|---|
| 联网搜索 | 内置 WebSearch | Tavily API |
| AI 资讯 | 内置 aihot 技能 | 直连 aihot API（域名 aihot.news，需 `--compressed`） |
| 生成 HTML | 模型直接写 | LLM 输出结构化 JSON + 固定模板渲染（样式更稳定） |
| 展示 | `present_files` 弹出 | 提交到 `output/`，走 GitHub Pages |
| 去重基线 | 读本地目录 | 读仓库 `output/` 历史文件 |

内容口径（六类检索、框架外强制检查、事实要求、卡片结构）已写进脚本的 system prompt，与原任务保持一致。
