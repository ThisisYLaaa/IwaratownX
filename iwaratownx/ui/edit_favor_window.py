"""编辑收藏夹窗口模块
提供收藏作者列表的文本编辑界面。
"""

from PyQt5.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QTextEdit,
    QLabel,
)


class EditFavorWindow(QMainWindow):
    """编辑收藏夹窗口
    
    以文本编辑器方式管理收藏作者列表，
    每行一个作者名，支持批量编辑。
    """

    def __init__(self, parent=None, favor_data: dict = None):
        super().__init__(parent)
        self.setWindowTitle("编辑收藏夹")
        self.setGeometry(300, 200, 600, 700)

        self.parent_window = parent
        self.favor_data: dict = (favor_data or {}).copy()
        self._create_widgets()

    def _create_widgets(self):
        """创建界面组件"""
        central_widget = QWidget()
        main_layout = QVBoxLayout(central_widget)

        # 提示标签
        label = QLabel("每行一个作者名:")
        main_layout.addWidget(label)

        # 文本编辑区域（预填充现有数据）
        self.text_editor = QTextEdit()
        authors = self.favor_data.get("hanime1", [])
        self.text_editor.setText("\n".join(authors))
        main_layout.addWidget(self.text_editor)

        # 按钮区域
        button_widget = QWidget()
        button_layout = QHBoxLayout(button_widget)

        save_button = QPushButton("保存")
        save_button.clicked.connect(self._on_save)
        button_layout.addWidget(save_button)

        cancel_button = QPushButton("取消")
        cancel_button.clicked.connect(self.close)
        button_layout.addWidget(cancel_button)

        main_layout.addWidget(button_widget)
        self.setCentralWidget(central_widget)

    def _on_save(self):
        """保存收藏夹编辑结果"""
        # 解析文本内容，每行一个作者
        text = self.text_editor.toPlainText()
        authors = []
        for line in text.splitlines():
            author = line.strip()
            if author:
                authors.append(author)

        # 去重并排序
        authors = sorted(list(set(authors)))

        # 更新收藏数据
        self.favor_data["hanime1"] = authors

        # 通知父窗口更新
        if self.parent_window:
            self.parent_window.update_favor(self.favor_data)

        self.close()
