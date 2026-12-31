"""Plain-language, creator-friendly changelog entries displayed in Settings -> About.

All descriptions intentionally avoid technical jargon, code identifiers, and
internal file or protocol names so writers and creators can read every release
note effortlessly in Simplified Chinese, English, or Japanese.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class ChangelogGroup:
    """One category sub-card inside a version entry (added / improved / fixed)."""

    kind: str  # "added" | "improved" | "fixed"
    items: Tuple[str, ...]


@dataclass(frozen=True)
class ChangelogEntry:
    """Localized release entry ordered newest-first in the About tab."""

    version: str
    date: str
    is_latest: bool
    headline: str
    groups: Tuple[ChangelogGroup, ...]


_RAW_CHANGELOG: Tuple[Dict[str, object], ...] = (
    {
        "version": "1.9.5",
        "date": "2026-12-31",
        "is_latest": True,
        "headline": {
            "zh": "剧本工程管理紧凑封面卡重构、置顶与一句话简介、摘要自动去噪及文字裁切修复",
            "en": "Compact Cover-Led Project Manager Cards, Project Pinning & One-Line Summaries, Clean Previews & Text Clipping Fix",
            "ja": "プロジェクト管理のコンパクト表紙カード化、ピン留め・一言メモ、要約ノイズ除去と文字切れ修正",
        },
        "groups": (
            (
                "added",
                {
                    "zh": (
                        "支持剧本「置顶」与「可选一句话简介」：在卡片右键菜单或右侧详情栏点击「置顶」，置顶剧本在所有排序方式下稳定排在最前；右侧标题下方可直接填写一句话简介，回车或失焦自动保存并实时显示在左侧卡片上，且不会打乱原更新时间排序",
                    ),
                    "en": (
                        "Added project pinning and optional one-line summaries: pin scripts from the card right-click menu or the detail header so favorites always stay at the top across all sort modes, and write an inline one-line summary shown right on the list card without altering last-edited timestamps",
                    ),
                    "ja": (
                        "台本の「ピン留め」と「任意の一言メモ」に対応：右クリックメニューまたは詳細ヘッダーからピン留めするとどの並び替えでも先頭に表示され、一言メモを編集すると更新日時を変えずに左のカードへ即時反映されます",
                    ),
                },
            ),
            (
                "improved",
                {
                    "zh": (
                        "左侧剧本列表重构为紧凑封面卡：移除拥挤的三行正文墙，改为左侧圆角代表图（无图时自动分配柔和莫兰迪色首字块）+ 右侧单行标题、时间与精简统计（含参考图数），一屏可浏览近两倍数量且一眼就能辨认项目",
                        "右侧场景结构概览自动过滤反引号、加粗符号及制作备注类括号标注（保留正常表演提示），阅读更清爽；打开窗口时自动将当前编辑的剧本滚动到可见位置",
                        "优化剧本工程管理窗口在缩放比例下的文字清晰度，所有卡片与场景文字统一使用更稳的整数像素字号",
                    ),
                    "en": (
                        "Redesigned the left project list into compact cover cards with a rounded representative image (or distinct soft-toned initial tile when imageless), single-line title, timestamp, and concise stats including image count—fitting nearly twice as many scripts per screen",
                        "Automatically cleaned Markdown markers and technical production notes out of scene outline titles and preview lines (preserving normal acting notes), and auto-scrolled the currently active script into view on open",
                        "Improved text crispness in the Project Manager across display scales using clean integer pixel font sizes",
                    ),
                    "ja": (
                        "左側の台本一覧をコンパクトな表紙カードに刷新：丸角の代表画像（画像なしの場合は色分けイニシャル）＋ 1 行タイトル・更新日時・簡潔な統計（画像枚数付き）に整理し、1 画面に約 2 倍の台本を見やすく表示します",
                        "右側のシーン一覧から Markdown 記号や制作メモ括弧を自動整理（演技メモは保持）し、起動時に編集中の台本へ自動スクロールします",
                        "拡大率変更時の文字のにじみを抑えるため、プロジェクト管理画面のフォントサイズを整数 px に最適化しました",
                    ),
                },
            ),
            (
                "fixed",
                {
                    "zh": (
                        "彻底修复剧本列表卡片与右侧场景预览在界面缩放下因固定高度限制把文字横切一半、且不显示省略号的问题，改为随窗口宽度动态省略并支持悬停查看完整内容",
                    ),
                    "en": (
                        "Fixed project list snippets and scene outline previews getting sliced vertically in half at higher UI scales by replacing fixed height caps with dynamic width-aware ellipsis and full-text hover tooltips",
                    ),
                    "ja": (
                        "表示倍率を上げた際にカード本文やシーン抜粋の下半分が切れて省略記号が出ない不具合を修正し、幅に応じた動的省略とツールチップ表示に対応しました",
                    ),
                },
            ),
        ),
    },
    {
        "version": "1.9.4",
        "date": "2026-12-30",
        "is_latest": False,
        "headline": {
            "zh": "素材库分类标签（人物/场景+自定义）、台词行仅限人物说话、@ 引用搜索与分类筛选，及修复文字选区堆积",
            "en": "Asset Category Tags (Characters/Scenes + Custom), Character-Only Dialogue Speakers, Searchable @ Mention Popup & Selection Fix",
            "ja": "素材カテゴリ分類（人物/シーン＋カスタム）、セリフ発言者を人物のみに限定、＠引用の検索・分類タブ、選択ハイライト残存修正",
        },
        "groups": (
            (
                "added",
                {
                    "zh": (
                        "左侧素材库新增分类标签体系：内置固定「人物」与「场景」两个分类，并支持点击「+」自由创建、重命名与删除自定义分类（如道具、物品、Q版）；支持直接把素材卡片拖到分类标签上归类、右键「移动到分类」子菜单，以及在对应分类下导入/粘贴/拖入图片自动归入该分类（全程支持单步撤回）",
                        "@ 行内引用浮层升级为「内置搜索框 + 分类标签切换」：既可在正文继续输入 @关键词 实时过滤，也可直接点进弹窗搜索框按名称/简称/分类搜素材或一键切换分类标签（空白台词行首输入 @ 选说话人时自动仅显示「人物」）",
                        "画布顶部快捷素材条多分类时自动提供紧凑分类筛选下拉，AI 助手参考图选择器按分类分组展示，构图台人物绑定置顶「人物」/底图选择置顶「场景」并将其他分类收入二级子菜单",
                    ),
                    "en": (
                        "Added an asset category system to the left sidebar with built-in \"Characters\" and \"Scenes\" tags plus unlimited user-defined custom tags (e.g. Props, Items, Chibi): drag cards directly onto category tags, use the right-click Move to Category submenu, or import/paste/drop straight into the active category (with full 1-step Undo)",
                        "Upgraded the @ inline mention popup with a built-in search input and category filter tabs (All / Characters / Scenes / Custom), supporting both zero-click @keyword typing and mouse search/filtering (and automatically limiting to Characters when picking a speaker on an empty dialogue line)",
                        "Integrated categories across all pickers: compact category filter dropdown on the top quick-asset strip, grouped categories in the AI Assistant reference picker, and prioritized Characters/Scenes with clean submenus in the Composition Desk",
                    ),
                    "ja": (
                        "左サイドバーに素材カテゴリ機能を追加：固定の「人物」「シーン」に加え、「+」からカスタムカテゴリ（小物・アイテム・SD など）を自由に作成・名前変更・削除可能。タグへのドラッグ＆ドロップ分類、右クリック「カテゴリへ移動」、選択中カテゴリへの自動取り込みに対応（Ctrl+Z で 1 手戻し可能）",
                        "@ 参照ポップアップに検索欄とカテゴリ切替タブを追加：本文でそのまま @キーワード 入力しても、ポップアップ内から検索・タブ絞り込みしてもすばやく挿入でき、空のセリフ行頭では自動で「人物」のみ表示します",
                        "上部クイック素材バーのカテゴリ絞り込み、AI アシスタント参照画像のカテゴリ別表示、構図デスクの人物／背景メニュー最適化を全箇所で統一しました",
                    ),
                },
            ),
            (
                "improved",
                {
                    "zh": (
                        "台词行说话人下拉列表与新增/自动交替说话人严格限制仅显示「人物」分类，背景与道具素材不再混入说话人名单（旧剧本中若已有绑定仍会兜底保留并标注分类，方便切换）",
                    ),
                    "en": (
                        "Restricted dialogue speaker dropdowns, default speakers, and auto-alternating speakers strictly to the \"Characters\" category so scene backgrounds and props never clutter dialogue lists (legacy assignments remain safely visible with a category tag until reassigned)",
                    ),
                    "ja": (
                        "セリフ行の発言者一覧と自動交互切替を「人物」カテゴリのみに限定し、背景や小物が発言者候補に混ざらないように改善しました（既存台本で別カテゴリが設定されている場合も安全に表示されます）",
                    ),
                },
            ),
            (
                "fixed",
                {
                    "zh": (
                        "修复在台词或正文块中使用 Ctrl+A 全选或拖拽选中文字后，切换到其他块时蓝色选中高亮不会消失反而逐行堆积的问题（同时保留右键弹出菜单时的选区，不影响右键复制）",
                    ),
                    "en": (
                        "Fixed text selections (Ctrl+A or drag-select) remaining highlighted and piling up across multiple blocks when switching lines or copying dialogue, while preserving active selections during right-click context menus",
                    ),
                    "ja": (
                        "Ctrl+A 全選択やドラッグ選択した青いハイライトが別ブロックへ移動しても消えず積み重なってしまう不具合を修正しました（右クリックメニュー表示中の選択は維持されます）",
                    ),
                },
            ),
        ),
    },
    {
        "version": "1.9.3",
        "date": "2026-12-29",
        "is_latest": False,
        "headline": {
            "zh": "独立左右分栏「剧本工程管理」窗口、构图台底图叠加与纯净底图、电影一键反打/运镜预览与 UI 细节打磨",
            "en": "Master-Detail Project Manager Window, Composition Backdrop & Clean Mode, Reverse Shot / Live Motion Preview & UI Polish",
            "ja": "独立した左右分割「台本プロジェクト管理」、構図デスク背景重ね合わせ・クリーン出力・切り返し／カメラワーク再生と UI 刷新",
        },
        "groups": (
            (
                "added",
                {
                    "zh": (
                        "全新独立「剧本工程管理」弹窗（点击顶栏剧本名或按 Ctrl+O 打开）：采用左右分栏设计，左侧以独立卡片展示全部剧本，支持多关键词实时搜索（名称/场景/正文/角色）、6 种排序方式与 5 个快捷筛选胶囊（全部 / 近 7 天 / 含参考图 / 含 3D 构图 / 含台词）；右侧实时预览所选剧本的场景数、台词数、镜头与 3D 构图统计、预估时长、参考图画廊（含引用次数并支持点击查看大图）及场景结构概览，底栏常驻历史/复制/重命名/删除与打开操作",
                        "构图台新增「参考底图叠加」与「纯净图」模式：可在镜头环境区绑定左侧素材库原图作为背景并调节透明度（10%–100%），勾选「纯净图」可隐藏网格、辅助线、标牌与参数条，直接用于实时预览、一键复制（Ctrl+Shift+C）与导出干净的 AI 图生图参考底图",
                        "构图台新增视听语言快捷工具与实时运镜预览：支持一键平拍/仰拍/俯拍/倾斜机位、180° 轴线安全「一键反打」、整镜「左右镜像」、人物「面向镜头 / 看向对方」，以及按空格或点击「▶ 运镜」在 3D 取景器与俯视图上同步动态预览 8 种运镜轨迹",
                        "构图台舞台容量与景物扩充：人物上限提升至 6 人、景物上限提升至 8 件，新增沙发、栏杆与台阶 3 种 3D 灰模景物，支持 Shift+D 快捷复制与 Delete 快速删除选中对象",
                    ),
                    "en": (
                        "Replaced the cramped project dropdown with a standalone Master-Detail Project Manager window (click the project title or press Ctrl+O): browse distinct project cards on the left with multi-keyword search, 6 sort modes, and 5 script filter chips (All / Last 7 Days / With Images / With 3D / With Dialogue); inspect scene/dialogue/shot/duration metrics, clickable reference image gallery with ref counts, scene outline, and quick actions on the right",
                        "Added Reference Backdrop overlay (bind any sidebar image behind the 3D stage with 10%–100% opacity) and Clean Image toggle in both the Composition Desk and preview dialog, hiding grids, guides, labels, and HUD overlays for clean AI img2img/ControlNet copy and PNG export",
                        "Added cinematography quick actions and live motion preview in the Composition Desk: Eye/Low/High/Dutch angle presets, 180°-safe Reverse Shot, Horizontal Mirror, actor Face Camera / Face Other, and Spacebar / ▶ Motion playback animating all 8 camera motions across both 3D and top-down views",
                        "Expanded stage capacity to 6 actors and 8 props, added 3 new 3D studio props (Sofa, Railing, Stairs), and added Shift+D duplicate and Delete remove shortcuts for selected stage items",
                    ),
                    "ja": (
                        "従来の狭いプルダウンに代わり、独立した左右分割「台本プロジェクト管理」ウィンドウを追加（上部タイトルクリック／Ctrl+O）。左側に独立カード一覧・リアルタイム検索・6 種並び替え・5 種絞り込み（すべて／直近 7 日／参考画像あり／3D 構図あり／セリフあり）、右側にシーン・セリフ・カット・尺統計、原寸プレビュー可能な参考画像ギャラリー、シーン構成一覧と操作バーを備えます",
                        "構図デスクに「背景参考画像の重ね合わせ」（透過率 10%〜100%）と「クリーン出力」モードを追加。グリッド・ガイド・ラベル・HUD を非表示にしたままプレビュー・コピー（Ctrl+Shift+C）・PNG 書き出しができ、AI 画像生成の下絵に最適です",
                        "映像演出ショートカットとリアルタイムカメラワーク再生を追加：水平／アオリ／俯瞰／ダッチ角の 4 プリセット、180° ラインを守るワンクリック切り返し、左右反転、カメラ目線／相手を見る、および Space／「▶ 動き」で 8 種のカメラワークを 3D と俯瞰図で同時プレビューできます",
                        "構図デスクの上限を人物 6 名・小物 8 点に拡張し、ソファ・手すり・階段の 3 種 3D 小物を追加。Shift+D で選択中の人物・小物を複製、Delete で削除できるようになりました",
                    ),
                },
            ),
            (
                "improved",
                {
                    "zh": (
                        "构图台俯视调度图专业增强：双人及以上自动绘制 180° 琥珀虚线轴线，光轴上实时显示机位到焦点的米距胶囊，处于画面视野外的人物自动变暗并标示虚线出画提示，沙发与台阶拥有专属俯视轮廓",
                        "重做构图台「景物」与「人物」页分区布局：将「添加参考景物」与「场内景物」彻底分离为虚线生成区与独立实体卡片，已放置景物与人物统一采用 3 列换行网格并附带颜色圆点与数量计数，彻底告别多景物被挤成省略号的问题",
                    ),
                    "en": (
                        "Enhanced the Top-Down Blocking Map with a dashed 180° action line between the first two actors, a live camera-to-target metric distance badge, dimmed dashed-ring cues for off-screen actors outside the camera FOV, and distinct 2D footprints for sofas and stairs",
                        "Redesigned the Composition Desk Props and Actors panels to clearly separate the dashed Add Prop palette from the solid Stage Props / Stage Actors cards, using clean 3-column wrapping grids with color dots and capacity counters so labels never truncate",
                    ),
                    "ja": (
                        "俯瞰マップを強化：2 名以上の場面で 180° ラインを表示し、カメラから注視点までの実距離バッジ、画角外キャラの半透明＋破線リング表示、ソファ・階段の専用シルエットを追加しました",
                        "構図デスクの「小物」「人物」タブを再設計：破線の追加パレットと配置済みカードを明確に分離し、3 列折り返しグリッド＋カラー点・件数表示で項目が増えても文字が潰れなくなりました",
                    ),
                },
            ),
            (
                "fixed",
                {
                    "zh": (
                        "修复构图台折叠卡片在展开状态下鼠标悬停标题栏时，底部出现多余圆角缺口与平直分隔线不贴合的视觉问题",
                    ),
                    "en": (
                        "Fixed a visual mismatch where hovering an expanded collapsible section header in the Composition Desk showed rounded bottom corners against the flat horizontal divider",
                    ),
                    "ja": (
                        "構図デスクの折りたたみセクションを展開した状態でタイトルにホバーした際、下端に不要な角丸の隙間が出ていた表示を修正しました",
                    ),
                },
            ),
        ),
    },
    {
        "version": "1.9.2",
        "date": "2026-12-28",
        "is_latest": False,
        "headline": {
            "zh": "素材双击原图预览、剪贴板粘贴/复制图片、侧边栏筛选与引用查找、块快捷复制移序及构图一键复制",
            "en": "Original Image Lightbox, Clipboard Paste/Copy, Asset Filter, Block Duplicate/Move & Copy Composition",
            "ja": "素材の原画プレビュー、クリップボード貼付/コピー、素材絞り込み、ブロック複製・移動と構図コピー",
        },
        "groups": (
            (
                "added",
                {
                    "zh": (
                        "左侧素材栏支持双击查看高清原图（顶部新增「双击查看原图 · 右键更多功能」小字提示）：原图灯箱支持滚轮缩放、拖拽平移、透明棋盘格、左右键连续翻看全部素材、一键复制图片（Ctrl+C）、编辑头像与定位文件目录",
                        "素材栏新增剪贴板快速工作流：随时按 Ctrl+Shift+V（或点侧栏顶部粘贴按钮 / 右键空白处）直接把截图或复制的图片导入为素材；右键素材卡片可一键「复制原图」或「查找所有引用」",
                        "素材栏顶部新增实时筛选框，支持按名称与简称快速定位角色、场景和道具素材（Esc 一键清空）",
                        "编辑器新增 Ctrl+D 一键复制当前块（完整保留 3D 构图与时长）以及 Alt+↑/↓ 键盘微调块顺序；构图台与构图大图预览新增一键「复制画面」（Ctrl+Shift+C），底边栏快捷键提示已同步更新",
                    ),
                    "en": (
                        "Double-click any sidebar asset card to open its full-resolution original image in a lightbox viewer (with a subtle usage hint above the list), supporting wheel zoom, pan, transparency checkerboard, ←/→ navigation, Copy Image (Ctrl+C), Edit Avatar, and Open Folder",
                        "Added sidebar clipboard workflows: press Ctrl+Shift+V (or click the header paste button / right-click blank space) to import copied images or screenshots directly; right-click any card to Copy Original Image or Find All References",
                        "Added a real-time filter box above the sidebar list to quickly locate characters, scenes, and props by name or alias (press Esc to clear)",
                        "Added Ctrl+D to duplicate the active block (preserving 3D composition & duration), Alt+↑/↓ to reorder blocks, and one-click Copy Image (Ctrl+Shift+C) in the Composition Desk and preview dialog, with updated bottom-bar shortcut hints",
                    ),
                    "ja": (
                        "左サイドバーの素材カードをダブルクリックして高解像度の原画をプレビュー可能に（一覧上部にヒント表示を追加）：ホイール拡縮・ドラッグ移動・透過市松模様・←/→切替・画像コピー（Ctrl+C）・アイコン編集・フォルダ表示に対応",
                        "クリップボード連携を追加：Ctrl+Shift+V（または上部ボタン／余白右クリック）でスクリーンショットやコピー画像を直接素材に追加、カード右クリックから「原画をコピー」「すべての引用を検索」が可能に",
                        "サイドバー上部にリアルタイム絞り込み欄を追加し、キャラ・背景・小物を名前や略称ですばやく検索可能に（Esc でクリア）",
                        "Ctrl+D で現在のブロックを 3D 構図・尺ごと複製、Alt+↑/↓ で順序移動、構図デスクとプレビューにワンクリック「画像をコピー」（Ctrl+Shift+C）を追加し、下部バーのショートカット案内を更新",
                    ),
                },
            ),
            (
                "fixed",
                {
                    "zh": (
                        "修复角色查找引用时同一镜头块因同时存在正文引用与 3D 构图绑定而被重复计数的问题，并为台词说话人与纯 3D 构图匹配补齐醒目高亮边框（全部替换仍会同步更新 3D 构图角色）",
                    ),
                    "en": (
                        "Fixed Character Mode reference search double-counting shots that referenced the same character in both text and 3D composition, and added clear highlight borders for dialogue speaker and 3D-only matches while keeping Replace All synced",
                    ),
                    "ja": (
                        "キャラクター検索で本文引用と 3D 構図の両方に含まれるカットが二重カウントされる問題を修正し、発言者や 3D 構図のみのヒットにもハイライト枠を追加（一括置換は引き続き 3D 構図も同期更新）",
                    ),
                },
            ),
        ),
    },
    {
        "version": "1.9.1",
        "date": "2026-12-27",
        "is_latest": False,
        "headline": {
            "zh": "俯视调度图比例调节与平移、单开防存档错乱自动唤起，以及构图台快捷键修复",
            "en": "Top-Down Map Zoom & Pan, Single-Instance Protection & Composition Desk Shortcut Fix",
            "ja": "俯瞰マップの倍率調整・移動、多重起動防止と自動復帰、構図デスクのショートカット修正",
        },
        "groups": (
            (
                "added",
                {
                    "zh": (
                        "构图台「俯视调度图」新增预览比例滑块（50%–400%）与一键居中重置，支持滚轮缩放、拖空白处或中键平移，并随倍率自适应显示精细网格与比例尺，多人与多道具布景不再挤在一起",
                        "新增单实例运行保护：程序已在运行时再次启动不会多开导致存档错乱，而是自动把原有窗口（包括最小化或隐藏在托盘中的窗口）直接拉到前台",
                    ),
                    "en": (
                        "Added a 50%–400% preview scale slider and one-click reset to the Composition Desk Top-Down Map, with wheel zoom, empty-space/middle-drag panning, and adaptive metric grid & scale bar so crowded scenes stay uncluttered",
                        "Added single-instance protection: launching the app while it is already running now restores and brings the existing window (including minimized or tray-hidden) straight to the front instead of opening a duplicate window",
                    ),
                    "ja": (
                        "構図デスクの俯瞰マップに 50%〜400% の倍率スライダーとワンクリック中央戻しを追加。ホイール拡縮・空白ドラッグ移動・自動グリッド／スケール表示で要素が多い場面も見やすく調整できます",
                        "多重起動防止を追加：すでに起動中に再実行した場合は二重起動せず、最小化やトレイ格納中の既存ウィンドウを自動で前面に復帰させます",
                    ),
                },
            ),
            (
                "fixed",
                {
                    "zh": (
                        "修复构图台内移动（G）、旋转（R）、缩放（S）、聚焦（F）、数字切页（1/2/3）、切镜（←/→）与撤销/重做快捷键失效的问题，并优化输入框与画布之间的点击切焦体验",
                    ),
                    "en": (
                        "Fixed Composition Desk shortcuts (G move, R rotate, S scale, F focus, 1/2/3 tabs, ←/→ shot navigation, Esc, and Undo/Redo) and improved focus switching between text inputs and the 3D/top-down canvases",
                    ),
                    "ja": (
                        "構図デスクのショートカット（G 移動 / R 回転 / S 拡縮 / F 注視 / 1・2・3 タブ切替 / ←・→ カット移動 / 元に戻す）が効かない不具合を修正し、入力欄からキャンバスへのフォーカス復帰を改善しました",
                    ),
                },
            ),
        ),
    },
    {
        "version": "1.9.0",
        "date": "2026-12-27",
        "is_latest": False,
        "headline": {
            "zh": "便携版一键自动升级、分镜序列图/表格导出、自定义布景预设、长剧本加速与 3D 构图穿帮自检",
            "en": "Portable Auto-Upgrade, Storyboard Batch/CSV Export, Custom Presets, Faster Long Scripts & 3D Framing Warnings",
            "ja": "ポータブル版自動更新、絵コンテ連番/CSV 出力、マイ配置保存、長編高速化と構図切れ警告",
        },
        "groups": (
            (
                "added",
                {
                    "zh": (
                        "绿色便携版现已支持一键自动升级：点击「立即退出并自动升级」后会自动解压覆盖程序文件并重启新版本，同时完整保留你的剧本与设置，同时仍保留手动打开文件夹入口",
                        "分镜表新增「导出序列 PNG」与「导出 CSV」：可按当前场次一键批量输出单镜参考图序列，以及用表格软件直接打开不乱码的 13 列分镜制片表",
                        "构图台新增「我的布景预设」：可把常用的机位、站位、景物、环境与主光保存下来跨剧本复用，套用时自动保留当前镜头角色绑定，并支持覆盖、重命名与删除",
                        "新增 3D 构图穿帮/出画自动告警：自动检测头顶裁切、肩部出框、镜头过近、人物画外或过肩前景丢失，实时提示在构图台摘要栏并写入外接剧本参考注释，方便外部助手写完后自己检查修正",
                    ),
                    "en": (
                        "Portable builds now support one-click auto-upgrade: exits, safely replaces program files, preserves all scripts and settings, cleans up the archive, and relaunches automatically (with Open Folder still available)",
                        "Added Export PNG Seq and Export CSV to Storyboard Overview for batch single-shot reference frames and Excel-friendly 13-column production sheets matching the active scene filter",
                        "Added Saved Stage Presets in the Composition Desk to store and reuse camera, actor blocking, prop, environment, and lighting setups across projects while keeping current cast slots intact (save, apply, overwrite, rename, delete)",
                        "Added automatic 3D framing warnings for clipped heads, clipped shoulders, overly tight close-ups, and offscreen/missing foreground actors—shown live in the Composition Desk and in mirror script notes for AI self-checking",
                    ),
                    "ja": (
                        "ポータブル版でもワンクリック自動更新に対応：終了後にプログラムだけを上書きして自動再起動し、台本や設定はそのまま保持（フォルダを開く操作も継続利用可）",
                        "絵コンテ一覧に「連番 PNG 出力」と「CSV 出力」を追加：選択シーンのカット連番画像と、表計算ソフトで文字化けしない 13 列制作表を一括出力",
                        "構図デスクに「マイステージ保存」を追加：カメラ・人物配置・小物・環境・照明を作品間で再利用でき、適用時も現在の配役を維持（保存・適用・上書き・改名・削除に対応）",
                        "頭頂切れ・肩の見切れ・近すぎ・画外・肩越し前景の消失を自動検出し、構図デスク下部と外部連携メモに警告を表示して AI の自己修正をサポート",
                    ),
                },
            ),
            (
                "improved",
                {
                    "zh": (
                        "长剧本打开与滚动更流畅：折叠场次改为展开时再加载与排版，构图缩略图启用快速缓存与分帧绘制，几十场戏也能顺畅操作",
                        "人物身高缩放范围放宽至 0.50–1.35，方便准确呈现 Q 版、儿童与高大角色的体型差，并在协作说明文档中补全了灰模尺寸、真实视角换算、过肩示例与朝向提示",
                        "拆分整理构图台内部模块，界面交互与快捷键完全保持不变，后续维护更清爽稳定",
                    ),
                    "en": (
                        "Long scripts load and scroll noticeably smoother thanks to lazy mounting for collapsed scenes and viewport-prioritized cached thumbnail rendering",
                        "Expanded character height scale to 0.50–1.35 for chibi, child, and tall proportions, and enriched the collaboration guide with mannequin dimensions, exact lens math, facing rules, and a verified over-the-shoulder example",
                        "Modularized the Composition Desk internals cleanly with identical controls and shortcuts for easier future updates",
                    ),
                    "ja": (
                        "折りたたみシーンの遅延読み込みとサムネイルのキャッシュ・分割描画により、長編台本の読み込みとスクロールを高速化",
                        "キャラクターの身長倍率を 0.50–1.35 に拡大してデフォルメ・子ども・長身キャラを表現しやすくなり、連携ガイドに人体寸法・正確な画角計算・向きルール・肩越し例を追記",
                        "構図デスク内部を整理・分割し、操作性をそのままに今後の保守性を向上",
                    ),
                },
            ),
        ),
    },
    {
        "version": "1.8.0",
        "date": "2026-12-26",
        "is_latest": False,
        "headline": {
            "zh": "Blender 式 3D 构图操作、体积减半、更新安装包自动清理与手动清缓存",
            "en": "Blender-Style 3D Desk Controls, ~50% Smaller Package & Update Cache Cleanup",
            "ja": "Blender 風 3D 構図操作、容量約半減、更新ファイル自動削除とキャッシュ整理",
        },
        "groups": (
            (
                "added",
                {
                    "zh": (
                        "构图台统一改为更直观的三维坐标系（红 X 左右、绿 Y 前后、蓝 Z 上下），补齐人物三轴与离地垂线，旧工程打开自动兼容",
                        "新增熟悉的 G / R / S / F 模态快捷键：按 G 水平移动（可按 X/Y/Z 锁轴或按 Shift+轴锁面，并显示彩色延长参考线）、R 旋转、S 缩放、F 聚焦，支持直接输数字、Shift 微调、Ctrl 吸附，左键或回车确认、右键或 Esc 取消；顶部实时显示当前操作状态徽章",
                        "右侧面板改为可折叠卡片（默认仅展开常用构图模板，折叠栏带实时摘要并记住展开状态），镜头页新增远景 / 全身 / 七分 / 半身 / 近景 / 特写 6 档快捷景别按钮",
                        "外接剧本镜像的构图标记下方自动附带只读物理景别摘要注释，方便外部工具快速了解画面景别",
                        "更新后自动清理残留的旧安装包、便携包与长时间未完成的临时文件（并自动删掉空文件夹）；设置页「软件更新」新增实时缓存占用提示与一键「清理缓存」按钮",
                    ),
                    "en": (
                        "Unified the Composition Desk to an intuitive upright coordinate system (red X left/right, green Y depth, blue Z height) with floor axes and vertical drop lines, transparently compatible with older projects",
                        "Added Blender-style G / R / S / F modal controls: G moves on the ground plane (with X/Y/Z axis lock, Shift+axis plane lock, and colored guide lines), R rotates, S scales, F focuses, with direct numeric typing, Shift precision, Ctrl snap, click/Enter to confirm, and right-click/Esc to cancel, paired with a live mode badge",
                        "Redesigned the right inspector into collapsible section cards with live summary badges (only Framing Templates open by default, state remembered), and added 6 one-click shot-size pills (Extreme Wide through Close-Up) in the Camera tab",
                        "Added read-only physical framing summary comments under composition markers in external mirror scripts so collaborators can read shot size at a glance",
                        "Added automatic post-upgrade cleanup of old installers, portable archives, stale partial downloads, and empty cache folders, plus a live cache readout and one-click Clear Cache button in Settings → Software Updates",
                    ),
                    "ja": (
                        "構図デスクの座標を直感的な形式（赤 X 左右・緑 Y 奥行き・青 Z 高さ）に統一し、人物の 3 軸と地面への垂線を追加。旧プロジェクトもそのまま互換",
                        "Blender 風の G / R / S / F 操作を追加：G 移動（X/Y/Z 軸固定・Shift+軸の平面固定・カラー補助線付き）、R 回転、S 拡縮、F フォーカス。数値直接入力・Shift 微調整・Ctrl スナップ・左クリック/Enter 確定・右クリック/Esc キャンセルに対応し、上部にモード表示バッジを新設",
                        "右パネルを折りたたみカード化し（初期状態はよく使う構図テンプレートのみ展開、各欄に要約バッジ・開閉状態を保存）、カメラタブに遠景〜アップの 6 段階クイックサイズボタンを追加",
                        "外部連携用台本の構図マーク下に、読み取り専用の物理サイズ要約コメントを自動付与",
                        "アップデート後の古いインストーラーや一時ファイル・空フォルダを自動削除する機能と、設定の「ソフトウェア更新」内に容量表示と「キャッシュ削除」ボタンを追加",
                    ),
                },
            ),
            (
                "improved",
                {
                    "zh": (
                        "精简移除打包时误带的冗余组件与无关语言包，安装包和绿色便携包体积接近减半，下载与解压更快，功能完全不变",
                        "构图台底部画面摘要与快捷键提示栏改为固定三行高度排版，拖动或调整物体时画面不再上下抖动",
                    ),
                    "en": (
                        "Trimmed unused bundled components and extra language packs so both the installer and portable package are nearly half their previous size—faster to download and extract with identical features",
                        "Locked the Composition Desk bottom spatial preview and shortcut bar to a fixed 3-line layout with zero vertical jitter during dragging or transforms",
                    ),
                    "ja": (
                        "不要な同梱コンポーネントと未使用言語パックを整理し、インストーラー・ポータブル版ともに容量をほぼ半減。機能はそのままでダウンロード・展開が高速化",
                        "構図デスク下部の空間サマリーと操作ヒント欄を固定 3 行レイアウトに変更し、ドラッグや変形中のがたつきを解消",
                    ),
                },
            ),
        ),
    },
    {
        "version": "1.7.0",
        "date": "2026-12-26",
        "is_latest": False,
        "headline": {
            "zh": "分镜总览与长图导出、镜头时长、运镜主光、构图交互打磨与角色拖拽排序",
            "en": "Storyboard Sheet, Shot Durations, Motion & Lighting, 3D Desk UX & Cast Reorder",
            "ja": "絵コンテ一覧・長画像出力、尺管理、動きと照明、構図操作改善とキャラ並替",
        },
        "groups": (
            (
                "added",
                {
                    "zh": (
                        "构图台新增上一镜 / 下一镜快速切换与「沿用上镜布景」（保留当前机位，一键复制人物站位、景物、环境与主光），底部加入清爽的快捷键提示栏",
                        "新增 8 种常用运镜与 6 种摄影棚主光（含逆光轮廓），3D 画面实时光影预览、俯视调度图显示运镜轨迹箭头，并同步写入空间摘要与外接剧本",
                        "顶栏新增「分镜表」总览弹窗：支持按场次筛选、3 / 4 列切换、显示台词描写、直达 3D 构图，并可一键导出高清分镜长图 PNG（含导出后打开目录）",
                        "镜头与构图行支持标注单镜时长，场次标题与底部状态栏自动汇总总时长，随可分享剧本无损保存与还原",
                        "左侧角色库支持直接拖拽卡片调整顺序（不影响拖入外部图片新建角色），并支持一步撤销",
                    ),
                    "en": (
                        "Added previous/next shot navigation and Inherit Previous Stage in the Composition Desk (copying actors, props, environment, and lighting while keeping the current camera), plus a clean bottom shortcut bar",
                        "Added 8 camera motions and 6 studio lighting moods (including rim backlight) with live 3D shading, top-down motion arrows, and synced spatial summaries for AI workflows",
                        "Added a Storyboard Overview dialog from the top bar with scene filtering, 3/4-column layouts, optional captions, one-click jump to 3D Composition, and high-res storyboard PNG sheet export with Open Folder",
                        "Added per-shot duration planning on camera and composition cards with automatic scene and total duration rollups, preserved losslessly in shareable scripts",
                        "Added drag-and-drop card reordering in the character sidebar while preserving external image drops, undoable in one step",
                    ),
                    "ja": (
                        "構図デスクに前後カット切替と「前カット継承」（現在のカメラを維持して人物配置・小物・環境・照明をコピー）を追加し、下部に操作ショートカット欄を新設",
                        "8 種のカメラワークと 6 種のスタジオ照明（逆光リムライト対応）を追加。3D 画面へのリアルタイム反映、俯瞰マップの動き矢印、空間サマリー連携に対応",
                        "上部バーに「絵コンテ一覧」ダイアログを追加：シーン絞込、3/4 列切替、セリフ・描写表示、3D 構図への直接移動、高解像度 PNG 長画像書き出し（フォルダを開く付き）",
                        "各カットに秒数を設定可能になり、シーン見出しと下部バーで合計尺を自動集計。共有台本形式でもそのまま保存・復元",
                        "左のキャラクター欄でカードをドラッグして並び替え可能（外部画像のドロップ追加も維持、1 ステップで元に戻せる）",
                    ),
                },
            ),
            (
                "improved",
                {
                    "zh": (
                        "构图台新增「视角 / 移物」双模式：默认左键即使点到模型也能顺畅旋转视角避免误拖，纯点击选中、Alt+左键或按 G 切换移物；点击空白处或按 Esc 可取消高亮，并保留在撤回记录中",
                        "新增 3D 橙色外轮廓高亮与左上角选中物体 / 绑定角色卡提示，即使视角看不到脚下也能一眼看清当前选中对象",
                        "构图台放大后紧贴主窗口边界，拖动标题栏会带动主窗口与构图台同步移动（最大化时拖下自动还原并保持贴合）；紧凑小窗也会跟随主窗口移动且不会跑出边界",
                        "分镜总览与构图预览弹窗均补齐毛玻璃背景虚化，从预览跳转到构图台时过渡自然不闪烁",
                    ),
                    "en": (
                        "Added View / Move dual modes in the Composition Desk: default left-drag always orbits smoothly without accidentally moving models, click selects, Alt+drag or G moves; clicking empty space or pressing Esc clears the highlight cleanly and stays in undo history",
                        "Added a crisp 3D amber silhouette outline and a top-left selection/character card so you always know what is selected even when the floor ring is out of view",
                        "Locked the expanded Composition Desk to the main window frame so dragging its title bar moves both together (restoring smoothly if maximized), while compact mode tracks the main window and stays inside its bounds",
                        "Added frosted-glass backdrop blur to both the Storyboard Overview and Composition Preview dialogs with seamless handoff into the Composition Desk",
                    ),
                    "ja": (
                        "構図デスクに「視点 / 移動」2 モードを追加：標準の左ドラッグはモデル上でも誤移動せず視点回転でき、クリックで選択、Alt+ドラッグまたは G で移動。余白クリックや Esc で選択解除でき、アンドゥ履歴にも保持",
                        "足元のリングが見えない角度でも分かりやすい 3D オレンジ輪郭ハイライトと、左上の選択対象・キャラカード表示を追加",
                        "拡大表示中の構図デスクをメインウィンドウにぴったり連動させ、タイトルバーのドラッグで両方まとめて移動可能に（最大化中は自動で通常サイズへ戻しつつ密着）。通常サイズもメイン枠内に追従",
                        "絵コンテ一覧と構図プレビューの背景にすりガラスぼかしを適用し、構図デスクへの切り替えも違和感なく連携",
                    ),
                },
            ),
        ),
    },
    {
        "version": "1.6.0",
        "date": "2026-12-25",
        "is_latest": False,
        "headline": {
            "zh": "全新 3D 灰模构图台、20 种细分动作与神态、窗内撤回与一键放大",
            "en": "3D Clay Composition Desk, 20 Poses & Moods, Desk Undo & Expand",
            "ja": "新 3D 構図デスク、20 種のポーズと表情、個別アンドゥ・拡大表示",
        },
        "groups": (
            (
                "added",
                {
                    "zh": (
                        "全新 3D 灰模构图台：立体摄影棚视图搭配右侧俯视调度图，支持 1–4 人同框、自定义简单景物与 10 套物理机位模板，旧版构图打开自动无损升级",
                        "更顺手的机位与参数调节：机位位置与角度彼此独立互不干扰，参数栏按住左右拖动、单击输入精确数值、右键一键复原；支持在 3D 画面直接拖动人物与景物站位，新增人物自动避开重叠",
                        "6 大基础体态 × 20 种细分动作 × 8 种神态（涵盖站立、行进、坐姿、蹲姿、侧倚、躺姿，含抱胸、奔跑、抱膝、单膝跪地、仰卧、侧卧、半躺撑肘与闭目等），采用胶囊分组卡片与神态网格，点选直达",
                        "构图台新增独立撤回 / 重做（含重置视角与单次拖拽合并），标题栏支持一键放大至主窗口大小并记住偏好",
                    ),
                    "en": (
                        "New 3D Clay Composition Desk pairing a studio viewfinder with a top-down blocking map, supporting 1–4 mannequins, simple studio props, 10 framing presets, and lossless automatic upgrade for legacy compositions",
                        "Cleaner camera and parameter controls: camera position and rotation stay independent, fields scrub horizontally on drag, accept typed values on click, and reset on right-click; drag actors and props directly in 3D view with overlap-free spawning",
                        "6 base postures × 20 articulated poses × 8 expressions (standing, walking, sitting, crouching, leaning, lying — including crossed arms, running, hugging knees, kneeling, supine, side curl, elbow prop, and closed eyes) presented in clean capsule cards without dropdown clutter",
                        "Added internal Undo / Redo inside the Composition Desk (including Reset View and coalesced drags) plus a one-click Expand/Restore toggle matching the main window size and remembering your preference",
                    ),
                    "ja": (
                        "立体スタジオ画面と俯瞰マップを備えた新 3D 構図デスク：1〜4 人の配置、シンプルな小物、10 種の物理プリセットに対応し、旧版の構図も自動で引き継ぎ",
                        "位置と向きを独立操作できるカメラ制御と、ドラッグ調整・クリック数値入力・右クリック復元に対応した数値欄；3D 画面上で人物や小物を直接動かせ、追加時は自動で重なりを回避",
                        "6 つの基本姿勢 × 20 種の詳細ポーズ × 8 種の表情（立ち・歩行・座り・しゃがみ・寄り・横臥、腕組み・走り・体育座り・片膝立ち・仰向け・横向き寝・肘つき・閉目など）をドロップダウン不要の整理されたボタンカードで直感的に選択",
                        "構図デスク専用の元に戻す・やり直す（視点リセットや連続ドラッグまとめ対応）と、メイン画面サイズへ拡大・記憶できるボタンを追加",
                    ),
                },
            ),
            (
                "improved",
                {
                    "zh": (
                        "实时空间摘要与外接指令同步升级，更清晰传达机高、焦段、景别、站位、细微动作与神态，兼容旧工程与镜像台本双向同步",
                    ),
                    "en": (
                        "Upgraded live spatial summaries and external instructions to convey height, lens, shot size, blocking, detailed poses, and moods clearly while staying compatible with older projects and mirror scripts",
                    ),
                    "ja": (
                        "空間サマリーと外部連携の内容を強化し、カメラ高・焦点距離・サイズ・立ち位置・詳細ポーズ・表情を正確に伝達（旧プロジェクト・ミラー台本とも互換）",
                    ),
                },
            ),
        ),
    },
    {
        "version": "1.5.0",
        "date": "2026-12-25",
        "is_latest": False,
        "headline": {
            "zh": "查找与角色一键替换、可分享剧本、历史快照与全面提速",
            "en": "Find & Character Swap, Shareable Scripts, Snapshots & Polish",
            "ja": "検索・キャラ一括置換、共有台本、履歴スナップショットと高速化",
        },
        "groups": (
            (
                "added",
                {
                    "zh": (
                        "新增全剧本查找与替换：文字模式可同时查找正文与角色引用胶囊，角色模式支持一键替换引用胶囊、台词说话人与构图台站位，均可一键撤销",
                        "导出新增「熙云剧本台可分享格式」，去除本机图片路径便于分享；左上角项目列表新增「导入」一键还原完整剧本结构与构图",
                        "新增项目历史快照：自动滚动保留最近 8 份轻量备份，支持手动创建快照与一键安全恢复",
                        "设置页新增可查看、可自定义的导演与分镜风格预设（通用 / 日漫 / 电影 / 短剧 / 自定义），同步作用于内置与外接 AI",
                        "启动或切换剧本时，若检测到外接工具修改过镜像剧本，会温和提示并让你选择导入、保留或稍后处理",
                    ),
                    "en": (
                        "Added script-wide Find & Replace: Text mode searches prose and inline character mentions together, while Character mode swaps mentions, speakers, and Composition Desk roles in one undoable step",
                        "Added Shareable XiyunScriptDesk export (without local image paths) and an Import button in the project switcher to restore complete structure and compositions",
                        "Added rolling Project Snapshots keeping up to 8 lightweight backups with manual snapshot creation and safe one-click restore",
                        "Added viewable and customizable Director Style presets (Balanced / Anime / Film / Short Drama / Custom) synced across built-in and external AI workflows",
                        "Added gentle prompts on startup or project switch when external edits are detected in the mirror script",
                    ),
                    "ja": (
                        "台本全体の検索・置換を追加：文字モードは本文とキャラ参照を同時検索し、キャラモードは参照・話者・構図デスク配置を一括置換（一括で元に戻す対応）",
                        "ローカル画像パスを除いた共有形式の書き出しと、プロジェクト一覧からの「インポート」復元に対応",
                        "直近 8 件の軽量バックアップを自動保持する履歴スナップショットを追加し、手動保存とワンクリック復元に対応",
                        "内蔵・外部 AI の両方に同期する演出スタイルプリセット（標準 / アニメ / 映画 / ショートドラマ / カスタム）を追加",
                        "起動・切替時に外部ツールで更新されたミラー台本があれば、取り込み・保持・後で確認を選べる案内を表示",
                    ),
                },
            ),
            (
                "improved",
                {
                    "zh": (
                        "导出成功弹窗新增「打开导出目录」按钮，保存后可直接打开文件夹查看",
                        "本地保存的接口密钥升级为系统当前用户加密保护，旧版配置打开时自动无感升级",
                        "全面优化弹窗阴影与图片缓存管理，界面切换、长时使用与卡片展开收起更加轻快流畅",
                    ),
                    "en": (
                        "Added an Open Folder button right inside the export success dialog",
                        "Upgraded locally saved API keys with current-user Windows encryption, automatically migrating older configs",
                        "Replaced heavy dialog shadows and added bounded caches for noticeably smoother card toggling and long sessions",
                    ),
                    "ja": (
                        "書き出し完了画面に「フォルダを開く」ボタンを追加",
                        "ローカル保存の API キーを Windows ユーザー暗号化で保護し、旧設定も自動で安全に移行",
                        "ダイアログの影描画とキャッシュ管理を見直し、カード開閉や長時間利用がさらに軽快に",
                    ),
                },
            ),
            (
                "fixed",
                {
                    "zh": (
                        "彻底修复导出、设置等弹窗下拉框偶发变透明不显示的问题，现已支持再次点击收起且截图不消失",
                        "修复关于页开发日志默认未全部收起、按钮文字判断错误以及单卡收起卡顿的问题",
                    ),
                    "en": (
                        "Fixed dropdown menus in frameless dialogs occasionally turning transparent; they now toggle cleanly and remain visible during screenshots",
                        "Fixed the About changelog default collapsed state, Expand/Collapse All button logic, and card collapse lag",
                    ),
                    "ja": (
                        "枠なし画面のドロップダウンが透明になる不具合を修正し、再クリック開閉とスクショ保持に対応",
                        "「このアプリについて」の開発履歴が初期状態で折りたたまれない問題、一括開閉ボタン判定、折りたたみ時の重さを修正",
                    ),
                },
            ),
        ),
    },
    {
        "version": "1.4.1",
        "date": "2026-12-24",
        "is_latest": False,
        "headline": {
            "zh": "场景导航、标题自适应与剧本复制",
            "en": "Scene Navigation, Auto-Sizing Headers & Script Duplication",
            "ja": "シーン移動・見出し自動調整・台本複製",
        },
        "groups": (
            (
                "added",
                {
                    "zh": (
                        "右下角新增悬浮场景目录，支持关键词筛选并一键跳转到指定场景",
                        "新增一键全部展开 / 收起所有场景，长剧本浏览更省心",
                        "左上角项目列表新增「复制剧本」，可选完整复制或只带走角色与素材开新剧本",
                        "设置「关于」页面内置完整版本开发日志，随时查看历次更新",
                    ),
                    "en": (
                        "Added a floating scene directory at the bottom-right with quick search and one-click jump",
                        "Added one-click Expand All / Collapse All scenes for easier browsing of long scripts",
                        "Added Duplicate Script in the project switcher: copy everything or carry over cast & assets only",
                        "Added this built-in changelog inside Settings -> About to browse every past update",
                    ),
                    "ja": (
                        "右下にフローティングのシーン一覧を追加し、キーワード検索とワンクリック移動に対応",
                        "すべてのシーンを一括で展開・折りたたみするボタンを追加",
                        "プロジェクト一覧に台本複製を追加し、丸ごと複製またはキャラ素材のみ引き継ぎを選択可能に",
                        "設定の「このアプリについて」に開発履歴を内蔵し、過去の更新をいつでも確認可能に",
                    ),
                },
            ),
            (
                "improved",
                {
                    "zh": (
                        "场景的地点与时间输入框会随文字自动伸展，不再挤在固定小框里，悬停可看全文",
                        "场景目录在全收起状态下依然随时可用，并清晰显示各场次条目数量",
                    ),
                    "en": (
                        "Scene location and time fields now expand automatically with your text, with full-text tooltips on hover",
                        "The scene directory stays accessible even when all scenes are collapsed and shows item counts clearly",
                    ),
                    "ja": (
                        "シーンの場所・時間入力欄が文字数に応じて自動で伸びるようになり、ホバーで全文を表示",
                        "全シーンを折りたたんだ状態でもシーン一覧ボタンが常に使え、各件数を見やすく表示",
                    ),
                },
            ),
        ),
    },
    {
        "version": "1.4.0",
        "date": "2026-12-23",
        "is_latest": False,
        "headline": {
            "zh": "外接 AI 协作、构图台焕新与场景快捷删除",
            "en": "External AI Collaboration, Redesigned Composition Desk & Scene Delete",
            "ja": "外部 AI 連携・構図デスク刷新・シーン削除確認",
        },
        "groups": (
            (
                "added",
                {
                    "zh": (
                        "支持外接本地与网页端订阅制 AI 助手：本地改稿自动同步回剧本，网页回复一键复制回写，均可一键撤销",
                        "外接指令自动附带参考图与本地技能模板位置，切换写稿和写提示词更顺畅",
                        "删除包含内容的场景时弹出确认选项，可选择连同内容整场删除或仅删除场景标题行",
                        "镜头预设新增「摇镜」与「跟镜」，覆盖更常用的运镜表达",
                    ),
                    "en": (
                        "Added external collaboration for local and web subscription AI tools with live sync or clipboard write-back and one-step undo",
                        "External handoff instructions automatically include reference image and local template locations",
                        "Deleting a scene with content now asks whether to remove the whole scene or keep its inner items",
                        "Added Pan and Tracking to the camera preset list",
                    ),
                    "ja": (
                        "ローカル・Web の外部 AI 連携に対応し、自動同期やクリップボード取り込みと一括元に戻すが可能に",
                        "外部 AI 向け指示に参考画像やローカルテンプレートの案内先を自動添付",
                        "中身のあるシーンを削除する際、丸ごと削除するか見出しのみ削除するか選択可能に",
                        "カメラプリセットに「パン」と「トラッキング」を追加",
                    ),
                },
            ),
            (
                "improved",
                {
                    "zh": (
                        "构图台右侧全面改版为「构图 / 背景 / 主体 / 前景」四个分页，并带实时填写状态圆点",
                        "导出提示词文本只保留纯净正文，说明文字不再混进文件里",
                        "优化 AI 创作引导方式，鼓励自然混排镜头、描写、构图与台词，减少生硬限制",
                    ),
                    "en": (
                        "Redesigned the Composition Desk inspector into 4 clean tabs (Framing / Background / Subject / Foreground) with fill indicators",
                        "Exported prompt text files now contain only clean prompt content without extra notes mixed in",
                        "Refined AI scriptwriting guidance to encourage a more natural mix of shots, direction, framing, and dialogue",
                    ),
                    "ja": (
                        "構図デスク右側を「構図・背景・被写体・前景」の 4 タブに刷新し、入力状況ドットを表示",
                        "書き出したプロンプトテキストには本文のみを残し、補足メモを分離",
                        "AI の台本作成ガイドを見直し、カット・描写・構図・セリフをより自然に織り交ぜられるよう改善",
                    ),
                },
            ),
            (
                "fixed",
                {
                    "zh": (
                        "修复构图台在部分窗口宽度或界面缩放比例下右侧内容超出边界的问题",
                    ),
                    "en": (
                        "Fixed right-edge clipping in the Composition Desk at certain window widths and display scales",
                    ),
                    "ja": (
                        "一部のウィンドウ幅や表示倍率で構図デスク右側がはみ出す不具合を修正",
                    ),
                },
            ),
        ),
    },
    {
        "version": "1.3.0",
        "date": "2026-12-22",
        "is_latest": False,
        "headline": {
            "zh": "可视化构图台、AI 改稿同步与全新对话体验",
            "en": "Visual Composition Desk, AI Script Sync & Upgraded Chat",
            "ja": "ビジュアル構図デスク・AI 編集同期・チャット刷新",
        },
        "groups": (
            (
                "added",
                {
                    "zh": (
                        "推出独立可视化构图台：内置 10 套构图模板、5 档人物入镜比例、多人同框与丰富的背景前景预设，支持导出图片和卡片悬停查看大图",
                        "AI 输入栏新增「编辑剧本」开关，开启后可将 AI 润色或创作的内容预览并一键回写到剧本，还能同步生成构图台内容",
                        "参考图改为由你手动勾选并自由调整发送顺序，构图示意图默认不混入视频参考图",
                        "AI 对话升级为左右气泡布局，新增划词引用提问、鼠标悬停删除单轮对话与长提示词悬浮复制按钮",
                        "AI 接口设置新增上下文长度、最大输出、历史轮数、超时时间等更多常用参数",
                    ),
                    "en": (
                        "Launched the standalone Visual Composition Desk with 10 templates, 5 character shot sizes, multi-character staging, rich presets, PNG export, and hover-zoom previews",
                        "Added an Edit Script toggle in the AI bar to preview and apply AI revisions directly into your script and sync compositions",
                        "Reference images are now manually selected and ordered by you; composition diagrams stay excluded by default",
                        "Upgraded AI chat to left/right bubbles with text-selection quote reply, hover-only turn delete, and a floating copy button on long prompts",
                        "Expanded AI settings with context length, max output, history depth, timeout, and extra instructions",
                    ),
                    "ja": (
                        "独立したビジュアル構図デスクを追加（10 種のテンプレート・5 段階の人物サイズ・複数人配置・豊富なプリセット・画像書き出し・拡大プレビュー）",
                        "AI 入力欄に「台本編集」スイッチを追加し、提案内容をプレビュー付きで台本と構図デスクへ反映可能に",
                        "参考画像を手動選択・並べ替えできる方式へ変更し、構図図解は初期状態で混入しないよう保護",
                        "AI チャットを左右吹き出し形式に刷新し、選択引用・ホバーでの 1 ターン削除・長文プロンプトの追従コピーボタンを追加",
                        "AI 設定にコンテキスト長・最大出力・履歴件数・タイムアウトなどの詳細項目を追加",
                    ),
                },
            ),
            (
                "improved",
                {
                    "zh": (
                        "打开构图台时自动加入柔和背景虚化与悬浮阴影，窗口层次更分明",
                        "右下角上下定位箭头会根据滚动位置自动显隐，减少多余遮挡",
                        "Windows 安装程序与卸载列表统一显示中文名「熙云剧本台」",
                    ),
                    "en": (
                        "Added frosted backdrop blur and soft elevation behind the Composition Desk for clearer depth",
                        "Bottom-right scroll arrows now appear and hide automatically based on scroll position",
                        "The Windows installer and uninstall entry now display the proper localized app name",
                    ),
                    "ja": (
                        "構図デスク表示時に背景を柔らかくぼかす演出を追加し、見やすさを向上",
                        "右下の移動ボタンがスクロール位置に応じて自動で表示・非表示になるよう改善",
                        "Windows インストーラーの表示名を分かりやすいアプリ名に統一",
                    ),
                },
            ),
            (
                "fixed",
                {
                    "zh": (
                        "修复 AI 生成提示词时容易误带自定义角色名的问题",
                        "修复部分下拉菜单偶发点击失灵、关闭图标残留以及点击虚化背景误关遮罩的问题",
                    ),
                    "en": (
                        "Fixed AI prompts accidentally including custom character names",
                        "Fixed occasional unresponsive dropdowns, lingering close-icon highlights, and clicking the blur backdrop dismissing the overlay",
                    ),
                    "ja": (
                        "AI プロンプトに独自のキャラ名が混ざってしまう問題を修正",
                        "ドロップダウンが反応しにくい現象や閉じるアイコンの表示残り、背景クリック時の不具合を修正",
                    ),
                },
            ),
        ),
    },
    {
        "version": "1.2.0",
        "date": "2026-12-21",
        "is_latest": False,
        "headline": {
            "zh": "全软件流畅度提速与界面语言统一",
            "en": "Major Speed Boost & Consistent Interface Language",
            "ja": "動作の大幅高速化と言語表示の統一",
        },
        "groups": (
            (
                "improved",
                {
                    "zh": (
                        "大幅提升切换角色、新增条目、连续打字、加载高清头像与自动保存时的响应速度，操作更跟手",
                        "优化弹窗阴影与侧栏聚焦刷新方式，滚动与切换页面更加轻快",
                    ),
                    "en": (
                        "Significantly improved responsiveness when switching characters, adding items, typing, loading avatars, and auto-saving",
                        "Lighter popup shadows and smarter sidebar updates make scrolling and switching views noticeably smoother",
                    ),
                    "ja": (
                        "キャラ切替・項目追加・文字入力・アイコン読み込み・自動保存の応答速度を大幅に改善",
                        "ポップアップやサイドバーの描画を見直し、画面操作全体がより軽快に",
                    ),
                },
            ),
            (
                "fixed",
                {
                    "zh": (
                        "修复输入框右键菜单与系统提示偶发中英文混杂的问题",
                        "打通输入框右键菜单里的撤销与重做，与全局历史步骤保持一致",
                    ),
                    "en": (
                        "Fixed mixed-language items appearing in right-click menus and standard dialog prompts",
                        "Connected right-click Undo and Redo in text fields to the full editing history",
                    ),
                    "ja": (
                        "右クリックメニューや確認画面で言語が混在する問題を修正",
                        "入力欄の右クリックメニューから全体の元に戻す・やり直しが使えるよう修正",
                    ),
                },
            ),
        ),
    },
    {
        "version": "1.1.0",
        "date": "2026-12-21",
        "is_latest": False,
        "headline": {
            "zh": "内置 AI 助手、构图条目与多语言托盘支持",
            "en": "Built-In AI Assistant, Composition Blocks & System Tray",
            "ja": "内蔵 AI アシスタント・構図項目・多言語＆トレイ対応",
        },
        "groups": (
            (
                "added",
                {
                    "zh": (
                        "新增可折叠 AI 助手侧栏，支持接入云端与本地模型、看图参考、多段对话历史记录与一键导出提示词",
                        "新增技能模板管理与直接导入，对话中途随时输入「@」即可叠加调用多个模板",
                        "新增第 6 类「构图」剧本块与 10 套常用构图预设，镜头和构图标签升级为一体化下拉胶囊",
                        "新增日语界面与跟随系统语言 / 深浅色主题设置，并加入「关于」页面",
                        "关闭主窗口默认最小化到系统托盘，随时点击恢复（可在设置中调整）",
                    ),
                    "en": (
                        "Added a collapsible AI assistant supporting cloud and local models, image references, chat history, and one-click prompt export",
                        "Added skill template management and direct file import; type @ anytime to layer multiple templates",
                        "Added Composition as the 6th block type with 10 presets and unified dropdown pills for camera and composition tags",
                        "Added Japanese UI, automatic system language/theme detection, and the About page",
                        "Closing the window now minimizes to the system tray by default (configurable in Settings)",
                    ),
                    "ja": (
                        "折りたたみ式 AI アシスタントを追加（クラウド・ローカルモデル対応、画像参照、履歴保存、プロンプト書き出し）",
                        "スキルテンプレートの管理と直接インポートに対応し、会話の途中で @ を打って複数併用可能に",
                        "6 種類目の「構図」ブロックと 10 種のプリセット、一体型ドロップダウンピルを追加",
                        "日本語表示・システム言語およびテーマ自動追従・「このアプリについて」ページを追加",
                        "ウィンドウを閉じると初期設定でシステムトレイへ格納されるように（設定で変更可能）",
                    ),
                },
            ),
            (
                "improved",
                {
                    "zh": (
                        "添加条目的操作栏移至顶部常驻，长剧本添加新内容后自动平滑滚到对应位置",
                        "AI 侧栏宽度可自由拖拽并固定保持，不再随窗口缩放乱变",
                        "AI 回复在生成过程中实时排版显示，下拉菜单支持再次点击收起且截图时不会自动关闭",
                    ),
                    "en": (
                        "Pinned the block creation bar at the top with smooth scrolling when adding items to long scripts",
                        "AI drawer width can now be resized freely and stays locked when resizing the main window",
                        "AI replies format live while streaming, and dropdown menus toggle cleanly while staying visible during screenshots",
                    ),
                    "ja": (
                        "項目追加バーを上部に常駐化し、長い台本へ追加した際は自動で滑らかにスクロール",
                        "AI サイドバーの幅を自由に調整して固定保持できるよう改善",
                        "AI の返答をリアルタイムで整形表示し、メニューは再クリック開閉とスクショ撮影時の保持に対応",
                    ),
                },
            ),
        ),
    },
    {
        "version": "1.0.0",
        "date": "2026-12-21",
        "is_latest": False,
        "headline": {
            "zh": "熙云剧本台首个正式版",
            "en": "First Official Release of XiyunScriptDesk",
            "ja": "XiyunScriptDesk 初の正式リリース",
        },
        "groups": (
            (
                "added",
                {
                    "zh": (
                        "打造无边框原生桌面写作工作台，支持暖纸浅色与柔灰暗色双主题以及自由调节界面大小",
                        "推出悬浮场景卡片与五类剧本块（正文、台词、描写 / 旁白、镜头、场景），支持跨场景拖拽整理",
                        "支持拖入图片快速创建角色、社媒风格 1:1 头像框选裁切，以及句子中随时插入角色引用",
                        "内置角色聚焦高亮、纯台词预览、实时字数与场次统计、多步撤销重做与多种格式导出",
                        "所有剧本直接按项目名称保存在本地目录，并内置云端自动检查更新与便捷安装方式",
                    ),
                    "en": (
                        "Built a native frameless desktop workspace with Warm Paper Light / Soft Gray Dark themes and live UI scaling",
                        "Introduced floating scene cards and five core block types (Text, Dialogue, Direction, Camera, Scene) with cross-scene dragging",
                        "Added drag-to-create characters, 1:1 avatar framing cropper, and inline character mentions anywhere in a line",
                        "Included character focus highlighting, dialogue-only preview, live counts, multi-step undo/redo, and document export",
                        "Projects save locally under readable folder names with built-in cloud update checks and easy installation",
                    ),
                    "ja": (
                        "フレームレスのネイティブデスクトップ作業画面に、ライト / ダークの 2 テーマと表示倍率調整を搭載",
                        "浮かぶシーンカードと 5 種の基本ブロック（本文・セリフ・描写・カメラ・シーン）およびシーン間ドラッグに対応",
                        "画像ドロップでのキャラ作成、1:1 アイコントリミング、文章中へのキャラ参照挿入を実装",
                        "キャラ強調表示・セリフのみ表示・文字数とシーン数集計・複数回の元に戻す / やり直し・書き出し機能を搭載",
                        "プロジェクト名そのままのローカル保存とクラウド自動更新チェックに対応",
                    ),
                },
            ),
        ),
    },
)


def _pick_lang(lang: str) -> str:
    if lang in ("zh", "en", "ja"):
        return lang
    return "en"


def get_changelog_entries(lang: str = "zh") -> List[ChangelogEntry]:
    """Return all changelog entries localized for *lang*, ordered newest-first."""
    code = _pick_lang(lang)
    result: List[ChangelogEntry] = []
    for raw in _RAW_CHANGELOG:
        headline_map = raw["headline"]
        assert isinstance(headline_map, dict)
        raw_groups = raw["groups"]
        assert isinstance(raw_groups, tuple)
        groups: List[ChangelogGroup] = []
        for kind, items_map in raw_groups:
            localized_items = items_map.get(code) or items_map["zh"]
            groups.append(ChangelogGroup(kind=str(kind), items=tuple(localized_items)))
        result.append(
            ChangelogEntry(
                version=str(raw["version"]),
                date=str(raw["date"]),
                is_latest=bool(raw["is_latest"]),
                headline=str(headline_map.get(code) or headline_map["zh"]),
                groups=tuple(groups),
            )
        )
    return result
