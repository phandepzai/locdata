import sys
import os
import math
import pathlib
from datetime import datetime
from typing import List, Tuple

from PySide6.QtCore import (
    Qt,
    QObject,
    QRunnable,
    QThreadPool,
    Signal,
)
from PySide6.QtGui import (
    QPalette,
    QColor,
    QTextCursor,
    QMouseEvent,
    QCursor,
    QGuiApplication,
    QTextOption,
    QFont,
    QTextFormat,
)
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QPlainTextEdit,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QMenu,
    QFileDialog,
    QMessageBox,
    QFrame,
    QSplitter,
    QTextEdit,
    QToolTip,
)

# ====================== MÀU HIGHLIGHT ======================
HIGHLIGHT_CLICK_COLOR = QColor("#EEA30D")   # Cam nhạt – dòng đang click
HIGHLIGHT_MATCH_COLOR = QColor("#3054C9")   # Xanh nhạt – dòng trùng key
SCROLLBAR_WIDTH = 16                                    


class PlaceholderPlainTextEdit(QPlainTextEdit):
    def __init__(self, placeholder: str = "", parent=None):
        super().__init__(parent)
        self._placeholder = placeholder
        self._show_placeholder = True

        self.blockSignals(True)
        self.setPlainText(placeholder)
        self.blockSignals(False)

        self._apply_placeholder_style()
        self.textChanged.connect(self._on_text_changed)

    def _apply_placeholder_style(self):
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Text, QColor("#A0A0A0"))
        self.setPalette(pal)
        f = self.font()
        f.setItalic(True)
        self.setFont(f)

    def _remove_placeholder_style(self):
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Text, self.palette().color(QPalette.ColorRole.WindowText))
        self.setPalette(pal)
        f = self.font()
        f.setItalic(False)
        self.setFont(f)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if self._show_placeholder:
            self.clear()
            self._remove_placeholder_style()
            self._show_placeholder = False

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if not self.toPlainText().strip():
            self._show_placeholder = True
            self.blockSignals(True)
            self.setPlainText(self._placeholder)
            self.blockSignals(False)
            self._apply_placeholder_style()

    def _on_text_changed(self):
        if self._show_placeholder and self.toPlainText().strip():
            self._show_placeholder = False
            self._remove_placeholder_style()

    # ←←← HÀM QUAN TRỌNG: Dùng cho nút XÓA và Làm sạch
    def reset_placeholder(self):
        self.blockSignals(True)
        self.clear()
        self.setPlainText(self._placeholder)
        self.blockSignals(False)
        self._show_placeholder = True
        self._apply_placeholder_style()


class MainForm(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("DATAFILTER – Lọc dữ liệu khác biệt")
        self.resize(800, 600)

        self._create_text_edits()
        self._create_bottom_bar()
        self._create_status_bar()

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(8, 8, 8, 8)   #可选: thêm margin đẹp hơn
        main_layout.setSpacing(6)

        # ←←← QUAN TRỌNG: Cho phép splitter kéo giãn hết chỗ trống
        main_layout.addWidget(self.splitter, stretch=1)   # stretch=1 → chiếm hết không gian còn lại

        main_layout.addSpacing(4)
        main_layout.addLayout(self.status_layout)

        # Thanh dưới cùng và status bar giữ nguyên kích thước
        main_layout.addWidget(self.bottom_bar_frame)      # không có stretch → cố định cao

        self.filterButton.clicked.connect(self._on_filter_clicked)
        self.clearButton.clicked.connect(self._on_clear_clicked)
        self.exportButton.clicked.connect(self._on_export_clicked)
        self.inputBox.textChanged.connect(self._on_input_text_changed)
        self.resultBox.textChanged.connect(self._on_result_text_changed)

        self._create_context_menus()
        self.threadPool = QThreadPool.globalInstance()
        self._update_line_counts()

    # ====================== TẠO GIAO DIỆN ======================
    def _create_text_edits(self):
        font = QFont("Consolas", 11) if sys.platform.startswith("win") else QFont("Monospace", 11)

        class ClickablePlainTextEdit(PlaceholderPlainTextEdit):
            def __init__(self, placeholder, parent=None):
                super().__init__(placeholder, parent)
                self.main_form = parent

            def mousePressEvent(self, event):
                if event.button() == Qt.MouseButton.LeftButton:
                    super().mousePressEvent(event)  # vẫn chọn text bình thường
                    if self.main_form:
                        self.main_form._handle_line_click(self, event)
                    return
                super().mousePressEvent(event)

        self.inputBox = ClickablePlainTextEdit("Paste dữ liệu vào đây...", self)
        self.resultBox = ClickablePlainTextEdit("Kết quả sẽ hiển thị ở đây...", self)

        for box in (self.inputBox, self.resultBox):
            box.setFont(font)
            box.setWordWrapMode(QTextOption.WrapMode.NoWrap)
            box.setStyleSheet(f"padding:4px; QScrollBar::vertical {{width: {SCROLLBAR_WIDTH}px;}}")

        # Label + Frame
        for box, title, frame_attr in [
            (self.inputBox, "<b>Dữ liệu nhập cần lọc</b>", "inputFrame"),
            (self.resultBox, "<b>Kết quả đã lọc</b>", "resultFrame")
        ]:
            lbl = QLabel(title)
            lbl.setStyleSheet("margin:0 0 0 10px; border: none; font-size:10pt; font-weight:bold; font-style:italic;")
            lbl.setFixedHeight(26)

            frame = QFrame()
            frame.setFrameShape(QFrame.Shape.StyledPanel)
            frame.setStyleSheet("QFrame {border: 1px solid #C0C0C0; border-radius: 6px;}")
            layout = QVBoxLayout(frame)
            layout.setContentsMargins(4,4,4,4)
            layout.setSpacing(6)
            layout.addWidget(lbl)
            layout.addWidget(box)
            setattr(self, frame_attr, frame)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(self.inputFrame)
        self.splitter.addWidget(self.resultFrame)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setHandleWidth(6)
        self.splitter.setMinimumHeight(autoFillHeight := self.inputFrame.minimumSize().height() + 10)

    def _create_bottom_bar(self):
        self.filterButton = QPushButton("LỌC DỮ LIỆU")
        self.exportButton = QPushButton("XUẤT FILE")
        self.clearButton = QPushButton("LÀM SẠCH")

        for btn in (self.filterButton, self.exportButton, self.clearButton):
            btn.setMinimumHeight(38)
            btn.setMinimumWidth(130)
            btn.setStyleSheet("QPushButton {font-size:10pt; font-weight:bold; padding:4px 12px;}")

        self.lineCountCombo = QComboBox()
        self.lineCountCombo.addItems(["1 dòng", "2 dòng", "3 dòng"])
        self.lineCountCombo.setMinimumHeight(34)
        self.lineCountCombo.setStyleSheet("font-weight:bold; font-size:10pt; padding:2px 10px;")

        bar_layout = QHBoxLayout()
        bar_layout.setContentsMargins(12, 8, 12, 8)
        bar_layout.setSpacing(12)
        bar_layout.addWidget(QLabel("Số dòng:"))
        bar_layout.addWidget(self.lineCountCombo)
        bar_layout.addStretch()
        bar_layout.addWidget(self.filterButton)
        bar_layout.addWidget(self.exportButton)
        bar_layout.addWidget(self.clearButton)

        self.bottom_bar_frame = QFrame()
        self.bottom_bar_frame.setLayout(bar_layout)
        self.bottom_bar_frame.setFixedHeight(50)
        self.bottom_bar_frame.setStyleSheet("font-weight:bold; font-size:10pt; ")

    def _create_status_bar(self):
        style = "font-weight: bold; font-size: 10pt; margin:0 10px; color: #dcdcdc;"  # có thể chỉnh màu luôn
        self.inputCountLabel  = QLabel("Số lượng nhập vào: 0")
        self.resultCountLabel = QLabel("Số lượng kết quả: 0")

        for lbl in (self.inputCountLabel, self.resultCountLabel):
            lbl.setStyleSheet(style)                  # gộp style lại 1 lần

        self.status_layout = QHBoxLayout()
        self.status_layout.addWidget  (self.inputCountLabel)
        self.status_layout.addStretch ()
        self.status_layout.addWidget  (self.resultCountLabel)

    def _create_context_menus(self):  # tạo menu (self):
        inputMenu = QMenu(self)
        inputMenu.addAction("Dán từ clipboard", self._paste_into_input)
        inputMenu.addAction("Làm sạch", self._clear_input)
        self.inputBox.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.inputBox.customContextMenuRequested.connect(lambda _: inputMenu.exec_(QCursor.pos()))

        resultMenu = QMenu(self)
        resultMenu.addAction("Xuất thành file", self._on_export_clicked)
        resultMenu.addAction("Làm sạch", self._clear_result)
        self.resultBox.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.resultBox.customContextMenuRequested.connect(lambda _: resultMenu.exec_(QCursor.pos()))

    # ====================== CLICK ĐỒNG BỘ DÒNG ======================
    def _handle_line_click(self, edit: QPlainTextEdit, ev: QMouseEvent):
        if getattr(edit, "_show_placeholder", False):
            return

        # luôn clear mọi highlight cũ khi người dùng click (trừ placeholder)
        self._clear_highlights()

        pos = ev.position().toPoint() if hasattr(ev.position(), "toPoint") else ev.pos()
        cursor = edit.cursorForPosition(pos)
        line_idx = cursor.blockNumber()
        lines = edit.toPlainText().splitlines()
        if line_idx >= len(lines):
            return
        line = lines[line_idx].strip()
        if not line:
            return

        key = self._extract_key(line)
        if not key:
            QToolTip.showText(QCursor.pos(), "Dòng không chứa key hợp lệ!")
            return

        other = self.resultBox if edit is self.inputBox else self.inputBox
        matches = self._find_lines_by_key(other, key)

        if matches:
            for idx in matches:
                self._highlight_line(other, idx, HIGHLIGHT_MATCH_COLOR, move_cursor=False)
            # highlight dòng đang click sau cùng (move_cursor True)
            self._highlight_line(edit, line_idx, HIGHLIGHT_CLICK_COLOR, move_cursor=True)
        else:
            self._highlight_line(edit, line_idx, HIGHLIGHT_CLICK_COLOR, move_cursor=True)
            QToolTip.showText(QCursor.pos(), "Không tìm thấy dòng trùng key ở bên kia!")

    @staticmethod
    def _extract_key(line: str) -> str | None:
        line = line.strip()
        if "\t" in line:
            return line.split("\t", 1)[0].strip()
        if "=" in line:
            return line.split("=", 1)[0].strip()
        return None

    def _find_lines_by_key(self, edit: QPlainTextEdit, key: str) -> List[int]:
        return [i for i, ln in enumerate(edit.toPlainText().splitlines()) if self._extract_key(ln) == key]

    def _clear_highlights(self):
        # Xóa cả extraSelections và selection "thực" do con trỏ để lại
        for box in (self.inputBox, self.resultBox):
            box.setExtraSelections([])
            cur = box.textCursor()
            cur.clearSelection()
            box.setTextCursor(cur)

    def _highlight_line(self, edit: QPlainTextEdit, line_idx: int, color: QColor, move_cursor: bool = False):
        block = edit.document().findBlockByNumber(line_idx)
        if not block.isValid():
            return
        # ExtraSelection dùng để tô nền (không làm thay đổi selection thực của widget)
        sel_cursor = QTextCursor(block)
        sel_cursor.select(QTextCursor.SelectionType.LineUnderCursor)
        sel = QTextEdit.ExtraSelection()
        sel.format.setBackground(color)
        # tính màu chữ tương phản
        r, g, b = color.red(), color.green(), color.blue()
        luminance = 0.299 * r + 0.587 * g + 0.114 * b
        fg = QColor("#FFFFFF") if luminance < 128 else QColor("#000000")
        sel.format.setForeground(fg)
        sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        sel.cursor = sel_cursor

        selections = edit.extraSelections()
        selections.append(sel)
        edit.setExtraSelections(selections)

        if move_cursor:
            # Di chuyển con trỏ đến đầu block nhưng KHÔNG tạo selection thực
            caret = edit.textCursor()
            caret.setPosition(block.position())
            caret.clearSelection()
            edit.setTextCursor(caret)
            edit.ensureCursorVisible()

    # ====================== CÁC HÀM KHÁC ======================
    def _paste_into_input(self):
        txt = QGuiApplication.clipboard().text().replace("\r\n", "\n").replace("\r", "\n").strip()
        if txt:
            self.inputBox.blockSignals(True)
            self.inputBox.setPlainText(txt + "\n")
            self.inputBox._show_placeholder = False
            self.inputBox._remove_placeholder_style()
            self.inputBox.blockSignals(False)
            self._update_line_counts()

    def _clear_input(self):
        self.inputBox.reset_placeholder()
        self._update_line_counts()
        self._clear_highlights()

    def _clear_result(self):
        self.resultBox.reset_placeholder()
        self._update_line_counts()
        self._clear_highlights()

    def _update_line_counts(self):
        def count(e): return sum(1 for l in e.toPlainText().splitlines() if l.strip()) if not getattr(e, "_show_placeholder", False) else 0
        self.inputCountLabel.setText(f"Số lượng nhập vào: {count(self.inputBox)}")
        self.resultCountLabel.setText(f"Số lượng kết quả: {count(self.resultBox)}")

    def _on_input_text_changed(self): self._update_line_counts()
    def _on_result_text_changed(self): self._update_line_counts()

    def _on_filter_clicked(self):
        if self.threadPool.activeThreadCount() > 0:
            QMessageBox.information(self, "Đang xử lý", "Vui lòng đợi xử lý xong...")
            return
        self.filterButton.setEnabled(False)
        self.filterButton.setText("Đang xử lý…")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

        lines = [ln for ln in self.inputBox.toPlainText().splitlines() if ln.strip()]
        lineCount = self.lineCountCombo.currentIndex() + 1
        worker = FilterWorker(lines, lineCount)
        worker.signals.finished.connect(self._filter_finished)
        worker.signals.error.connect(self._filter_error)
        self.threadPool.start(worker)

    def _filter_finished(self, filtered: List[str]):
        self.filterButton.setEnabled(True)
        self.filterButton.setText("LỌC DỮ LIỆU")
        QApplication.restoreOverrideCursor()
        self.resultBox.blockSignals(True)
        self.resultBox.clear()
        self.resultBox._show_placeholder = False
        self.resultBox._remove_placeholder_style()
        self.resultBox.setPlainText("\n".join(filtered) + "\n")
        self.resultBox.blockSignals(False)
        self._update_line_counts()

    def _filter_error(self, msg: str):
        self.filterButton.setEnabled(True)
        self.filterButton.setText("LỌC DỮ LIỆU")
        QApplication.restoreOverrideCursor()
        QMessageBox.critical(self, "Lỗi", f"Lỗi khi lọc dữ liệu:\n{msg}")

    def _on_export_clicked(self):
        if getattr(self.resultBox, "_show_placeholder", False) or not self.resultBox.toPlainText().strip():
            QMessageBox.warning(self, "Không có dữ liệu", "Không có dữ liệu để xuất!")
            return

        # ==== Đường dẫn lưu file ====
        preferred_dir = pathlib.Path("D:/Non_Documents")
        if not preferred_dir.exists():
            preferred_dir = pathlib.Path.home() / "Documents"
        default_filename = f"TOA_DO_{datetime.now():%Y%m%d_%H%M%S}.txt"
        default_path = preferred_dir / default_filename

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Xuất dữ liệu ra file",
            str(default_path),
            "Text Files (*.txt);;All Files (*)"
        )
        if not file_path:
            return  # người dùng bấm Cancel

        try:
            # ==== Ghi file ====
            pathlib.Path(file_path).write_text(self.resultBox.toPlainText().rstrip(),
                                            encoding="utf-8")

            # ==== Tạo QMessageBox thành công ====
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Icon.Information)
            msg.setWindowTitle("Thành công!")
            msg.setText("Đã xuất file thành công.\n\nMở thư mục và chọn file vừa tạo?")
            msg.setInformativeText(pathlib.Path(file_path).name)

            # ----- CHI TIẾT (Detailed Text) -----
            # Thông tin tóm tắt
            try:
                p = pathlib.Path(file_path)
                st = p.stat()
                size_kb = st.st_size / 1024
                mtime = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                size_kb = None
                mtime = "N/A"

            preview = "\n".join(self.resultBox.toPlainText().splitlines()[:10])
            details_plain = (
                f"Đường dẫn: {file_path}\n"
                f"Kích thước: {size_kb:,.2f} KB\n" if size_kb is not None else "Kích thước: N/A\n"
                f"Ngày sửa: {mtime}\n\n"
                "Preview (tối đa 10 dòng):\n"
                f"{preview or '[Không có nội dung hiển thị]'}"
            )
            # Qt sẽ tự sinh một nút “Hiển thị chi tiết…” → không đóng dialog khi nhấn
            msg.setDetailedText(details_plain)

            # ----- Nút Yes/No (đổi sang tiếng Việt) -----
            msg.setStandardButtons(QMessageBox.StandardButton.Yes |
                                QMessageBox.StandardButton.No)
            yes_btn = msg.button(QMessageBox.StandardButton.Yes)
            no_btn  = msg.button(QMessageBox.StandardButton.No)
            if yes_btn: yes_btn.setText("Có")
            if no_btn:  no_btn.setText("Không")
            msg.setDefaultButton(QMessageBox.StandardButton.Yes)
            msg.setMinimumWidth(420)

            # hiển thị dialog và xử lý kết quả
            reply = msg.exec()
            if reply == QMessageBox.StandardButton.Yes:
                import subprocess
                subprocess.run(['explorer', '/select,', os.path.normpath(file_path)])

        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Không lưu được file:\n{e}")

    def _on_clear_clicked(self):
        self._clear_input()
        self._clear_result()


class FilterWorkerSignals(QObject):
    finished = Signal(list)
    error = Signal(str)

class FilterWorker(QRunnable):
    def __init__(self, lines: List[str], lineCount: int):
        super().__init__()
        self.lines = lines
        self.lineCount = lineCount
        self.signals = FilterWorkerSignals()

    def run(self):
        try:
            result = self._filter_data(self.lines, self.lineCount)
            self.signals.finished.emit(result)
        except Exception as e:
            self.signals.error.emit(str(e))

    @staticmethod
    def _select_different_lines(values: List[Tuple[int, int]], line_count: int) -> List[int]:
        if line_count == 1:
            distances = [(i, max((math.hypot(v[0]-o[0], v[1]-o[1]) for j, o in enumerate(values) if i != j), default=0)) for i, v in enumerate(values)]
            distances.sort(key=lambda x: -x[1])
            return [distances[0][0]] if distances else []

        selected = []
        remaining = list(range(len(values)))
        # Chọn điểm đầu tiên có trung bình khoảng cách lớn nhất
        avg = []
        for i in remaining:
            total = sum(math.hypot(values[i][0] - values[j][0], values[i][1] - values[j][1]) for j in remaining if i != j)
            avg.append((i, total / max(len(remaining)-1, 1)))
        avg.sort(key=lambda x: -x[1])
        first = avg[0][0]
        selected.append(first)
        remaining.remove(first)

        while len(selected) < line_count and remaining:
            best_idx = max(remaining, key=lambda i: min(math.hypot(values[i][0] - values[s][0], values[i][1] - values[s][1]) for s in selected))
            selected.append(best_idx)
            remaining.remove(best_idx)
        selected.sort()
        return selected

    @staticmethod
    def _filter_data(lines: List[str], line_count: int) -> List[str]:
        is_tab = any("\t" in l for l in lines[:10])
        groups = {}
        for line in lines:
            parts = line.split("\t") if is_tab else line.split("=")
            if len(parts) < 2: continue
            key = parts[0].strip()
            vals_str = ("\t".join(parts[1:]) if is_tab else ",".join(parts[1:])).strip()
            vals = [int(x) for x in (vals_str.split("\t") if is_tab else vals_str.split(",")) if x.strip().isdigit()]
            if len(vals) != 2: continue
            groups.setdefault(key, []).append(tuple(vals))

        result = []
        for key, vals in groups.items():
            if len(vals) <= 1:
                v1, v2 = vals[0]
                result.append(f"{key}\t{v1}\t{v2}" if is_tab else f"{key}={v1},{v2}")
            else:
                indices = FilterWorker._select_different_lines(vals, line_count)
                for i in indices:
                    v1, v2 = vals[i]
                    result.append(f"{key}\t{v1}\t{v2}" if is_tab else f"{key}={v1},{v2}")
        return result


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = MainForm()
    win.show()
    sys.exit(app.exec())