"""
SudoMind 설정 파일
"""
import os
from pathlib import Path

# ============================================================
# LLM 백엔드 설정
# ============================================================

# LLM 백엔드 선택: "ollama" 또는 "huggingface"
LLM_BACKEND = os.getenv("SUDOMIND_BACKEND", "ollama")

# --- Ollama 설정 ---
OLLAMA_MODEL = os.getenv("SUDOMIND_OLLAMA_MODEL", "gemma3:27b")
OLLAMA_BASE_URL = os.getenv("OLLAMA_HOST", "http://localhost:11434")

# --- HuggingFace 설정 (백업용) ---
MODEL_NAME = os.getenv("SUDOMIND_MODEL", "Qwen/Qwen2.5-7B-Instruct")
MODEL_DTYPE = "bfloat16"
DEVICE_MAP = "auto"
LOAD_IN_4BIT = True
BNB_4BIT_COMPUTE_DTYPE = "bfloat16"
BNB_4BIT_QUANT_TYPE = "nf4"

# 생성 설정 (공통)
MAX_NEW_TOKENS = 2048
TEMPERATURE = 0.7
TOP_P = 0.9
DO_SAMPLE = True

# ============================================================
# 검색 설정
# ============================================================

# Tavily API 키 (선택사항 - 더 나은 검색 결과)
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", None)

# DuckDuckGo 검색 설정
SEARCH_MAX_RESULTS = 5
SEARCH_TIMEOUT = 10  # 초

# ============================================================
# 안전 설정
# ============================================================

# 위험 명령어 블랙리스트
DANGEROUS_COMMANDS = [
    r"rm\s+-rf\s+/",           # rm -rf /
    r"rm\s+-rf\s+/\*",         # rm -rf /*
    r"dd\s+if=/dev/zero",      # dd로 디스크 덮어쓰기
    r"dd\s+if=/dev/random",
    r"mkfs\.",                 # 파일시스템 포맷
    r":\(\)\{\s*:\|:&\s*\};:", # Fork bomb
    r">\s*/dev/sda",           # 디스크 직접 쓰기
    r"chmod\s+-R\s+777\s+/",   # 전체 권한 변경
    r"chown\s+-R.*\s+/",       # 전체 소유자 변경
    r"mv\s+/\s+",              # 루트 이동
    r"wget.*\|\s*sh",          # 원격 스크립트 실행
    r"curl.*\|\s*sh",
    r"curl.*\|\s*bash",
]

# sudo가 필요한 명령어 패턴 (사용자 확인 필요)
SUDO_PATTERNS = [
    r"^sudo\s+",
    r"apt\s+install",
    r"apt\s+remove",
    r"apt\s+update",
    r"apt\s+upgrade",
    r"yum\s+install",
    r"yum\s+remove",
    r"dnf\s+install",
    r"systemctl\s+",
    r"service\s+",
]

# 명령어 실행 타임아웃 (초)
COMMAND_TIMEOUT = 60

# 명령어 실행 전 사용자 확인 여부
REQUIRE_CONFIRMATION = True

# ============================================================
# Agent 설정
# ============================================================

# ReAct 최대 반복 횟수
MAX_REACT_ITERATIONS = 10

# 대화 히스토리 최대 길이
MAX_HISTORY_LENGTH = 20

# ============================================================
# 경로 설정
# ============================================================

PROJECT_ROOT = Path(__file__).parent
LOGS_DIR = PROJECT_ROOT / "logs"
LOGS_DIR.mkdir(exist_ok=True)
