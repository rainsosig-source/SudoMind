"""
도구 기본 클래스
모든 도구의 공통 인터페이스 정의
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional
from dataclasses import dataclass


@dataclass
class ToolResult:
    """도구 실행 결과"""
    success: bool
    output: str
    error: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    
    def __str__(self) -> str:
        if self.success:
            return self.output
        return f"오류: {self.error or self.output}"


class BaseTool(ABC):
    """도구 기본 클래스"""
    
    name: str = "base_tool"
    description: str = "기본 도구"
    
    @abstractmethod
    def execute(self, *args, **kwargs) -> ToolResult:
        """도구 실행"""
        pass
    
    def __call__(self, *args, **kwargs) -> str:
        """도구 호출시 실행"""
        result = self.execute(*args, **kwargs)
        return str(result)
    
    def get_schema(self) -> Dict[str, Any]:
        """도구 스키마 반환 (LLM용)"""
        return {
            "name": self.name,
            "description": self.description,
        }
