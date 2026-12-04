# 播客工厂 Web 化 — M1 实施计划（骨架 + 登录 + 话题库）

> **For agentic workers:** 由 `/coder` 会话 Read **executing-plans** 按任务逐步实施；或使用 Task 工具分 task 派发。Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 交付可登录的内网 Web 工作台：每日自动爬 5 平台热点入库（可搜/可筛/可收藏/手动触发/失败如实记录），前后端可跑。

**Architecture:** FastAPI + SQLite 单体后端（`web/backend/`），复用仓库根 `scripts/scraper.py` 的抓取解析；APScheduler 进程内每日调度 + 启动补跑；Vue3 + Element Plus 前端（`web/frontend/`），Vite dev server 代理 `/api`。Session Cookie 登录（单管理员）。

**Tech Stack:** Python 3.15 / FastAPI / SQLite / APScheduler / bcrypt / pytest；Vue3 / Vite / Element Plus / axios。

**Spec / PRD:** `/Users/biancahartleyyael/Documents/Trae-CN/agentflow-backup-20261204/PRD-podcast-studio-web-20261204.md`（M1 范围 = §10 里程碑 1 + F1/F6 全部、F2 不做）

**纪律（PRD §7，M1 涉及项）:** 来源缺链接或缺日期的条目不入库；抓取失败记「暂无数据」不编造；全站无对外发布入口。

---

## 文件结构

```
web/
├── backend/
│   ├── requirements.txt
│   ├── config.yaml               # 抓取时刻、session 密钥环境变量名
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config.py             # 读 config.yaml、取 session 密钥
│   │   ├── db.py                 # SQLite 连接 + 建表
│   │   ├── auth.py               # 登录/登出/me + require_user 依赖 + 密码哈希
│   │   ├── init_admin.py         # CLI：初始化管理员账号
│   │   ├── scheduler.py          # APScheduler 每日任务 + 启动补跑判断
│   │   ├── main.py               # create_app 装配
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   └── crawler.py        # 复用 scraper.py；纪律过滤；写 topics/crawl_logs
│   │   └── api/
│   │       ├── __init__.py
│   │       ├── topics.py         # 列表/搜索/筛选/收藏
│   │       └── crawl.py          # 手动触发 + 抓取日志
│   └── tests/
│       ├── test_config.py
│       ├── test_db.py
│       ├── test_auth.py
│       ├── test_crawler.py
│       ├── test_topics_api.py
│       ├── test_crawl_api.py
│       └── test_scheduler.py
└── frontend/
    ├── package.json
    ├── vite.config.js
    ├── index.html
    └── src/
        ├── main.js
        ├── App.vue
        ├── api.js
        ├── router.js
        └── views/
            ├── Login.vue
            └── Topics.vue
```

---

### Task 0: 特性分支

**Files:** 无（git 操作）

- [ ] **Step 1: 建分支**

```powershell
git status
git checkout -b feature/podcast-studio-web
```

若仓库已有 `dev` 分支，先 `git checkout dev` 再建分支（遵循 AGENTS.md：feature 分支从 dev 出）。

---

### Task 1: 后端骨架 + 配置加载

**Files:**
- Create: `web/backend/requirements.txt`
- Create: `web/backend/config.yaml`
- Create: `web/backend/app/__init__.py`（空文件）
- Create: `web/backend/app/config.py`
- Test: `web/backend/tests/test_config.py`

- [ ] **Step 1: 依赖与配置文件**

`web/backend/requirements.txt`：

```text
fastapi
uvicorn[standard]
pyyaml
requests
bcrypt
apscheduler
itsdangerous
pytest
httpx
```

`web/backend/config.yaml`：

```yaml
crawl:
  cron_hour: 8
  cron_minute: 0
server:
  session_secret_env: PODCAST_STUDIO_SECRET
```

- [ ] **Step 2: 建虚拟环境并安装依赖**

```powershell
cd web\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Expected: 全部安装成功（`pytest --version` 可运行）。

- [ ] **Step 3: 写失败测试** `web/backend/tests/test_config.py`

```python
import pytest

from app.config import get_secret, load_config


def test_load_config_reads_crawl_schedule():
    cfg = load_config()
    assert cfg["crawl"]["cron_hour"] == 8
    assert cfg["crawl"]["cron_minute"] == 0


def test_get_secret_missing_env_raises(monkeypatch):
    monkeypatch.delenv("PODCAST_STUDIO_SECRET", raising=False)
    cfg = {"server": {"session_secret_env": "PODCAST_STUDIO_SECRET"}}
    with pytest.raises(RuntimeError, match="PODCAST_STUDIO_SECRET"):
        get_secret(cfg)


def test_get_secret_reads_env(monkeypatch):
    monkeypatch.setenv("PODCAST_STUDIO_SECRET", "s3cret")
    cfg = {"server": {"session_secret_env": "PODCAST_STUDIO_SECRET"}}
    assert get_secret(cfg) == "s3cret"
```

- [ ] **Step 4: 跑测试确认失败**

```powershell
python -m pytest tests/test_config.py -v
```

Expected: FAIL（`ModuleNotFoundError: app.config`）。

- [ ] **Step 5: 实现** `web/backend/app/config.py`

```python
"""配置加载：config.yaml + 环境变量密钥。密钥不落仓。"""
import os
from pathlib import Path

import yaml

BASE_DIR = Path(__file__).resolve().parent          # app/
DEFAULT_CONFIG_PATH = BASE_DIR.parent / "config.yaml"  # backend/config.yaml


def load_config(path: Path | None = None) -> dict:
    with open(Path(path) if path else DEFAULT_CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_secret(cfg: dict) -> str:
    env_name = cfg["server"]["session_secret_env"]
    secret = os.environ.get(env_name)
    if not secret:
        raise RuntimeError(f"缺少环境变量 {env_name}（session 密钥）")
    return secret
```

- [ ] **Step 6: 跑测试确认通过**

```powershell
python -m pytest tests/test_config.py -v
```

Expected: 3 passed。

- [ ] **Step 7: Commit**

```powershell
git add web/backend/requirements.txt web/backend/config.yaml web/backend/app web/backend/tests/test_config.py
git commit -m "feat: M1 后端骨架与配置加载"
```

---

### Task 2: 数据库层（SQLite 建表）

**Files:**
- Create: `web/backend/app/db.py`
- Test: `web/backend/tests/test_db.py`

- [ ] **Step 1: 写失败测试** `web/backend/tests/test_db.py`

```python
import sqlite3

import pytest

from app.db import connect, init_db


@pytest.fixture()
def db(tmp_path):
    conn = connect(tmp_path / "app.db")
    init_db(conn)
    yield conn
    conn.close()


def test_tables_exist(db):
    names = {r["name"] for r in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"users", "topics", "inspirations", "crawl_logs"} <= names


def test_topic_unique_per_platform_title_date(db):
    row = ("标题A", "weibo", "热度1", "https://x.cn/1", "2026-12-04", "2026-12-04")
    sql = ("INSERT OR IGNORE INTO topics "
           "(title, platform, heat, link, pub_date, crawled_at) VALUES (?,?,?,?,?,?)")
    db.execute(sql, row)
    db.execute(sql, row)
    db.commit()
    assert db.execute("SELECT COUNT(*) c FROM topics").fetchone()["c"] == 1


def test_foreign_keys_on(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO inspirations (topic_id, created_at) VALUES (999, '2026-12-04')")
        db.commit()
```

- [ ] **Step 2: 跑测试确认失败**

```powershell
python -m pytest tests/test_db.py -v
```

Expected: FAIL（`ModuleNotFoundError: app.db`）。

- [ ] **Step 3: 实现** `web/backend/app/db.py`

```python
"""SQLite 连接与建表。单文件零运维（PRD §6）。"""
import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "app.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS topics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    platform TEXT NOT NULL,
    heat TEXT NOT NULL DEFAULT '',
    link TEXT NOT NULL,
    pub_date TEXT NOT NULL,
    crawled_at TEXT NOT NULL,
    UNIQUE (platform, title, crawled_at)
);
CREATE TABLE IF NOT EXISTS inspirations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id INTEGER NOT NULL REFERENCES topics(id),
    created_at TEXT NOT NULL,
    UNIQUE (topic_id)
);
CREATE TABLE IF NOT EXISTS crawl_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL,
    status TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
"""


def connect(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()
```

- [ ] **Step 4: 跑测试确认通过**

```powershell
python -m pytest tests/test_db.py -v
```

Expected: 3 passed。

- [ ] **Step 5: Commit**

```powershell
git add web/backend/app/db.py web/backend/tests/test_db.py
git commit -m "feat: M1 SQLite 数据层（users/topics/inspirations/crawl_logs）"
```

---

### Task 3: 登录认证（单管理员 + Session）

**Files:**
- Create: `web/backend/app/auth.py`
- Create: `web/backend/app/init_admin.py`
- Test: `web/backend/tests/test_auth.py`

- [ ] **Step 1: 写失败测试** `web/backend/tests/test_auth.py`

```python
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.auth import hash_password, router, verify_password
from app.db import connect, init_db


@pytest.fixture()
def client(tmp_path):
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="test-secret")
    conn = connect(tmp_path / "app.db")
    init_db(conn)
    conn.execute(
        "INSERT INTO users (username, password_hash) VALUES (?, ?)",
        ("admin", hash_password("pw12345")),
    )
    conn.commit()
    app.state.db = conn
    app.include_router(router)
    return TestClient(app)


def test_password_hash_roundtrip():
    assert verify_password("pw12345", hash_password("pw12345"))
    assert not verify_password("wrong", hash_password("pw12345"))


def test_login_success_sets_session(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "pw12345"})
    assert r.status_code == 200
    assert client.get("/api/auth/me").json() == {"username": "admin"}


def test_login_wrong_password(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "bad"})
    assert r.status_code == 401


def test_me_unauthenticated(client):
    assert client.get("/api/auth/me").status_code == 401


def test_logout_clears_session(client):
    client.post("/api/auth/login", json={"username": "admin", "password": "pw12345"})
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401
```

- [ ] **Step 2: 跑测试确认失败**

```powershell
python -m pytest tests/test_auth.py -v
```

Expected: FAIL（`ModuleNotFoundError: app.auth`）。

- [ ] **Step 3: 实现** `web/backend/app/auth.py`

```python
"""登录认证：单管理员、bcrypt 哈希、Session Cookie（PRD F6）。"""
import bcrypt
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginBody(BaseModel):
    username: str
    password: str


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    return bcrypt.checkpw(pw.encode(), hashed.encode())


def require_user(request: Request) -> str:
    """受保护接口的依赖：未登录 401。"""
    user = request.session.get("user")
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    return user


@router.post("/login")
def login(body: LoginBody, request: Request):
    row = request.app.state.db.execute(
        "SELECT * FROM users WHERE username = ?", (body.username,)
    ).fetchone()
    if row is None or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    request.session["user"] = row["username"]
    return {"username": row["username"]}


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@router.get("/me")
def me(request: Request):
    user = request.session.get("user")
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    return {"username": user}
```

`web/backend/app/init_admin.py`：

```python
"""初始化管理员账号。用法（在 web/backend 下）：
$env:PODCAST_STUDIO_ADMIN_PASSWORD='<密码>'; python -m app.init_admin
"""
import os
import sys

from .auth import hash_password
from .db import DEFAULT_DB_PATH, connect, init_db


def main() -> int:
    password = os.environ.get("PODCAST_STUDIO_ADMIN_PASSWORD")
    if not password:
        print("缺少环境变量 PODCAST_STUDIO_ADMIN_PASSWORD", file=sys.stderr)
        return 1
    DEFAULT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(DEFAULT_DB_PATH)
    init_db(conn)
    conn.execute(
        "INSERT OR IGNORE INTO users (username, password_hash) VALUES (?, ?)",
        ("admin", hash_password(password)),
    )
    conn.commit()
    print("admin 已初始化")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: 跑测试确认通过**

```powershell
python -m pytest tests/test_auth.py -v
```

Expected: 5 passed。

- [ ] **Step 5: Commit**

```powershell
git add web/backend/app/auth.py web/backend/app/init_admin.py web/backend/tests/test_auth.py
git commit -m "feat: M1 登录认证（bcrypt + Session）"
```

---

### Task 4: 抓取服务（复用 scraper.py + 纪律过滤 + 日志）

**Files:**
- Create: `web/backend/app/services/__init__.py`（空文件）
- Create: `web/backend/app/services/crawler.py`
- Test: `web/backend/tests/test_crawler.py`

- [ ] **Step 1: 写失败测试** `web/backend/tests/test_crawler.py`

```python
import json

import pytest

import scraper  # 经 crawler 注入 sys.path 后可导入（先 import crawler）
from app.db import connect, init_db
from app.services import crawler


@pytest.fixture()
def db(tmp_path):
    conn = connect(tmp_path / "app.db")
    init_db(conn)
    yield conn
    conn.close()


ZHIHU_RAW = json.dumps({"data": [
    {"target": {"title": "测试话题1", "id": 123}, "detail_text": "10万热度"},
]})


def test_filter_valid_drops_missing_link_or_date():
    items = [
        {"title": "好", "link": "https://x.cn", "date": "2026-12-04"},
        {"title": "缺链接", "link": "", "date": "2026-12-04"},
        {"title": "缺日期", "link": "https://x.cn", "date": ""},
    ]
    assert crawler.filter_valid(items) == [items[0]]


def test_run_crawl_saves_zhihu(db, monkeypatch):
    monkeypatch.setattr(scraper, "fetch", lambda url, extra_headers=None: ZHIHU_RAW)
    summary = crawler.run_crawl(db, platforms=["zhihu"])
    assert summary["zhihu"]["status"] == "ok"
    row = db.execute("SELECT * FROM topics").fetchone()
    assert row["title"] == "测试话题1"
    assert row["link"] == "https://www.zhihu.com/question/123"
    log = db.execute("SELECT * FROM crawl_logs").fetchone()
    assert log["status"] == "ok" and log["count"] == 1


def test_run_crawl_fetch_failure_logs_failed(db, monkeypatch):
    monkeypatch.setattr(scraper, "fetch", lambda url, extra_headers=None: None)
    summary = crawler.run_crawl(db, platforms=["weibo"])
    assert summary["weibo"]["status"] == "failed"
    log = db.execute("SELECT * FROM crawl_logs").fetchone()
    assert log["status"] == "failed"
    assert db.execute("SELECT COUNT(*) c FROM topics").fetchone()["c"] == 0


def test_run_crawl_empty_result_logs_empty(db, monkeypatch):
    monkeypatch.setattr(scraper, "fetch", lambda url, extra_headers=None: json.dumps({"data": []}))
    summary = crawler.run_crawl(db, platforms=["zhihu"])
    assert summary["zhihu"]["status"] == "empty"


def test_run_crawl_dedup(db, monkeypatch):
    monkeypatch.setattr(scraper, "fetch", lambda url, extra_headers=None: ZHIHU_RAW)
    crawler.run_crawl(db, platforms=["zhihu"])
    crawler.run_crawl(db, platforms=["zhihu"])
    assert db.execute("SELECT COUNT(*) c FROM topics").fetchone()["c"] == 1
```

注意：测试文件顶部 `import scraper` 依赖 crawler 模块注入的 sys.path，所以 `from app.services import crawler` 必须在 `import scraper` 之前——上面顺序已满足（`import scraper` 放第一行会失败，实际写法见下）。

修正后的导入顺序（以此为准）：

```python
from app.services import crawler  # noqa: E402  先导入，注入 sys.path
import scraper  # noqa: E402
```

- [ ] **Step 2: 跑测试确认失败**

```powershell
python -m pytest tests/test_crawler.py -v
```

Expected: FAIL（`ModuleNotFoundError: app.services.crawler`）。

- [ ] **Step 3: 实现** `web/backend/app/services/crawler.py`

```python
"""抓取服务：复用仓库根 scripts/scraper.py（PRD F1）。
纪律：缺链接/缺日期的条目不入库；失败如实记 crawl_logs，不编造。
"""
import sys
from datetime import date, datetime
from pathlib import Path

# 仓库根 scripts/ 注入 sys.path：
# crawler.py -> services -> app -> backend -> web -> 仓库根
SCRIPTS_DIR = Path(__file__).resolve().parents[4] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import scraper  # noqa: E402


def filter_valid(items: list[dict]) -> list[dict]:
    """纪律过滤：标题/来源链接/发布日期缺一不可。"""
    return [it for it in items if it.get("title") and it.get("link") and it.get("date")]


def log_crawl(db, platform: str, status: str, count: int, message: str) -> None:
    db.execute(
        "INSERT INTO crawl_logs (platform, status, count, message, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (platform, status, count, message,
         datetime.now().isoformat(timespec="seconds")),
    )
    db.commit()


def run_crawl(db, platforms: list[str] | None = None) -> dict:
    """逐平台抓取入库。返回 {platform: {status, count}}；status ∈ ok/empty/failed。"""
    platforms = platforms or list(scraper.PLATFORMS)
    today = date.today().isoformat()
    summary = {}
    for src in platforms:
        conf = scraper.PLATFORMS[src]
        raw = scraper.fetch(conf["url"], conf.get("headers"))
        if raw is None:
            log_crawl(db, src, "failed", 0, "抓取失败（详见服务日志）")
            summary[src] = {"status": "failed", "count": 0}
            continue
        items = filter_valid(getattr(scraper, conf["parse"])(raw))
        saved = 0
        for it in items:
            cur = db.execute(
                "INSERT OR IGNORE INTO topics "
                "(title, platform, heat, link, pub_date, crawled_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (it["title"], src, it.get("heat", ""), it["link"], it["date"], today),
            )
            saved += cur.rowcount
        db.commit()
        status = "ok" if saved else "empty"
        message = "" if saved else "暂无数据"
        log_crawl(db, src, status, saved, message)
        summary[src] = {"status": status, "count": saved}
    return summary
```

- [ ] **Step 4: 跑测试确认通过**

```powershell
python -m pytest tests/test_crawler.py -v
```

Expected: 5 passed。

- [ ] **Step 5: Commit**

```powershell
git add web/backend/app/services web/backend/tests/test_crawler.py
git commit -m "feat: M1 抓取服务（复用 scraper + 纪律过滤 + 抓取日志）"
```

---

### Task 5: 话题 API（列表/搜索/筛选/收藏）

**Files:**
- Create: `web/backend/app/api/__init__.py`（空文件）
- Create: `web/backend/app/api/topics.py`
- Test: `web/backend/tests/test_topics_api.py`

- [ ] **Step 1: 写失败测试** `web/backend/tests/test_topics_api.py`

```python
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.api.topics import router
from app.auth import hash_password
from app.db import connect, init_db


@pytest.fixture()
def client(tmp_path):
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="test-secret")
    conn = connect(tmp_path / "app.db")
    init_db(conn)
    conn.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                 ("admin", hash_password("pw")))
    for i, (title, platform, pub) in enumerate([
        ("年轻人租房", "weibo", "2026-12-04"),
        ("异地恋话题", "zhihu", "2026-12-04"),
        ("旧闻一条", "weibo", "2026-11-01"),
    ]):
        conn.execute(
            "INSERT INTO topics (title, platform, heat, link, pub_date, crawled_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (title, platform, "", f"https://x.cn/{i}", pub, "2026-12-04"))
    conn.commit()
    app.state.db = conn
    app.include_router(router)
    c = TestClient(app)
    c.post("/api/auth/login", json={"username": "admin", "password": "pw"})
    return c


def test_list_requires_login(tmp_path):
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="t")
    conn = connect(tmp_path / "a.db"); init_db(conn)
    app.state.db = conn
    app.include_router(router)
    assert TestClient(app).get("/api/topics").status_code == 401


def test_list_and_search(client):
    r = client.get("/api/topics")
    assert r.json()["total"] == 3
    r = client.get("/api/topics", params={"q": "异地恋"})
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["title"] == "异地恋话题"


def test_filter_by_platform_and_date(client):
    r = client.get("/api/topics", params={"platform": "weibo", "start_date": "2026-12-01"})
    titles = [it["title"] for it in r.json()["items"]]
    assert titles == ["年轻人租房"]


def test_favorite_toggle(client):
    topic_id = client.get("/api/topics").json()["items"][0]["id"]
    assert client.post(f"/api/topics/{topic_id}/favorite").json()["favorited"] is True
    assert client.get("/api/topics", params={"favorite": 1}).json()["total"] == 1
    assert client.post(f"/api/topics/{topic_id}/favorite").json()["favorited"] is False
    assert client.get("/api/topics", params={"favorite": 1}).json()["total"] == 0
```

- [ ] **Step 2: 跑测试确认失败**

```powershell
python -m pytest tests/test_topics_api.py -v
```

Expected: FAIL（`ModuleNotFoundError: app.api.topics`）。

- [ ] **Step 3: 实现** `web/backend/app/api/topics.py`

```python
"""话题库 API：列表/搜索/筛选/收藏（PRD F1）。"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.auth import require_user

router = APIRouter(prefix="/api/topics", tags=["topics"])


@router.get("")
def list_topics(
    request: Request,
    q: str | None = None,
    platform: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    favorite: int | None = Query(default=None, ge=0, le=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: str = Depends(require_user),
):
    db = request.app.state.db
    where, params = [], []
    if q:
        where.append("t.title LIKE ?"); params.append(f"%{q}%")
    if platform:
        where.append("t.platform = ?"); params.append(platform)
    if start_date:
        where.append("t.pub_date >= ?"); params.append(start_date)
    if end_date:
        where.append("t.pub_date <= ?"); params.append(end_date)
    join = ""
    if favorite == 1:
        join = "JOIN inspirations i ON i.topic_id = t.id"
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    total = db.execute(
        f"SELECT COUNT(*) c FROM topics t {join} {where_sql}", params).fetchone()["c"]
    rows = db.execute(
        f"""SELECT t.*, EXISTS(SELECT 1 FROM inspirations i WHERE i.topic_id = t.id) favorited
            FROM topics t {join} {where_sql}
            ORDER BY t.id DESC LIMIT ? OFFSET ?""",
        [*params, page_size, (page - 1) * page_size],
    ).fetchall()
    return {
        "items": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/{topic_id}/favorite")
def toggle_favorite(topic_id: int, request: Request, user: str = Depends(require_user)):
    db = request.app.state.db
    if db.execute("SELECT 1 FROM topics WHERE id = ?", (topic_id,)).fetchone() is None:
        raise HTTPException(status_code=404, detail="话题不存在")
    existing = db.execute(
        "SELECT id FROM inspirations WHERE topic_id = ?", (topic_id,)).fetchone()
    if existing:
        db.execute("DELETE FROM inspirations WHERE id = ?", (existing["id"],))
        favorited = False
    else:
        db.execute(
            "INSERT INTO inspirations (topic_id, created_at) VALUES (?, ?)",
            (topic_id, datetime.now().isoformat(timespec="seconds")))
        favorited = True
    db.commit()
    return {"favorited": favorited}
```

- [ ] **Step 4: 跑测试确认通过**

```powershell
python -m pytest tests/test_topics_api.py -v
```

Expected: 4 passed。

- [ ] **Step 5: Commit**

```powershell
git add web/backend/app/api web/backend/tests/test_topics_api.py
git commit -m "feat: M1 话题库 API（搜索/筛选/收藏）"
```

---

### Task 6: 抓取 API（手动触发 + 日志查询）

**Files:**
- Create: `web/backend/app/api/crawl.py`
- Test: `web/backend/tests/test_crawl_api.py`

- [ ] **Step 1: 写失败测试** `web/backend/tests/test_crawl_api.py`

```python
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.api.crawl import router
from app.auth import hash_password
from app.db import connect, init_db
from app.services import crawler


@pytest.fixture()
def client(tmp_path, monkeypatch):
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="t")
    conn = connect(tmp_path / "app.db")
    init_db(conn)
    conn.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                 ("admin", hash_password("pw")))
    conn.commit()
    app.state.db = conn
    app.include_router(router)
    c = TestClient(app)
    c.post("/api/auth/login", json={"username": "admin", "password": "pw"})
    return c


def test_run_crawl_endpoint(client, monkeypatch):
    monkeypatch.setattr(crawler, "run_crawl",
                        lambda db, platforms=None: {"weibo": {"status": "ok", "count": 3}})
    r = client.post("/api/crawl/run")
    assert r.status_code == 200
    assert r.json()["summary"]["weibo"]["count"] == 3


def test_crawl_logs_endpoint(client):
    client.app.state.db.execute(
        "INSERT INTO crawl_logs (platform, status, count, message, created_at) "
        "VALUES ('weibo', 'failed', 0, '抓取失败', '2026-12-04T08:00:00')")
    client.app.state.db.commit()
    r = client.get("/api/crawl/logs")
    assert r.json()[0]["platform"] == "weibo"
    assert r.json()[0]["status"] == "failed"
```

- [ ] **Step 2: 跑测试确认失败**

```powershell
python -m pytest tests/test_crawl_api.py -v
```

Expected: FAIL（`ModuleNotFoundError: app.api.crawl`）。

- [ ] **Step 3: 实现** `web/backend/app/api/crawl.py`

```python
"""抓取 API：手动触发 + 日志查询（PRD F1 手动触发）。"""
from fastapi import APIRouter, Depends, Request

from app.auth import require_user
from app.services import crawler

router = APIRouter(prefix="/api/crawl", tags=["crawl"])


@router.post("/run")
def run_now(request: Request, user: str = Depends(require_user)):
    summary = crawler.run_crawl(request.app.state.db)
    return {"summary": summary}


@router.get("/logs")
def logs(request: Request, user: str = Depends(require_user)):
    rows = request.app.state.db.execute(
        "SELECT * FROM crawl_logs ORDER BY id DESC LIMIT 200").fetchall()
    return [dict(r) for r in rows]
```

注意：`run_now` 直接调用 `crawler.run_crawl`（模块属性引用），所以测试可以 monkeypatch `crawler.run_crawl`。

- [ ] **Step 4: 跑测试确认通过**

```powershell
python -m pytest tests/test_crawl_api.py -v
```

Expected: 2 passed。

- [ ] **Step 5: Commit**

```powershell
git add web/backend/app/api/crawl.py web/backend/tests/test_crawl_api.py
git commit -m "feat: M1 抓取 API（手动触发 + 日志）"
```

---

### Task 7: 调度（每日定时 + 启动补跑）

**Files:**
- Create: `web/backend/app/scheduler.py`
- Test: `web/backend/tests/test_scheduler.py`

- [ ] **Step 1: 写失败测试** `web/backend/tests/test_scheduler.py`

```python
import pytest

from app.db import connect, init_db
from app.scheduler import should_backfill_today


@pytest.fixture()
def db(tmp_path):
    conn = connect(tmp_path / "app.db")
    init_db(conn)
    yield conn
    conn.close()


def test_backfill_when_no_log_today(db):
    assert should_backfill_today(db) is True


def test_no_backfill_when_crawled_today(db):
    db.execute(
        "INSERT INTO crawl_logs (platform, status, count, message, created_at) "
        "VALUES ('weibo', 'ok', 5, '', datetime('now', 'localtime'))")
    db.commit()
    assert should_backfill_today(db) is False


def test_backfill_when_only_old_logs(db):
    db.execute(
        "INSERT INTO crawl_logs (platform, status, count, message, created_at) "
        "VALUES ('weibo', 'ok', 5, '', '2026-12-01T08:00:00')")
    db.commit()
    assert should_backfill_today(db) is True
```

- [ ] **Step 2: 跑测试确认失败**

```powershell
python -m pytest tests/test_scheduler.py -v
```

Expected: FAIL（`ModuleNotFoundError: app.scheduler`）。

- [ ] **Step 3: 实现** `web/backend/app/scheduler.py`

```python
"""调度：APScheduler 每日定时抓取 + 启动补跑判断（PRD F1 / 决策 2a）。
注意：APScheduler 在工作线程跑任务，SQLite 连接不能跨线程——
任务内用 db_path 新开连接。
"""
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler

from app.db import connect
from app.services.crawler import run_crawl


def should_backfill_today(db) -> bool:
    row = db.execute(
        "SELECT COUNT(*) c FROM crawl_logs "
        "WHERE date(created_at) = date('now', 'localtime')").fetchone()
    return row["c"] == 0


def _job(db_path: Path) -> None:
    conn = connect(db_path)
    try:
        run_crawl(conn)
    finally:
        conn.close()


def start_scheduler(db_path: Path, cfg: dict) -> BackgroundScheduler:
    sched = BackgroundScheduler()
    sched.add_job(
        _job, "cron",
        hour=cfg["crawl"]["cron_hour"],
        minute=cfg["crawl"]["cron_minute"],
        args=[db_path],
    )
    sched.start()
    return sched
```

- [ ] **Step 4: 跑测试确认通过**

```powershell
python -m pytest tests/test_scheduler.py -v
```

Expected: 3 passed。

- [ ] **Step 5: Commit**

```powershell
git add web/backend/app/scheduler.py web/backend/tests/test_scheduler.py
git commit -m "feat: M1 每日抓取调度与启动补跑"
```

---

### Task 8: 应用装配 + 冒烟验证

**Files:**
- Create: `web/backend/app/main.py`

- [ ] **Step 1: 实现** `web/backend/app/main.py`

```python
"""应用装配：create_app 工厂（测试可注入 tmp 库、关调度）。"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app import auth
from app.api import crawl as crawl_api
from app.api import topics as topics_api
from app.config import get_secret, load_config
from app.db import DEFAULT_DB_PATH, connect, init_db
from app.scheduler import should_backfill_today, start_scheduler
from app.services.crawler import run_crawl


def create_app(db_path: Path | None = None, start_sched: bool = True) -> FastAPI:
    cfg = load_config()
    db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(db_path)
    init_db(conn)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        sched = None
        if start_sched:
            if should_backfill_today(conn):
                run_crawl(conn)          # 启动补跑当日缺失
            sched = start_scheduler(db_path, cfg)
        yield
        if sched:
            sched.shutdown()

    app = FastAPI(title="播客工厂工作台", lifespan=lifespan)
    app.add_middleware(SessionMiddleware, secret_key=get_secret(cfg))
    app.state.db = conn
    app.include_router(auth.router)
    app.include_router(topics_api.router)
    app.include_router(crawl_api.router)
    return app


app = create_app()
```

- [ ] **Step 2: 全量回归**

```powershell
python -m pytest tests -v
```

Expected: 全部 passed（22 个）。

- [ ] **Step 3: 初始化管理员并起服务（人工冒烟）**

```powershell
$env:PODCAST_STUDIO_SECRET='dev-secret-change-me'
$env:PODCAST_STUDIO_ADMIN_PASSWORD='<由操作者设定>'
python -m app.init_admin
python -m uvicorn app.main:app --port 8000
```

另开终端验证（需真实网络；沙箱内抓取会失败属预期，看日志即可）：

```powershell
curl.exe -c cookies.txt -X POST http://127.0.0.1:8000/api/auth/login -H "Content-Type: application/json" -d '{\"username\":\"admin\",\"password\":\"<密码>\"}'
curl.exe -b cookies.txt http://127.0.0.1:8000/api/topics
curl.exe -b cookies.txt -X POST http://127.0.0.1:8000/api/crawl/run
curl.exe -b cookies.txt http://127.0.0.1:8000/api/crawl/logs
```

Expected: 登录 200；未带 cookie 访问 /api/topics 返回 401；手动抓取返回各平台 summary（失败的平台 status=failed，且 crawl_logs 如实记录）。

- [ ] **Step 4: Commit**

```powershell
git add web/backend/app/main.py
git commit -m "feat: M1 应用装配与启动补跑冒烟"
```

---

### Task 9: 前端骨架 + 登录页

**Files:**
- Create: `web/frontend/package.json`、`vite.config.js`、`index.html`
- Create: `web/frontend/src/main.js`、`App.vue`、`api.js`、`router.js`、`views/Login.vue`

- [ ] **Step 1: 手写骨架文件（不用交互式脚手架）**

`web/frontend/package.json`：

```json
{
  "name": "podcast-studio-frontend",
  "private": true,
  "version": "0.1.0",
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "axios": "^1.7.0",
    "element-plus": "^2.8.0",
    "vue": "^3.5.0",
    "vue-router": "^4.4.0"
  },
  "devDependencies": {
    "@vitejs/plugin-vue": "^5.1.0",
    "vite": "^5.4.0"
  }
}
```

`web/frontend/vite.config.js`：

```js
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
})
```

`web/frontend/index.html`：

```html
<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>播客工厂工作台</title>
  </head>
  <body>
    <div id="app"></div>
    <script type="module" src="/src/main.js"></script>
  </body>
</html>
```

`web/frontend/src/main.js`：

```js
import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import App from './App.vue'
import router from './router'

createApp(App).use(ElementPlus).use(router).mount('#app')
```

`web/frontend/src/api.js`：

```js
import axios from 'axios'

const api = axios.create({ baseURL: '/api', withCredentials: true })

api.interceptors.response.use(
  (r) => r,
  (err) => {
    if (err.response && err.response.status === 401 && location.pathname !== '/login') {
      location.href = '/login'
    }
    return Promise.reject(err)
  },
)

export default api
```

`web/frontend/src/router.js`：

```js
import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/login', component: () => import('./views/Login.vue') },
  { path: '/topics', component: () => import('./views/Topics.vue') },
  { path: '/', redirect: '/topics' },
]

export default createRouter({ history: createWebHistory(), routes })
```

`web/frontend/src/App.vue`：

```vue
<template>
  <el-container>
    <el-header v-if="showNav" style="display: flex; align-items: center; justify-content: space-between">
      <strong>播客工厂</strong>
      <el-button size="small" @click="logout">退出</el-button>
    </el-header>
    <el-main><router-view /></el-main>
  </el-container>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from './api'

const route = useRoute()
const router = useRouter()
const showNav = computed(() => route.path !== '/login')

async function logout() {
  await api.post('/auth/logout')
  router.push('/login')
}
</script>
```

`web/frontend/src/views/Login.vue`：

```vue
<template>
  <div style="max-width: 360px; margin: 120px auto">
    <el-card>
      <h2 style="text-align: center; margin-top: 0">播客工厂工作台</h2>
      <el-form @submit.prevent="login">
        <el-form-item>
          <el-input v-model="form.username" placeholder="用户名" />
        </el-form-item>
        <el-form-item>
          <el-input v-model="form.password" type="password" placeholder="密码" show-password />
        </el-form-item>
        <el-button type="primary" style="width: 100%" :loading="loading" @click="login">
          登录
        </el-button>
      </el-form>
    </el-card>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api from '../api'

const router = useRouter()
const form = reactive({ username: '', password: '' })
const loading = ref(false)

async function login() {
  loading.value = true
  try {
    await api.post('/auth/login', form)
    router.push('/topics')
  } catch {
    ElMessage.error('用户名或密码错误')
  } finally {
    loading.value = false
  }
}
</script>
```

- [ ] **Step 2: 安装依赖并起 dev server**

```powershell
cd web\frontend
npm install
npm run dev
```

Expected: Vite 起在 http://localhost:5173，浏览器打开见登录卡片（后端未起时登录报错属预期）。

- [ ] **Step 3: Commit**

```powershell
git add web/frontend
git commit -m "feat: M1 前端骨架与登录页"
```

---

### Task 10: 话题库页面（列表/搜索/筛选/收藏/手动抓取）

**Files:**
- Create: `web/frontend/src/views/Topics.vue`

- [ ] **Step 1: 实现** `web/frontend/src/views/Topics.vue`

```vue
<template>
  <div>
    <el-card style="margin-bottom: 12px">
      <el-row :gutter="8" align="middle">
        <el-col :span="6">
          <el-input v-model="filters.q" placeholder="搜索话题关键词" clearable @keyup.enter="load(1)" />
        </el-col>
        <el-col :span="4">
          <el-select v-model="filters.platform" placeholder="平台" clearable>
            <el-option v-for="p in platforms" :key="p" :label="p" :value="p" />
          </el-select>
        </el-col>
        <el-col :span="6">
          <el-date-picker
            v-model="dateRange" type="daterange" value-format="YYYY-MM-DD"
            start-placeholder="发布起" end-placeholder="发布止" />
        </el-col>
        <el-col :span="8" style="text-align: right">
          <el-button @click="load(1)">查询</el-button>
          <el-button :loading="crawling" @click="crawlNow">立即抓取</el-button>
        </el-col>
      </el-row>
    </el-card>

    <el-table :data="items" v-loading="loading" border>
      <el-table-column label="话题" min-width="280">
        <template #default="{ row }">
          <a :href="row.link" target="_blank" rel="noopener">{{ row.title }}</a>
        </template>
      </el-table-column>
      <el-table-column prop="platform" label="平台" width="100" />
      <el-table-column prop="heat" label="热度" width="140" />
      <el-table-column prop="pub_date" label="发布日期" width="120" />
      <el-table-column label="收藏" width="80">
        <template #default="{ row }">
          <el-button
            :type="row.favorited ? 'warning' : 'default'" size="small"
            @click="toggleFav(row)">
            {{ row.favorited ? '已收藏' : '收藏' }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-pagination
      style="margin-top: 12px; justify-content: flex-end"
      layout="total, prev, pager, next"
      :total="total" :page-size="pageSize" :current-page="page"
      @current-change="load" />
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../api'

const platforms = ['weibo', 'zhihu', 'douyin', 'xiaohongshu', 'douban']
const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const crawling = ref(false)
const dateRange = ref(null)
const filters = reactive({ q: '', platform: '' })

async function load(p = page.value) {
  loading.value = true
  try {
    const params = { page: p, page_size: pageSize }
    if (filters.q) params.q = filters.q
    if (filters.platform) params.platform = filters.platform
    if (dateRange.value && dateRange.value.length === 2) {
      params.start_date = dateRange.value[0]
      params.end_date = dateRange.value[1]
    }
    const { data } = await api.get('/topics', { params })
    items.value = data.items
    total.value = data.total
    page.value = data.page
  } finally {
    loading.value = false
  }
}

async function toggleFav(row) {
  const { data } = await api.post(`/topics/${row.id}/favorite`)
  row.favorited = data.favorited
}

async function crawlNow() {
  crawling.value = true
  try {
    const { data } = await api.post('/crawl/run')
    const brief = Object.entries(data.summary)
      .map(([p, s]) => `${p}:${s.status}(${s.count})`).join(' ')
    ElMessage.info(`抓取完成 — ${brief}`)
    load(1)
  } catch {
    ElMessage.error('抓取触发失败')
  } finally {
    crawling.value = false
  }
}

onMounted(() => load(1))
</script>
```

- [ ] **Step 2: 端到端冒烟（人工）**

后端（8000）与前端（5173）都起着，浏览器打开 http://localhost:5173：
1. 未登录访问 `/topics` → 接口 401 → 自动跳 `/login`
2. 登录成功 → 话题列表页
3. 点「立即抓取」→ 提示各平台 summary，列表刷新（沙箱/断网时 failed 属预期）
4. 搜索、平台筛选、日期筛选、收藏切换均生效

- [ ] **Step 3: Commit**

```powershell
git add web/frontend/src/views/Topics.vue
git commit -m "feat: M1 话题库页面（搜索/筛选/收藏/手动抓取）"
```

---

### Task 11: 收尾（全量回归 + worklog）

**Files:**
- Modify: `proj-context/worklog.md`（不存在则创建）

- [ ] **Step 1: 全量回归**

```powershell
cd web\backend
python -m pytest tests -v
```

Expected: 22 passed。

- [ ] **Step 2: 记 worklog**

在 `proj-context/worklog.md` 追加：

```markdown
## 2026-12-04 播客工厂 Web 化 M1
- 完成：后端骨架/登录/抓取服务/话题 API/抓取 API/调度/前端登录页/话题库页
- 纪律落地：缺链接/日期不入库；失败记 crawl_logs「暂无数据」
- 待办：M2 垂类匹配推荐（见 PRD §5 F2）
```

- [ ] **Step 3: Commit**

```powershell
git add proj-context/worklog.md
git commit -m "docs: M1 worklog"
```

---

## Self-Review 记录

- **Spec 覆盖**：PRD M1 = 骨架✓(T1/T8) 登录✓(T3/T9) 抓取✓(T4) 列表✓(T5/T10) 搜索✓ 收藏✓ 手动触发✓(T6) 每日调度✓(T7) 启动补跑✓(T8) 抓取日志✓(T6)。F2/F3/F4/F5 明确属 M2–M4，不在本计划。
- **占位符扫描**：无 TBD/TODO；所有代码步骤含完整代码。
- **类型一致性**：`run_crawl(db, platforms=None)`、`filter_valid(items)`、`should_backfill_today(db)`、`start_scheduler(db_path, cfg)`、`create_app(db_path=None, start_sched=True)`、`require_user(request)` 在各任务间签名一致。
- **已知环境注意**：真实抓取冒烟需网络（沙箱内失败属预期，纪律上如实记 failed）；`crawler.py` 的 `parents[4]` 指向仓库根 `scripts/`，若目录层级调整需同步改。
