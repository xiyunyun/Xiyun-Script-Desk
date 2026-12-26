"""Frameless cloud update dialog modeled after Xiyun_Library (PrismVault) UpdateModal."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from core.i18n import i18n, tr
from core.paths import get_resource_path
from core.updater import CloudUpdater, UpdateState, format_file_size
from core.version import GITHUB_RELEASES_URL
from ui.icons import get_icon
from ui.theme import theme_manager
from ui.widgets.custom_dialogs import BaseStyledDialog


def _format_iso_date(raw: Optional[str]) -> str:
    if not raw:
        return tr("updater.meta_date_unknown")
    try:
        cleaned = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned).astimezone()
        return dt.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return raw[:16]


class UpdateDialog(BaseStyledDialog):
    """Non-blocking cloud update dialog supporting live download progress & SHA-256 status."""

    open_settings_requested = Signal()
    quit_for_install_requested = Signal()

    def __init__(self, updater: CloudUpdater, parent: Optional[QWidget] = None) -> None:
        super().__init__(tr("updater.modal_title_available"), parent)
        self._updater = updater
        self._state: UpdateState = updater.get_state()
        self.setMinimumWidth(560)
        self.setMaximumWidth(680)
        self.setModal(False)

        self._build_ui()
        self._render_state(self._state)

        self._updater.state_changed.connect(self._on_state_changed)
        i18n.language_changed.connect(self._refresh_all)
        theme_manager.theme_changed.connect(self._refresh_all)

    def _build_ui(self) -> None:
        # Hero row: icon + heading + version badge
        hero = QHBoxLayout()
        hero.setSpacing(12)

        self._icon_lbl = QLabel(self._body_widget)
        self._icon_lbl.setFixedSize(40, 40)
        self._icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_path = get_resource_path("assets/app_icon.png")
        if icon_path.is_file():
            self._icon_lbl.setPixmap(QIcon(str(icon_path)).pixmap(QSize(40, 40)))
        hero.addWidget(self._icon_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        top_line = QHBoxLayout()
        top_line.setSpacing(8)
        self._heading_lbl = QLabel(self._body_widget)
        self._heading_lbl.setStyleSheet("font-size: 15px; font-weight: 700;")
        top_line.addWidget(self._heading_lbl)

        self._ver_badge = QLabel(self._body_widget)
        self._ver_badge.setObjectName("UpdateVersionBadge")
        self._ver_badge.setProperty("ready", "false")
        top_line.addWidget(self._ver_badge)
        top_line.addStretch(1)
        title_col.addLayout(top_line)

        self._subtitle_lbl = QLabel(self._body_widget)
        self._subtitle_lbl.setStyleSheet("font-size: 12px;")
        title_col.addWidget(self._subtitle_lbl)
        hero.addLayout(title_col, 1)
        self.content_layout.addLayout(hero)

        # Metadata bar
        self._meta_bar = QFrame(self._body_widget)
        self._meta_bar.setObjectName("UpdateMetaBar")
        meta_lay = QHBoxLayout(self._meta_bar)
        meta_lay.setContentsMargins(12, 7, 12, 7)
        meta_lay.setSpacing(16)
        self._meta_ver_lbl = QLabel(self._meta_bar)
        self._meta_date_lbl = QLabel(self._meta_bar)
        self._meta_src_lbl = QLabel(self._meta_bar)
        meta_lay.addWidget(self._meta_ver_lbl)
        meta_lay.addWidget(self._meta_date_lbl)
        meta_lay.addStretch(1)
        meta_lay.addWidget(self._meta_src_lbl)
        self.content_layout.addWidget(self._meta_bar)

        # Changelog markdown area
        self._notes_header = QLabel(tr("updater.notes_header"), self._body_widget)
        self._notes_header.setStyleSheet("font-size: 11.5px; font-weight: 700;")
        self.content_layout.addWidget(self._notes_header)

        self._notes_view = QTextBrowser(self._body_widget)
        self._notes_view.setObjectName("UpdateNotesView")
        self._notes_view.setOpenExternalLinks(False)
        self._notes_view.anchorClicked.connect(self._on_link_clicked)
        self._notes_view.setMinimumHeight(180)
        self._notes_view.setMaximumHeight(280)
        self._notes_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.content_layout.addWidget(self._notes_view)

        # Downloading card
        self._dl_card = QFrame(self._body_widget)
        self._dl_card.setObjectName("UpdateCard")
        dl_lay = QVBoxLayout(self._dl_card)
        dl_lay.setContentsMargins(12, 10, 12, 10)
        dl_lay.setSpacing(6)
        dl_top = QHBoxLayout()
        self._dl_file_lbl = QLabel(self._dl_card)
        self._dl_pct_lbl = QLabel(self._dl_card)
        self._dl_pct_lbl.setStyleSheet("font-weight: 700;")
        dl_top.addWidget(self._dl_file_lbl, 1)
        dl_top.addWidget(self._dl_pct_lbl)
        dl_lay.addLayout(dl_top)

        self._progress_bar = QProgressBar(self._dl_card)
        self._progress_bar.setObjectName("UpdateProgressBar")
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setRange(0, 100)
        dl_lay.addWidget(self._progress_bar)

        dl_bot = QHBoxLayout()
        self._dl_stats_lbl = QLabel(self._dl_card)
        self._dl_cancel_btn = QPushButton(tr("updater.cancel_download"), self._dl_card)
        self._dl_cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._dl_cancel_btn.clicked.connect(self._updater.cancel_download)
        dl_bot.addWidget(self._dl_stats_lbl, 1)
        dl_bot.addWidget(self._dl_cancel_btn)
        dl_lay.addLayout(dl_bot)
        self._dl_card.hide()
        self.content_layout.addWidget(self._dl_card)

        # Downloaded ready card
        self._ready_card = QFrame(self._body_widget)
        self._ready_card.setObjectName("UpdateReadyCard")
        rd_lay = QVBoxLayout(self._ready_card)
        rd_lay.setContentsMargins(12, 10, 12, 10)
        rd_lay.setSpacing(4)
        rd_top = QHBoxLayout()
        rd_top.setSpacing(8)
        self._ready_lbl = QLabel(self._ready_card)
        self._ready_lbl.setWordWrap(True)
        self._ready_lbl.setStyleSheet("font-weight: 600;")
        self._sha_badge = QLabel(tr("updater.sha256_ok"), self._ready_card)
        self._sha_badge.setObjectName("UpdateShaBadge")
        rd_top.addWidget(self._ready_lbl, 1)
        rd_top.addWidget(self._sha_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        rd_lay.addLayout(rd_top)
        self._portable_tip_lbl = QLabel(tr("updater.portable_tip"), self._ready_card)
        self._portable_tip_lbl.setWordWrap(True)
        rd_lay.addWidget(self._portable_tip_lbl)
        self._ready_card.hide()
        self.content_layout.addWidget(self._ready_card)

        # Error card
        self._err_card = QFrame(self._body_widget)
        self._err_card.setObjectName("UpdateErrorCard")
        err_lay = QHBoxLayout(self._err_card)
        err_lay.setContentsMargins(12, 9, 12, 9)
        self._err_lbl = QLabel(self._err_card)
        self._err_lbl.setWordWrap(True)
        err_lay.addWidget(self._err_lbl, 1)
        self._err_card.hide()
        self.content_layout.addWidget(self._err_card)

        # Footer action bar
        footer = QHBoxLayout()
        footer.setSpacing(8)

        self._settings_btn = QPushButton(tr("updater.open_settings"), self._body_widget)
        self._settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._settings_btn.clicked.connect(self._on_open_settings)
        footer.addWidget(self._settings_btn)

        footer.addStretch(1)

        self._browser_btn = QPushButton(tr("updater.open_releases"), self._body_widget)
        self._browser_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._browser_btn.clicked.connect(self._on_open_releases)
        footer.addWidget(self._browser_btn)

        self._alt_btn = QPushButton(self._body_widget)
        self._alt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._alt_btn.clicked.connect(self._on_download_alt)
        footer.addWidget(self._alt_btn)

        self._primary_btn = QPushButton(self._body_widget)
        self._primary_btn.setObjectName("PrimaryButton")
        self._primary_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._primary_btn.clicked.connect(self._on_primary_clicked)
        footer.addWidget(self._primary_btn)

        self.content_layout.addLayout(footer)

    def _on_link_clicked(self, url: QUrl) -> None:
        if url.scheme() in ("http", "https"):
            QDesktopServices.openUrl(url)

    def _on_open_settings(self) -> None:
        self.hide()
        self.open_settings_requested.emit()

    def _on_open_releases(self) -> None:
        url = self._state.release.html_url if self._state.release else GITHUB_RELEASES_URL
        QDesktopServices.openUrl(QUrl(url))

    def _on_download_alt(self) -> None:
        if (
            self._state.status == "downloaded"
            and self._state.download is not None
            and self._state.download.kind == "portable"
            and self._updater.can_auto_apply_portable()
        ):
            ok, action, msg = self._updater.install_downloaded_update(reveal_only=True)
            if ok and action == "revealed-portable":
                self._err_card.hide()
                self._portable_tip_lbl.setText(tr("updater.portable_revealed"))
                self._portable_tip_lbl.show()
            else:
                self._err_lbl.setText(msg)
                self._err_card.show()
            return
        rel = self._state.release
        if rel is None or rel.recommended_asset is None:
            return
        alt_kind = "portable" if rel.recommended_asset.kind == "installer" else "installer"
        self._updater.download_update_async(alt_kind)

    def _on_primary_clicked(self) -> None:
        status = self._state.status
        if status == "downloading":
            self.hide()
            return
        if status == "downloaded":
            ok, action, msg = self._updater.install_downloaded_update()
            if ok and action == "launched-installer":
                self._err_card.hide()
                self._portable_tip_lbl.setText(tr("updater.install_launched"))
                self._portable_tip_lbl.show()
                self.quit_for_install_requested.emit()
            elif ok and action == "launched-portable-updater":
                self._err_card.hide()
                self._portable_tip_lbl.setText(tr("updater.portable_install_launched"))
                self._portable_tip_lbl.show()
                self.quit_for_install_requested.emit()
            elif ok and action == "revealed-portable":
                self._portable_tip_lbl.setText(tr("updater.portable_revealed"))
                self._portable_tip_lbl.show()
            else:
                self._err_lbl.setText(msg)
                self._err_card.show()
            return
        if status == "error":
            self._updater.check_for_updates_async(silent=False)
            return
        rel = self._state.release
        if rel is not None and rel.recommended_asset is not None:
            self._updater.download_update_async(rel.recommended_asset.kind)

    def _on_state_changed(self, state: object) -> None:
        if isinstance(state, UpdateState):
            self._state = state
            self._render_state(state)

    def _refresh_all(self, *_: object) -> None:
        self._render_state(self._state)

    def _render_state(self, state: UpdateState) -> None:
        p = theme_manager.palette
        rel = state.release
        is_ready = state.status == "downloaded"

        self.setWindowTitle(
            tr("updater.modal_title_ready" if is_ready else "updater.modal_title_available")
        )
        self._heading_lbl.setText(
            tr("updater.modal_title_ready" if is_ready else "updater.modal_title_available")
        )
        self._subtitle_lbl.setStyleSheet(f"font-size: 12px; color: {p.text_secondary};")
        self._notes_header.setStyleSheet(f"font-size: 11.5px; font-weight: 700; color: {p.text_muted};")
        self._meta_ver_lbl.setStyleSheet(f"font-size: 11.5px; color: {p.text_secondary};")
        self._meta_date_lbl.setStyleSheet(f"font-size: 11.5px; color: {p.text_secondary};")
        self._meta_src_lbl.setStyleSheet(f"font-size: 11px; color: {p.text_muted};")
        self._settings_btn.setText(tr("updater.open_settings"))
        self._settings_btn.setIcon(get_icon("settings", p.text_secondary, 13, self))
        self._browser_btn.setText(tr("updater.open_releases"))
        self._browser_btn.setIcon(get_icon("external_link", p.text_secondary, 13, self))
        self._notes_header.setText(tr("updater.notes_header"))
        self._dl_cancel_btn.setText(tr("updater.cancel_download"))
        self._sha_badge.setText(tr("updater.sha256_ok"))
        self._notes_view.document().setDefaultStyleSheet(
            f"a {{ color: {p.accent}; text-decoration: none; }} "
            f"h1, h2, h3 {{ color: {p.text_primary}; margin-top: 8px; margin-bottom: 4px; }} "
            f"li {{ margin-bottom: 3px; }} "
            f"code {{ color: {p.accent}; }}"
        )

        self._ver_badge.setProperty("ready", "true" if is_ready else "false")
        self._ver_badge.style().unpolish(self._ver_badge)
        self._ver_badge.style().polish(self._ver_badge)

        if rel is not None:
            self._ver_badge.setText(f"v{state.current_version} → v{rel.version}")
            self._subtitle_lbl.setText(rel.name)
            self._meta_ver_lbl.setText(f"{tr('updater.meta_version')} v{rel.version}")
            self._meta_date_lbl.setText(
                f"{tr('updater.meta_date')} {_format_iso_date(rel.published_at)}"
            )
            self._meta_src_lbl.setText(
                tr("updater.meta_source", source=rel.check_source) if rel.check_source else ""
            )
            self._notes_view.setMarkdown(rel.notes or tr("updater.notes_empty"))
        else:
            self._ver_badge.setText(f"v{state.current_version}")
            self._subtitle_lbl.setText("")
            self._notes_view.setPlainText(tr("updater.notes_empty"))

        self._dl_card.setVisible(state.status == "downloading" and state.download is not None)
        self._ready_card.setVisible(state.status == "downloaded" and state.download is not None)
        self._err_card.setVisible(state.status == "error" and bool(state.error))

        if state.status == "downloading" and state.download is not None:
            dl = state.download
            self._dl_file_lbl.setText(tr("updater.downloading_file", name=dl.file_name))
            self._dl_pct_lbl.setText(f"{dl.percent}%")
            self._progress_bar.setValue(max(0, min(100, dl.percent)))
            parts = [format_file_size(dl.transferred_bytes)]
            if dl.total_bytes > 0:
                parts[-1] += f" / {format_file_size(dl.total_bytes)}"
            if dl.bytes_per_second > 0:
                parts.append(f"{format_file_size(dl.bytes_per_second)}/s")
            if dl.route_label:
                parts.append(dl.route_label)
            self._dl_stats_lbl.setText(" · ".join(parts))
            self._dl_stats_lbl.setStyleSheet(f"font-size: 11px; color: {p.text_secondary};")

        if state.status == "downloaded" and state.download is not None:
            dl = state.download
            self._ready_lbl.setText(
                tr("updater.ready_banner", name=dl.file_name, size=format_file_size(dl.total_bytes))
            )
            self._sha_badge.setVisible(dl.verified_sha256)
            can_auto_portable = dl.kind == "portable" and self._updater.can_auto_apply_portable()
            self._portable_tip_lbl.setText(
                tr("updater.portable_auto_tip" if can_auto_portable else "updater.portable_tip")
            )
            self._portable_tip_lbl.setStyleSheet(f"font-size: 11.5px; color: {p.text_secondary};")
            self._portable_tip_lbl.setVisible(dl.kind == "portable")

        if state.status == "error" and state.error:
            self._err_lbl.setText(state.error)
            self._err_lbl.setStyleSheet(f"font-size: 12px; color: {p.danger};")

        # Footer buttons
        self._alt_btn.hide()
        if state.status == "downloading":
            self._primary_btn.setText(tr("updater.bg_download"))
            self._primary_btn.setIcon(QIcon())
            self._primary_btn.setEnabled(True)
        elif state.status == "downloaded" and state.download is not None:
            if state.download.kind == "installer":
                self._primary_btn.setText(tr("updater.install_now"))
                self._primary_btn.setIcon(get_icon("arrow_up_circle", "#FFFFFF", 14, self))
            elif self._updater.can_auto_apply_portable():
                self._primary_btn.setText(tr("updater.portable_install_now"))
                self._primary_btn.setIcon(get_icon("arrow_up_circle", "#FFFFFF", 14, self))
                self._alt_btn.setText(tr("updater.open_folder"))
                self._alt_btn.show()
            else:
                self._primary_btn.setText(tr("updater.open_folder"))
                self._primary_btn.setIcon(get_icon("folder", "#FFFFFF", 14, self))
            self._primary_btn.setEnabled(True)
        elif state.status == "error":
            self._primary_btn.setText(tr("updater.recheck"))
            self._primary_btn.setIcon(get_icon("refresh", "#FFFFFF", 14, self))
            self._primary_btn.setEnabled(True)
        elif rel is not None and rel.recommended_asset is not None:
            rec = rel.recommended_asset
            base_txt = tr(
                "updater.download_installer" if rec.kind == "installer" else "updater.download_portable"
            )
            size_txt = f" ({format_file_size(rec.size)})" if rec.size > 0 else ""
            self._primary_btn.setText(f"{base_txt}{size_txt}")
            self._primary_btn.setIcon(get_icon("download", "#FFFFFF", 14, self))
            self._primary_btn.setEnabled(True)
            if rel.installer_asset is not None and rel.portable_asset is not None:
                self._alt_btn.setText(
                    tr("updater.switch_to_portable" if rec.kind == "installer" else "updater.switch_to_installer")
                )
                self._alt_btn.show()
        else:
            self._primary_btn.setText(tr("updater.open_releases"))
            self._primary_btn.setEnabled(False)

        self.adjustSize()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        # Hide instead of destroying if a background download is running
        event.ignore()
        self.hide()

    def dispose(self) -> None:
        for sig, slot in (
            (self._updater.state_changed, self._on_state_changed),
            (i18n.language_changed, self._refresh_all),
            (theme_manager.theme_changed, self._refresh_all),
        ):
            try:
                sig.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
