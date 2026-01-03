"""
위험 명령어 필터
블랙리스트 기반 위험 명령어 차단
"""
import re
from typing import Tuple, List
from enum import Enum

import sys
sys.path.append('..')
import config


class RiskLevel(str, Enum):
    SAFE = "safe"           # 안전
    CAUTION = "caution"     # 주의 (사용자 확인 필요)
    DANGEROUS = "dangerous" # 위험 (차단)


class CommandFilter:
    """명령어 안전성 필터"""
    
    def __init__(self):
        # 위험 명령어 패턴 (정규식)
        self.dangerous_patterns = [re.compile(p, re.IGNORECASE) for p in config.DANGEROUS_COMMANDS]
        
        # sudo 필요 패턴
        self.sudo_patterns = [re.compile(p, re.IGNORECASE) for p in config.SUDO_PATTERNS]
        
        # 추가 위험 패턴
        self.additional_dangerous = [
            r">\s*/etc/passwd",
            r">\s*/etc/shadow",
            r"cat\s+/dev/urandom\s*>\s*/dev/",
            r"shutdown",
            r"reboot",
            r"halt",
            r"poweroff",
            r"init\s+0",
            r"init\s+6",
            r"rm\s+-rf\s+~",
            r"rm\s+-rf\s+\$HOME",
            r"history\s+-c",  # 기록 삭제
        ]
        self.additional_dangerous = [re.compile(p, re.IGNORECASE) for p in self.additional_dangerous]
    
    def check(self, command: str) -> Tuple[RiskLevel, str]:
        """
        명령어 안전성 검사
        
        Args:
            command: 검사할 명령어
            
        Returns:
            (위험 수준, 메시지)
        """
        command = command.strip()
        
        if not command:
            return RiskLevel.SAFE, ""
        
        # 위험 명령어 검사
        for pattern in self.dangerous_patterns + self.additional_dangerous:
            if pattern.search(command):
                return RiskLevel.DANGEROUS, f"⛔ 위험한 명령어가 감지되었습니다: {pattern.pattern}"
        
        # sudo/관리자 권한 필요 명령 검사
        for pattern in self.sudo_patterns:
            if pattern.search(command):
                return RiskLevel.CAUTION, f"⚠️ 관리자 권한이 필요한 명령입니다. 실행하시겠습니까?"
        
        # 파이프를 통한 위험 명령 검사
        if "|" in command:
            pipe_parts = command.split("|")
            for part in pipe_parts:
                part = part.strip()
                # 파이프 후 sh/bash 실행 검사
                if re.search(r'\b(sh|bash|zsh|ksh)\b', part):
                    return RiskLevel.CAUTION, "⚠️ 파이프를 통한 스크립트 실행이 감지되었습니다."
        
        # 리다이렉션을 통한 시스템 파일 덮어쓰기 검사
        if ">" in command:
            # 주요 시스템 파일 경로
            system_paths = ["/etc/", "/boot/", "/sys/", "/proc/", "/dev/"]
            for path in system_paths:
                if path in command:
                    return RiskLevel.CAUTION, f"⚠️ 시스템 경로({path})에 쓰기 시도가 감지되었습니다."
        
        return RiskLevel.SAFE, "✅ 안전한 명령어입니다."
    
    def is_safe(self, command: str) -> bool:
        """명령어가 안전한지 확인"""
        level, _ = self.check(command)
        return level == RiskLevel.SAFE
    
    def is_dangerous(self, command: str) -> bool:
        """명령어가 위험한지 확인"""
        level, _ = self.check(command)
        return level == RiskLevel.DANGEROUS
    
    def requires_confirmation(self, command: str) -> bool:
        """사용자 확인이 필요한지 확인"""
        level, _ = self.check(command)
        return level == RiskLevel.CAUTION
    
    def sanitize(self, command: str) -> str:
        """
        명령어 정제 (안전하지 않은 부분 제거)
        주의: 완전한 보안을 보장하지 않음
        """
        # 세미콜론으로 구분된 다중 명령에서 위험한 부분 제거
        if ";" in command:
            parts = command.split(";")
            safe_parts = [p for p in parts if self.is_safe(p.strip())]
            return "; ".join(safe_parts)
        
        return command


# 싱글톤 인스턴스
_filter: CommandFilter = None


def get_command_filter() -> CommandFilter:
    """명령어 필터 싱글톤 반환"""
    global _filter
    if _filter is None:
        _filter = CommandFilter()
    return _filter
