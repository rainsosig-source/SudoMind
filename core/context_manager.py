"""
LLM 컨텍스트 윈도우 관리자
토큰 수 계산, 대화 요약, 히스토리 압축
"""
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
import re

import sys
sys.path.append('..')
import config


@dataclass
class ContextStats:
    """컨텍스트 통계"""
    total_tokens: int
    system_tokens: int
    history_tokens: int
    available_tokens: int
    message_count: int
    is_overflow: bool


class ContextWindowManager:
    """
    LLM 컨텍스트 윈도우 관리자
    
    기능:
    - 토큰 수 추정
    - 오래된 메시지 제거
    - 대화 요약 (압축)
    - 중요 정보 유지
    """
    
    # 모델별 컨텍스트 윈도우 크기
    MODEL_CONTEXT_SIZES = {
        "Qwen/Qwen2.5-Coder-7B-Instruct": 32768,
        "Qwen/Qwen2.5-Coder-14B-Instruct": 32768,
        "Qwen/Qwen2.5-Coder-32B-Instruct": 32768,
        "default": 32768,
    }
    
    # 응답 생성을 위해 예약할 토큰 수
    RESERVE_FOR_RESPONSE = 4096
    
    def __init__(
        self,
        model_name: str = None,
        max_context_tokens: int = None,
        max_history_messages: int = None,
        tokenizer = None
    ):
        """
        Args:
            model_name: 모델 이름 (컨텍스트 크기 자동 설정)
            max_context_tokens: 최대 컨텍스트 토큰 수 (직접 지정)
            max_history_messages: 최대 히스토리 메시지 수
            tokenizer: 토크나이저 (정확한 토큰 계산용)
        """
        self.model_name = model_name or config.MODEL_NAME
        self.max_context_tokens = max_context_tokens or self.MODEL_CONTEXT_SIZES.get(
            self.model_name, 
            self.MODEL_CONTEXT_SIZES["default"]
        )
        self.max_history_messages = max_history_messages or config.MAX_HISTORY_LENGTH
        self.tokenizer = tokenizer
        
        # 시스템 프롬프트 캐시
        self._system_prompt_tokens: int = 0
        
        # 요약된 컨텍스트 저장
        self._summary: Optional[str] = None
    
    def estimate_tokens(self, text: str) -> int:
        """
        토큰 수 추정
        
        정확한 토크나이저가 없으면 휴리스틱 사용:
        - 영어: ~4 문자 = 1 토큰
        - 한국어: ~2 문자 = 1 토큰
        """
        if self.tokenizer:
            return len(self.tokenizer.encode(text))
        
        # 휴리스틱 기반 추정
        # 한국어/중국어/일본어 문자 수
        cjk_chars = len(re.findall(r'[\u4e00-\u9fff\uac00-\ud7af\u3040-\u309f\u30a0-\u30ff]', text))
        # 나머지 문자 (영어 등)
        other_chars = len(text) - cjk_chars
        
        # CJK는 2자당 1토큰, 그 외는 4자당 1토큰으로 추정
        estimated = (cjk_chars / 2) + (other_chars / 4)
        
        # 최소 1토큰
        return max(1, int(estimated))
    
    def count_message_tokens(self, message: Dict[str, str]) -> int:
        """단일 메시지 토큰 수 계산"""
        # role + content + 구분자 오버헤드 (~4 토큰)
        role_tokens = self.estimate_tokens(message.get("role", "user"))
        content_tokens = self.estimate_tokens(message.get("content", ""))
        return role_tokens + content_tokens + 4
    
    def count_history_tokens(self, messages: List[Dict[str, str]]) -> int:
        """전체 히스토리 토큰 수 계산"""
        return sum(self.count_message_tokens(m) for m in messages)
    
    def set_system_prompt(self, system_prompt: str) -> None:
        """시스템 프롬프트 설정 및 토큰 수 캐시"""
        self._system_prompt_tokens = self.estimate_tokens(system_prompt)
    
    def get_stats(self, messages: List[Dict[str, str]], system_prompt: str = None) -> ContextStats:
        """컨텍스트 통계 반환"""
        if system_prompt:
            self.set_system_prompt(system_prompt)
        
        history_tokens = self.count_history_tokens(messages)
        total_tokens = self._system_prompt_tokens + history_tokens
        available = self.max_context_tokens - total_tokens - self.RESERVE_FOR_RESPONSE
        
        return ContextStats(
            total_tokens=total_tokens,
            system_tokens=self._system_prompt_tokens,
            history_tokens=history_tokens,
            available_tokens=max(0, available),
            message_count=len(messages),
            is_overflow=available < 0
        )
    
    def truncate_output(self, output: str, max_tokens: int = 1000) -> str:
        """
        긴 출력 (명령 실행 결과 등) 자르기
        
        Args:
            output: 원본 출력
            max_tokens: 최대 토큰 수
            
        Returns:
            잘린 출력
        """
        current_tokens = self.estimate_tokens(output)
        
        if current_tokens <= max_tokens:
            return output
        
        # 앞부분과 뒷부분 유지
        lines = output.split('\n')
        if len(lines) <= 10:
            # 라인 수가 적으면 문자 단위로 자르기
            chars_per_token = len(output) / current_tokens
            max_chars = int(max_tokens * chars_per_token)
            half = max_chars // 2
            return output[:half] + "\n\n... [출력 생략: 너무 깁니다] ...\n\n" + output[-half:]
        
        # 라인 단위로 자르기
        head_lines = lines[:5]
        tail_lines = lines[-5:]
        omitted_count = len(lines) - 10
        
        return '\n'.join(head_lines) + f"\n\n... [{omitted_count}줄 생략] ...\n\n" + '\n'.join(tail_lines)
    
    def compress_history(
        self, 
        messages: List[Dict[str, str]], 
        target_tokens: int = None
    ) -> List[Dict[str, str]]:
        """
        히스토리 압축
        
        전략:
        1. 오래된 메시지부터 제거
        2. 가장 최근 N개 메시지는 유지
        3. 이전 대화는 요약으로 대체
        
        Args:
            messages: 원본 메시지 리스트
            target_tokens: 목표 토큰 수 (없으면 자동 계산)
            
        Returns:
            압축된 메시지 리스트
        """
        if not messages:
            return messages
        
        if target_tokens is None:
            target_tokens = self.max_context_tokens - self._system_prompt_tokens - self.RESERVE_FOR_RESPONSE
        
        current_tokens = self.count_history_tokens(messages)
        
        # 이미 목표 이내면 그대로 반환
        if current_tokens <= target_tokens:
            return messages
        
        # 최근 메시지 보존 (최소 4개: 마지막 2턴)
        min_preserve = min(4, len(messages))
        preserved = messages[-min_preserve:]
        older = messages[:-min_preserve]
        
        # 오래된 메시지 중 일부 제거
        while older and self.count_history_tokens(older + preserved) > target_tokens:
            # 가장 오래된 것부터 제거
            older.pop(0)
        
        # 제거된 메시지가 있으면 요약 추가
        if len(older) < len(messages) - min_preserve:
            removed_count = len(messages) - len(older) - min_preserve
            summary_msg = {
                "role": "system",
                "content": f"[이전 대화 {removed_count}개 메시지가 컨텍스트 제한으로 생략되었습니다]"
            }
            return [summary_msg] + older + preserved
        
        return older + preserved
    
    def create_summary(self, messages: List[Dict[str, str]], llm_summarize_fn = None) -> str:
        """
        대화 요약 생성
        
        Args:
            messages: 요약할 메시지 리스트
            llm_summarize_fn: LLM을 사용한 요약 함수 (선택)
            
        Returns:
            요약 문자열
        """
        if llm_summarize_fn:
            # LLM으로 요약
            return llm_summarize_fn(messages)
        
        # 간단한 규칙 기반 요약
        summary_parts = []
        
        for msg in messages:
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            
            if role == "user":
                # 사용자 요청 요약
                first_line = content.split('\n')[0][:100]
                summary_parts.append(f"- 사용자 요청: {first_line}")
            elif role == "assistant" and "execute" in content.lower():
                # 명령 실행 결과
                summary_parts.append(f"- 명령 실행됨")
        
        return "\n".join(summary_parts[:10])  # 최대 10개
    
    def prepare_for_generation(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str,
        max_output_tokens: int = None
    ) -> Tuple[List[Dict[str, str]], ContextStats]:
        """
        생성 전 컨텍스트 준비
        
        Args:
            messages: 대화 히스토리
            system_prompt: 시스템 프롬프트
            max_output_tokens: 최대 출력 토큰 수
            
        Returns:
            (준비된 메시지, 통계)
        """
        self.set_system_prompt(system_prompt)
        
        reserve = max_output_tokens or self.RESERVE_FOR_RESPONSE
        target = self.max_context_tokens - self._system_prompt_tokens - reserve
        
        # 필요시 압축
        compressed = self.compress_history(messages, target)
        
        # 통계 계산
        stats = self.get_stats(compressed, system_prompt)
        
        return compressed, stats


class ServerContextManager:
    """
    서버별 컨텍스트 관리자
    
    각 서버마다 독립적인 대화 히스토리와 컨텍스트를 유지합니다.
    서버 전환 시 해당 서버의 컨텍스트가 자동으로 로드됩니다.
    """
    
    def __init__(self, context_manager: ContextWindowManager = None):
        """
        Args:
            context_manager: 기본 컨텍스트 윈도우 관리자
        """
        self.context_manager = context_manager or ContextWindowManager()
        
        # 서버별 히스토리: {server_name: [messages]}
        self._server_histories: Dict[str, List[Dict[str, str]]] = {}
        
        # 서버별 요약: {server_name: summary_text}
        self._server_summaries: Dict[str, str] = {}
        
        # 글로벌 히스토리 (서버 무관한 대화)
        self._global_history: List[Dict[str, str]] = []
        
        # 현재 활성 서버
        self._active_server: Optional[str] = None
    
    def set_active_server(self, server_name: Optional[str]) -> None:
        """활성 서버 설정"""
        self._active_server = server_name
    
    def get_active_server(self) -> Optional[str]:
        """현재 활성 서버 반환"""
        return self._active_server
    
    def add_message(
        self, 
        message: Dict[str, str], 
        server_name: str = None,
        global_context: bool = False
    ) -> None:
        """
        메시지 추가
        
        Args:
            message: 메시지 딕셔너리
            server_name: 연결된 서버 이름 (없으면 활성 서버)
            global_context: True면 글로벌 히스토리에 추가
        """
        if global_context:
            self._global_history.append(message)
            return
        
        target_server = server_name or self._active_server
        
        if target_server:
            if target_server not in self._server_histories:
                self._server_histories[target_server] = []
            self._server_histories[target_server].append(message)
        else:
            # 서버가 없으면 글로벌에 추가
            self._global_history.append(message)
    
    def get_messages(
        self, 
        server_name: str = None, 
        include_global: bool = True,
        max_messages: int = None
    ) -> List[Dict[str, str]]:
        """
        서버별 메시지 조회
        
        Args:
            server_name: 서버 이름 (없으면 활성 서버)
            include_global: 글로벌 히스토리 포함 여부
            max_messages: 최대 메시지 수
            
        Returns:
            메시지 리스트
        """
        target_server = server_name or self._active_server
        
        messages = []
        
        # 글로벌 히스토리 먼저
        if include_global:
            messages.extend(self._global_history)
        
        # 서버별 히스토리
        if target_server and target_server in self._server_histories:
            messages.extend(self._server_histories[target_server])
        
        # 최대 메시지 수 제한
        if max_messages and len(messages) > max_messages:
            messages = messages[-max_messages:]
        
        return messages
    
    def get_context_for_server(
        self,
        server_name: str = None,
        system_prompt: str = None
    ) -> Tuple[List[Dict[str, str]], ContextStats]:
        """
        서버별 컨텍스트 준비
        
        Args:
            server_name: 서버 이름
            system_prompt: 시스템 프롬프트
            
        Returns:
            (준비된 메시지, 통계)
        """
        messages = self.get_messages(server_name)
        
        if system_prompt:
            return self.context_manager.prepare_for_generation(messages, system_prompt)
        else:
            stats = self.context_manager.get_stats(messages)
            return messages, stats
    
    def compress_server_history(self, server_name: str = None) -> None:
        """서버 히스토리 압축"""
        target = server_name or self._active_server
        if not target or target not in self._server_histories:
            return
        
        history = self._server_histories[target]
        compressed = self.context_manager.compress_history(history)
        self._server_histories[target] = compressed
    
    def clear_server_history(self, server_name: str = None) -> None:
        """서버 히스토리 초기화"""
        target = server_name or self._active_server
        if target and target in self._server_histories:
            del self._server_histories[target]
    
    def clear_all(self) -> None:
        """모든 히스토리 초기화"""
        self._server_histories.clear()
        self._server_summaries.clear()
        self._global_history.clear()
    
    def get_all_servers(self) -> List[str]:
        """히스토리가 있는 모든 서버 목록"""
        return list(self._server_histories.keys())
    
    def get_server_stats(self) -> Dict[str, Dict]:
        """모든 서버의 컨텍스트 통계"""
        stats = {}
        
        for server_name in self._server_histories:
            messages = self._server_histories[server_name]
            tokens = self.context_manager.count_history_tokens(messages)
            stats[server_name] = {
                "message_count": len(messages),
                "token_count": tokens,
                "is_active": server_name == self._active_server
            }
        
        return stats
    
    def merge_server_context(self, from_server: str, to_server: str) -> None:
        """한 서버의 컨텍스트를 다른 서버로 병합"""
        if from_server not in self._server_histories:
            return
        
        if to_server not in self._server_histories:
            self._server_histories[to_server] = []
        
        self._server_histories[to_server].extend(self._server_histories[from_server])
        del self._server_histories[from_server]
    
    def summarize_and_reset(
        self,
        server_name: str = None,
        llm_summarize_fn = None,
        threshold_ratio: float = 0.8
    ) -> Optional[str]:
        """
        컨텍스트가 꽉 차면 이전 대화를 요약하고 리셋
        
        Args:
            server_name: 서버 이름 (없으면 활성 서버)
            llm_summarize_fn: LLM 요약 함수
                함수 시그니처: fn(messages: List[Dict]) -> str
            threshold_ratio: 리셋 임계치 (0.8 = 80% 차면 요약)
            
        Returns:
            생성된 요약 또는 None (리셋 불필요 시)
        """
        target = server_name or self._active_server
        if not target or target not in self._server_histories:
            return None
        
        messages = self._server_histories[target]
        stats = self.context_manager.get_stats(messages)
        
        # 임계치 확인
        max_tokens = self.context_manager.max_context_tokens - self.context_manager.RESERVE_FOR_RESPONSE
        usage_ratio = stats.total_tokens / max_tokens
        
        if usage_ratio < threshold_ratio:
            return None  # 아직 여유 있음
        
        # 요약 생성
        if llm_summarize_fn:
            summary = llm_summarize_fn(messages)
        else:
            summary = self._create_simple_summary(messages)
        
        # 서버별 요약 저장
        self._server_summaries[target] = summary
        
        # 히스토리 리셋 (요약 메시지만 남김)
        summary_message = {
            "role": "system",
            "content": f"""[이전 대화 요약]
{summary}

---
위 내용은 이전 대화의 요약입니다. 새 대화를 이어갑니다."""
        }
        
        self._server_histories[target] = [summary_message]
        
        return summary
    
    def _create_simple_summary(self, messages: List[Dict[str, str]]) -> str:
        """규칙 기반 간단 요약 생성"""
        summary_parts = []
        commands_executed = []
        user_requests = []
        
        for msg in messages:
            role = msg.get("role", "")
            content = msg.get("content", "")
            
            if role == "user":
                # 사용자 요청 추출
                first_line = content.split('\n')[0][:80]
                user_requests.append(first_line)
                
            elif role == "assistant":
                # 실행된 명령 추출
                if "execute" in content.lower() or "실행" in content:
                    # 명령어 패턴 찾기
                    import re
                    cmd_match = re.search(r'`([^`]+)`', content)
                    if cmd_match:
                        commands_executed.append(cmd_match.group(1)[:50])
        
        # 요약 구성
        if user_requests:
            summary_parts.append("## 사용자 요청 기록")
            for i, req in enumerate(user_requests[-10:], 1):  # 최근 10개
                summary_parts.append(f"{i}. {req}")
        
        if commands_executed:
            summary_parts.append("\n## 실행된 주요 명령")
            for cmd in commands_executed[-10:]:  # 최근 10개
                summary_parts.append(f"- `{cmd}`")
        
        summary_parts.append(f"\n**총 대화 수**: {len(messages)}개 메시지")
        
        return "\n".join(summary_parts)
    
    def check_and_summarize(
        self,
        server_name: str = None,
        llm_summarize_fn = None
    ) -> Tuple[bool, Optional[str]]:
        """
        컨텍스트 상태 확인 후 필요시 자동 요약
        
        Returns:
            (요약 수행 여부, 요약 내용 또는 None)
        """
        target = server_name or self._active_server
        if not target:
            return False, None
        
        summary = self.summarize_and_reset(target, llm_summarize_fn)
        return summary is not None, summary
    
    def get_summary(self, server_name: str = None) -> Optional[str]:
        """저장된 서버 요약 조회"""
        target = server_name or self._active_server
        return self._server_summaries.get(target)


# 싱글톤 인스턴스
_context_manager: Optional[ContextWindowManager] = None
_server_context_manager: Optional[ServerContextManager] = None


def get_context_manager() -> ContextWindowManager:
    """컨텍스트 윈도우 관리자 싱글톤 반환"""
    global _context_manager
    if _context_manager is None:
        _context_manager = ContextWindowManager()
    return _context_manager


def get_server_context_manager() -> ServerContextManager:
    """서버별 컨텍스트 관리자 싱글톤 반환"""
    global _server_context_manager
    if _server_context_manager is None:
        _server_context_manager = ServerContextManager()
    return _server_context_manager
