# 播客工厂（Podcast Studio）

给内容团队用的播客选题工作台：把热点抓下来、按垂类打分，再在网页上生成可改、可导出的逐字稿。

技术栈：**Vue 3 + Element Plus** 前端，**FastAPI + SQLite** 后端。

## 能做什么

- **话题库**：按关键词、平台、日期搜索热点；可收藏。支持手动抓取，也可用定时任务每天入库（微博、知乎、抖音、小红书、豆瓣）。
- **垂类匹配**：新话题按 8 个垂类预设打分，并给出推荐角度和争议点。模型网关不可用时话题仍会入库，页面显示「待打分」。
- **选题工作台**：选话题和垂类后生成初稿，在线改稿，导出六字段 JSON。
- **登录**：单个管理员账号。

## 本地运行

需要 Python 3.11+ 和 Node.js 18+。

```bash
# 后端
cd web/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# 编辑 .env：填写 PODCAST_STUDIO_SECRET，以及可选的模型网关地址和密钥

export PODCAST_STUDIO_ADMIN_PASSWORD='你的管理员密码'
python -m app.init_admin
python -m uvicorn app.main:app --port 8000

# 另开一个终端：前端（把 /api 代理到 8000）
cd web/frontend
npm install
npm run dev
```

浏览器打开 `http://127.0.0.1:5173`，用用户名 `admin` 和上面设置的密码登录。

密钥只放在 `web/backend/.env` 里，该文件已在 `.gitignore` 中，不会进入仓库。

## 测试

```bash
cd web/backend
python -m pytest
```

## 仓库里还有什么

根目录的 `AGENTS.md`、`CLAUDE.md` 和 `.claude/` 是多智能体工作流模板，用来在 IDE 里走「规划 → 实现 → 评审」这条流水线。网页工作台的代码在 `web/`。
