"""
SSH 서버 인벤토리 관리
JSON 파일 기반 서버 목록 저장 및 관리
"""
import json
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass, asdict, field
from enum import Enum


class AuthType(str, Enum):
    PASSWORD = "password"
    KEY = "key"


@dataclass
class ServerConfig:
    """서버 설정 데이터 클래스"""
    name: str
    host: str
    port: int = 22
    username: str = "root"
    auth_type: AuthType = AuthType.KEY
    password: Optional[str] = None  # 보안 저장소에서 관리 권장
    key_file: Optional[str] = None
    passphrase: Optional[str] = None  # 보안 저장소에서 관리 권장
    sudo_password: Optional[str] = None  # 보안 저장소에서 관리 권장
    groups: List[str] = field(default_factory=list)
    description: str = ""
    enabled: bool = True
    
    def to_dict(self) -> dict:
        """딕셔너리로 변환 (비밀번호 마스킹)"""
        d = asdict(self)
        d['auth_type'] = self.auth_type.value
        # SSH 비밀번호는 마스킹하여 저장 (보안)
        # sudo_password는 기능 동작을 위해 저장
        for secret_field in ['password', 'passphrase']:
            if d.get(secret_field):
                d[secret_field] = "***"
        return d
    
    @classmethod
    def from_dict(cls, data: dict) -> 'ServerConfig':
        """딕셔너리에서 생성"""
        data = data.copy()
        if 'auth_type' in data:
            data['auth_type'] = AuthType(data['auth_type'])
        return cls(**data)


class ServerInventory:
    """서버 인벤토리 관리자"""
    
    def __init__(self, config_file: str = None):
        """
        Args:
            config_file: 서버 목록 JSON 파일 경로
        """
        if config_file is None:
            config_file = Path(__file__).parent.parent / "servers.json"
        self.config_file = Path(config_file)
        self.servers: Dict[str, ServerConfig] = {}
        self._load()
    
    def _load(self) -> None:
        """설정 파일 로드"""
        if self.config_file.exists():
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for server_data in data.get('servers', []):
                        server = ServerConfig.from_dict(server_data)
                        self.servers[server.name] = server
            except Exception as e:
                print(f"⚠️ 서버 목록 로드 실패: {e}")
    
    def _save(self) -> None:
        """설정 파일 저장"""
        data = {
            "servers": [s.to_dict() for s in self.servers.values()]
        }
        with open(self.config_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    
    def add_server(
        self,
        name: str,
        host: str,
        username: str = "root",
        port: int = 22,
        auth_type: str = "key",
        password: str = None,
        key_file: str = None,
        passphrase: str = None,
        groups: List[str] = None,
        description: str = ""
    ) -> ServerConfig:
        """
        서버 추가
        
        Args:
            name: 서버 별명 (고유)
            host: 호스트 주소
            username: SSH 사용자명
            port: SSH 포트
            auth_type: 인증 방식 ("password" or "key")
            password: 비밀번호 (auth_type이 password일 때)
            key_file: SSH 키 파일 경로 (auth_type이 key일 때)
            passphrase: 키 파일 암호
            groups: 서버 그룹 목록
            description: 서버 설명
            
        Returns:
            생성된 ServerConfig
        """
        server = ServerConfig(
            name=name,
            host=host,
            port=port,
            username=username,
            auth_type=AuthType(auth_type),
            password=password,
            key_file=key_file,
            passphrase=passphrase,
            groups=groups or [],
            description=description
        )
        self.servers[name] = server
        self._save()
        return server
    
    def remove_server(self, name: str) -> bool:
        """서버 제거"""
        if name in self.servers:
            del self.servers[name]
            self._save()
            return True
        return False
    
    def get_server(self, name: str) -> Optional[ServerConfig]:
        """이름으로 서버 조회"""
        return self.servers.get(name)
    
    def list_servers(self) -> List[ServerConfig]:
        """전체 서버 목록"""
        return list(self.servers.values())
    
    def get_servers_by_group(self, group: str) -> List[ServerConfig]:
        """그룹별 서버 목록"""
        return [s for s in self.servers.values() if group in s.groups]
    
    def update_server(self, name: str, **kwargs) -> Optional[ServerConfig]:
        """서버 정보 업데이트"""
        if name not in self.servers:
            return None
        
        server = self.servers[name]
        for key, value in kwargs.items():
            if hasattr(server, key):
                # auth_type은 문자열을 enum으로 변환
                if key == 'auth_type' and isinstance(value, str):
                    value = AuthType(value)
                setattr(server, key, value)
        
        self._save()
        return server
    
    def get_groups(self) -> List[str]:
        """모든 그룹 목록"""
        groups = set()
        for server in self.servers.values():
            groups.update(server.groups)
        return sorted(list(groups))
    
    def to_table(self) -> str:
        """테이블 형식으로 출력"""
        if not self.servers:
            return "등록된 서버가 없습니다."
        
        lines = []
        lines.append("┌─────────────┬─────────────────────┬───────┬──────────────┬────────────────┐")
        lines.append("│ 이름        │ 호스트              │ 포트  │ 사용자       │ 그룹           │")
        lines.append("├─────────────┼─────────────────────┼───────┼──────────────┼────────────────┤")
        
        for server in self.servers.values():
            groups = ", ".join(server.groups) if server.groups else "-"
            lines.append(
                f"│ {server.name:<11} │ {server.host:<19} │ {server.port:<5} │ {server.username:<12} │ {groups:<14} │"
            )
        
        lines.append("└─────────────┴─────────────────────┴───────┴──────────────┴────────────────┘")
        return "\n".join(lines)


# 싱글톤 인스턴스
_inventory: Optional[ServerInventory] = None


def get_inventory() -> ServerInventory:
    """서버 인벤토리 싱글톤 반환"""
    global _inventory
    if _inventory is None:
        _inventory = ServerInventory()
    return _inventory
