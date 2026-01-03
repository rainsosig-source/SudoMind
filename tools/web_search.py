"""
인터넷 검색 도구
DuckDuckGo 및 Tavily API 지원
"""
from typing import List, Dict, Optional
import requests

from tools.base import BaseTool, ToolResult

import sys
sys.path.append('..')
import config


class WebSearchTool(BaseTool):
    """인터넷 검색 도구"""
    
    name = "web_search"
    description = "인터넷에서 정보를 검색합니다. 최신 정보나 모르는 내용을 찾을 때 사용합니다."
    
    def __init__(self, api_key: str = None):
        """
        Args:
            api_key: Tavily API 키 (선택)
        """
        self.tavily_api_key = api_key or config.TAVILY_API_KEY
    
    def execute(self, query: str, max_results: int = None) -> ToolResult:
        """
        검색 실행
        
        Args:
            query: 검색어
            max_results: 최대 결과 수
            
        Returns:
            ToolResult
        """
        max_results = max_results or config.SEARCH_MAX_RESULTS
        
        # Tavily API 사용 (있는 경우)
        if self.tavily_api_key:
            return self._search_tavily(query)
        
        # 기본: DuckDuckGo
        return self._search_duckduckgo(query, max_results)
    
    def _search_duckduckgo(self, query: str, max_results: int) -> ToolResult:
        """DuckDuckGo 검색"""
        try:
            from duckduckgo_search import DDGS
            
            ddgs = DDGS()
            # region='wt-wt'로 글로벌 결과, backend='api'로 더 나은 결과
            results = list(ddgs.text(
                query, 
                max_results=max_results + 5,  # 필터링 후 충분한 결과 확보
                region='wt-wt'  # 글로벌 검색
            ))
            
            # 뉴스 사이트 필터링
            news_domains = ['yna.co.kr', 'news.google.com', 'news.naver.com', 
                          'daum.net/news', 'yonhapnews', 'chosun.com', 'donga.com']
            filtered_results = []
            for r in results:
                url = r.get('href', '')
                is_news = any(domain in url for domain in news_domains)
                if not is_news:
                    filtered_results.append(r)
                if len(filtered_results) >= max_results:
                    break
            
            if not filtered_results:
                # 필터링 후 결과 없으면 원본 사용
                filtered_results = results[:max_results]
            
            if not filtered_results:
                return ToolResult(
                    success=True,
                    output="검색 결과가 없습니다.",
                    metadata={"query": query, "count": 0}
                )
            
            # 결과 포맷팅
            formatted = f"🔍 검색어: {query}\n\n"
            for i, r in enumerate(filtered_results, 1):
                formatted += f"**{i}. {r.get('title', 'N/A')}**\n"
                formatted += f"   URL: {r.get('href', 'N/A')}\n"
                formatted += f"   {r.get('body', '')[:200]}...\n\n"
            
            return ToolResult(
                success=True,
                output=formatted,
                metadata={"query": query, "count": len(filtered_results)}
            )
            
        except ImportError:
            return ToolResult(
                success=False,
                output="",
                error="duckduckgo-search 패키지가 설치되지 않았습니다. pip install duckduckgo-search"
            )
        except Exception as e:
            return ToolResult(
                success=False,
                output="",
                error=f"검색 오류: {str(e)}"
            )
    
    def _search_tavily(self, query: str) -> ToolResult:
        """Tavily API 검색"""
        try:
            response = requests.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": self.tavily_api_key,
                    "query": query,
                    "search_depth": "advanced",
                    "include_answer": True,
                    "max_results": config.SEARCH_MAX_RESULTS
                },
                timeout=config.SEARCH_TIMEOUT
            )
            response.raise_for_status()
            data = response.json()
            
            # 결과 포맷팅
            formatted = f"🔍 검색어: {query}\n\n"
            
            # AI 요약 답변
            if data.get("answer"):
                formatted += f"**📝 요약:**\n{data['answer']}\n\n"
            
            # 검색 결과
            formatted += "**📚 관련 문서:**\n"
            for i, r in enumerate(data.get("results", []), 1):
                formatted += f"{i}. [{r.get('title', 'N/A')}]({r.get('url', '')})\n"
                formatted += f"   {r.get('content', '')[:150]}...\n\n"
            
            return ToolResult(
                success=True,
                output=formatted,
                metadata={"query": query, "source": "tavily"}
            )
            
        except Exception as e:
            # Tavily 실패시 DuckDuckGo 폴백
            return self._search_duckduckgo(query, config.SEARCH_MAX_RESULTS)
    
    def search(self, query: str) -> str:
        """간단한 검색 인터페이스"""
        result = self.execute(query)
        return str(result)
