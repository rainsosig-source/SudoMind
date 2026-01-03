"""
SudoMind REST API 서버
외부 SSH/웹/앱에서 접속 가능한 API 제공
"""
from fastapi import FastAPI, HTTPException, Depends, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List, Dict
from datetime import datetime, timedelta
from jose import JWTError, jwt
from passlib.context import CryptContext
import asyncio
import uuid

# ============================================================
# 설정
# ============================================================

SECRET_KEY = "your-secret-key-change-in-production"  # 프로덕션에서 변경 필수!
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24시간

# ============================================================
# Pydantic 모델
# ============================================================

class UserCredentials(BaseModel):
    username: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None

class ChatResponse(BaseModel):
    response: str
    session_id: str
    timestamp: str
    actions_taken: Optional[List[Dict]] = None

class SystemStatus(BaseModel):
    status: str
    model_loaded: bool
    active_sessions: int
    uptime: str

# ============================================================
# 보안 설정
# ============================================================

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()

# 간단한 사용자 DB (프로덕션에서는 실제 DB 사용)
fake_users_db = {
    "admin": {
        "username": "admin",
        "hashed_password": pwd_context.hash("sudomind123"),  # 기본 비밀번호
        "disabled": False,
    }
}

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise HTTPException(status_code=401, detail="Invalid token")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    user = fake_users_db.get(username)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    return user

# ============================================================
# FastAPI 앱
# ============================================================

app = FastAPI(
    title="SudoMind API",
    description="AI-Powered Linux System Controller API",
    version="1.0.0",
)

# CORS 설정 (원격 접속 허용)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 프로덕션에서는 특정 도메인만 허용
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 세션 저장소
sessions: Dict[str, Dict] = {}
start_time = datetime.now()

# Agent 인스턴스 (지연 로딩)
_agent = None

def get_agent():
    global _agent
    if _agent is None:
        from core.agent import SudoMindAgent
        _agent = SudoMindAgent()
    return _agent

# ============================================================
# API 엔드포인트
# ============================================================

@app.get("/", tags=["Health"])
async def root():
    """헬스 체크"""
    return {"status": "ok", "service": "SudoMind API"}

@app.post("/auth/login", response_model=Token, tags=["Authentication"])
async def login(credentials: UserCredentials):
    """로그인 및 JWT 토큰 발급"""
    user = fake_users_db.get(credentials.username)
    if not user or not verify_password(credentials.password, user["hashed_password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    access_token = create_access_token(
        data={"sub": credentials.username},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/status", response_model=SystemStatus, tags=["System"])
async def get_status(user: dict = Depends(get_current_user)):
    """시스템 상태 조회"""
    uptime = datetime.now() - start_time
    return SystemStatus(
        status="running",
        model_loaded=_agent is not None and _agent.llm._loaded if _agent else False,
        active_sessions=len(sessions),
        uptime=str(uptime)
    )

@app.post("/chat", response_model=ChatResponse, tags=["Chat"])
async def chat(request: ChatRequest, user: dict = Depends(get_current_user)):
    """
    채팅 메시지 처리
    
    - 자연어 명령을 받아 시스템 작업 수행
    - 필요시 자동으로 인터넷 검색
    - 세션 기반 대화 히스토리 유지
    """
    agent = get_agent()
    
    # 세션 관리
    session_id = request.session_id or str(uuid.uuid4())
    if session_id not in sessions:
        sessions[session_id] = {
            "created_at": datetime.now().isoformat(),
            "history": []
        }
    
    # Agent 실행
    try:
        response, actions = await asyncio.to_thread(
            agent.run, 
            request.message,
            session_id=session_id
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
    # 히스토리 저장
    sessions[session_id]["history"].append({
        "user": request.message,
        "assistant": response,
        "timestamp": datetime.now().isoformat()
    })
    
    return ChatResponse(
        response=response,
        session_id=session_id,
        timestamp=datetime.now().isoformat(),
        actions_taken=actions
    )

@app.get("/sessions", tags=["Sessions"])
async def list_sessions(user: dict = Depends(get_current_user)):
    """활성 세션 목록 조회"""
    return {
        session_id: {
            "created_at": data["created_at"],
            "message_count": len(data["history"])
        }
        for session_id, data in sessions.items()
    }

@app.delete("/sessions/{session_id}", tags=["Sessions"])
async def delete_session(session_id: str, user: dict = Depends(get_current_user)):
    """세션 삭제"""
    if session_id in sessions:
        del sessions[session_id]
        return {"status": "deleted", "session_id": session_id}
    raise HTTPException(status_code=404, detail="Session not found")

# ============================================================
# WebSocket 엔드포인트 (실시간 스트리밍)
# ============================================================

@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    """
    WebSocket 연결로 실시간 스트리밍 응답 제공
    
    SSH 클라이언트나 터미널 앱에서 실시간 출력 확인 가능
    """
    await websocket.accept()
    
    # 세션 초기화
    if session_id not in sessions:
        sessions[session_id] = {
            "created_at": datetime.now().isoformat(),
            "history": []
        }
    
    try:
        while True:
            # 메시지 수신
            data = await websocket.receive_text()
            
            # Agent 스트리밍 실행
            agent = get_agent()
            
            async for chunk in agent.run_stream(data, session_id=session_id):
                await websocket.send_json({
                    "type": "chunk",
                    "content": chunk
                })
            
            await websocket.send_json({
                "type": "done",
                "session_id": session_id
            })
            
    except WebSocketDisconnect:
        print(f"WebSocket disconnected: {session_id}")


# ============================================================
# 서버 실행 함수
# ============================================================

def run_server(host: str = "0.0.0.0", port: int = 8000):
    """API 서버 실행"""
    import uvicorn
    print(f"""
╔═══════════════════════════════════════════════════════════╗
║                    SudoMind API Server                    ║
╠═══════════════════════════════════════════════════════════╣
║  🌐 API:       http://{host}:{port}                         ║
║  📚 Docs:      http://{host}:{port}/docs                    ║
║  🔌 WebSocket: ws://{host}:{port}/ws/{{session_id}}           ║
╠═══════════════════════════════════════════════════════════╣
║  기본 로그인: admin / sudomind123                          ║
╚═══════════════════════════════════════════════════════════╝
    """)
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    run_server()
