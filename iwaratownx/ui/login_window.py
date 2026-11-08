"""Iwara登录窗口模块
提供Iwara账号的登录、登退功能，保存账号信息到配置文件。
"""

from PyQt5.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLineEdit,
    QLabel,
    QMessageBox,
)
from PyQt5.QtCore import Qt

from api_client import ApiClient
from iwaratownx.core import get_settings_manager
from iwaratownx.utils import get_logger

logger = get_logger("LoginWindow")


class LoginWindow(QMainWindow):
    """Iwara登录窗口
    
    提供Iwara账号密码的填写、登录和退登功能。
    登录成功后将账号密码保存到配置文件中。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Iwara 登录")
        self.setGeometry(200, 200, 400, 250)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)

        self._create_widgets()
        self._load_saved_credentials()
        self._update_login_status()

    def _create_widgets(self):
        """创建界面组件"""
        central_widget = QWidget()
        main_layout = QVBoxLayout(central_widget)

        # 邮箱输入
        email_layout = QHBoxLayout()
        email_label = QLabel("邮箱:")
        email_label.setFixedWidth(60)
        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("请输入Iwara账号邮箱")
        email_layout.addWidget(email_label)
        email_layout.addWidget(self.email_input)
        main_layout.addLayout(email_layout)

        # 密码输入
        password_layout = QHBoxLayout()
        password_label = QLabel("密码:")
        password_label.setFixedWidth(60)
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("请输入Iwara账号密码")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        password_layout.addWidget(password_label)
        password_layout.addWidget(self.password_input)
        main_layout.addLayout(password_layout)

        # 登录状态标签
        self.status_label = QLabel("")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(self.status_label)

        # 按钮区域
        button_layout = QHBoxLayout()

        self.login_button = QPushButton("登录")
        self.login_button.clicked.connect(self._on_login)
        button_layout.addWidget(self.login_button)

        self.logout_button = QPushButton("退登")
        self.logout_button.clicked.connect(self._on_logout)
        button_layout.addWidget(self.logout_button)

        main_layout.addLayout(button_layout)
        main_layout.addStretch()

        self.setCentralWidget(central_widget)

    def _load_saved_credentials(self):
        """从配置加载已保存的账号密码"""
        settings = get_settings_manager().settings
        email = settings.get("iwara_email", "")
        password = settings.get("iwara_password", "")
        if email:
            self.email_input.setText(email)
        if password:
            self.password_input.setText(password)

    def _update_login_status(self):
        """更新登录状态显示"""
        from iwaratownx.core.iwara_search_engine import get_api_client
        client = get_api_client()
        if client.token:
            self.status_label.setText("✅ 已登录")
            self.status_label.setStyleSheet("color: green;")
            self.login_button.setEnabled(False)
            self.logout_button.setEnabled(True)
        else:
            self.status_label.setText("❌ 未登录")
            self.status_label.setStyleSheet("color: red;")
            self.login_button.setEnabled(True)
            self.logout_button.setEnabled(False)

    def _on_login(self):
        """登录按钮处理"""
        email = self.email_input.text().strip()
        password = self.password_input.text().strip()

        if not email or not password:
            QMessageBox.warning(self, "提示", "请输入邮箱和密码")
            return

        logger.info("尝试登录Iwara...")
        try:
            client = ApiClient(email, password)
            r = client.login()
            if client.token:
                # 保存配置
                settings = get_settings_manager().settings
                settings["iwara_email"] = email
                settings["iwara_password"] = password
                get_settings_manager().save()

                # 更新全局ApiClient
                from iwaratownx.core.iwara_search_engine import _api_client
                import iwaratownx.core.iwara_search_engine as iwara_module
                iwara_module._api_client = client

                QMessageBox.information(self, "成功", "Iwara 登录成功！")
                self._update_login_status()
                logger.info("Iwara 登录成功，配置已保存")
            else:
                error_msg = r.json().get("message", "未知错误")
                QMessageBox.warning(self, "登录失败", f"登录失败: {error_msg}")
                logger.warning(f"Iwara 登录失败: {error_msg}")
        except Exception as e:
            QMessageBox.warning(self, "错误", f"登录时发生错误: {e}")
            logger.error(f"Iwara 登录异常: {e}")

    def _on_logout(self):
        """退登按钮处理：清除配置中的账号密码"""
        reply = QMessageBox.question(
            self,
            "确认退登",
            "确定要退出登录吗？这将清除已保存的账号信息。\n（需要重启工具后生效）",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            settings = get_settings_manager().settings
            settings["iwara_email"] = ""
            settings["iwara_password"] = ""
            get_settings_manager().save()

            # 清除全局ApiClient
            import iwaratownx.core.iwara_search_engine as iwara_module
            iwara_module._api_client = None

            self.email_input.clear()
            self.password_input.clear()
            self._update_login_status()
            QMessageBox.information(self, "成功", "已退登，账号信息已清除\n请重启工具使设置生效")
            logger.info("Iwara 已退登，配置已清除")
