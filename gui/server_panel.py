"""
SudoMind GUI - 서버 상태 패널
서버 목록과 연결 상태를 표시
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QListWidget, QListWidgetItem, QPushButton, QFrame, QMenu
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QAction


class ServerPanel(QWidget):
    """서버 목록 및 상태 패널"""
    
    server_selected = pyqtSignal(str)  # 서버 선택 시그널
    connect_requested = pyqtSignal(str)  # 연결 요청 시그널
    add_server_requested = pyqtSignal()  # 서버 추가 요청 시그널
    edit_server_requested = pyqtSignal(str)  # 서버 수정 요청 시그널
    delete_server_requested = pyqtSignal(str)  # 서버 삭제 요청 시그널
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setup_ui()
        
    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # 헤더
        header = QLabel("서버 목록")
        header.setStyleSheet("""
            QLabel {
                font-size: 14px;
                font-weight: bold;
                color: #e0e0e0;
                padding: 12px;
                background-color: #2d2d2d;
                border-bottom: 1px solid #404040;
            }
        """)
        layout.addWidget(header)
        
        # 서버 리스트
        self.server_list = QListWidget()
        self.server_list.setStyleSheet("""
            QListWidget {
                background-color: #1e1e1e;
                border: none;
                color: #e0e0e0;
                font-size: 13px;
            }
            QListWidget::item {
                padding: 14px 12px;
                border-bottom: 1px solid #333;
            }
            QListWidget::item:selected {
                background-color: #0d47a1;
            }
            QListWidget::item:hover {
                background-color: #333;
            }
        """)
        self.server_list.itemClicked.connect(self._on_server_clicked)
        self.server_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.server_list.customContextMenuRequested.connect(self._show_context_menu)
        layout.addWidget(self.server_list)
        
        # 버튼 영역
        button_frame = QFrame()
        button_frame.setStyleSheet("""
            QFrame {
                background-color: #252525;
                border-top: 1px solid #333;
            }
        """)
        button_layout = QHBoxLayout(button_frame)
        button_layout.setContentsMargins(8, 8, 8, 8)
        button_layout.setSpacing(6)
        
        # 버튼 스타일
        btn_style = """
            QPushButton {
                background-color: #333;
                border: 1px solid #404040;
                border-radius: 4px;
                color: #aaa;
                font-size: 12px;
                padding: 8px 12px;
            }
            QPushButton:hover {
                background-color: #404040;
                color: #e0e0e0;
                border-color: #555;
            }
            QPushButton:pressed {
                background-color: #2a2a2a;
            }
        """
        
        # 추가 버튼
        self.add_btn = QPushButton("+ 추가")
        self.add_btn.setStyleSheet(btn_style + """
            QPushButton:hover {
                border-color: #4caf50;
                color: #4caf50;
            }
        """)
        self.add_btn.clicked.connect(self._on_add_server_clicked)
        button_layout.addWidget(self.add_btn)
        
        # 수정 버튼
        self.edit_btn = QPushButton("✎ 수정")
        self.edit_btn.setStyleSheet(btn_style + """
            QPushButton:hover {
                border-color: #2196f3;
                color: #2196f3;
            }
        """)
        self.edit_btn.clicked.connect(self._on_edit_server_clicked)
        button_layout.addWidget(self.edit_btn)
        
        # 삭제 버튼
        self.delete_btn = QPushButton("✕ 삭제")
        self.delete_btn.setStyleSheet(btn_style + """
            QPushButton:hover {
                border-color: #f44336;
                color: #f44336;
            }
        """)
        self.delete_btn.clicked.connect(self._on_delete_server_clicked)
        button_layout.addWidget(self.delete_btn)
        
        layout.addWidget(button_frame)
        
        # 상태 표시 영역
        self.status_frame = QFrame()
        self.status_frame.setStyleSheet("""
            QFrame {
                background-color: #2d2d2d;
                border-top: 1px solid #404040;
            }
        """)
        status_layout = QVBoxLayout(self.status_frame)
        status_layout.setContentsMargins(12, 10, 12, 10)
        
        self.status_label = QLabel("상태: 연결 대기")
        self.status_label.setStyleSheet("color: #888; font-size: 12px;")
        status_layout.addWidget(self.status_label)
        
        layout.addWidget(self.status_frame)
    
    def update_servers(self, servers: list, active_server: str = None, connected_servers: list = None):
        """서버 목록 업데이트"""
        self.server_list.clear()
        connected = connected_servers or []
        
        for server in servers:
            item = QListWidgetItem()
            
            # 상태 아이콘 + 이름
            is_connected = server.name in connected
            is_active = server.name == active_server
            
            status_icon = "●" if is_connected else "○"
            active_marker = " (활성)" if is_active else ""
            
            item.setText(f"{status_icon} {server.name}{active_marker}")
            item.setData(Qt.ItemDataRole.UserRole, server.name)
            
            if is_active:
                item.setForeground(QColor("#4fc3f7"))
            elif is_connected:
                item.setForeground(QColor("#4caf50"))
            else:
                item.setForeground(QColor("#888"))
            
            self.server_list.addItem(item)
        
        # 상태 업데이트
        if active_server:
            self.status_label.setText(f"활성: {active_server}")
            self.status_label.setStyleSheet("color: #4caf50; font-size: 12px;")
        else:
            self.status_label.setText("상태: 연결 대기")
            self.status_label.setStyleSheet("color: #888; font-size: 12px;")
        
        # 버튼 상태 업데이트
        has_selection = self.server_list.currentItem() is not None
        self.edit_btn.setEnabled(len(servers) > 0)
        self.delete_btn.setEnabled(len(servers) > 0)
    
    def _get_selected_server(self) -> str:
        """현재 선택된 서버 이름 반환"""
        item = self.server_list.currentItem()
        if item:
            return item.data(Qt.ItemDataRole.UserRole)
        # 선택된 게 없으면 첫 번째 서버
        if self.server_list.count() > 0:
            return self.server_list.item(0).data(Qt.ItemDataRole.UserRole)
        return None
    
    def _on_server_clicked(self, item):
        server_name = item.data(Qt.ItemDataRole.UserRole)
        if server_name:
            self.server_selected.emit(server_name)
    
    def _on_add_server_clicked(self):
        self.add_server_requested.emit()
    
    def _on_edit_server_clicked(self):
        server_name = self._get_selected_server()
        if server_name:
            self.edit_server_requested.emit(server_name)
    
    def _on_delete_server_clicked(self):
        server_name = self._get_selected_server()
        if server_name:
            self.delete_server_requested.emit(server_name)
    
    def _show_context_menu(self, position):
        """우클릭 컨텍스트 메뉴"""
        item = self.server_list.itemAt(position)
        if not item:
            return
        
        server_name = item.data(Qt.ItemDataRole.UserRole)
        
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: #2d2d2d;
                border: 1px solid #404040;
                border-radius: 5px;
                padding: 5px;
            }
            QMenu::item {
                color: #e0e0e0;
                padding: 8px 20px;
                border-radius: 3px;
            }
            QMenu::item:selected {
                background-color: #0d47a1;
            }
        """)
        
        connect_action = menu.addAction("연결")
        connect_action.triggered.connect(lambda: self.server_selected.emit(server_name))
        
        menu.addSeparator()
        
        edit_action = menu.addAction("수정")
        edit_action.triggered.connect(lambda: self.edit_server_requested.emit(server_name))
        
        delete_action = menu.addAction("삭제")
        delete_action.triggered.connect(lambda: self.delete_server_requested.emit(server_name))
        
        menu.exec(self.server_list.mapToGlobal(position))
