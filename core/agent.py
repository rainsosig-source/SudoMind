"""
SudoMind ReAct Agent
다중 서버 관리를 위한 AI 에이전트
"""
from typing import List, Dict, Optional, Tuple, Generator
import re

from core.llm_engine import get_engine
from core.tool_router import ToolRouter, get_router
from tools.web_search import WebSearchTool
from ssh.connection_manager import SSHConnectionManager, get_ssh_manager
from ssh.server_inventory import get_inventory
from safety.command_filter import CommandFilter, get_command_filter, RiskLevel

import sys
sys.path.append('..')
import config


SYSTEM_PROMPT = """당신은 SudoMind, AI 기반 다중 리눅스 서버 관리 어시스턴트입니다.

## ⚠️ 핵심 규칙 (반드시 지켜야 함!)

1. **절대로 결과를 추측하거나 가정하지 마세요!**
2. **모든 시스템 정보 확인 요청에는 반드시 execute() 도구를 호출해야 합니다!**
3. **"행동:" 형식으로 도구를 호출하지 않으면 아무것도 확인할 수 없습니다!**

## 사용 가능한 도구

{tools_description}

## 현재 상태

- 활성 서버: **{active_server}**
- 등록된 서버: {server_count}개 ({server_list})

## 응답 형식 (반드시 따라야 함!)

**첫 번째 응답**: 반드시 도구 호출!
```
생각: [확인해야 할 내용 설명]
행동: execute(리눅스 명령어)
```

**관찰 결과 받은 후**: 최종 답변만 출력!
```
최종 답변: [실행 결과를 한국어로 설명]
```

## 예시

사용자: "패스워드 만료 설정 확인해줘"

올바른 응답:
```
생각: 비밀번호 정책을 확인하기 위해 login.defs 파일을 확인합니다.
행동: execute(grep -E "^PASS_" /etc/login.defs)
```

❌ 잘못된 응답 (절대 금지!):
```
/etc/login.defs 파일을 확인한 결과, PASS_MAX_DAYS가 90으로...
```
→ 이런 식으로 도구 호출 없이 결과를 만들어내면 안 됩니다!

## 자주 사용하는 명령어

- 비밀번호 정책: `grep -E "^PASS_" /etc/login.defs`
- 디스크 사용량: `df -h`
- 메모리: `free -h`
- 시스템 정보: `uname -a`
- 서비스 상태: `systemctl status 서비스명`
"""


class SudoMindAgent:
    """다중 서버 관리 AI 에이전트"""
    
    def __init__(self):
        self.llm = get_engine()
        self.router = get_router()
        self.ssh_manager = get_ssh_manager()
        self.command_filter = get_command_filter()
        
        # 대화 히스토리 (세션별)
        self.histories: Dict[str, List[Dict]] = {}
        
        # 도구 등록
        self._register_tools()
    
    def _register_tools(self) -> None:
        """도구 등록"""
        # 웹 검색
        self.router.register_tool(WebSearchTool())
        
        # 서버 관리
        self.router.register(
            "list_servers", 
            lambda: self.ssh_manager.get_status_table(),
            "등록된 서버 목록과 연결 상태를 표시합니다."
        )
        
        self.router.register(
            "switch_server",
            lambda name: self.ssh_manager.set_active(name)[1],
            "활성 서버를 변경합니다. 예: switch_server(web1)"
        )
        
        self.router.register(
            "connect",
            lambda name: self.ssh_manager.connect(name)[1],
            "서버에 SSH 연결합니다. 예: connect(web1)"
        )
        
        self.router.register(
            "disconnect",
            lambda name: self.ssh_manager.disconnect(name)[1],
            "서버 연결을 해제합니다. 예: disconnect(web1)"
        )
        
        # 명령 실행
        self.router.register(
            "execute",
            self._execute_command,
            "현재 활성 서버에서 명령을 실행합니다. 예: execute(df -h)"
        )
        
        self.router.register(
            "execute_on",
            self._execute_on_server,
            "특정 서버에서 명령을 실행합니다. 예: execute_on(web1, uptime)"
        )
        
        self.router.register(
            "execute_all",
            self._execute_all,
            "모든 서버에서 명령을 실행합니다. 예: execute_all(uptime)"
        )
        
        # 서버 정보
        self.router.register(
            "server_info",
            self._get_server_info,
            "서버 기본 정보(OS, CPU, 메모리 등)를 조회합니다."
        )
    
    def _execute_command(self, command: str) -> str:
        """현재 활성 서버에서 명령 실행 (안전성 검사 포함)"""
        # 안전성 검사
        risk_level, message = self.command_filter.check(command)
        
        if risk_level == RiskLevel.DANGEROUS:
            return f"⛔ 명령 차단됨: {message}"
        
        if risk_level == RiskLevel.CAUTION:
            # sudo 명령이고 sudo 비밀번호가 설정되어 있으면 실행 허용
            if command.strip().startswith('sudo '):
                active_server = self.ssh_manager.active_server
                if active_server:
                    server = self.ssh_manager.inventory.get_server(active_server)
                    if server and server.sudo_password:
                        # sudo 비밀번호가 설정되어 있으므로 실행 진행
                        pass
                    else:
                        return f"⚠️ sudo 비밀번호가 설정되지 않았습니다.\n서버 설정에서 sudo 비밀번호를 먼저 입력하세요."
            else:
                return f"⚠️ 확인 필요: {message}\n이 명령을 실행하려면 사용자에게 확인을 받으세요."
        
        # 명령 실행
        success, stdout, stderr = self.ssh_manager.execute_on_active(command)
        
        if not success:
            return f"❌ 명령 실패:\n{stderr or stdout}"
        
        # stdout이 있으면 stdout 반환, 없으면 stderr 확인 (nginx -v 같은 경우)
        output = stdout.strip() if stdout else (stderr.strip() if stderr else "")
        return output if output else "✅ 명령이 성공적으로 실행되었습니다. (출력 없음)"
    
    def _execute_on_server(self, server: str, command: str = None) -> str:
        """특정 서버에서 명령 실행"""
        # 인자 처리 (단일 인자로 들어온 경우)
        if command is None and "," in server:
            parts = server.split(",", 1)
            server = parts[0].strip()
            command = parts[1].strip()
        
        if not command:
            return "❌ 명령어가 지정되지 않았습니다."
        
        # 안전성 검사
        risk_level, message = self.command_filter.check(command)
        
        if risk_level == RiskLevel.DANGEROUS:
            return f"⛔ 명령 차단됨: {message}"
        
        success, stdout, stderr = self.ssh_manager.execute(server, command)
        
        if not success:
            return f"❌ [{server}] 명령 실패:\n{stderr or stdout}"
        
        return f"✅ [{server}] 실행 결과:\n{stdout}" if stdout else f"✅ [{server}] 명령 완료 (출력 없음)"
    
    def _execute_all(self, command: str, group: str = None) -> str:
        """모든 서버에서 명령 실행"""
        # 안전성 검사
        risk_level, message = self.command_filter.check(command)
        
        if risk_level == RiskLevel.DANGEROUS:
            return f"⛔ 명령 차단됨: {message}"
        
        results = self.ssh_manager.execute_all(command, group)
        
        output_lines = [f"📊 전체 서버 실행 결과 (명령: {command})\n"]
        
        for server_name, (success, stdout, stderr) in results.items():
            status = "✅" if success else "❌"
            result = stdout[:200] if stdout else (stderr[:200] if stderr else "(출력 없음)")
            output_lines.append(f"{status} [{server_name}]: {result}")
        
        return "\n".join(output_lines)
    
    def _get_server_info(self, server: str = None) -> str:
        """서버 기본 정보 조회"""
        target = server or self.ssh_manager.active_server
        if not target:
            return "❌ 서버가 지정되지 않았습니다."
        
        commands = {
            "OS": "cat /etc/os-release | grep PRETTY_NAME | cut -d= -f2 | tr -d '\"'",
            "커널": "uname -r",
            "호스트명": "hostname",
            "업타임": "uptime -p",
            "CPU": "nproc",
            "메모리": "free -h | awk '/^Mem:/ {print $2}'",
            "디스크": "df -h / | awk 'NR==2 {print $2 \" (사용: \" $5 \")\"}'"
        }
        
        info_lines = [f"📊 서버 정보: {target}\n"]
        
        for label, cmd in commands.items():
            success, stdout, _ = self.ssh_manager.execute(target, cmd)
            value = stdout.strip() if success and stdout else "N/A"
            info_lines.append(f"  • {label}: {value}")
        
        return "\n".join(info_lines)
    
    def _get_system_prompt(self) -> str:
        """현재 상태를 반영한 시스템 프롬프트 생성"""
        active = self.ssh_manager.active_server or "없음 (서버에 먼저 연결하세요)"
        servers = self.ssh_manager.inventory.list_servers()
        server_count = len(servers)
        server_list = ", ".join([s.name for s in servers]) if servers else "없음"
        
        return SYSTEM_PROMPT.format(
            tools_description=self.router.get_tools_description(),
            active_server=active,
            server_count=server_count,
            server_list=server_list
        )
    
    def run(self, user_input: str, session_id: str = "default") -> Tuple[str, List[Dict]]:
        """
        사용자 입력 처리 (ReAct 루프)
        
        Args:
            user_input: 사용자 메시지
            session_id: 세션 ID
            
        Returns:
            (응답 문자열, 실행된 액션 목록)
        """
        # 세션 히스토리 초기화
        if session_id not in self.histories:
            self.histories[session_id] = []
        
        history = self.histories[session_id]
        history.append({"role": "user", "content": user_input})
        
        # 히스토리 길이 제한
        if len(history) > config.MAX_HISTORY_LENGTH * 2:
            history = history[-(config.MAX_HISTORY_LENGTH * 2):]
            self.histories[session_id] = history
        
        actions_taken = []
        current_context = ""
        
        # 디버그 모드 (config에서 설정 가능)
        DEBUG = getattr(config, 'DEBUG_MODE', True)
        
        for iteration in range(config.MAX_REACT_ITERATIONS):
            if DEBUG:
                print(f"\n{'='*50}")
                print(f"[DEBUG] 반복 #{iteration + 1}")
                print(f"{'='*50}")
            
            # LLM 호출
            messages = history.copy()
            if current_context:
                messages.append({"role": "assistant", "content": current_context})
            
            response = self.llm.generate(
                messages=messages,
                system_prompt=self._get_system_prompt()
            )
            
            if DEBUG:
                print(f"\n[DEBUG] LLM 응답:")
                print(f"--- 시작 ---")
                print(response[:500] + ("..." if len(response) > 500 else ""))
                print(f"--- 끝 ---")
            
            # 최종 답변 확인
            if "최종 답변:" in response:
                final_answer = response.split("최종 답변:")[-1].strip()
                
                # "행동:" 이전까지만 추출 (잘못된 형식 방지)
                if "행동:" in final_answer:
                    final_answer = final_answer.split("행동:")[0].strip()
                
                # 코드 블록 마커 제거
                final_answer = final_answer.replace("```", "").strip()
                
                # 중국어가 많으면 한국어 부분만 추출 (간단한 처리)
                import re
                chinese_ratio = len(re.findall(r'[\u4e00-\u9fff]', final_answer)) / max(len(final_answer), 1)
                if chinese_ratio > 0.3:  # 중국어가 30% 이상이면
                    # 한국어/영어 부분만 추출
                    korean_parts = re.findall(r'[가-힣a-zA-Z0-9\s\.\,\!\?\:]+', final_answer)
                    final_answer = ' '.join(korean_parts).strip()
                
                if DEBUG:
                    print(f"\n[DEBUG] 최종 답변 감지됨!")
                history.append({"role": "assistant", "content": final_answer})
                return final_answer, actions_taken
            
            # 도구 호출 파싱
            tool_call = self.router.parse_action(response)
            
            if DEBUG:
                if tool_call:
                    print(f"\n[DEBUG] 도구 호출 감지: {tool_call.tool_name}")
                    print(f"[DEBUG] 인자: {tool_call.arguments}")
                else:
                    print(f"\n[DEBUG] ⚠️ 도구 호출 감지 안 됨!")
            
            if tool_call:
                # 같은 명령 반복 감지
                current_call_key = f"{tool_call.tool_name}:{tool_call.arguments}"
                if len(actions_taken) > 0:
                    last_call_key = f"{actions_taken[-1]['tool']}:{actions_taken[-1]['arguments']}"
                    if current_call_key == last_call_key:
                        if DEBUG:
                            print(f"\n[DEBUG] ⚠️ 같은 명령 반복 감지! 강제 최종 답변 요청")
                        # 마지막 결과를 바탕으로 최종 답변 요청
                        force_answer_prompt = f"""이전에 실행한 명령의 결과가 이미 있습니다:
{actions_taken[-1]['result'][:500]}

이 결과를 바탕으로 사용자에게 답변하세요.
최종 답변:"""
                        current_context += f"\n\n시스템 알림: {force_answer_prompt}"
                        continue
                
                # 도구 실행
                if DEBUG:
                    print(f"\n[DEBUG] 도구 실행 중...")
                
                observation = self.router.execute(tool_call)
                
                if DEBUG:
                    print(f"\n[DEBUG] 실행 결과:")
                    print(observation[:300] + ("..." if len(observation) > 300 else ""))
                
                actions_taken.append({
                    "tool": tool_call.tool_name,
                    "arguments": tool_call.arguments,
                    "result": observation[:500]
                })
                
                current_context += f"{response}\n관찰: {observation}\n\n"
                
                # 성공적인 결과 후 바로 최종 답변 유도
                if not observation.startswith("❌"):
                    current_context += "이제 위 결과를 바탕으로 '최종 답변:'을 출력하세요.\n\n"
            else:
                # 도구 호출이 없으면 - 첫 번째 반복에서는 재시도 유도
                if iteration == 0 and len(actions_taken) == 0:
                    if DEBUG:
                        print(f"\n[DEBUG] ⚠️ 첫 응답에서 도구 호출 없음 - 재시도 유도")
                    
                    # 도구 호출을 유도하는 메시지 추가
                    retry_prompt = """당신은 도구를 사용하지 않고 답변했습니다. 
이것은 허용되지 않습니다. 실제 서버에서 명령을 실행하여 확인해야 합니다.

반드시 다음 형식으로 다시 응답하세요:
생각: [상황 분석]
행동: execute(확인할 명령어)

예시:
생각: 웹서버 설치 여부를 확인하기 위해 dpkg 명령으로 확인합니다.
행동: execute(dpkg -l | grep -E 'apache|nginx' || echo "웹서버 미설치")"""
                    
                    current_context += f"{response}\n\n시스템 알림: {retry_prompt}\n\n"
                    continue  # 다음 반복으로
                
                # 그 외의 경우 응답 반환
                if DEBUG:
                    print(f"\n[DEBUG] 도구 호출 없음 - 응답 반환")
                history.append({"role": "assistant", "content": response})
                return response, actions_taken
        
        # 최대 반복 도달 - 실행된 결과가 있으면 그 결과 반환
        if DEBUG:
            print(f"\n[DEBUG] 최대 반복 도달!")
        
        if actions_taken:
            # 마지막 실행 결과 기반으로 응답 생성
            last_result = actions_taken[-1]['result']
            final_msg = f"실행 결과:\n{last_result}"
        else:
            final_msg = "작업이 복잡하여 처리 중입니다. 더 구체적으로 요청해 주세요."
        return final_msg, actions_taken
    
    async def run_stream(self, user_input: str, session_id: str = "default") -> Generator[str, None, None]:
        """스트리밍 응답 생성"""
        # 간단 구현: 전체 응답을 생성한 후 청크로 분할
        response, _ = self.run(user_input, session_id)
        
        # 단어 단위로 스트리밍
        words = response.split()
        for i, word in enumerate(words):
            yield word + (" " if i < len(words) - 1 else "")
    
    def clear_history(self, session_id: str = None) -> None:
        """대화 히스토리 초기화"""
        if session_id:
            if session_id in self.histories:
                del self.histories[session_id]
        else:
            self.histories.clear()
