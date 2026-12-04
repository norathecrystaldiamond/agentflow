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
