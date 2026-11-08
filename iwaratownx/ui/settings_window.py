"""设置窗口模块
提供应用配置的图形化编辑界面。
"""

from PyQt5.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLineEdit,
    QLabel,
    QFileDialog,
    QMessageBox,
)

from iwaratownx.config.settings import HOSTNAME, DOWNLOAD_PATH, IWARA_DOWNLOAD_PATH, MAX_THREAD
from iwaratownx.core import get_settings_manager


class SettingsWindow(QMainWindow):
    """设置窗口
    
    提供主机的配置编辑界面：
    - 主机名
    - Hanime1 下载路径
    - Iwara 下载路径
    - 最大线程数
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("设置")
        self.setGeometry(200, 200, 800, 400)

        self._create_widgets()
        self._load_current_settings()

    def _create_widgets(self):
        """创建界面组件"""
        central_widget = QWidget()
        main_layout = QVBoxLayout(central_widget)

        # 主机名设置
        hostname_layout = QHBoxLayout()
        hostname_label = QLabel("主机名:")
        self.hostname_input = QLineEdit()
        hostname_layout.addWidget(hostname_label)
        hostname_layout.addWidget(self.hostname_input)
        main_layout.addLayout(hostname_layout)

        # Hanime1 下载路径设置
        download_layout = QHBoxLayout()
        download_label = QLabel("Hanime1 下载路径:")
        self.download_path_input = QLineEdit()
        self.browse_button = QPushButton("浏览")
        self.browse_button.clicked.connect(self._on_browse_directory)
        download_layout.addWidget(download_label)
        download_layout.addWidget(self.download_path_input)
        download_layout.addWidget(self.browse_button)
        main_layout.addLayout(download_layout)

        # Iwara 下载路径设置
        iwara_download_layout = QHBoxLayout()
        iwara_download_label = QLabel("Iwara 下载路径:")
        self.iwara_download_path_input = QLineEdit()
        self.iwara_browse_button = QPushButton("浏览")
        self.iwara_browse_button.clicked.connect(self._on_browse_iwara_directory)
        iwara_download_layout.addWidget(iwara_download_label)
        iwara_download_layout.addWidget(self.iwara_download_path_input)
        iwara_download_layout.addWidget(self.iwara_browse_button)
        main_layout.addLayout(iwara_download_layout)

        # 最大线程数设置
        thread_layout = QHBoxLayout()
        thread_label = QLabel("最大线程数:")
        self.max_threads_input = QLineEdit()
        thread_layout.addWidget(thread_label)
        thread_layout.addWidget(self.max_threads_input)
        main_layout.addLayout(thread_layout)

        # 保存按钮
        self.save_button = QPushButton("保存")
        self.save_button.clicked.connect(self._on_save_settings)
        main_layout.addWidget(self.save_button)

        main_layout.addStretch()
        self.setCentralWidget(central_widget)

    def _load_current_settings(self):
        """加载当前设置到界面"""
        settings = get_settings_manager().settings
        self.hostname_input.setText(settings.get("hostname", HOSTNAME))
        self.download_path_input.setText(
            settings.get("download_path", DOWNLOAD_PATH)
        )
        self.iwara_download_path_input.setText(
            settings.get("iwara_download_path", IWARA_DOWNLOAD_PATH)
        )
        self.max_threads_input.setText(
            str(settings.get("max_threads", MAX_THREAD))
        )

    def _on_browse_directory(self):
        """浏览并选择 Hanime1 下载目录"""
        directory = QFileDialog.getExistingDirectory(self, "选择 Hanime1 下载路径")
        if directory:
            self.download_path_input.setText(directory)

    def _on_browse_iwara_directory(self):
        """浏览并选择 Iwara 下载目录"""
        directory = QFileDialog.getExistingDirectory(self, "选择 Iwara 下载路径")
        if directory:
            self.iwara_download_path_input.setText(directory)

    def _on_save_settings(self):
        """保存设置到配置文件"""
        settings = get_settings_manager().settings
        settings["hostname"] = self.hostname_input.text().strip()
        settings["download_path"] = self.download_path_input.text().strip()
        settings["iwara_download_path"] = self.iwara_download_path_input.text().strip()

        # 验证线程数
        try:
            max_threads = int(self.max_threads_input.text())
            if 1 <= max_threads <= 32:
                settings["max_threads"] = max_threads
            else:
                QMessageBox.warning(self, "提示", "线程数必须在 1-32 之间")
                return
        except ValueError:
            QMessageBox.warning(self, "提示", "请输入有效的线程数")
            return

        get_settings_manager().save()
        self.close()
