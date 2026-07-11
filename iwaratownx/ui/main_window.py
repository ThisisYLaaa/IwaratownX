"""主窗口模块
应用的核心界面，包含搜索、下载、收藏夹等功能。
"""

import os
import sys
import queue
import threading
import subprocess
import webbrowser
from typing import List, Optional

from PyQt5.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLineEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QCheckBox,
    QProgressBar,
    QMessageBox,
)
from PyQt5.QtCore import Qt, pyqtSignal

from iwaratownx.config.settings import BILI_URL, EDGE_FILE, MAX_THREAD
from iwaratownx.core import (
    get_search_engine,
    get_download_engine,
    get_settings_manager,
)
from iwaratownx.models.video import VideoHanime1
from iwaratownx.utils import get_logger

logger = get_logger("MainWindow")


class MainWindow(QMainWindow):
    """主窗口
    
    提供完整的视频搜索和下载管理界面：
    - 工具栏：设置、收藏夹、外部链接
    - 搜索区域：关键词输入、严格搜索选项
    - 视频列表：展示搜索结果，支持多选下载
    - 进度条：显示下载进度
    """

    # 跨线程信号（用于安全地更新GUI）
    _sig_update_tree = pyqtSignal()
    _sig_download_finished = pyqtSignal(bool, str)
    _sig_author_counts = pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("IwaratownX")
        self.setGeometry(100, 100, 1200, 600)

        # 加载QSS样式表
        self._load_stylesheet()

        # 初始化数据
        self.video_list: List[VideoHanime1] = []
        self.download_queue: queue.Queue = queue.Queue()
        self.max_threads: int = get_settings_manager().settings.get(
            "max_threads", MAX_THREAD
        )
        self.active_workers: int = 0

        # 创建UI组件
        self._create_toolbar()
        self._create_search_area()
        self._create_video_list()
        self._create_progress_bar()
        self._setup_layout()

        # 连接跨线程信号 → 主线程GUI更新
        self._sig_update_tree.connect(self._on_update_tree)
        self._sig_download_finished.connect(self._on_download_finished)
        self._sig_author_counts.connect(self._on_author_counts_updated)

        # 初始化下载工作线程池
        self._init_download_workers()

    # ================================================================
    # 样式加载
    # ================================================================
    def _load_stylesheet(self):
        """加载QSS样式表"""
        style_file = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "resources",
            "styles",
            "light.qss",
        )
        if os.path.exists(style_file):
            with open(style_file, "r", encoding="utf-8") as f:
                self.setStyleSheet(f.read())

    # ================================================================
    # UI创建
    # ================================================================
    def _create_toolbar(self):
        """创建工具栏"""
        self.toolbar = QWidget()
        toolbar_layout = QHBoxLayout(self.toolbar)

        # 设置按钮
        self._button_settings = QPushButton("设置")
        self._button_settings.clicked.connect(self._on_open_settings)
        toolbar_layout.addWidget(self._button_settings)

        # 收藏夹按钮
        self._button_favor = QPushButton("收藏夹")
        self._button_favor.clicked.connect(self._on_open_favor)
        toolbar_layout.addWidget(self._button_favor)

        # 作者Bilibili按钮
        self._button_bilibili = QPushButton("打开作者Bilibili")
        self._button_bilibili.clicked.connect(self._on_open_bilibili)
        toolbar_layout.addWidget(self._button_bilibili)

        # 作者页面按钮
        self._button_author_page = QPushButton("打开作者页面")
        self._button_author_page.clicked.connect(self._on_open_author_page)
        toolbar_layout.addWidget(self._button_author_page)

        # 本地文件夹按钮
        self._button_local_folder = QPushButton("打开本地文件夹")
        self._button_local_folder.clicked.connect(
            self._on_open_local_folder
        )
        toolbar_layout.addWidget(self._button_local_folder)

    def _create_search_area(self):
        """创建搜索区域"""
        self.search_widget = QWidget()
        search_layout = QHBoxLayout(self.search_widget)

        self.entry_search = QLineEdit()
        self.entry_search.setFixedWidth(300)
        search_layout.addWidget(self.entry_search)

        self._button_search = QPushButton("搜索")
        self._button_search.clicked.connect(self._on_start_search)
        search_layout.addWidget(self._button_search)

        self.checkbox_strict = QCheckBox("严格搜索")
        self.checkbox_strict.setChecked(True)
        search_layout.addWidget(self.checkbox_strict)

        self._button_download = QPushButton("下载")
        self._button_download.clicked.connect(self._on_start_download)
        search_layout.addWidget(self._button_download)

    def _create_video_list(self):
        """创建视频列表控件"""
        self.tree_widget = QTreeWidget()
        self.tree_widget.setColumnCount(6)
        self.tree_widget.setHeaderLabels(
            ["日期", "标题", "作者", "状态", "时长", "操作"]
        )
        self.tree_widget.setColumnWidth(0, 120)
        self.tree_widget.setColumnWidth(1, 400)
        self.tree_widget.setColumnWidth(2, 120)
        self.tree_widget.setColumnWidth(3, 80)
        self.tree_widget.setColumnWidth(4, 80)
        self.tree_widget.setColumnWidth(5, 100)

        # 双击事件：打开视频页面
        self.tree_widget.itemDoubleClicked.connect(
            self._on_item_double_clicked
        )
        # 多选模式
        self.tree_widget.setSelectionMode(QTreeWidget.ExtendedSelection)

    def _create_progress_bar(self):
        """创建进度条"""
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)

    def _setup_layout(self):
        """设置主布局"""
        central_widget = QWidget()
        main_layout = QVBoxLayout(central_widget)

        main_layout.addWidget(self.toolbar)
        main_layout.addWidget(self.search_widget)
        main_layout.addWidget(self.tree_widget)
        main_layout.addWidget(self.progress_bar)

        self.setCentralWidget(central_widget)

    # ================================================================
    # 下载工作线程
    # ================================================================
    def _init_download_workers(self):
        """初始化下载工作线程池"""
        for _ in range(self.max_threads):
            worker = threading.Thread(
                target=self._download_worker, daemon=True
            )
            worker.start()

    def _download_worker(self):
        """下载工作线程的主循环
        
        从下载队列中取出任务并执行下载，完成后通知主线程更新UI。
        """
        while True:
            video: VideoHanime1 = self.download_queue.get()
            if video is None:
                break

            self.active_workers += 1
            logger.info(
                f"开始下载: {video.title} (活跃线程: {self.active_workers})"
            )

            success: bool = get_download_engine().download(video)

            self.active_workers -= 1
            logger.info(
                f"下载完成: {video.title} (活跃线程: {self.active_workers})"
            )

            # 通知主线程更新GUI
            self._sig_download_finished.emit(success, video.title)
            self.download_queue.task_done()

    # ================================================================
    # 事件处理 - 搜索
    # ================================================================
    def _on_start_search(self):
        """开始搜索"""
        keyword = self.entry_search.text().strip()
        if not keyword:
            QMessageBox.warning(self, "提示", "请输入搜索关键词")
            return

        if self.checkbox_strict.isChecked():
            keyword = f"[{keyword}]"

        logger.info(f"开始搜索: {keyword}")
        self.tree_widget.clear()

        def _search_thread():
            try:
                self.video_list = get_search_engine().search_video(keyword)
            except Exception as e:
                logger.error(f"搜索时发生错误: {e}")
            finally:
                self._sig_update_tree.emit()

        threading.Thread(target=_search_thread, daemon=True).start()

    def _on_update_tree(self):
        """更新视频列表显示（主线程安全）"""
        self.tree_widget.clear()

        for video in self.video_list:
            # 检测下载状态
            video_path = os.path.join(video.download_path, video.stitle)
            status = "已下载" if os.path.exists(video_path) else "未下载"

            item = QTreeWidgetItem(
                [
                    video.date or "未知",
                    video.title,
                    video.author,
                    status,
                    str(video.duration) if video.duration else "未知",
                    "打开页面",
                ]
            )
            # 存储视频对象到UserRole，供双击事件使用
            item.setData(0, Qt.ItemDataRole.UserRole, video)
            self.tree_widget.addTopLevelItem(item)

        logger.info(f"共找到 {len(self.video_list)} 个视频")

        # 统计收藏作者的未下载数量
        self._update_favor_counts()

    def _update_favor_counts(self):
        """更新收藏作者在当前搜索结果中的未下载数量"""
        favor_data = get_settings_manager().settings.get("favor", {})
        favor_authors = set(favor_data.get("hanime1", []))
        if not favor_authors:
            return

        counts: dict[str, int] = {}
        for video in self.video_list:
            if video.author not in favor_authors:
                continue
            video_path = os.path.join(video.download_path, video.stitle)
            if not os.path.exists(video_path):
                counts[video.author] = counts.get(video.author, 0) + 1

        if counts:
            self._sig_author_counts.emit(counts)

    # ================================================================
    # 事件处理 - 下载
    # ================================================================
    def _on_start_download(self):
        """开始下载选中的视频"""
        selected_items = self.tree_widget.selectedItems()
        if not selected_items:
            QMessageBox.warning(self, "提示", "请选择要下载的视频")
            return

        selected_indices = [
            self.tree_widget.indexOfTopLevelItem(item)
            for item in selected_items
        ]
        selected_videos = [self.video_list[i] for i in selected_indices]

        self.progress_bar.setRange(0, len(selected_videos))
        self.progress_bar.setValue(0)

        for video in selected_videos:
            self.download_queue.put(video)

        logger.info(f"已将 {len(selected_videos)} 个视频加入下载队列")

    def _on_download_finished(self, success: bool, title: str):
        """下载完成回调（主线程安全）"""
        if success:
            logger.info(f"下载成功: {title}")
        else:
            logger.error(f"下载失败: {title}")

        # 更新进度条
        current_value = self.progress_bar.value()
        self.progress_bar.setValue(current_value + 1)

        # 刷新视频列表
        self._on_update_tree()

    # ================================================================
    # 事件处理 - 工具栏按钮
    # ================================================================
    def _on_open_settings(self):
        """打开设置窗口"""
        from iwaratownx.ui.settings_window import SettingsWindow

        settings_window = SettingsWindow(self)
        settings_window.show()

    def _on_open_favor(self):
        """打开收藏夹窗口"""
        from iwaratownx.ui.favor_window import FavorWindow

        favor_window = FavorWindow(self)
        # 连接主窗口的搜索计数信号
        self._sig_author_counts.connect(
            favor_window.on_author_counts_from_main
        )
        favor_window.show()

    def _on_open_bilibili(self):
        """在默认浏览器中打开作者Bilibili主页"""
        logger.info(f"打开作者Bilibili页面: {BILI_URL}")
        webbrowser.open(BILI_URL)

    def _on_open_author_page(self):
        """在Edge隐私模式中打开第一个视频的作者页面"""
        if not self.video_list:
            QMessageBox.warning(self, "提示", "请先搜索视频")
            return

        first_video = self.video_list[0]
        if first_video.parent_url:
            logger.info(f"使用Edge InPrivate模式打开作者页面: {first_video.parent_url}")
            try:
                subprocess.Popen([EDGE_FILE, "--inprivate", first_video.parent_url])
            except Exception as e:
                logger.error(f"打开Edge失败: {e}")
                QMessageBox.warning(self, "错误", f"打开Edge失败: {e}")
        else:
            QMessageBox.warning(self, "提示", "无法获取作者页面链接")

    def _on_open_local_folder(self):
        """在文件管理器中打开下载文件夹"""
        if not self.video_list:
            QMessageBox.warning(self, "提示", "请先搜索视频")
            return

        first_video = self.video_list[0]
        if first_video.download_path and os.path.exists(
            first_video.download_path
        ):
            logger.info(f"打开本地文件夹: {first_video.download_path}")
            os.startfile(first_video.download_path)
        else:
            QMessageBox.warning(self, "提示", "本地文件夹不存在")

    # ================================================================
    # 事件处理 - 视频列表交互
    # ================================================================
    def _on_item_double_clicked(self, item, column):
        """双击视频列表项：在Edge隐私模式中打开视频页面"""
        if column == 5:  # "操作"列
            video: Optional[VideoHanime1] = item.data(
                0, Qt.ItemDataRole.UserRole
            )
            if video:
                logger.info(
                    f"使用Edge InPrivate模式打开视频页面: {video.direct_url}"
                )
                try:
                    subprocess.Popen(
                        [EDGE_FILE, "--inprivate", video.direct_url]
                    )
                except Exception as e:
                    logger.error(f"打开Edge失败: {e}")
                    QMessageBox.warning(self, "错误", f"打开Edge失败: {e}")

    def _on_author_counts_updated(self, counts: dict[str, int]):
        """收藏夹作者计数更新信号处理"""
        pass  # 信号由FavorWindow消费

    # ================================================================
    # 公共方法
    # ================================================================
    def start_search(self):
        """外部可调用的搜索方法（供收藏夹窗口使用）"""
        self._on_start_search()

    def open_video_page(self, url: str):
        """在Edge隐私模式中打开指定URL
        
        :param url: 要打开的URL
        """
        logger.info(f"使用Edge InPrivate模式打开: {url}")
        try:
            subprocess.Popen([EDGE_FILE, "--inprivate", url])
        except Exception as e:
            logger.error(f"打开Edge失败: {e}")
            QMessageBox.warning(self, "错误", f"打开Edge失败: {e}")


# ================================================================
# 应用入口函数
# ================================================================
def main():
    """启动GUI应用"""
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
