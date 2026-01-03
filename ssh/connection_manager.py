"""
SSH 연결 관리자
Paramiko 기반 다중 SSH 연결 풀 관리
"""
import paramiko
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
from concurrent.futures import ThreadPoolExecutor, as_completed

from ssh.server_inventory import ServerConfig, ServerInventory, get_inventory
from security.credential_manager import CredentialManager, get_credential_manager

import sys
sys.path.append('..')
import config


class ConnectionStatus(str, Enum):
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    ERROR = "error"


@dataclass
class SSHConnection:
    """SSH 연결 정보"""
    server: ServerConfig
    client: Optional[paramiko.SSHClient] = None
    status: ConnectionStatus = ConnectionStatus.DISCONNECTED
    last_activity: float = 0
    error_message: str = ""
    
    @property
    def is_connected(self) -> bool:
        if self.client is None:
            return False
        try:
            transport = self.client.get_transport()
            return transport is not None and transport.is_active()
        except:
            return False


class SSHConnectionManager:
    """다중 SSH 연결 관리자"""
    
    def __init__(self, inventory: ServerInventory = None, credential_manager: CredentialManager = None):
        """
        Args:
            inventory: 서버 인벤토리 (없으면 기본 인벤토리 사용)
            credential_manager: 자격 증명 관리자 (없으면 기본 관리자 사용)
        """
        self.inventory = inventory or get_inventory()
        self.credentials = credential_manager or get_credential_manager()
        self.connections: Dict[str, SSHConnection] = {}
        self.active_server: Optional[str] = None
        self._lock = threading.Lock()
        
        # 연결 유지 스레드
        self._keepalive_thread = None
        self._keepalive_running = False
    
    def connect(self, server_name: str) -> Tuple[bool, str]:
        """
        서버에 SSH 연결
        
        Args:
            server_name: 서버 이름
            
        Returns:
            (성공 여부, 메시지)
        """
        server = self.inventory.get_server(server_name)
        if server is None:
            return False, f"서버를 찾을 수 없습니다: {server_name}"
        
        if not server.enabled:
            return False, f"비활성화된 서버입니다: {server_name}"
        
        with self._lock:
            # 이미 연결된 경우
            if server_name in self.connections and self.connections[server_name].is_connected:
                return True, f"이미 연결됨: {server_name}"
            
            # 새 연결 생성
            conn = SSHConnection(server=server, status=ConnectionStatus.CONNECTING)
            self.connections[server_name] = conn
        
        try:
            client = paramiko.SSHClient()
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            
            # 연결 파라미터
            connect_kwargs = {
                "hostname": server.host,
                "port": server.port,
                "username": server.username,
                "timeout": 10,
            }
            
            # 인증 방식
            if server.auth_type.value == "key":
                key_path = Path(server.key_file).expanduser() if server.key_file else Path.home() / ".ssh" / "id_rsa"
                if key_path.exists():
                    connect_kwargs["key_filename"] = str(key_path)
                    # passphrase: 서버 설정 → 자격 증명 관리자 순으로 조회
                    passphrase = server.passphrase
                    if not passphrase:
                        creds = self.credentials.get_credentials(server_name, interactive=False)
                        passphrase = creds.key_passphrase
                    if passphrase:
                        connect_kwargs["passphrase"] = passphrase
                else:
                    return False, f"SSH 키 파일을 찾을 수 없습니다: {key_path}"
            else:
                # 비밀번호: 서버 설정 → 자격 증명 관리자 순으로 조회
                password = server.password
                if not password or password == "***":
                    creds = self.credentials.get_credentials(server_name, interactive=False)
                    password = creds.ssh_password
                
                if not password:
                    return False, f"비밀번호가 설정되지 않았습니다: {server_name}\n환경변수 SUDOMIND_{server_name.upper()}_PASSWORD 또는 자격 증명 관리자를 사용하세요."
                connect_kwargs["password"] = password
            
            # 연결
            client.connect(**connect_kwargs)
            
            with self._lock:
                conn.client = client
                conn.status = ConnectionStatus.CONNECTED
                conn.last_activity = time.time()
                conn.error_message = ""
            
            return True, f"연결 성공: {server_name} ({server.host})"
            
        except paramiko.AuthenticationException:
            error_msg = "인증 실패 - 자격 증명을 확인하세요"
        except paramiko.SSHException as e:
            error_msg = f"SSH 오류: {str(e)}"
        except Exception as e:
            error_msg = f"연결 실패: {str(e)}"
        
        with self._lock:
            conn.status = ConnectionStatus.ERROR
            conn.error_message = error_msg
        
        return False, error_msg
    
    def disconnect(self, server_name: str) -> Tuple[bool, str]:
        """서버 연결 해제"""
        with self._lock:
            if server_name not in self.connections:
                return False, f"연결이 없습니다: {server_name}"
            
            conn = self.connections[server_name]
            if conn.client:
                try:
                    conn.client.close()
                except:
                    pass
            
            conn.client = None
            conn.status = ConnectionStatus.DISCONNECTED
            
            if self.active_server == server_name:
                self.active_server = None
        
        return True, f"연결 해제됨: {server_name}"
    
    def disconnect_all(self) -> None:
        """모든 연결 해제"""
        with self._lock:
            for conn in self.connections.values():
                if conn.client:
                    try:
                        conn.client.close()
                    except:
                        pass
                    conn.client = None
                    conn.status = ConnectionStatus.DISCONNECTED
            self.active_server = None
    
    def execute(self, server_name: str, command: str, timeout: int = None) -> Tuple[bool, str, str]:
        """
        특정 서버에서 명령 실행
        
        Args:
            server_name: 서버 이름
            command: 실행할 명령어
            timeout: 타임아웃 (초)
            
        Returns:
            (성공 여부, stdout, stderr)
        """
        timeout = timeout or config.COMMAND_TIMEOUT
        
        # 연결 확인/재연결
        if server_name not in self.connections or not self.connections[server_name].is_connected:
            success, msg = self.connect(server_name)
            if not success:
                return False, "", msg
        
        conn = self.connections[server_name]
        
        # sudo 명령 감지 및 비밀번호 처리
        if 'sudo ' in command:
            server = self.inventory.get_server(server_name)
            sudo_password = server.sudo_password if server else None
            
            if sudo_password:
                # 모든 sudo를 sudo -S로 변경하고 비밀번호 전달
                # SUDO_ASKPASS 환경변수를 사용하여 비밀번호 전달
                # 또는 각 sudo 앞에 echo password | 추가
                import re
                # 모든 'sudo '를 찾아서 'echo password | sudo -S '로 교체
                # 단, 이미 -S가 있는 경우는 제외
                command = re.sub(
                    r'\bsudo(?!\s+-S)\s+', 
                    f"echo '{sudo_password}' | sudo -S ", 
                    command
                )
        
        try:
            stdin, stdout, stderr = conn.client.exec_command(command, timeout=timeout)
            
            stdout_str = stdout.read().decode('utf-8', errors='replace')
            stderr_str = stderr.read().decode('utf-8', errors='replace')
            exit_code = stdout.channel.recv_exit_status()
            
            # sudo 비밀번호 관련 stderr 메시지 정리
            if '[sudo]' in stderr_str:
                stderr_str = '\n'.join(
                    line for line in stderr_str.split('\n') 
                    if not line.strip().startswith('[sudo]')
                )
            
            conn.last_activity = time.time()
            
            return exit_code == 0, stdout_str, stderr_str
            
        except Exception as e:
            conn.status = ConnectionStatus.ERROR
            conn.error_message = str(e)
            return False, "", f"명령 실행 오류: {str(e)}"
    
    def execute_on_active(self, command: str) -> Tuple[bool, str, str]:
        """현재 활성 서버에서 명령 실행"""
        if not self.active_server:
            return False, "", "활성 서버가 없습니다. 먼저 서버를 선택하세요."
        return self.execute(self.active_server, command)
    
    def execute_all(self, command: str, group: str = None) -> Dict[str, Tuple[bool, str, str]]:
        """
        모든 서버 (또는 특정 그룹)에서 명령 실행
        
        Args:
            command: 실행할 명령어
            group: 특정 그룹만 대상 (선택)
            
        Returns:
            {서버이름: (성공, stdout, stderr)} 딕셔너리
        """
        results = {}
        
        # 대상 서버 선택
        if group:
            servers = self.inventory.get_servers_by_group(group)
        else:
            servers = self.inventory.list_servers()
        
        enabled_servers = [s for s in servers if s.enabled]
        
        # 병렬 실행
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = {
                executor.submit(self.execute, server.name, command): server.name
                for server in enabled_servers
            }
            
            for future in as_completed(futures):
                server_name = futures[future]
                try:
                    results[server_name] = future.result()
                except Exception as e:
                    results[server_name] = (False, "", str(e))
        
        return results
    
    def set_active(self, server_name: str) -> Tuple[bool, str]:
        """활성 서버 설정"""
        if server_name not in self.inventory.servers:
            return False, f"서버를 찾을 수 없습니다: {server_name}"
        
        # 연결 확인
        if server_name not in self.connections or not self.connections[server_name].is_connected:
            success, msg = self.connect(server_name)
            if not success:
                return False, msg
        
        self.active_server = server_name
        return True, f"활성 서버 변경: {server_name}"
    
    def get_status(self) -> Dict[str, dict]:
        """모든 서버 연결 상태"""
        status = {}
        for server in self.inventory.list_servers():
            conn = self.connections.get(server.name)
            if conn:
                status[server.name] = {
                    "host": server.host,
                    "status": conn.status.value,
                    "is_active": server.name == self.active_server,
                    "error": conn.error_message if conn.status == ConnectionStatus.ERROR else None,
                }
            else:
                status[server.name] = {
                    "host": server.host,
                    "status": "not_connected",
                    "is_active": False,
                    "error": None,
                }
        return status
    
    def get_status_table(self) -> str:
        """상태 테이블 문자열 반환"""
        lines = []
        lines.append("┌─────────────┬─────────────────────┬────────────┬────────┐")
        lines.append("│ 이름        │ 호스트              │ 상태       │ 활성   │")
        lines.append("├─────────────┼─────────────────────┼────────────┼────────┤")
        
        status_icons = {
            "connected": "🟢 연결됨",
            "disconnected": "⚪ 미연결",
            "connecting": "🟡 연결중",
            "error": "🔴 오류",
            "not_connected": "⚪ 미연결",
        }
        
        for server in self.inventory.list_servers():
            conn = self.connections.get(server.name)
            status = conn.status.value if conn else "not_connected"
            status_str = status_icons.get(status, status)
            is_active = "✓" if server.name == self.active_server else ""
            
            lines.append(
                f"│ {server.name:<11} │ {server.host:<19} │ {status_str:<10} │ {is_active:<6} │"
            )
        
        lines.append("└─────────────┴─────────────────────┴────────────┴────────┘")
        return "\n".join(lines)
    
    def start_keepalive(self, interval: int = 60) -> None:
        """연결 유지 스레드 시작"""
        if self._keepalive_running:
            return
        
        self._keepalive_running = True
        
        def keepalive_loop():
            while self._keepalive_running:
                time.sleep(interval)
                for conn in self.connections.values():
                    if conn.is_connected:
                        try:
                            conn.client.exec_command("echo keepalive", timeout=5)
                            conn.last_activity = time.time()
                        except:
                            conn.status = ConnectionStatus.ERROR
        
        self._keepalive_thread = threading.Thread(target=keepalive_loop, daemon=True)
        self._keepalive_thread.start()
    
    def stop_keepalive(self) -> None:
        """연결 유지 스레드 중지"""
        self._keepalive_running = False


# 싱글톤 인스턴스
_manager: Optional[SSHConnectionManager] = None


def get_ssh_manager() -> SSHConnectionManager:
    """SSH 연결 관리자 싱글톤 반환"""
    global _manager
    if _manager is None:
        _manager = SSHConnectionManager()
    return _manager
