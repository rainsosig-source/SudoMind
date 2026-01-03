"""
SudoMind SSH 터미널 클라이언트
외부에서 SSH처럼 접속하여 사용하는 CLI 클라이언트
"""
import requests
import websockets
import asyncio
import json
import sys
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt
from getpass import getpass

console = Console()

class SudoMindClient:
    """SudoMind API 클라이언트"""
    
    def __init__(self, server_url: str = "http://localhost:8000"):
        self.server_url = server_url.rstrip("/")
        self.ws_url = self.server_url.replace("http://", "ws://").replace("https://", "wss://")
        self.token = None
        self.session_id = None
    
    def login(self, username: str, password: str) -> bool:
        """API 서버 로그인"""
        try:
            response = requests.post(
                f"{self.server_url}/auth/login",
                json={"username": username, "password": password}
            )
            if response.status_code == 200:
                data = response.json()
                self.token = data["access_token"]
                return True
            else:
                console.print(f"[red]로그인 실패: {response.json().get('detail', 'Unknown error')}[/red]")
                return False
        except requests.exceptions.ConnectionError:
            console.print(f"[red]서버 연결 실패: {self.server_url}[/red]")
            return False
    
    def chat(self, message: str) -> str:
        """채팅 메시지 전송 (REST API)"""
        if not self.token:
            return "로그인이 필요합니다."
        
        response = requests.post(
            f"{self.server_url}/chat",
            json={"message": message, "session_id": self.session_id},
            headers={"Authorization": f"Bearer {self.token}"}
        )
        
        if response.status_code == 200:
            data = response.json()
            self.session_id = data["session_id"]
            return data["response"]
        else:
            return f"오류: {response.json().get('detail', 'Unknown error')}"
    
    async def chat_stream(self, message: str):
        """WebSocket을 통한 스트리밍 채팅"""
        if not self.session_id:
            import uuid
            self.session_id = str(uuid.uuid4())
        
        uri = f"{self.ws_url}/ws/{self.session_id}"
        
        try:
            async with websockets.connect(uri) as websocket:
                await websocket.send(message)
                
                while True:
                    response = await websocket.recv()
                    data = json.loads(response)
                    
                    if data["type"] == "chunk":
                        console.print(data["content"], end="")
                    elif data["type"] == "done":
                        console.print()  # 줄바꿈
                        break
        except Exception as e:
            console.print(f"[red]WebSocket 오류: {e}[/red]")
    
    def get_status(self) -> dict:
        """서버 상태 조회"""
        if not self.token:
            return {"error": "로그인이 필요합니다."}
        
        response = requests.get(
            f"{self.server_url}/status",
            headers={"Authorization": f"Bearer {self.token}"}
        )
        return response.json()


def print_banner():
    """배너 출력"""
    banner = """
╔═══════════════════════════════════════════════════════════╗
║                                                           ║
║   ███████╗██╗   ██╗██████╗  ██████╗ ███╗   ███╗██╗███╗   ██╗██████╗  ║
║   ██╔════╝██║   ██║██╔══██╗██╔═══██╗████╗ ████║██║████╗  ██║██╔══██╗ ║
║   ███████╗██║   ██║██║  ██║██║   ██║██╔████╔██║██║██╔██╗ ██║██║  ██║ ║
║   ╚════██║██║   ██║██║  ██║██║   ██║██║╚██╔╝██║██║██║╚██╗██║██║  ██║ ║
║   ███████║╚██████╔╝██████╔╝╚██████╔╝██║ ╚═╝ ██║██║██║ ╚████║██████╔╝ ║
║   ╚══════╝ ╚═════╝ ╚═════╝  ╚═════╝ ╚═╝     ╚═╝╚═╝╚═╝  ╚═══╝╚═════╝  ║
║                                                           ║
║              AI-Powered Linux System Controller           ║
║                                                           ║
╚═══════════════════════════════════════════════════════════╝
"""
    console.print(banner, style="bold cyan")


def main():
    """메인 CLI 루프"""
    print_banner()
    
    # 서버 URL 입력
    if len(sys.argv) > 1:
        server_url = sys.argv[1]
    else:
        server_url = Prompt.ask(
            "[cyan]서버 주소[/cyan]",
            default="http://localhost:8000"
        )
    
    client = SudoMindClient(server_url)
    
    # 로그인
    console.print("\n[yellow]로그인이 필요합니다.[/yellow]")
    username = Prompt.ask("[cyan]사용자명[/cyan]", default="admin")
    password = getpass("비밀번호: ")
    
    if not client.login(username, password):
        console.print("[red]로그인 실패. 프로그램을 종료합니다.[/red]")
        return
    
    console.print("[green]✓ 로그인 성공![/green]\n")
    console.print("[dim]명령어 도움말: /help | 종료: /exit[/dim]\n")
    
    # 대화 루프
    while True:
        try:
            user_input = Prompt.ask("[bold green]You[/bold green]")
            
            if not user_input.strip():
                continue
            
            # 특수 명령어 처리
            if user_input.strip().lower() == "/exit":
                console.print("[yellow]안녕히 가세요! 👋[/yellow]")
                break
            elif user_input.strip().lower() == "/help":
                help_text = """
## 사용 가능한 명령어

- `/exit` - 클라이언트 종료
- `/help` - 이 도움말 표시
- `/status` - 서버 상태 확인
- `/clear` - 화면 지우기

## 자연어 명령 예시

- "현재 디스크 사용량 알려줘"
- "nginx 설치하는 방법 검색해줘"
- "SSH 설정 파일 보여줘"
- "시스템 업데이트 해줘"
                """
                console.print(Markdown(help_text))
                continue
            elif user_input.strip().lower() == "/status":
                status = client.get_status()
                console.print(Panel(json.dumps(status, indent=2), title="서버 상태"))
                continue
            elif user_input.strip().lower() == "/clear":
                console.clear()
                print_banner()
                continue
            
            # AI 응답 받기
            console.print("\n[bold cyan]SudoMind[/bold cyan]", end=": ")
            response = client.chat(user_input)
            console.print(Markdown(response))
            console.print()
            
        except KeyboardInterrupt:
            console.print("\n[yellow]Ctrl+C 감지. /exit으로 종료하세요.[/yellow]")
        except Exception as e:
            console.print(f"[red]오류: {e}[/red]")


if __name__ == "__main__":
    main()
