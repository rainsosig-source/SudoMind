"""
보안 자격 증명 관리자
환경변수, 암호화 저장소, 대화형 입력 지원
"""
import os
import json
import base64
from pathlib import Path
from typing import Optional, Dict
from dataclasses import dataclass
from getpass import getpass

# 암호화를 위한 cryptography (선택적)
try:
    from cryptography.fernet import Fernet
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    CRYPTO_AVAILABLE = True
except ImportError:
    CRYPTO_AVAILABLE = False

# OS 키체인 지원 (선택적)
try:
    import keyring
    KEYRING_AVAILABLE = True
except ImportError:
    KEYRING_AVAILABLE = False


@dataclass
class ServerCredentials:
    """서버 자격 증명"""
    ssh_password: Optional[str] = None
    sudo_password: Optional[str] = None
    key_passphrase: Optional[str] = None


class CredentialManager:
    """
    보안 자격 증명 관리자
    
    우선순위:
    1. 환경변수
    2. OS 키체인 (keyring)
    3. 암호화된 파일
    4. 대화형 입력
    """
    
    SERVICE_NAME = "SudoMind"
    
    def __init__(self, credentials_file: str = None, master_password: str = None):
        """
        Args:
            credentials_file: 암호화된 자격 증명 파일 경로
            master_password: 암호화용 마스터 비밀번호
        """
        if credentials_file is None:
            credentials_file = Path(__file__).parent.parent / ".credentials.enc"
        self.credentials_file = Path(credentials_file)
        self._master_password = master_password
        self._fernet: Optional[Fernet] = None
        self._cache: Dict[str, ServerCredentials] = {}
    
    def _get_env_var(self, server_name: str, var_type: str) -> Optional[str]:
        """환경변수에서 자격 증명 조회"""
        # 형식: SUDOMIND_{SERVER_NAME}_{TYPE}
        # 예: SUDOMIND_WEB1_PASSWORD, SUDOMIND_WEB1_SUDO_PASSWORD
        env_key = f"SUDOMIND_{server_name.upper()}_{var_type.upper()}"
        return os.getenv(env_key)
    
    def _get_from_keyring(self, server_name: str, var_type: str) -> Optional[str]:
        """OS 키체인에서 자격 증명 조회"""
        if not KEYRING_AVAILABLE:
            return None
        try:
            return keyring.get_password(self.SERVICE_NAME, f"{server_name}_{var_type}")
        except Exception:
            return None
    
    def _set_to_keyring(self, server_name: str, var_type: str, value: str) -> bool:
        """OS 키체인에 자격 증명 저장"""
        if not KEYRING_AVAILABLE:
            return False
        try:
            keyring.set_password(self.SERVICE_NAME, f"{server_name}_{var_type}", value)
            return True
        except Exception:
            return False
    
    def _delete_from_keyring(self, server_name: str, var_type: str) -> bool:
        """OS 키체인에서 자격 증명 삭제"""
        if not KEYRING_AVAILABLE:
            return False
        try:
            keyring.delete_password(self.SERVICE_NAME, f"{server_name}_{var_type}")
            return True
        except Exception:
            return False
    
    def _init_encryption(self, password: str = None) -> bool:
        """암호화 초기화"""
        if not CRYPTO_AVAILABLE:
            return False
        
        password = password or self._master_password
        if not password:
            return False
        
        # PBKDF2로 키 유도
        salt = b"SudoMind_Salt_v1"  # 고정 salt (프로덕션에서는 랜덤 생성 권장)
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=480000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(password.encode()))
        self._fernet = Fernet(key)
        return True
    
    def _load_encrypted_file(self) -> Dict:
        """암호화된 파일 로드"""
        if not self._fernet or not self.credentials_file.exists():
            return {}
        
        try:
            with open(self.credentials_file, 'rb') as f:
                encrypted_data = f.read()
            decrypted_data = self._fernet.decrypt(encrypted_data)
            return json.loads(decrypted_data.decode())
        except Exception:
            return {}
    
    def _save_encrypted_file(self, data: Dict) -> bool:
        """암호화된 파일 저장"""
        if not self._fernet:
            return False
        
        try:
            json_data = json.dumps(data).encode()
            encrypted_data = self._fernet.encrypt(json_data)
            with open(self.credentials_file, 'wb') as f:
                f.write(encrypted_data)
            return True
        except Exception:
            return False
    
    def get_credentials(self, server_name: str, interactive: bool = True) -> ServerCredentials:
        """
        서버 자격 증명 조회
        
        Args:
            server_name: 서버 이름
            interactive: 없을 경우 대화형으로 입력받을지 여부
            
        Returns:
            ServerCredentials
        """
        # 캐시 확인
        if server_name in self._cache:
            return self._cache[server_name]
        
        creds = ServerCredentials()
        
        # 1. 환경변수에서 조회
        creds.ssh_password = self._get_env_var(server_name, "PASSWORD")
        creds.sudo_password = self._get_env_var(server_name, "SUDO_PASSWORD")
        creds.key_passphrase = self._get_env_var(server_name, "KEY_PASSPHRASE")
        
        # 2. OS 키체인에서 조회
        if not creds.ssh_password:
            creds.ssh_password = self._get_from_keyring(server_name, "PASSWORD")
        if not creds.sudo_password:
            creds.sudo_password = self._get_from_keyring(server_name, "SUDO_PASSWORD")
        if not creds.key_passphrase:
            creds.key_passphrase = self._get_from_keyring(server_name, "KEY_PASSPHRASE")
        
        # 3. 암호화된 파일에서 조회
        if self._fernet:
            file_data = self._load_encrypted_file()
            server_data = file_data.get(server_name, {})
            if not creds.ssh_password:
                creds.ssh_password = server_data.get("password")
            if not creds.sudo_password:
                creds.sudo_password = server_data.get("sudo_password")
            if not creds.key_passphrase:
                creds.key_passphrase = server_data.get("key_passphrase")
        
        # 캐시에 저장
        self._cache[server_name] = creds
        return creds
    
    def set_credentials(
        self,
        server_name: str,
        ssh_password: str = None,
        sudo_password: str = None,
        key_passphrase: str = None,
        storage: str = "keyring"
    ) -> bool:
        """
        자격 증명 저장
        
        Args:
            server_name: 서버 이름
            ssh_password: SSH 비밀번호
            sudo_password: sudo 비밀번호
            key_passphrase: SSH 키 암호
            storage: 저장 위치 ("keyring", "file", "env")
            
        Returns:
            성공 여부
        """
        if storage == "keyring":
            success = True
            if ssh_password:
                success &= self._set_to_keyring(server_name, "PASSWORD", ssh_password)
            if sudo_password:
                success &= self._set_to_keyring(server_name, "SUDO_PASSWORD", sudo_password)
            if key_passphrase:
                success &= self._set_to_keyring(server_name, "KEY_PASSPHRASE", key_passphrase)
            return success
        
        elif storage == "file":
            if not self._fernet:
                return False
            
            data = self._load_encrypted_file()
            if server_name not in data:
                data[server_name] = {}
            
            if ssh_password:
                data[server_name]["password"] = ssh_password
            if sudo_password:
                data[server_name]["sudo_password"] = sudo_password
            if key_passphrase:
                data[server_name]["key_passphrase"] = key_passphrase
            
            return self._save_encrypted_file(data)
        
        elif storage == "env":
            # 환경변수는 런타임에만 설정 가능
            if ssh_password:
                os.environ[f"SUDOMIND_{server_name.upper()}_PASSWORD"] = ssh_password
            if sudo_password:
                os.environ[f"SUDOMIND_{server_name.upper()}_SUDO_PASSWORD"] = sudo_password
            if key_passphrase:
                os.environ[f"SUDOMIND_{server_name.upper()}_KEY_PASSPHRASE"] = key_passphrase
            return True
        
        return False
    
    def delete_credentials(self, server_name: str) -> bool:
        """자격 증명 삭제"""
        # 캐시에서 삭제
        if server_name in self._cache:
            del self._cache[server_name]
        
        # 키체인에서 삭제
        self._delete_from_keyring(server_name, "PASSWORD")
        self._delete_from_keyring(server_name, "SUDO_PASSWORD")
        self._delete_from_keyring(server_name, "KEY_PASSPHRASE")
        
        # 파일에서 삭제
        if self._fernet:
            data = self._load_encrypted_file()
            if server_name in data:
                del data[server_name]
                self._save_encrypted_file(data)
        
        return True
    
    def prompt_credentials(self, server_name: str, need_sudo: bool = False) -> ServerCredentials:
        """대화형으로 자격 증명 입력받기"""
        print(f"\n🔐 [{server_name}] 자격 증명 입력")
        
        creds = ServerCredentials()
        creds.ssh_password = getpass("SSH 비밀번호 (엔터로 건너뛰기): ") or None
        
        if need_sudo:
            creds.sudo_password = getpass("sudo 비밀번호 (엔터로 건너뛰기): ") or None
        
        # 저장 여부 확인
        if creds.ssh_password or creds.sudo_password:
            save = input("자격 증명을 저장하시겠습니까? (y/n): ").lower().strip()
            if save == 'y':
                if KEYRING_AVAILABLE:
                    self.set_credentials(
                        server_name,
                        ssh_password=creds.ssh_password,
                        sudo_password=creds.sudo_password,
                        storage="keyring"
                    )
                    print("✅ 시스템 키체인에 저장되었습니다.")
                else:
                    print("⚠️ keyring 패키지가 설치되지 않아 저장할 수 없습니다.")
        
        # 캐시에 저장
        self._cache[server_name] = creds
        return creds
    
    def clear_cache(self) -> None:
        """캐시 초기화"""
        self._cache.clear()
    
    def get_storage_status(self) -> Dict[str, bool]:
        """저장소 지원 상태 확인"""
        return {
            "environment_variables": True,
            "os_keychain": KEYRING_AVAILABLE,
            "encrypted_file": CRYPTO_AVAILABLE,
        }


# 싱글톤 인스턴스
_credential_manager: Optional[CredentialManager] = None


def get_credential_manager() -> CredentialManager:
    """자격 증명 관리자 싱글톤 반환"""
    global _credential_manager
    if _credential_manager is None:
        _credential_manager = CredentialManager()
    return _credential_manager
