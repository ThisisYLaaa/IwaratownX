import sys
import os

# 添加项目根目录到Python路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import threading
import queue
import subprocess
import json
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QPushButton, QLineEdit, QTreeWidget, QTreeWidgetItem, QTextEdit, QCheckBox,
    QProgressBar, QLabel, QFileDialog, QMessageBox
)
from PyQt5.QtCore import Qt, pyqtSignal

from EM import get_ES, get_ED, get_MS
from util.Iclass import Video_Hanime1
from util.initial_settings import *
from util import get_logger
logger = get_logger("GUI")

class MainWindow(QMainWindow):
    """主窗口"""

    _sig_update_tree = pyqtSignal()
    _sig_download_finished = pyqtSignal(bool, str)
    _sig_author_counts = pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("IwaratownX")
        self.setGeometry(100, 100, 1200, 600)
        
        # 加载样式
        self.load_stylesheet()
        
        # 初始化数据
        self.video_list: list[Video_Hanime1] = []
        self.download_queue: queue.Queue = queue.Queue()
        self.max_threads: int = get_MS().settings.get("max_threads", MAX_THREAD)
        
        # 创建UI
        self.create_widgets()
        self.setup_layout()

        # 连接跨线程信号 → 主线程 GUI 更新
        self._sig_update_tree.connect(self.update_tree)
        self._sig_download_finished.connect(self.on_download_finished)
        
        # 初始化下载线程
        self.init_download_workers()
    
    def load_stylesheet(self):
        """加载样式表"""
        style_file: str = os.path.join("QTWin11", "light.qss")
        if os.path.exists(style_file):
            with open(style_file, "r", encoding="utf-8") as f:
                self.setStyleSheet(f.read())
    
    def create_widgets(self):
        """创建组件"""
        # 工具栏
        self.toolbar = QWidget()
        self.toolbar_layout = QHBoxLayout(self.toolbar)
        
        # 设置按钮
        self.btn_settings = QPushButton("设置")
        self.btn_settings.clicked.connect(self.open_settings)
        self.toolbar_layout.addWidget(self.btn_settings)
        
        # 收藏夹按钮
        self.btn_favor = QPushButton("收藏夹")
        self.btn_favor.clicked.connect(self.open_favor)
        self.toolbar_layout.addWidget(self.btn_favor)
        
        # 打开作者Bilibili按钮
        self.btn_open_bilibili = QPushButton("打开作者Bilibili")
        self.btn_open_bilibili.clicked.connect(self.open_author_bilibili)
        self.toolbar_layout.addWidget(self.btn_open_bilibili)
        
        # 打开作者页面按钮
        self.btn_open_author_page = QPushButton("打开作者页面")
        self.btn_open_author_page.clicked.connect(self.open_author_page)
        self.toolbar_layout.addWidget(self.btn_open_author_page)
        
        # 打开本地文件夹按钮
        self.btn_open_local_folder = QPushButton("打开本地文件夹")
        self.btn_open_local_folder.clicked.connect(self.open_local_folder)
        self.toolbar_layout.addWidget(self.btn_open_local_folder)
        
        # 搜索区域
        self.search_widget = QWidget()
        self.search_layout = QHBoxLayout(self.search_widget)
        
        self.entry_search = QLineEdit()
        self.entry_search.setFixedWidth(300)
        self.search_layout.addWidget(self.entry_search)
        
        self.btn_search = QPushButton("搜索")
        self.btn_search.clicked.connect(self.start_search)
        self.search_layout.addWidget(self.btn_search)
        self.checkbox_strict = QCheckBox("严格搜索")
        self.checkbox_strict.setChecked(True)
        self.search_layout.addWidget(self.checkbox_strict)
        
        # 下载按钮
        self.btn_download = QPushButton("下载")
        self.btn_download.clicked.connect(self.start_download)
        self.search_layout.addWidget(self.btn_download)
        
        # 视频列表
        self.tree_widget = QTreeWidget()
        self.tree_widget.setColumnCount(6)
        self.tree_widget.setHeaderLabels(["日期", "标题", "作者", "状态", "时长", "操作"])
        self.tree_widget.setColumnWidth(0, 120)
        self.tree_widget.setColumnWidth(1, 400)
        self.tree_widget.setColumnWidth(2, 120)
        self.tree_widget.setColumnWidth(3, 80)
        self.tree_widget.setColumnWidth(4, 80)
        self.tree_widget.setColumnWidth(5, 100)
        
        # 绑定双击事件
        self.tree_widget.itemDoubleClicked.connect(self.on_item_double_clicked)
        # 设置为多选模式
        self.tree_widget.setSelectionMode(QTreeWidget.ExtendedSelection)
        
        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
    
    def setup_layout(self):
        """设置布局"""
        central_widget = QWidget()
        main_layout = QVBoxLayout(central_widget)
        
        main_layout.addWidget(self.toolbar)
        main_layout.addWidget(self.search_widget)
        main_layout.addWidget(self.tree_widget)
        main_layout.addWidget(self.progress_bar)
        
        self.setCentralWidget(central_widget)
    
    def init_download_workers(self):
        """初始化下载工作线程"""
        # 初始化下载队列和线程池
        self.active_workers: int = 0
        self.download_queue = queue.Queue()
        # 启动线程池
        for _ in range(self.max_threads):
            worker_thread = threading.Thread(target=self.download_worker, daemon=True)
            worker_thread.start()
    
    def open_settings(self, checked: bool = False):
        """打开设置窗口"""
        settings_window = SettingsWindow(self)
        settings_window.show()
    
    def start_search(self, checked: bool = False):
        """开始搜索"""
        keyword: str = self.entry_search.text().strip()
        if not keyword:
            QMessageBox.warning(self, "提示", "请输入搜索关键词")
            return
        
        if self.checkbox_strict.isChecked(): keyword = f"[{keyword}]"
        
        logger.info(f"开始搜索: {keyword}")
        self.tree_widget.clear()
        
        # 在后台线程中执行搜索
        def search_thread():
            try:
                self.video_list = get_ES().search_video(keyword)
                self._sig_update_tree.emit()
            except Exception as e:
                logger.error(f"搜索时发生错误: {e}")
                self._sig_update_tree.emit()
        
        threading.Thread(target=search_thread, daemon=True).start()
    
    def update_tree(self):
        """更新视频列表"""
        self.tree_widget.clear()
        
        video: Video_Hanime1
        for video in self.video_list:
            # 检查视频是否已下载
            video_path: str = os.path.join(video.download_path, f"{video.stitle}")
            status: str = "已下载" if os.path.exists(video_path) else "未下载"
            
            # 创建树节点
            item = QTreeWidgetItem([  # pyright: ignore[reportCallIssue, reportArgumentType]
                video.date or "未知",
                video.title,
                video.author,
                status,
                video.duration or "未知",
                "打开页面"
            ])
            # 存储视频对象到item中，以便双击时使用
            item.setData(0, Qt.ItemDataRole.UserRole, video)
            self.tree_widget.addTopLevelItem(item)
        
        logger.info(f"共找到 {len(self.video_list)} 个视频")

        favor_data: dict = get_MS().settings.get("favor", {})
        favor_authors: set = set(favor_data.get("hanime1", []))
        if not favor_authors:
            return

        counts: dict[str, int] = {}
        for video in self.video_list:
            if video.author not in favor_authors:
                continue
            video_path: str = os.path.join(video.download_path, video.stitle)
            if not os.path.exists(video_path):
                counts[video.author] = counts.get(video.author, 0) + 1

        if counts:
            self._sig_author_counts.emit(counts)
    
    def download_worker(self):
        """下载工作线程函数"""
        while True:
            # 从队列中获取任务
            video: Video_Hanime1 = self.download_queue.get()
            if video is None: break
            
            self.active_workers += 1
            logger.info(f"开始下载: {video.title} (活跃线程: {self.active_workers})")
            
            # 执行下载
            success: bool = get_ED().download(video)
            
            self.active_workers -= 1
            logger.info(f"下载完成: {video.title} (活跃线程: {self.active_workers})")
            
            # 通知主线程更新 GUI
            self._sig_download_finished.emit(success, video.title)
            
            # 标记任务完成
            self.download_queue.task_done()
    
    def start_download(self, checked: bool = False):
        """开始下载"""
        selected_items = self.tree_widget.selectedItems()
        if not selected_items:
            QMessageBox.warning(self, "提示", "请选择要下载的视频")
            return
        
        selected_indices: list[int] = [self.tree_widget.indexOfTopLevelItem(item) for item in selected_items]
        selected_videos: list[Video_Hanime1] = [self.video_list[i] for i in selected_indices]
        
        self.progress_bar.setRange(0, len(selected_videos))
        self.progress_bar.setValue(0)
        
        # 将视频添加到下载队列
        for video in selected_videos: self.download_queue.put(video)
        
        logger.info(f"已将 {len(selected_videos)} 个视频添加到下载队列")
    
    def on_download_finished(self, success, title):
        """下载完成回调"""
        if success: logger.info(f"下载成功: {title}")
        else: logger.error(f"下载失败: {title}")
        
        # 更新进度条
        current_value: int = self.progress_bar.value()
        self.progress_bar.setValue(current_value + 1)
        
        # 更新视频列表
        self.update_tree()
    
    def on_item_double_clicked(self, item, column, checked: bool = False):
        """处理双击事件"""
        if column == 5:  # 双击操作列
            video: Video_Hanime1 = item.data(0, Qt.ItemDataRole.UserRole)
            if video:
                self.open_video_page(video.direct_url)
    
    def open_video_page(self, url):
        """打开视频页面"""
        from util.initial_settings import EDGE_FILE
        logger.info(f"使用Edge InPrivate模式打开视频页面: {url}")
        try:
            subprocess.Popen([EDGE_FILE, "--inprivate", url])
        except Exception as e:
            logger.error(f"打开Edge失败: {e}")
            QMessageBox.warning(self, "错误", f"打开Edge失败: {e}")
    
    def open_author_bilibili(self, checked: bool = False):
        """打开作者Bilibili页面"""
        # 直接使用initial_settings.py中定义的BILIURL
        import webbrowser
        from util.initial_settings import BILIURL
        logger.info(f"打开作者Bilibili页面: {BILIURL}")
        webbrowser.open(BILIURL)
    
    def open_author_page(self, checked: bool = False):
        """打开作者页面"""
        if not self.video_list:
            QMessageBox.warning(self, "提示", "请先搜索视频")
            return
        
        # 使用第一个视频的parent_url
        first_video: Video_Hanime1 = self.video_list[0]
        if hasattr(first_video, 'parent_url') and first_video.parent_url:
            from util.initial_settings import EDGE_FILE
            url: str = first_video.parent_url
            logger.info(f"使用Edge InPrivate模式打开作者页面: {url}")
            try:
                subprocess.Popen([EDGE_FILE, "--inprivate", url])
            except Exception as e:
                logger.error(f"打开Edge失败: {e}")
                QMessageBox.warning(self, "错误", f"打开Edge失败: {e}")
        else:
            QMessageBox.warning(self, "提示", "无法获取作者页面链接")
    
    def open_local_folder(self, checked: bool = False):
        """打开本地文件夹"""
        if not self.video_list:
            QMessageBox.warning(self, "提示", "请先搜索视频")
            return
        
        # 使用第一个视频的download_path
        first_video: Video_Hanime1 = self.video_list[0]
        if hasattr(first_video, 'download_path') and first_video.download_path:
            logger.info(f"打开本地文件夹: {first_video.download_path}")
            if os.path.exists(first_video.download_path):
                os.startfile(first_video.download_path)
            else:
                QMessageBox.warning(self, "提示", "本地文件夹不存在")
        else:
            QMessageBox.warning(self, "提示", "无法获取本地文件夹路径")
    
    def open_favor(self, checked: bool = False):
        """打开收藏夹窗口"""
        favor_window = FavorWindow(self)
        self._sig_author_counts.connect(favor_window._on_author_counts_from_main)
        favor_window.show()

class SettingsWindow(QMainWindow):
    """设置窗口"""
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("设置")
        self.setGeometry(200, 200, 800, 400)
        
        central_widget = QWidget()
        main_layout = QVBoxLayout(central_widget)
        
        # 主机名设置
        hostname_layout = QHBoxLayout()
        hostname_label = QLabel("主机名:")
        self.hostname_entry = QLineEdit()
        hostname_layout.addWidget(hostname_label)
        hostname_layout.addWidget(self.hostname_entry)
        main_layout.addLayout(hostname_layout)
        
        # 下载路径设置
        download_path_layout = QHBoxLayout()
        download_path_label = QLabel("下载路径:")
        self.download_path_entry = QLineEdit()
        self.btn_browse = QPushButton("浏览")
        self.btn_browse.clicked.connect(self.browse_directory)
        download_path_layout.addWidget(download_path_label)
        download_path_layout.addWidget(self.download_path_entry)
        download_path_layout.addWidget(self.btn_browse)
        main_layout.addLayout(download_path_layout)
        
        # 最大线程数设置
        max_threads_layout = QHBoxLayout()
        max_threads_label = QLabel("最大线程数:")
        self.max_threads_entry = QLineEdit()
        max_threads_layout.addWidget(max_threads_label)
        max_threads_layout.addWidget(self.max_threads_entry)
        main_layout.addLayout(max_threads_layout)
        
        # 保存按钮
        self.btn_save = QPushButton("保存")
        self.btn_save.clicked.connect(self.save_settings)
        main_layout.addWidget(self.btn_save)
        
        self.setCentralWidget(central_widget)
        self.load_settings()
    
    def load_settings(self):
        """加载设置"""
        settings: dict = get_MS().settings
        self.hostname_entry.setText(settings.get("hostname", HOSTNAME))
        self.download_path_entry.setText(settings.get("download_path", DOWNLOAD_PATH))
        self.max_threads_entry.setText(str(settings.get("max_threads", MAX_THREAD)))
    
    def browse_directory(self, checked: bool = False):
        """浏览目录"""
        directory: str = QFileDialog.getExistingDirectory(self, "选择下载路径")
        if directory:
            self.download_path_entry.setText(directory)
    
    def save_settings(self, checked: bool = False):
        """保存设置"""
        settings: dict = get_MS().settings
        settings["hostname"] = self.hostname_entry.text().strip()
        settings["download_path"] = self.download_path_entry.text().strip()
        
        try:
            max_threads: int = int(self.max_threads_entry.text())
            if 1 <= max_threads <= 32:
                settings["max_threads"] = max_threads
            else:
                QMessageBox.warning(self, "提示", "线程数必须在 1-32 之间")
                return
        except ValueError:
            QMessageBox.warning(self, "提示", "请输入有效的线程数")
            return
        
        get_MS().save()
        self.close()

class FavorWindow(QMainWindow):
    """收藏夹窗口"""

    _sig_update_counts = pyqtSignal(dict)
    _sig_author_counts = pyqtSignal(dict)

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("收藏夹")
        self.setGeometry(200, 200, 700, 700)

        self.parent_: MainWindow = parent

        # 初始化收藏数据
        self.favor_data = get_MS().settings.get("favor", {"hanime1": []})
        if "hanime1" not in self.favor_data:
            self.favor_data["hanime1"] = []

        # 加载缓存的未下载数量
        self.favor_counts: dict[str, int] = self._load_favor_counts()

        self.create_widgets()

        # 连接信号
        self._sig_update_counts.connect(self._on_counts_updated)

    def _load_favor_counts(self) -> dict[str, int]:
        """从缓存文件读取未下载数量"""
        try:
            if os.path.exists(FAVOR_COUNT_CACHE):
                with open(FAVOR_COUNT_CACHE, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def _save_favor_counts(self):
        """保存未下载数量到缓存文件"""
        try:
            with open(FAVOR_COUNT_CACHE, "w", encoding="utf-8") as f:
                json.dump(self.favor_counts, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存收藏夹数量缓存失败: {e}")

    def create_widgets(self):
        """创建组件"""
        # 工具栏
        toolbar = QWidget()
        toolbar_layout = QHBoxLayout(toolbar)

        # 编辑按钮
        btn_edit = QPushButton("编辑")
        btn_edit.clicked.connect(self.edit_favor)
        toolbar_layout.addWidget(btn_edit)

        # 批量搜索按钮
        self.btn_batch_search = QPushButton("批量搜索未下载")
        self.btn_batch_search.clicked.connect(self.batch_search_undownloaded)
        toolbar_layout.addWidget(self.btn_batch_search)

        toolbar_layout.addStretch()

        # 收藏列表
        central_widget = QWidget()
        main_layout = QVBoxLayout(central_widget)
        main_layout.addWidget(toolbar)

        # 状态标签
        self.label_status = QLabel("")
        main_layout.addWidget(self.label_status)

        # 作者列表（两列：作者 + 未下载数量）
        self.tree_widget = QTreeWidget()
        self.tree_widget.setColumnCount(2)
        self.tree_widget.setHeaderLabels(["作者", "未下载数量"])
        self.tree_widget.setColumnWidth(0, 500)
        self.tree_widget.setColumnWidth(1, 100)

        # 填充数据（含缓存的数量）
        self._populate_tree()

        # 绑定双击事件
        self.tree_widget.itemDoubleClicked.connect(self.on_select)

        main_layout.addWidget(self.tree_widget)
        self.setCentralWidget(central_widget)

    def _populate_tree(self):
        """根据当前数据填充列表"""
        self.tree_widget.clear()
        for author in self.favor_data.get("hanime1", []):
            count: str = str(self.favor_counts.get(author, ""))
            item = QTreeWidgetItem([author, count])
            self.tree_widget.addTopLevelItem(item)

    def on_select(self, item, column, checked: bool = False):
        """处理双击事件"""
        author: str = item.text(0)
        self.close()
        self.parent_.entry_search.clear()
        self.parent_.entry_search.setText(author)
        self.parent_.start_search()

    def edit_favor(self, checked: bool = False):
        """打开编辑收藏夹窗口"""
        edit_window = EditFavorWindow(self, self.favor_data)
        edit_window.show()

    def update_favor(self, new_favor_data: dict):
        """更新收藏数据"""
        self.favor_data: dict = new_favor_data
        settings: dict = get_MS().settings
        settings["favor"] = self.favor_data
        get_MS().save()

        # 清理已不存在作者的缓存
        current_authors = set(self.favor_data.get("hanime1", []))
        self.favor_counts = {k: v for k, v in self.favor_counts.items() if k in current_authors}
        self._save_favor_counts()

        self._populate_tree()

    def batch_search_undownloaded(self, checked: bool = False):
        """批量搜索所有收藏作者的未下载视频数量"""
        authors: list[str] = self.favor_data.get("hanime1", [])
        if not authors:
            QMessageBox.information(self, "提示", "收藏夹中没有作者")
            return

        self.btn_batch_search.setEnabled(False)
        self.label_status.setText("正在搜索...")

        def _run():
            new_counts: dict[str, int] = {}
            strict: bool = self.parent_.checkbox_strict.isChecked()
            total: int = len(authors)
            for idx, author in enumerate(authors, 1):
                keyword: str = f"[{author}]" if strict else author
                try:
                    video_list: list[Video_Hanime1] = get_ES().search_video(keyword)
                    undownloaded: int = 0
                    for video in video_list:
                        video_path: str = os.path.join(video.download_path, video.stitle)
                        if not os.path.exists(video_path):
                            undownloaded += 1
                    new_counts[author] = undownloaded
                except Exception as e:
                    logger.error(f"搜索作者 {author} 时出错: {e}")
                    new_counts[author] = -1
                logger.info(f"[{idx}/{total}] {author}: {new_counts.get(author, '?')}")

            self._sig_update_counts.emit(new_counts)

        threading.Thread(target=_run, daemon=True).start()

    def _on_counts_updated(self, new_counts: dict[str, int]):
        """计数更新回调（主线程）"""
        self.favor_counts.update(new_counts)
        self._save_favor_counts()
        self._populate_tree()
        self.btn_batch_search.setEnabled(True)
        total_undownloaded: int = sum(v for v in self.favor_counts.values() if v > 0)
        self.label_status.setText(f"搜索完成，共 {total_undownloaded} 个未下载视频")

    def _on_author_counts_from_main(self, counts: dict[str, int]):
        """主窗口搜索完成后刷新收藏夹中对应作者的数量"""
        favor_authors: set = set(self.favor_data.get("hanime1", []))
        updated: bool = False
        for author, count in counts.items():
            if author in favor_authors:
                self.favor_counts[author] = count
                updated = True
        if updated:
            self._save_favor_counts()
            self._populate_tree()

class EditFavorWindow(QMainWindow):
    """编辑收藏夹窗口"""
    def __init__(self, parent, favor_data: dict):
        super().__init__(parent)
        self.setWindowTitle("编辑收藏夹")
        self.setGeometry(300, 200, 600, 700)
        
        self.parent_: FavorWindow = parent
        self.favor_data: dict = favor_data.copy()
        self.create_widgets()
    
    def create_widgets(self):
        """创建组件"""
        central_widget = QWidget()
        main_layout = QVBoxLayout(central_widget)
        
        # 提示标签
        label = QLabel("每行一个作者名:")
        main_layout.addWidget(label)
        
        # 文本编辑区域
        self.text_edit = QTextEdit()
        # 填充现有数据
        authors = self.favor_data.get("hanime1", [])
        self.text_edit.setText('\n'.join(authors))
        main_layout.addWidget(self.text_edit)
        
        # 按钮区域
        button_widget = QWidget()
        button_layout = QHBoxLayout(button_widget)
        
        # 保存按钮
        btn_save = QPushButton("保存")
        btn_save.clicked.connect(self.save)
        button_layout.addWidget(btn_save)
        
        # 取消按钮
        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(self.close_window)
        button_layout.addWidget(btn_cancel)
        
        main_layout.addWidget(button_widget)
        self.setCentralWidget(central_widget)
    
    def save(self, checked: bool = False):
        """保存收藏夹"""
        # 收集所有作者
        text = self.text_edit.toPlainText()
        authors: list[str] = []
        for line in text.splitlines():
            author: str = line.strip()
            if author: authors.append(author)
        
        # 去重并排序
        authors = sorted(list(set(authors)))
        
        # 更新收藏数据
        self.favor_data["hanime1"] = authors
        
        # 通知父窗口更新
        self.parent_.update_favor(self.favor_data)
        
        # 关闭窗口
        self.close_window()
    
    def close_window(self, checked: bool = False):
        """关闭窗口"""
        self.close()

def main():
    """主函数"""
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
