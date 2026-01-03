"""
도구 라우터
LLM 응답에서 도구 호출을 파싱하고 실행
"""
import re
from typing import Dict, Any, Optional, Tuple, Callable, List
from dataclasses import dataclass

from tools.base import BaseTool, ToolResult


@dataclass
class ToolCall:
    """도구 호출 정보"""
    tool_name: str
    arguments: Dict[str, Any]
    raw_text: str


class ToolRouter:
    """도구 라우팅 및 실행"""
    
    def __init__(self):
        self.tools: Dict[str, Callable] = {}
        self.tool_descriptions: Dict[str, str] = {}
    
    def register(self, name: str, func: Callable, description: str = "") -> None:
        """
        도구 등록
        
        Args:
            name: 도구 이름
            func: 도구 함수
            description: 도구 설명
        """
        self.tools[name] = func
        self.tool_descriptions[name] = description
    
    def register_tool(self, tool: BaseTool) -> None:
        """BaseTool 인스턴스 등록"""
        self.tools[tool.name] = tool
        self.tool_descriptions[tool.name] = tool.description
    
    def unregister(self, name: str) -> None:
        """도구 등록 해제"""
        if name in self.tools:
            del self.tools[name]
            del self.tool_descriptions[name]
    
    def parse_action(self, response: str) -> Optional[ToolCall]:
        """
        LLM 응답에서 도구 호출 파싱
        
        형식: 행동: tool_name(arg1, arg2) 또는 행동: tool_name("arg")
        
        Args:
            response: LLM 응답 텍스트
            
        Returns:
            ToolCall 또는 None
        """
        # "행동:" 또는 "Action:" 찾기
        action_match = re.search(r'(?:행동|Action):\s*(\w+)\s*\(', response)
        if not action_match:
            return None
        
        tool_name = action_match.group(1)
        start_idx = action_match.end() - 1  # '(' 위치
        
        # 괄호 매칭으로 인자 추출 (따옴표 내 괄호 무시)
        args_str = self._extract_balanced_parens(response[start_idx:])
        
        if args_str is None:
            return None
        
        # 인자 파싱
        arguments = self._parse_arguments(args_str)
        
        return ToolCall(
            tool_name=tool_name,
            arguments=arguments,
            raw_text=f"행동: {tool_name}({args_str})"
        )
    
    def _extract_balanced_parens(self, text: str) -> Optional[str]:
        """괄호 균형을 맞춰 인자 추출 (따옴표 내 괄호 무시)"""
        if not text or text[0] != '(':
            return None
        
        depth = 0
        in_single_quote = False
        in_double_quote = False
        
        for i, char in enumerate(text):
            # 따옴표 처리
            if char == "'" and not in_double_quote:
                in_single_quote = not in_single_quote
            elif char == '"' and not in_single_quote:
                in_double_quote = not in_double_quote
            
            # 따옴표 밖에서만 괄호 카운트
            if not in_single_quote and not in_double_quote:
                if char == '(':
                    depth += 1
                elif char == ')':
                    depth -= 1
                    if depth == 0:
                        return text[1:i]  # 괄호 안의 내용만 반환
        
        return None
    
    def _parse_arguments(self, args_str: str) -> Dict[str, Any]:
        """인자 문자열 파싱"""
        if not args_str:
            return {}
        
        args_str = args_str.strip()
        
        # 전체가 따옴표로 감싸진 경우만 따옴표 제거
        if (args_str.startswith('"') and args_str.endswith('"')) or \
           (args_str.startswith("'") and args_str.endswith("'")):
            return {"arg": args_str[1:-1]}
        
        # key=value 형식
        if "=" in args_str and not args_str.startswith("-"):
            args = {}
            parts = re.split(r',\s*(?=\w+=)', args_str)
            for part in parts:
                if "=" in part:
                    key, value = part.split("=", 1)
                    key = key.strip()
                    value = value.strip()
                    # 값이 따옴표로 완전히 감싸진 경우만 제거
                    if (value.startswith('"') and value.endswith('"')) or \
                       (value.startswith("'") and value.endswith("'")):
                        value = value[1:-1]
                    args[key] = value
            return args
        
        # 쉘 명령어 - 따옴표 유지! (중요)
        return {"arg": args_str}
    
    def execute(self, tool_call: ToolCall) -> str:
        """
        도구 실행
        
        Args:
            tool_call: 도구 호출 정보
            
        Returns:
            실행 결과 문자열
        """
        if tool_call.tool_name not in self.tools:
            return f"❌ 알 수 없는 도구: {tool_call.tool_name}"
        
        tool = self.tools[tool_call.tool_name]
        
        try:
            # 인자 처리
            if "arg" in tool_call.arguments and len(tool_call.arguments) == 1:
                # 단일 인자
                result = tool(tool_call.arguments["arg"])
            elif tool_call.arguments:
                # 키워드 인자
                result = tool(**tool_call.arguments)
            else:
                # 인자 없음
                result = tool()
            
            # ToolResult인 경우
            if isinstance(result, ToolResult):
                return str(result)
            
            return str(result)
            
        except Exception as e:
            return f"❌ 도구 실행 오류 ({tool_call.tool_name}): {str(e)}"
    
    def get_tools_description(self) -> str:
        """모든 도구 설명 문자열 반환 (프롬프트용)"""
        lines = []
        for name, desc in self.tool_descriptions.items():
            lines.append(f"- **{name}**: {desc}")
        return "\n".join(lines)
    
    def list_tools(self) -> List[str]:
        """등록된 도구 이름 목록"""
        return list(self.tools.keys())


# 싱글톤 인스턴스
_router: Optional[ToolRouter] = None


def get_router() -> ToolRouter:
    """도구 라우터 싱글톤 반환"""
    global _router
    if _router is None:
        _router = ToolRouter()
    return _router
