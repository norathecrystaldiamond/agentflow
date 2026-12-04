"""配置加载：config.yaml + 环境变量密钥。密钥不落仓（backend/.env，已被 .gitignore 忽略）。"""
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent          # app/
DEFAULT_CONFIG_PATH = BASE_DIR.parent / "config.yaml"  # backend/config.yaml
ENV_FILE_PATH = BASE_DIR.parent / ".env"            # backend/.env


def load_config(path: Path | None = None) -> dict:
    with open(Path(path) if path else DEFAULT_CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_secret(cfg: dict) -> str:
    # 优先真实环境变量；否则从 backend/.env 读（本地开发）
    load_dotenv(ENV_FILE_PATH)
    env_name = cfg["server"]["session_secret_env"]
    secret = os.environ.get(env_name)
    if not secret:
        raise RuntimeError(
            f"缺少环境变量 {env_name}（session 密钥）——"
            f"请复制 backend/.env.example 为 backend/.env 并填入密钥"
        )
    return secret
