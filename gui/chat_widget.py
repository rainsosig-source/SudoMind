"""
SudoMind GUI - 채팅 위젯
메시지 표시 및 입력 인터페이스
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTextEdit, 
    QLineEdit, QPushButton, QScrollArea, QLabel, QFrame
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QTime, QElapsedTimer
from PyQt6.QtGui import QTextCursor, QFont
import html
from datetime import datetime


class ChatWidget(QWidget):
    """채팅 인터페이스 위젯"""
    
    message_sent = pyqtSignal(str)  # 메시지 전송 시그널
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setup_ui()
        self._loading = False
        self._loading_timer = QTimer()
        self._loading_timer.timeout.connect(self._update_loading_indicator)
        self._loading_start_time = None
        self._loading_dots = 0
        
    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # 채팅 표시 영역
        self.chat_display = QTextEdit()
        self.chat_display.setReadOnly(True)
        self.chat_display.setStyleSheet("""
            QTextEdit {
                background-color: #1a1a1a;
                border: none;
                color: #e0e0e0;
                font-size: 14px;
                padding: 15px;
                font-family: 'Malgun Gothic', 'Segoe UI', sans-serif;
            }
        """)
        layout.addWidget(self.chat_display)
        
        # 상태 표시 바
        self.status_bar = QFrame()
        self.status_bar.setStyleSheet("""
            QFrame {
                background-color: #252525;
                border-top: 1px solid #333;
                padding: 8px 15px;
            }
        """)
        self.status_bar.setVisible(False)
        status_layout = QHBoxLayout(self.status_bar)
        status_layout.setContentsMargins(15, 8, 15, 8)
        
        self.status_label = QLabel("🔄 명령 처리 중...")
        self.status_label.setStyleSheet("color: #4fc3f7; font-size: 13px;")
        status_layout.addWidget(self.status_label)
        
        status_layout.addStretch()
        
        self.elapsed_label = QLabel("0.0초")
        self.elapsed_label.setStyleSheet("color: #888; font-size: 12px;")
        status_layout.addWidget(self.elapsed_label)
        
        layout.addWidget(self.status_bar)
        
        # 입력 영역
        input_frame = QFrame()
        input_frame.setStyleSheet("""
            QFrame {
                background-color: #2d2d2d;
                border-top: 1px solid #404040;
            }
        """)
        input_layout = QHBoxLayout(input_frame)
        input_layout.setContentsMargins(15, 10, 15, 10)
        input_layout.setSpacing(10)
        
        # 입력창
        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("메시지를 입력하세요... (Enter로 전송)")
        self.input_field.setStyleSheet("""
            QLineEdit {
                background-color: #1e1e1e;
                border: 1px solid #404040;
                border-radius: 8px;
                color: #e0e0e0;
                font-size: 14px;
                padding: 12px 15px;
            }
            QLineEdit:focus {
                border-color: #0d47a1;
            }
        """)
        self.input_field.returnPressed.connect(self._send_message)
        input_layout.addWidget(self.input_field)
        
        # 전송 버튼
        self.send_button = QPushButton("전송")
        self.send_button.setStyleSheet("""
            QPushButton {
                background-color: #0d47a1;
                border: none;
                border-radius: 8px;
                color: white;
                font-size: 14px;
                font-weight: bold;
                padding: 12px 25px;
            }
            QPushButton:hover {
                background-color: #1565c0;
            }
            QPushButton:pressed {
                background-color: #0a3d91;
            }
            QPushButton:disabled {
                background-color: #555;
                color: #888;
            }
        """)
        self.send_button.clicked.connect(self._send_message)
        input_layout.addWidget(self.send_button)
        
        layout.addWidget(input_frame)
        
        # 초기 메시지
        self._add_system_message("SudoMind에 오신 것을 환영합니다! 자연어로 서버 관리 명령을 입력하세요.")
    
    def _send_message(self):
        """메시지 전송"""
        text = self.input_field.text().strip()
        if text and not self._loading:
            self.input_field.clear()
            self.add_user_message(text)
            self.message_sent.emit(text)
    
    def _get_timestamp(self) -> str:
        """현재 시간 문자열 반환"""
        return datetime.now().strftime("%H:%M:%S")
    
    def add_user_message(self, message: str):
        """사용자 메시지 추가"""
        timestamp = self._get_timestamp()
        html_msg = f"""
        <div style="margin: 10px 0;">
            <span style="color: #81d4fa; font-weight: bold;">👤 You</span>
            <span style="color: #666; font-size: 11px; margin-left: 10px;">{timestamp}</span><br>
            <span style="background-color: #0d47a1; color: white; padding: 10px 15px; 
                         border-radius: 15px 15px 15px 3px; display: inline-block; 
                         max-width: 70%; margin-top: 5px; text-align: left;">
                {html.escape(message)}
            </span>
        </div>
        """
        self.chat_display.append(html_msg)
        self._scroll_to_bottom()
    
    def add_assistant_message(self, message: str):
        """AI 응답 메시지 추가"""
        timestamp = self._get_timestamp()
        # 코드 블록 처리
        formatted = html.escape(message)
        formatted = formatted.replace('\n', '<br>')
        
        html_msg = f"""
        <div style="margin: 10px 0;">
            <span style="color: #4fc3f7; font-weight: bold;">🤖 SudoMind</span>
            <span style="color: #666; font-size: 11px; margin-left: 10px;">{timestamp}</span><br>
            <span style="background-color: #2d2d2d; color: #e0e0e0; padding: 10px 15px; 
                         border-radius: 3px 15px 15px 15px; display: inline-block; 
                         max-width: 80%; margin-top: 5px;">
                {formatted}
            </span>
        </div>
        """
        self.chat_display.append(html_msg)
        self._scroll_to_bottom()
    
    def add_command_result(self, command: str, result: str):
        """명령 실행 결과 추가"""
        result_escaped = html.escape(result)
        html_msg = f"""
        <div style="margin: 5px 0 15px 20px;">
            <span style="color: #888; font-size: 12px;">실행: <code>{html.escape(command)}</code></span><br>
            <pre style="background-color: #1e1e1e; color: #4caf50; padding: 10px; 
                        border-radius: 5px; margin: 5px 0; font-size: 12px; 
                        white-space: pre-wrap; font-family: 'Consolas', monospace;">
{result_escaped}</pre>
        </div>
        """
        self.chat_display.append(html_msg)
        self._scroll_to_bottom()
    
    def _add_system_message(self, message: str):
        """시스템 메시지 추가"""
        html_msg = f"""
        <div style="margin: 10px 0;">
            <span style="background-color: #333; color: #4caf50; padding: 8px 15px; 
                         border-radius: 10px; font-size: 12px;">
                {html.escape(message)}
            </span>
        </div>
        """
        self.chat_display.append(html_msg)
    
    def set_loading(self, loading: bool):
        """로딩 상태 설정"""
        self._loading = loading
        self.input_field.setEnabled(not loading)
        self.send_button.setEnabled(not loading)
        self.status_bar.setVisible(loading)
        
        if loading:
            self.send_button.setText("처리중...")
            self._loading_start_time = datetime.now()
            self._loading_dots = 0
            self._loading_timer.start(100)  # 100ms마다 업데이트
            self._update_loading_indicator()
        else:
            self.send_button.setText("전송")
            self._loading_timer.stop()
            self._loading_start_time = None
    
    def _update_loading_indicator(self):
        """로딩 인디케이터 업데이트"""
        if not self._loading or not self._loading_start_time:
            return
        
        # 경과 시간 계산
        elapsed = (datetime.now() - self._loading_start_time).total_seconds()
        self.elapsed_label.setText(f"{elapsed:.1f}초")
        
        # 애니메이션 점 업데이트
        self._loading_dots = (self._loading_dots + 1) % 4
        dots = "." * self._loading_dots
        
        messages = ["🔄 명령 처리 중", "🧠 AI 분석 중", "⚙️ 서버 실행 중"]
        phase = int(elapsed / 3) % len(messages)
        self.status_label.setText(f"{messages[phase]}{dots}")
    
    def _scroll_to_bottom(self):
        """스크롤 맨 아래로"""
        cursor = self.chat_display.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.chat_display.setTextCursor(cursor)
