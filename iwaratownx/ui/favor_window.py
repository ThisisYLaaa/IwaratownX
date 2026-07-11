"""收藏夹窗口模块
管理Hanime1作者收藏列表，支持批量搜索未下载视频。
"""

import json
import os
import threading

from PyQt5.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QLabel,
    QMessageBox,
)
from PyQt5.QtCore import pyqtSignal

from iwaratownx.config.settings import FAVOR_COUNT_CACHE
from iwaratownx.core import get_settings_manager, get_search_engine
from iwaratownx.utils import get_logger

logger = get_logger("FavorWindow")


class FavorWindow(QMainWindow):
    """收藏夹窗口
    
    功能：
    - 展示收藏作者及其未下载视频数量
    - 双击作者名可快速搜索该作者
    - 批量搜索所有收藏作者的未下载视频数
    - 编辑收藏作者列表
    """

    _sig_counts_updated = pyqtSignal(dict)
    _sig_author_counts = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("收藏夹")
        self.setGeometry(200, 200, 700, 700)

        self._main_window = parent

        # 初始化收藏数据
        self.favor_data = get_settings_manager().settings.get(
            "favor", {"hanime1": []}
        )
        if "hanime1" not in self.favor_data:
            self.favor_data["hanime1"] = []

        # 加载缓存的未下载数量
        self.favor_counts: dict[str, int] = self._load_favor_counts()

        self._create_widgets()

        # 连接信号
        self._sig_counts_updated.connect(self._on_counts_updated)

    def _load_favor_counts(self) -> dict[str, int]:
        """从缓存文件加载未下载数量"""
        try:
            if os.path.exists(FAVOR_COUNT_CACHE):
                with open(FAVOR_COUNT_CACHE, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def _save_favor_counts(self) -> None:
        """保存未下载数量到缓存文件"""
        try:
            with open(FAVOR_COUNT_CACHE, "w", encoding="utf-8") as f:
                json.dump(self.favor_counts, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存收藏夹数量缓存失败: {e}")

    def _create_widgets(self):
        """创建界面组件"""
        # 工具栏
        toolbar = QWidget()
        toolbar_layout = QHBoxLayout(toolbar)

        edit_button = QPushButton("编辑")
        edit_button.clicked.connect(self._on_edit_favor)
        toolbar_layout.addWidget(edit_button)

        self.batch_search_button = QPushButton("批量搜索未下载")
        self.batch_search_button.clicked.connect(
            self._on_batch_search_undownloaded
        )
        toolbar_layout.addWidget(self.batch_search_button)

        toolbar_layout.addStretch()

        # 主布局
        central_widget = QWidget()
        main_layout = QVBoxLayout(central_widget)
        main_layout.addWidget(toolbar)

        # 状态标签
        self.status_label = QLabel("")
        main_layout.addWidget(self.status_label)

        # 作者列表（两列：作者名 + 未下载数量）
        self.tree_widget = QTreeWidget()
        self.tree_widget.setColumnCount(2)
        self.tree_widget.setHeaderLabels(["作者", "未下载数量"])
        self.tree_widget.setColumnWidth(0, 500)
        self.tree_widget.setColumnWidth(1, 100)

        self._populate_tree()

        # 双击作者名 → 搜索该作者
        self.tree_widget.itemDoubleClicked.connect(self._on_author_selected)

        main_layout.addWidget(self.tree_widget)
        self.setCentralWidget(central_widget)

    def _populate_tree(self):
        """根据当前数据填充作者列表"""
        self.tree_widget.clear()
        for author in self.favor_data.get("hanime1", []):
            count = str(self.favor_counts.get(author, ""))
            item = QTreeWidgetItem([author, count])
            self.tree_widget.addTopLevelItem(item)

    def _on_author_selected(self, item, column):
        """双击作者名时的处理：填充搜索框并搜索"""
        author = item.text(0)
        if self._main_window:
            self._main_window.entry_search.clear()
            self._main_window.entry_search.setText(author)
            self._main_window.start_search()
        self.close()

    def _on_edit_favor(self):
        """打开编辑收藏夹窗口"""
        from iwaratownx.ui.edit_favor_window import EditFavorWindow

        edit_window = EditFavorWindow(self, self.favor_data)
        edit_window.show()

    def update_favor(self, new_favor_data: dict):
        """更新收藏数据（由编辑窗口回调）"""
        self.favor_data = new_favor_data
        settings = get_settings_manager().settings
        settings["favor"] = self.favor_data
        get_settings_manager().save()

        # 清理不存在的作者缓存
        current_authors = set(self.favor_data.get("hanime1", []))
        self.favor_counts = {
            k: v
            for k, v in self.favor_counts.items()
            if k in current_authors
        }
        self._save_favor_counts()
        self._populate_tree()

    def _on_batch_search_undownloaded(self):
        """批量搜索所有收藏作者的未下载视频数量"""
        authors = self.favor_data.get("hanime1", [])
        if not authors:
            QMessageBox.information(self, "提示", "收藏夹中没有作者")
            return

        self.batch_search_button.setEnabled(False)
        self.status_label.setText("正在搜索...")

        def _run_search():
            new_counts: dict[str, int] = {}
            use_strict = (
                self._main_window.checkbox_strict.isChecked()
                if self._main_window
                else True
            )
            total = len(authors)

            for idx, author in enumerate(authors, 1):
                keyword = f"[{author}]" if use_strict else author
                try:
                    video_list = get_search_engine().search_video(keyword)
                    undownloaded = 0
                    for video in video_list:
                        video_path = os.path.join(
                            video.download_path, video.stitle
                        )
                        if not os.path.exists(video_path):
                            undownloaded += 1
                    new_counts[author] = undownloaded
                except Exception as e:
                    logger.error(f"搜索作者 {author} 时出错: {e}")
                    new_counts[author] = -1

                logger.info(
                    f"[{idx}/{total}] {author}: {new_counts.get(author, '?')}"
                )

            self._sig_counts_updated.emit(new_counts)

        threading.Thread(target=_run_search, daemon=True).start()

    def _on_counts_updated(self, new_counts: dict[str, int]):
        """计数更新后的UI刷新（主线程回调）"""
        self.favor_counts.update(new_counts)
        self._save_favor_counts()
        self._populate_tree()
        self.batch_search_button.setEnabled(True)

        total_undownloaded = sum(
            v for v in self.favor_counts.values() if v > 0
        )
        self.status_label.setText(
            f"搜索完成，共 {total_undownloaded} 个未下载视频"
        )

    def on_author_counts_from_main(self, counts: dict[str, int]):
        """主窗口搜索完成后，刷新对应作者的未下载数量"""
        favor_authors = set(self.favor_data.get("hanime1", []))
        updated = False
        for author, count in counts.items():
            if author in favor_authors:
                self.favor_counts[author] = count
                updated = True

        if updated:
            self._save_favor_counts()
            self._populate_tree()
