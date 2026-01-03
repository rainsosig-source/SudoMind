"""
SudoMind GUI - 서버 추가/수정 다이얼로그
서버 정보 입력 폼
"""
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QLineEdit, QSpinBox, QComboBox, QPushButton,
    QDialogButtonBox, QMessageBox, QGroupBox
)
from PyQt6.QtCore import Qt


class AddServerDialog(QDialog):
    """서버 추가/수정 다이얼로그"""
    
    def __init__(self, parent=None, edit_mode=False, server_data=None):
        super().__init__(parent)
        self.server_data = None
        self.edit_mode = edit_mode
        self.original_name = server_data.get('name') if server_data else None
        self.initial_data = server_data or {}
        self.setup_ui()
        
        if edit_mode and server_data:
            self.load_server_data(server_data)
        
    def setup_ui(self):
        title = "서버 수정" if self.edit_mode else "서버 추가"
        self.setWindowTitle(title)
        self.setMinimumSize(500, 450)
        self.setStyleSheet("""
            QDialog {
                background-color: #2d2d2d;
            }
            QLabel {
                color: #e0e0e0;
                font-size: 13px;
            }
            QLineEdit, QSpinBox, QComboBox {
                background-color: #1e1e1e;
                border: 1px solid #404040;
                border-radius: 5px;
                color: #e0e0e0;
                padding: 10px 12px;
                font-size: 13px;
                min-height: 20px;
            }
            QLineEdit:focus, QSpinBox:focus, QComboBox:focus {
                border-color: #0d47a1;
            }
            QSpinBox {
                padding-right: 25px;
            }
            QComboBox {
                padding-right: 30px;
            }
            QComboBox::drop-down {
                border: none;
                padding-right: 10px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #888;
            }
            QGroupBox {
                color: #4fc3f7;
                font-size: 14px;
                font-weight: bold;
                border: 1px solid #404040;
                border-radius: 8px;
                margin-top: 15px;
                padding-top: 15px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 15px;
                padding: 0 5px;
            }
            QPushButton {
                background-color: #0d47a1;
                border: none;
                border-radius: 5px;
                color: white;
                font-size: 13px;
                padding: 12px 25px;
                min-width: 80px;
            }
            QPushButton:hover {
                background-color: #1565c0;
            }
            QPushButton:pressed {
                background-color: #0a3d91;
            }
            QPushButton#cancelBtn {
                background-color: #555;
            }
            QPushButton#cancelBtn:hover {
                background-color: #666;
            }
        """)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(20)
        layout.setContentsMargins(25, 25, 25, 25)
        
        # 타이틀
        title_label = QLabel("새 서버 추가" if not self.edit_mode else "서버 정보 수정")
        title_label.setStyleSheet("font-size: 20px; font-weight: bold; color: #4fc3f7; margin-bottom: 5px;")
        layout.addWidget(title_label)
        
        # 기본 정보 그룹
        basic_group = QGroupBox("기본 정보")
        basic_layout = QFormLayout(basic_group)
        basic_layout.setSpacing(15)
        basic_layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        basic_layout.setContentsMargins(20, 25, 20, 20)
        
        # 서버 이름
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("예: my_web_server")
        if self.edit_mode:
            self.name_input.setEnabled(False)
            self.name_input.setStyleSheet(self.name_input.styleSheet() + "background-color: #333;")
        basic_layout.addRow("서버 이름:", self.name_input)
        
        # 호스트
        self.host_input = QLineEdit()
        self.host_input.setPlaceholderText("예: 192.168.1.100 또는 server.example.com")
        basic_layout.addRow("호스트 주소:", self.host_input)
        
        # 포트
        self.port_input = QSpinBox()
        self.port_input.setRange(1, 65535)
        self.port_input.setValue(22)
        basic_layout.addRow("SSH 포트:", self.port_input)
        
        # 사용자명
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("예: ubuntu, root")
        self.username_input.setText("root")
        basic_layout.addRow("사용자명:", self.username_input)
        
        layout.addWidget(basic_group)
        
        # 인증 정보 그룹
        auth_group = QGroupBox("인증 정보")
        auth_layout = QFormLayout(auth_group)
        auth_layout.setSpacing(15)
        auth_layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        auth_layout.setContentsMargins(20, 25, 20, 20)
        
        # 인증 방식
        self.auth_combo = QComboBox()
        self.auth_combo.addItems(["password", "key"])
        self.auth_combo.currentTextChanged.connect(self._on_auth_changed)
        auth_layout.addRow("인증 방식:", self.auth_combo)
        
        # 비밀번호/키 파일
        self.credential_input = QLineEdit()
        self.credential_input.setPlaceholderText("비밀번호 입력")
        self.credential_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.credential_label = QLabel("비밀번호:")
        auth_layout.addRow(self.credential_label, self.credential_input)
        
        # sudo 비밀번호
        self.sudo_password_input = QLineEdit()
        self.sudo_password_input.setPlaceholderText("sudo 명령 실행 시 사용 (선택사항)")
        self.sudo_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        auth_layout.addRow("sudo 비밀번호:", self.sudo_password_input)
        
        layout.addWidget(auth_group)
        
        layout.addStretch()
        
        # 버튼
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        
        cancel_btn = QPushButton("취소")
        cancel_btn.setObjectName("cancelBtn")
        cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(cancel_btn)
        
        save_btn = QPushButton("저장" if self.edit_mode else "추가")
        save_btn.clicked.connect(self._on_save_clicked)
        button_layout.addWidget(save_btn)
        
        layout.addLayout(button_layout)
    
    def load_server_data(self, data: dict):
        """기존 서버 데이터 로드"""
        self.name_input.setText(data.get('name', ''))
        self.host_input.setText(data.get('host', ''))
        self.port_input.setValue(data.get('port', 22))
        self.username_input.setText(data.get('username', 'root'))
        
        auth_type = data.get('auth_type', 'password')
        index = self.auth_combo.findText(auth_type)
        if index >= 0:
            self.auth_combo.setCurrentIndex(index)
    
    def _on_auth_changed(self, auth_type: str):
        """인증 방식 변경 시"""
        if auth_type == "password":
            self.credential_label.setText("비밀번호:")
            self.credential_input.setPlaceholderText("비밀번호 입력")
            self.credential_input.setEchoMode(QLineEdit.EchoMode.Password)
        else:
            self.credential_label.setText("키 파일:")
            self.credential_input.setPlaceholderText("~/.ssh/id_rsa")
            self.credential_input.setEchoMode(QLineEdit.EchoMode.Normal)
    
    def _on_save_clicked(self):
        """저장 버튼 클릭"""
        name = self.name_input.text().strip()
        host = self.host_input.text().strip()
        
        if not name:
            QMessageBox.warning(self, "입력 오류", "서버 이름을 입력하세요.")
            self.name_input.setFocus()
            return
        
        if not host:
            QMessageBox.warning(self, "입력 오류", "호스트 주소를 입력하세요.")
            self.host_input.setFocus()
            return
        
        self.server_data = {
            "name": name,
            "host": host,
            "port": self.port_input.value(),
            "username": self.username_input.text().strip() or "root",
            "auth_type": self.auth_combo.currentText(),
            "credential": self.credential_input.text(),
            "sudo_password": self.sudo_password_input.text() or None,
        }
        
        self.accept()
    
    def get_server_data(self) -> dict:
        """입력된 서버 데이터 반환"""
        return self.server_data


class DeleteServerDialog(QDialog):
    """서버 삭제 확인 다이얼로그"""
    
    def __init__(self, server_name: str, parent=None):
        super().__init__(parent)
        self.server_name = server_name
        self.setup_ui()
        
    def setup_ui(self):
        self.setWindowTitle("서버 삭제")
        self.setFixedSize(400, 180)
        self.setStyleSheet("""
            QDialog {
                background-color: #2d2d2d;
            }
            QLabel {
                color: #e0e0e0;
                font-size: 14px;
            }
            QPushButton {
                border: none;
                border-radius: 5px;
                color: white;
                font-size: 13px;
                padding: 12px 25px;
                min-width: 80px;
            }
            QPushButton#cancelBtn {
                background-color: #555;
            }
            QPushButton#cancelBtn:hover {
                background-color: #666;
            }
            QPushButton#deleteBtn {
                background-color: #c62828;
            }
            QPushButton#deleteBtn:hover {
                background-color: #e53935;
            }
        """)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(20)
        layout.setContentsMargins(25, 25, 25, 25)
        
        # 경고 아이콘과 메시지
        msg = QLabel(f"⚠️ 서버 '{self.server_name}'을(를) 삭제하시겠습니까?")
        msg.setStyleSheet("font-size: 15px; color: #ffb74d;")
        layout.addWidget(msg)
        
        sub_msg = QLabel("이 작업은 되돌릴 수 없습니다.")
        sub_msg.setStyleSheet("font-size: 13px; color: #888;")
        layout.addWidget(sub_msg)
        
        layout.addStretch()
        
        # 버튼
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        
        cancel_btn = QPushButton("취소")
        cancel_btn.setObjectName("cancelBtn")
        cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(cancel_btn)
        
        delete_btn = QPushButton("삭제")
        delete_btn.setObjectName("deleteBtn")
        delete_btn.clicked.connect(self.accept)
        button_layout.addWidget(delete_btn)
        
        layout.addLayout(button_layout)
