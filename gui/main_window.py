"""
SudoMind GUI - 메인 윈도우
PyQt6 기반 데스크톱 GUI
"""
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QSplitter, QApplication, QMessageBox
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont

from gui.server_panel import ServerPanel
from gui.chat_widget import ChatWidget
from gui.add_server_dialog import AddServerDialog, DeleteServerDialog

import sys
sys.path.insert(0, str(__file__).rsplit('\\', 2)[0])

from core.agent import SudoMindAgent
from ssh.connection_manager import get_ssh_manager
from ssh.server_inventory import get_inventory


class AgentWorker(QThread):
    """AI 에이전트 실행을 위한 워커 스레드"""
    finished = pyqtSignal(str, list)  # (응답, 액션 목록)
    error = pyqtSignal(str)
    
    def __init__(self, agent, message):
        super().__init__()
        self.agent = agent
        self.message = message
    
    def run(self):
        try:
            response, actions = self.agent.run(self.message)
            self.finished.emit(response, actions)
        except Exception as e:
            self.error.emit(str(e))


class MainWindow(QMainWindow):
    """SudoMind 메인 윈도우"""
    
    def __init__(self):
        super().__init__()
        self.agent = None
        self.worker = None
        self.ssh_manager = get_ssh_manager()
        self.inventory = get_inventory()
        
        self.setup_ui()
        self.setup_connections()
        self.initialize_agent()
        self.refresh_servers()
        
    def setup_ui(self):
        """UI 초기화"""
        self.setWindowTitle("SudoMind - AI Linux Server Controller")
        self.setMinimumSize(1000, 700)
        self.resize(1200, 800)
        
        # 다크 테마 스타일시트
        self.setStyleSheet("""
            QMainWindow {
                background-color: #1a1a1a;
            }
            QSplitter::handle {
                background-color: #404040;
            }
            QSplitter::handle:horizontal {
                width: 2px;
            }
        """)
        
        # 중앙 위젯
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 메인 레이아웃 - 스플리터
        layout = QHBoxLayout(central_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # 좌측 서버 패널
        self.server_panel = ServerPanel()
        self.server_panel.setMinimumWidth(200)
        self.server_panel.setMaximumWidth(350)
        splitter.addWidget(self.server_panel)
        
        # 우측 채팅 위젯
        self.chat_widget = ChatWidget()
        splitter.addWidget(self.chat_widget)
        
        # 스플리터 비율 설정 (1:4)
        splitter.setSizes([250, 950])
        
        layout.addWidget(splitter)
    
    def setup_connections(self):
        """시그널 연결"""
        self.chat_widget.message_sent.connect(self.on_message_sent)
        self.server_panel.server_selected.connect(self.on_server_selected)
        self.server_panel.add_server_requested.connect(self.on_add_server_requested)
        self.server_panel.edit_server_requested.connect(self.on_edit_server_requested)
        self.server_panel.delete_server_requested.connect(self.on_delete_server_requested)
    
    def initialize_agent(self):
        """에이전트 초기화"""
        try:
            self.chat_widget.set_loading(True)
            self.agent = SudoMindAgent()
            self.agent.llm.load()
            self.chat_widget.set_loading(False)
            
            # 서버 자동 연결 (1개인 경우)
            servers = self.inventory.list_servers()
            if len(servers) == 1 and servers[0].enabled:
                server = servers[0]
                success, msg = self.ssh_manager.connect(server.name)
                if success:
                    self.ssh_manager.set_active(server.name)
                    self.chat_widget._add_system_message(f"✓ {server.name} 서버에 자동 연결되었습니다.")
                    
        except Exception as e:
            QMessageBox.critical(self, "초기화 오류", f"에이전트 초기화 실패: {e}")
    
    def refresh_servers(self):
        """서버 목록 새로고침"""
        servers = self.inventory.list_servers()
        active = self.ssh_manager.active_server
        connected = [name for name, conn in self.ssh_manager.connections.items() 
                     if conn.is_connected]
        self.server_panel.update_servers(servers, active, connected)
    
    def on_message_sent(self, message: str):
        """메시지 전송 처리"""
        if not self.agent:
            self.chat_widget.add_assistant_message("⚠️ 에이전트가 초기화되지 않았습니다.")
            return
        
        if not self.ssh_manager.active_server:
            self.chat_widget.add_assistant_message("⚠️ 연결된 서버가 없습니다. 서버를 먼저 선택해주세요.")
            return
        
        self.chat_widget.set_loading(True)
        
        # 워커 스레드에서 실행
        self.worker = AgentWorker(self.agent, message)
        self.worker.finished.connect(self.on_agent_response)
        self.worker.error.connect(self.on_agent_error)
        self.worker.start()
    
    def on_agent_response(self, response: str, actions: list):
        """에이전트 응답 처리"""
        self.chat_widget.set_loading(False)
        
        # 실행된 명령이 있으면 표시
        for action in actions:
            if action['tool'] == 'execute':
                self.chat_widget.add_command_result(
                    action['arguments'].get('arg', ''),
                    action['result']
                )
        
        self.chat_widget.add_assistant_message(response)
        self.refresh_servers()
    
    def on_agent_error(self, error: str):
        """에이전트 오류 처리"""
        self.chat_widget.set_loading(False)
        self.chat_widget.add_assistant_message(f"❌ 오류 발생: {error}")
    
    def on_server_selected(self, server_name: str):
        """서버 선택 처리"""
        # 연결되어 있지 않으면 연결 시도
        if server_name not in [name for name, conn in self.ssh_manager.connections.items() 
                               if conn.is_connected]:
            success, msg = self.ssh_manager.connect(server_name)
            if success:
                self.chat_widget._add_system_message(f"✓ {server_name} 서버에 연결되었습니다.")
            else:
                self.chat_widget._add_system_message(f"❌ 연결 실패: {msg}")
                return
        
        # 활성 서버로 설정
        self.ssh_manager.set_active(server_name)
        self.refresh_servers()
        self.chat_widget._add_system_message(f"✓ 활성 서버가 {server_name}로 변경되었습니다.")
    
    def on_add_server_requested(self):
        """서버 추가 요청 처리"""
        dialog = AddServerDialog(self)
        if dialog.exec():
            data = dialog.get_server_data()
            if data:
                try:
                    # 서버 추가
                    if data['auth_type'] == 'password':
                        self.inventory.add_server(
                            name=data['name'],
                            host=data['host'],
                            username=data['username'],
                            port=data['port'],
                            auth_type=data['auth_type'],
                            password=data['credential']
                        )
                    else:
                        self.inventory.add_server(
                            name=data['name'],
                            host=data['host'],
                            username=data['username'],
                            port=data['port'],
                            auth_type=data['auth_type'],
                            key_file=data['credential'] or '~/.ssh/id_rsa'
                        )
                    
                    # sudo 비밀번호 저장
                    if data.get('sudo_password'):
                        self.inventory.update_server(data['name'], sudo_password=data['sudo_password'])
                    
                    self.refresh_servers()
                    self.chat_widget._add_system_message(f"✓ 서버 '{data['name']}'가 추가되었습니다.")
                    
                    # 자동 연결 시도
                    success, msg = self.ssh_manager.connect(data['name'])
                    if success:
                        self.ssh_manager.set_active(data['name'])
                        self.refresh_servers()
                        self.chat_widget._add_system_message(f"✓ {data['name']} 서버에 연결되었습니다.")
                except Exception as e:
                    self.chat_widget._add_system_message(f"❌ 서버 추가 실패: {e}")
    
    def on_edit_server_requested(self, server_name: str):
        """서버 수정 요청 처리"""
        server = self.inventory.get_server(server_name)
        if not server:
            self.chat_widget._add_system_message(f"❌ 서버를 찾을 수 없습니다: {server_name}")
            return
        
        # 기존 서버 데이터
        server_data = {
            'name': server.name,
            'host': server.host,
            'port': server.port,
            'username': server.username,
            'auth_type': server.auth_type.value if hasattr(server.auth_type, 'value') else server.auth_type
        }
        
        dialog = AddServerDialog(self, edit_mode=True, server_data=server_data)
        if dialog.exec():
            data = dialog.get_server_data()
            if data:
                try:
                    # 서버 정보 업데이트
                    self.inventory.update_server(
                        name=data['name'],
                        host=data['host'],
                        port=data['port'],
                        username=data['username'],
                        auth_type=data['auth_type'],
                        password=data['credential'] if data['auth_type'] == 'password' else None,
                        key_file=data['credential'] if data['auth_type'] == 'key' else None,
                        sudo_password=data.get('sudo_password')
                    )
                    self.refresh_servers()
                    self.chat_widget._add_system_message(f"✓ 서버 '{data['name']}' 정보가 수정되었습니다.")
                except Exception as e:
                    self.chat_widget._add_system_message(f"❌ 서버 수정 실패: {e}")
    
    def on_delete_server_requested(self, server_name: str):
        """서버 삭제 요청 처리"""
        dialog = DeleteServerDialog(server_name, self)
        if dialog.exec():
            try:
                # 연결 해제
                if server_name in self.ssh_manager.connections:
                    self.ssh_manager.disconnect(server_name)
                
                # 서버 삭제
                self.inventory.remove_server(server_name)
                self.refresh_servers()
                self.chat_widget._add_system_message(f"✓ 서버 '{server_name}'가 삭제되었습니다.")
            except Exception as e:
                self.chat_widget._add_system_message(f"❌ 서버 삭제 실패: {e}")
    
    def closeEvent(self, event):
        """윈도우 종료 시"""
        self.ssh_manager.disconnect_all()
        event.accept()


def run_gui():
    """GUI 실행"""
    app = QApplication(sys.argv)
    
    # 폰트 설정
    font = QFont("Malgun Gothic", 10)
    app.setFont(font)
    
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec())


if __name__ == "__main__":
    run_gui()
