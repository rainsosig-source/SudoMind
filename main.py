#!/usr/bin/env python3
"""
SudoMind - AI-Powered Multi-Server Linux Controller
메인 실행 파일
"""
import argparse
import sys
from pathlib import Path

# 프로젝트 루트 경로 추가
sys.path.insert(0, str(Path(__file__).parent))


def run_cli():
    """로컬 CLI 모드 실행"""
    from rich.console import Console
    from rich.markdown import Markdown
    from rich.panel import Panel
    from rich.prompt import Prompt
    
    from core.agent import SudoMindAgent
    from ssh.server_inventory import get_inventory
    from ssh.connection_manager import get_ssh_manager
    
    console = Console()
    
    # 배너 출력
    banner = r"""
[bold cyan]
╔══════════════════════════════════════════╗
║   ____            _       __  __ _       ║
║  / ___| _   _  __| | ___ |  \/  (_)_ __  ║
║  \___ \| | | |/ _` |/ _ \| |\/| | | '_ \ ║
║   ___) | |_| | (_| | (_) | |  | | | | | |║
║  |____/ \__,_|\__,_|\___/|_|  |_|_|_| |_|║
║                                          ║
║   AI-Powered Linux Server Controller     ║
╚══════════════════════════════════════════╝
[/bold cyan]
"""
    console.print(banner)
    
    # 초기화
    console.print("[yellow]🔄 시스템 초기화 중...[/yellow]")
    
    inventory = get_inventory()
    ssh_manager = get_ssh_manager()
    
    server_count = len(inventory.list_servers())
    console.print(f"[green]✓ 서버 인벤토리 로드 완료! 등록된 서버: {server_count}개[/green]")
    
    # LLM 모델 로드 (시작 시 즉시 로드)
    console.print("[yellow]🤖 LLM 모델 로딩 중... (첫 실행 시 다운로드가 필요할 수 있습니다)[/yellow]")
    agent = SudoMindAgent()
    agent.llm.load()  # 즉시 로드
    console.print("[green]✓ LLM 모델 로드 완료![/green]")
    
    console.print(f"[green]✓ 초기화 완료![/green]\n")
    
    # 서버가 1개면 자동 연결
    servers = inventory.list_servers()
    if len(servers) == 1:
        server = servers[0]
        if server.enabled:
            console.print(f"[cyan]🔗 유일한 서버 '{server.name}'에 자동 연결 시도 중...[/cyan]")
            success, msg = ssh_manager.connect(server.name)
            if success:
                ssh_manager.set_active(server.name)
                console.print(f"[green]✓ {msg}[/green]\n")
            else:
                console.print(f"[yellow]⚠️ 자동 연결 실패: {msg}[/yellow]\n")
    elif len(servers) == 0:
        console.print("[dim]팁: servers.json에 서버를 추가하거나 /add-server 명령을 사용하세요.[/dim]")
    else:
        console.print(f"[dim]팁: /connect <서버이름> 또는 /connect <번호>로 서버에 연결하세요.[/dim]")
    
    console.print("[dim]명령어 도움말: /help | 종료: /exit[/dim]\n")
    
    # 대화 루프
    while True:
        try:
            # 활성 서버 표시
            active = ssh_manager.active_server or "없음"
            prompt_text = f"[bold green]You[/bold green] [dim]({active})[/dim]"
            
            user_input = Prompt.ask(prompt_text)
            
            if not user_input.strip():
                continue
            
            # 특수 명령어 처리
            cmd = user_input.strip().lower()
            
            if cmd == "/exit" or cmd == "/quit":
                console.print("[yellow]👋 연결을 종료합니다...[/yellow]")
                ssh_manager.disconnect_all()
                break
            
            elif cmd == "/help":
                help_text = """
## SudoMind 명령어 도움말

### 시스템 명령어
- `/exit`, `/quit` - 프로그램 종료
- `/help` - 이 도움말 표시
- `/clear` - 화면 지우기
- `/status` - 서버 연결 상태 확인

### 서버 관리
- `/servers` - 등록된 서버 목록
- `/add-server` - 새 서버 추가
- `/connect <서버>` - 서버 연결
- `/switch <서버>` - 활성 서버 변경

### 자연어 명령 예시
- "현재 디스크 사용량 알려줘"
- "모든 서버 업타임 확인해줘"
- "web1 서버 nginx 상태 확인해줘"
- "nginx 설치하는 방법 검색해줘"
                """
                console.print(Markdown(help_text))
                continue
            
            elif cmd == "/clear":
                console.clear()
                console.print(banner)
                continue
            
            elif cmd == "/status":
                console.print(Panel(ssh_manager.get_status_table(), title="서버 상태"))
                continue
            
            elif cmd == "/servers":
                console.print(Panel(inventory.to_table(), title="등록된 서버"))
                continue
            
            elif cmd.startswith("/connect "):
                server_input = cmd.split(" ", 1)[1].strip()
                
                # 번호로 접속 지원
                servers = inventory.list_servers()
                if server_input.isdigit():
                    idx = int(server_input) - 1  # 1-based index
                    if 0 <= idx < len(servers):
                        server_name = servers[idx].name
                    else:
                        console.print(f"[red]잘못된 번호입니다. 1~{len(servers)} 사이로 입력하세요.[/red]")
                        continue
                else:
                    server_name = server_input
                
                success, msg = ssh_manager.connect(server_name)
                if success:
                    ssh_manager.set_active(server_name)
                console.print(f"[{'green' if success else 'red'}]{msg}[/]")
                continue
            
            elif cmd.startswith("/switch "):
                server_name = cmd.split(" ", 1)[1].strip()
                success, msg = ssh_manager.set_active(server_name)
                console.print(f"[{'green' if success else 'red'}]{msg}[/]")
                continue
            
            elif cmd == "/add-server":
                console.print("[cyan]새 서버 추가[/cyan]")
                name = Prompt.ask("서버 이름 (별명)")
                host = Prompt.ask("호스트 주소")
                username = Prompt.ask("사용자명", default="root")
                port = int(Prompt.ask("SSH 포트", default="22"))
                auth_type = Prompt.ask("인증 방식", choices=["key", "password"], default="key")
                
                if auth_type == "key":
                    key_file = Prompt.ask("키 파일 경로", default="~/.ssh/id_rsa")
                    inventory.add_server(name, host, username, port, auth_type, key_file=key_file)
                else:
                    from getpass import getpass
                    password = getpass("비밀번호: ")
                    inventory.add_server(name, host, username, port, auth_type, password=password)
                
                console.print(f"[green]✓ 서버 '{name}' 추가됨[/green]")
                continue
            
            # AI 응답 (로딩 스피너와 함께)
            from rich.status import Status
            import random
            import time
            from datetime import datetime
            
            thinking_messages = [
                "🤔 생각하는 중...",
                "🧠 분석 중...",
                "💭 처리 중...",
                "🔍 명령 해석 중...",
                "⚙️ 작업 준비 중...",
                "🚀 실행 준비 중...",
            ]
            
            start_time = time.time()
            start_datetime = datetime.now().strftime("%H:%M:%S")
            
            try:
                with Status(f"{random.choice(thinking_messages)} [dim](시작: {start_datetime})[/dim]", spinner="dots", console=console):
                    response, actions = agent.run(user_input)
                
                elapsed = time.time() - start_time
                console.print(f"\n[bold cyan]SudoMind[/bold cyan] [dim]({elapsed:.1f}초)[/dim]: ", end="")
                console.print(Markdown(response))
                
                if actions:
                    console.print(f"\n[dim]실행된 도구: {', '.join(a['tool'] for a in actions)}[/dim]")
            except Exception as e:
                elapsed = time.time() - start_time
                console.print(f"\n[bold cyan]SudoMind[/bold cyan] [dim]({elapsed:.1f}초)[/dim]: [red]오류: {e}[/red]")
            
            console.print()
            
        except KeyboardInterrupt:
            console.print("\n[yellow]Ctrl+C 감지. /exit으로 종료하세요.[/yellow]")
        except Exception as e:
            console.print(f"[red]오류: {e}[/red]")


def run_server(host: str = "0.0.0.0", port: int = 8000):
    """API 서버 모드 실행"""
    from api.server import run_server as start_api_server
    start_api_server(host, port)


def main():
    """메인 진입점"""
    parser = argparse.ArgumentParser(
        description="SudoMind - AI-Powered Multi-Server Linux Controller"
    )
    
    subparsers = parser.add_subparsers(dest="command", help="실행 모드")
    
    # CLI 모드
    cli_parser = subparsers.add_parser("cli", help="로컬 CLI 모드")
    
    # GUI 모드
    gui_parser = subparsers.add_parser("gui", help="데스크톱 GUI 모드")
    
    # 서버 모드
    server_parser = subparsers.add_parser("server", help="API 서버 모드")
    server_parser.add_argument("--host", default="0.0.0.0", help="바인딩 호스트")
    server_parser.add_argument("--port", type=int, default=8000, help="포트 번호")
    
    # 클라이언트 모드
    client_parser = subparsers.add_parser("client", help="원격 클라이언트 모드")
    client_parser.add_argument("--url", default="http://localhost:8000", help="서버 URL")
    
    args = parser.parse_args()
    
    if args.command == "gui":
        from gui.main_window import run_gui
        run_gui()
    elif args.command == "server":
        run_server(args.host, args.port)
    elif args.command == "client":
        # client.py 실행
        import subprocess
        subprocess.run([sys.executable, "client.py", args.url])
    else:
        # 기본: CLI 모드
        run_cli()


if __name__ == "__main__":
    main()
