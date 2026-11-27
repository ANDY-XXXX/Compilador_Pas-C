"""
Vista gráfica del árbol de análisis (sintáctico y semántico).

ParseTreeView es una opción más del selector de la ventana de resultados
(no abre otra ventana). ParseTreeWindow solo la envuelve por si se quiere
mostrar sola.

Se dibuja con el motor 2D de Qt (QGraphicsView + QPainter), incluido en PyQt6.
El acomodo de los nodos lo calcula LOGIC/sintactico/syntactic_analysis/parse_tree.py.

Funciones: zoom con la rueda (centrado en el puntero), arrastrar para moverse,
ajustar a la ventana, orientación vertical u horizontal, compactar reglas
unitarias (E ⇒ T ⇒ F), contraer y expandir subárboles (doble clic), buscar
símbolos o lexemas, inspector del nodo seleccionado (regla, lexema, línea,
valor semántico, cadena que genera) y exportar a PNG, SVG o PDF.
"""
from pathlib import Path

from PyQt6.QtCore import Qt, QRectF, QPointF, QSizeF, QMarginsF, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QBrush, QColor, QFont, QFontMetricsF, QImage, QKeySequence, QPainter,
    QPainterPath, QPen, QPageSize, QPdfWriter, QShortcut, QAction, QPageLayout,
)
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QGraphicsItem,
    QGraphicsPathItem, QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel,
    QLineEdit, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QSplitter,
    QToolBar, QToolButton, QVBoxLayout, QWidget,
)

try:
    from PyQt6.QtSvg import QSvgGenerator
except ImportError:  # PyQt6 sin el módulo QtSvg
    QSvgGenerator = None

from LOGIC.sintactico.syntactic_analysis.parse_tree import (
    frontier, iter_preorder, layout_tree, tree_stats, unit_chain,
)
from .style import STYLE

# ---------------------------------------------------------------- colores
PALETTE = {
    "nt":   {"fill": "#eaf0fb", "border": "#2456a6", "text": "#15263f"},
    "root": {"fill": "#2456a6", "border": "#163b78", "text": "#ffffff"},
    "t":    {"fill": "#e6f5ea", "border": "#2e8b57", "text": "#14532d"},
    "eps":  {"fill": "#f3f4f6", "border": "#9aa5b8", "text": "#6b7280"},
}
VALUE_COLOR = "#6b3fa0"
EDGE_COLOR = "#9aa8bf"
PATH_COLOR = "#f08c00"
MATCH_FILL = "#fff3bf"
SELECT_BORDER = "#f08c00"
BADGE_FILL = "#f08c00"

PAD_X, PAD_Y, RADIUS = 10.0, 6.0, 8.0
MAX_VALUE_CHARS = 26
BIG_TREE = 400            # a partir de aquí se abre compactado


def _short(text, limit):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


# =================================================================== nodo
class TreeNodeItem(QGraphicsItem):
    """Un nodo dibujado: rectángulo redondeado (no terminal) o píldora (terminal)."""

    def __init__(self, window, node, chain, kind, title, subtitle, value, hidden):
        super().__init__()
        self.window, self.node, self.chain = window, node, chain
        self.kind, self.title, self.subtitle, self.value = kind, title, subtitle, value
        self.hidden = hidden                     # descendientes ocultos (contraído)
        self.selected = self.on_path = self.match = False
        self.size = window.measure(title, subtitle, value, kind)
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setCacheMode(QGraphicsItem.CacheMode.DeviceCoordinateCache)
        self.setToolTip(window.tooltip_for(self))
        self.hover = False

    def boundingRect(self):
        w, h = self.size
        return QRectF(-3, -3, w + 6, h + 6 + (10 if self.hidden else 0))

    def paint(self, painter, option, widget=None):
        w, h = self.size
        colors = PALETTE[self.kind]
        rect = QRectF(0, 0, w, h)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # sombra suave
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(21, 38, 63, 28))
        painter.drawRoundedRect(rect.translated(1.5, 2.5), self._radius(h), self._radius(h))

        fill = QColor(MATCH_FILL) if self.match and self.kind != "root" else QColor(colors["fill"])
        if self.hover and not self.match:
            fill = fill.darker(104)
        border = QColor(SELECT_BORDER) if (self.selected or self.on_path) else QColor(colors["border"])
        pen = QPen(border, 3.0 if self.selected else (2.0 if self.on_path else 1.3))
        if self.kind == "eps":
            pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(QBrush(fill))
        painter.drawRoundedRect(rect, self._radius(h), self._radius(h))

        # texto
        fonts = self.window.fonts
        y = PAD_Y
        painter.setPen(QColor(colors["text"]))
        painter.setFont(fonts["eps"] if self.kind == "eps" else fonts["title"])
        line_h = QFontMetricsF(painter.font()).height()
        painter.drawText(QRectF(0, y, w, line_h), Qt.AlignmentFlag.AlignCenter, self.title)
        y += line_h
        if self.subtitle:
            painter.setFont(fonts["mono"])
            line_h = QFontMetricsF(fonts["mono"]).height()
            painter.setPen(QColor("#ffffff") if self.kind == "root" else QColor(colors["text"]).lighter(115))
            painter.drawText(QRectF(0, y, w, line_h), Qt.AlignmentFlag.AlignCenter, self.subtitle)
            y += line_h
        if self.value:
            painter.setFont(fonts["value"])
            line_h = QFontMetricsF(fonts["value"]).height()
            painter.setPen(QColor("#ffffff") if self.kind == "root" else QColor(VALUE_COLOR))
            painter.drawText(QRectF(0, y, w, line_h), Qt.AlignmentFlag.AlignCenter, self.value)

        # insignia "+N" de subárbol contraído
        if self.hidden:
            badge = f"+{self.hidden}"
            painter.setFont(fonts["badge"])
            bw = QFontMetricsF(fonts["badge"]).horizontalAdvance(badge) + 10
            badge_rect = QRectF((w - bw) / 2, h - 2, bw, 13)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(BADGE_FILL))
            painter.drawRoundedRect(badge_rect, 6.5, 6.5)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, badge)

    def _radius(self, h):
        return h / 2 if self.kind in ("t", "eps") else RADIUS

    def hoverEnterEvent(self, event):
        self.hover = True
        self.update()

    def hoverLeaveEvent(self, event):
        self.hover = False
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.window.select_item(self)
        event.accept()

    def mouseDoubleClickEvent(self, event):
        self.window.toggle_collapse(self)
        event.accept()

    def refresh(self):
        self.update()


# ================================================================== vista
class TreeView(QGraphicsView):
    zoomChanged = pyqtSignal(float)

    def __init__(self, scene):
        super().__init__(scene)
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                            | QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.SmartViewportUpdate)
        self.setBackgroundBrush(QColor("#fbfcfe"))
        self.setStyleSheet("QGraphicsView { border: 1px solid #e1e7f0; border-radius: 6px; }")

    def drawBackground(self, painter, rect):
        super().drawBackground(painter, rect)
        # cuadrícula de puntos discreta
        step = 28.0
        if self.transform().m11() < 0.35:
            return
        painter.setPen(QPen(QColor("#e3e9f3"), 0))
        left = int(rect.left() // step) * step
        top = int(rect.top() // step) * step
        x = left
        points = []
        while x < rect.right():
            y = top
            while y < rect.bottom():
                points.append(QPointF(x, y))
                y += step
            x += step
        if len(points) < 40000:
            painter.drawPoints(points)

    def wheelEvent(self, event):
        factor = 1.18 if event.angleDelta().y() > 0 else 1 / 1.18
        self.zoom_by(factor)

    def zoom_by(self, factor):
        current = self.transform().m11()
        new = min(max(current * factor, 0.03), 4.0)
        self.scale(new / current, new / current)
        self.zoomChanged.emit(new)

    def set_zoom(self, value):
        self.resetTransform()
        self.scale(value, value)
        self.zoomChanged.emit(value)

    def fit(self):
        rect = self.scene().itemsBoundingRect().marginsAdded(QMarginsF(30, 30, 30, 30))
        self.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
        if self.transform().m11() > 1.4:
            self.set_zoom(1.4)
        self.zoomChanged.emit(self.transform().m11())


# ================================================================== vista
class ParseTreeView(QWidget):
    """Árbol de análisis dibujado, con barra de herramientas e inspector."""

    def __init__(self, root, title="Árbol de análisis", subtitle=None):
        super().__init__(None)
        self.fonts = {
            "title": QFont("Segoe UI", 10, QFont.Weight.DemiBold),
            "mono": QFont("Consolas", 9),
            "value": QFont("Consolas", 8),
            "eps": QFont("Segoe UI", 10, QFont.Weight.Normal, True),
            "badge": QFont("Segoe UI", 7, QFont.Weight.Bold),
        }
        self.fonts["mono"].setStyleHint(QFont.StyleHint.Monospace)
        self.fonts["value"].setStyleHint(QFont.StyleHint.Monospace)

        self.root = None
        self.items = {}          # id(nodo cabeza) -> TreeNodeItem
        self.edges = {}          # id(nodo hijo)  -> QGraphicsPathItem
        self.head_of = {}        # id(nodo) -> nodo visible que lo representa
        self.parent = {}         # id(nodo) -> nodo padre real
        self.collapsed = set()
        self.selected_item = None
        self.matches, self.match_index = [], -1

        self._build_ui()
        self.set_tree(root, title, subtitle)

    # ------------------------------------------------------------- interfaz
    def _build_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 4, 0, 0)
        root_layout.setSpacing(6)
        toolbar = QToolBar("Árbol")
        toolbar.setMovable(False)
        toolbar.setStyleSheet("QToolBar { background: #ffffff; border: 1px solid #e1e7f0;"
                              " border-radius: 6px; padding: 3px; spacing: 6px; }")
        root_layout.addWidget(toolbar)

        def action(text, slot, shortcut=None, tip=None):
            act = QAction(text, self)
            act.triggered.connect(slot)
            if shortcut:
                act.setShortcut(QKeySequence(shortcut))
            act.setToolTip(tip or text)
            toolbar.addAction(act)
            return act

        action("Ajustar", lambda: self.view.fit(), "Ctrl+0", "Ajustar el árbol a la ventana (Ctrl+0)")
        action("100 %", lambda: self.view.set_zoom(1.0), None, "Tamaño real")
        action("−", lambda: self.view.zoom_by(1 / 1.25), "Ctrl+-", "Alejar (Ctrl+-)")
        action("+", lambda: self.view.zoom_by(1.25), "Ctrl++", "Acercar (Ctrl++)")
        toolbar.addSeparator()

        self.orientation = QComboBox()
        self.orientation.addItems(["Vertical", "Horizontal"])
        self.orientation.setToolTip("Dirección en la que crece el árbol")
        self.orientation.currentIndexChanged.connect(lambda: self.rebuild(keep_view=False))
        toolbar.addWidget(QLabel(" Orientación:"))
        toolbar.addWidget(self.orientation)

        self.compact_box = QCheckBox("Compactar reglas unitarias")
        self.compact_box.setToolTip("Une cadenas como EXPR ⇒ OR_EXPR ⇒ … ⇒ FACTOR en un solo nodo")
        self.compact_box.toggled.connect(lambda: self.rebuild(keep_view=False))
        toolbar.addWidget(self.compact_box)

        self.values_box = QCheckBox("Mostrar valores")
        self.values_box.setChecked(True)
        self.values_box.setToolTip("Valor semántico o traducción de cada nodo")
        self.values_box.toggled.connect(lambda: self.rebuild(keep_view=True))
        self.values_action = toolbar.addWidget(self.values_box)

        action("Expandir todo", self.expand_all, None, "Mostrar los subárboles contraídos")
        toolbar.addSeparator()

        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar símbolo o lexema…  (Enter = siguiente)")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(230)
        self.search.textChanged.connect(self.run_search)
        self.search.returnPressed.connect(self.next_match)
        toolbar.addWidget(self.search)
        self.match_label = QLabel("")
        toolbar.addWidget(self.match_label)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.search.setFocus)
        toolbar.addSeparator()

        export = QToolButton()
        export.setText("Exportar")
        export.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(export)
        menu.addAction("Imagen PNG…", lambda: self.export("png"))
        svg = menu.addAction("Vectorial SVG…", lambda: self.export("svg"))
        svg.setEnabled(QSvgGenerator is not None)
        menu.addAction("Documento PDF…", lambda: self.export("pdf"))
        export.setMenu(menu)
        toolbar.addWidget(export)

        # vista + inspector
        self.scene = QGraphicsScene(self)
        self.view = TreeView(self.scene)
        self.view.zoomChanged.connect(lambda z: self._update_status())

        inspector = QWidget()
        inspector.setMinimumWidth(290)
        inspector.setMaximumWidth(440)
        side = QVBoxLayout(inspector)
        side.setContentsMargins(12, 10, 10, 10)
        self.info_title = QLabel("Selecciona un nodo")
        self.info_title.setStyleSheet("font-size: 17px; font-weight: 600; color: #15263f;")
        self.info_title.setWordWrap(True)
        side.addWidget(self.info_title)
        self.info_kind = QLabel("")
        self.info_kind.setStyleSheet("color: #4d6485;")
        side.addWidget(self.info_kind)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.info = {}
        for key in ("Lexema", "Línea", "Regla", "Hijos", "Subárbol"):
            label = QLabel("—")
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.info[key] = label
            form.addRow(f"<b>{key}:</b>", label)
        side.addLayout(form)

        side.addWidget(QLabel("<b>Cadena que genera</b>"))
        self.info_yield = QPlainTextEdit()
        self.info_yield.setReadOnly(True)
        self.info_yield.setMaximumHeight(80)
        self.info_yield.setFont(self.fonts["mono"])
        side.addWidget(self.info_yield)

        self.value_label = QLabel("<b>Valor semántico / traducción</b>")
        side.addWidget(self.value_label)
        self.info_value = QPlainTextEdit()
        self.info_value.setReadOnly(True)
        self.info_value.setFont(self.fonts["mono"])
        side.addWidget(self.info_value, 1)

        legend = QLabel(
            "<span style='color:#2456a6'>■</span> No terminal &nbsp; "
            "<span style='color:#2e8b57'>●</span> Terminal &nbsp; "
            "<span style='color:#9aa5b8'>◌</span> ε &nbsp; "
            "<span style='color:#f08c00'>■</span> Selección<br>"
            "<span style='color:#4d6485'>Clic: inspeccionar · Doble clic: contraer/expandir · "
            "Rueda: zoom · Arrastrar: mover</span>")
        legend.setWordWrap(True)
        legend.setStyleSheet("font-size: 11px; padding-top: 6px;")
        side.addWidget(legend)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.view)
        splitter.addWidget(inspector)
        splitter.setStretchFactor(0, 1)
        splitter.setSizes([960, 320])

        self.subtitle_label = QLabel("")
        self.subtitle_label.setObjectName("subheading")
        self.subtitle_label.setWordWrap(True)
        root_layout.addWidget(self.subtitle_label)
        root_layout.addWidget(splitter, 1)
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: #4d6485; font-size: 11px;")
        root_layout.addWidget(self.status_label)

    # ---------------------------------------------------------------- datos
    def set_tree(self, root, title="Árbol de análisis", subtitle=None):
        self.title = title
        self.root = root
        self.parent = {}
        for node in iter_preorder(root):
            for child in node.children:
                self.parent[id(child)] = node
        self.stats = tree_stats(root)
        self.has_values = any(n.value not in (None, "") for n in iter_preorder(root))
        self.values_action.setVisible(self.has_values)
        self.value_label.setVisible(self.has_values)
        self.info_value.setVisible(self.has_values)
        # Sin valores semánticos, la cadena generada ocupa el espacio libre.
        self.info_yield.setMaximumHeight(80 if self.has_values else 16777215)
        self.collapsed = set()
        self.selected_item = None
        self.compact_box.blockSignals(True)
        self.compact_box.setChecked(self.stats["nodos"] > BIG_TREE)
        self.compact_box.blockSignals(False)
        self.subtitle_label.setText(subtitle or "")
        self.subtitle_label.setVisible(bool(subtitle))
        self.rebuild(keep_view=False)
        self._show_info(None)

    def _chain(self, node):
        return unit_chain(node) if self.compact_box.isChecked() else [node]

    def _visible_children(self, head):
        if id(head) in self.collapsed:
            return []
        return [self._chain(child)[0] for child in self._chain(head)[-1].children]

    def _hidden_count(self, head):
        if id(head) not in self.collapsed:
            return 0
        return sum(1 for _ in iter_preorder(head)) - 1

    def measure(self, title, subtitle, value, kind):
        fm_title = QFontMetricsF(self.fonts["eps"] if kind == "eps" else self.fonts["title"])
        width = fm_title.horizontalAdvance(title)
        height = fm_title.height()
        if subtitle:
            fm = QFontMetricsF(self.fonts["mono"])
            width = max(width, fm.horizontalAdvance(subtitle))
            height += fm.height()
        if value:
            fm = QFontMetricsF(self.fonts["value"])
            width = max(width, fm.horizontalAdvance(value))
            height += fm.height()
        min_w = height + 2 * PAD_Y if kind in ("t", "eps") else 44
        return max(width + 2 * PAD_X, min_w), height + 2 * PAD_Y

    def _describe(self, head):
        chain = self._chain(head)
        tail = chain[-1]
        if head is self.root:
            kind = "root"
        elif tail.epsilon:
            kind = "eps"
        elif tail.is_terminal:
            kind = "t"
        else:
            kind = "nt"
        if len(chain) > 2:
            title = f"{chain[0].symbol} ⇒ … ⇒ {tail.symbol}"
        elif len(chain) == 2:
            title = f"{chain[0].symbol} ⇒ {tail.symbol}"
        else:
            title = tail.symbol
        subtitle = ""
        if kind == "t" and tail.lexeme and tail.lexeme != tail.symbol:
            subtitle = _short(tail.lexeme, 24)
        value = ""
        if self.values_box.isChecked() and head.value not in (None, "") and kind not in ("t", "eps"):
            value = "= " + _short(head.value, MAX_VALUE_CHARS)
        return chain, kind, title, subtitle, value

    # -------------------------------------------------------------- dibujo
    def rebuild(self, keep_view=True):
        if self.root is None:
            return
        center = self.view.mapToScene(self.view.viewport().rect().center()) if keep_view else None
        transform = self.view.transform() if keep_view else None
        selected_node = self.selected_item.node if self.selected_item else None

        self.scene.clear()
        self.items, self.edges, self.head_of = {}, {}, {}
        horizontal = self.orientation.currentIndex() == 1

        # nodos visibles (cabezas de cadena)
        heads, stack = [], [self.root]
        while stack:
            head = stack.pop()
            heads.append(head)
            chain, kind, title, subtitle, value = self._describe(head)
            for member in chain:
                self.head_of[id(member)] = head
            item = TreeNodeItem(self, chain[-1], chain, kind, title, subtitle, value,
                                self._hidden_count(head))
            item.head = head
            self.items[id(head)] = item
            stack.extend(reversed(self._visible_children(head)))
        # nodos ocultos (dentro de un subárbol contraído) -> su cabeza visible
        for node in iter_preorder(self.root):
            if id(node) not in self.head_of:
                ancestor = self.parent.get(id(node))
                while ancestor is not None and id(ancestor) not in self.head_of:
                    ancestor = self.parent.get(id(ancestor))
                self.head_of[id(node)] = self.head_of[id(ancestor)] if ancestor is not None else self.root

        def size_of(head):
            w, h = self.items[id(head)].size
            return (h, w) if horizontal else (w, h)

        positions, _ = layout_tree(self.root, size_of,
                                   sibling_gap=14.0 if horizontal else 18.0,
                                   level_gap=70.0 if horizontal else 48.0,
                                   children_of=self._visible_children)
        for head in heads:
            item = self.items[id(head)]
            breadth, depth = positions[id(head)]
            w, h = item.size
            if horizontal:
                item.setPos(depth, breadth - h / 2)
            else:
                item.setPos(breadth - w / 2, depth)
            item.setZValue(2)
            self.scene.addItem(item)

        pen = QPen(QColor(EDGE_COLOR), 1.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        for head in heads:
            parent_item = self.items[id(head)]
            for child in self._visible_children(head):
                child_item = self.items[id(child)]
                edge = QGraphicsPathItem(self._edge_path(parent_item, child_item, horizontal))
                edge.setPen(pen)
                edge.setZValue(1)
                self.scene.addItem(edge)
                self.edges[id(child)] = edge

        self.scene.setSceneRect(self.scene.itemsBoundingRect().marginsAdded(QMarginsF(60, 60, 60, 60)))
        if keep_view and transform is not None:
            self.view.setTransform(transform)
            self.view.centerOn(center)
        elif self.isVisible():
            self._initial_view()
        else:
            self._pending_view = True    # se acomoda al mostrarse (showEvent)
        self.selected_item = None
        if selected_node is not None:
            head = self.head_of.get(id(selected_node))
            if head is not None and id(head) in self.items:
                self.select_item(self.items[id(head)], center=False)
        self.run_search(self.search.text())
        self._update_status()

    def showEvent(self, event):
        super().showEvent(event)
        if getattr(self, "_pending_view", False):
            self._pending_view = False
            QTimer.singleShot(0, self._initial_view)

    def _initial_view(self):
        """Ajusta a la ventana; si el árbol quedaría ilegible, empieza en la raíz a 80 %."""
        self.view.fit()
        if self.view.transform().m11() < 0.35 and self.root is not None:
            self.view.set_zoom(0.8)
            root_item = self.items.get(id(self.root))
            if root_item is not None:
                rect = root_item.sceneBoundingRect()
                viewport = self.view.viewport().rect()
                self.view.centerOn(rect.center().x(),
                                   rect.top() + viewport.height() / (2 * 0.8) - 40)

    @staticmethod
    def _edge_path(parent, child, horizontal):
        pw, ph = parent.size
        cw, ch = child.size
        if horizontal:
            start = parent.pos() + QPointF(pw, ph / 2)
            end = child.pos() + QPointF(0, ch / 2)
            mid = (start.x() + end.x()) / 2
            c1, c2 = QPointF(mid, start.y()), QPointF(mid, end.y())
        else:
            start = parent.pos() + QPointF(pw / 2, ph)
            end = child.pos() + QPointF(cw / 2, 0)
            mid = (start.y() + end.y()) / 2
            c1, c2 = QPointF(start.x(), mid), QPointF(end.x(), mid)
        path = QPainterPath(start)
        path.cubicTo(c1, c2, end)
        return path

    # ------------------------------------------------------- interacción
    def select_item(self, item, center=False):
        for other in self.items.values():
            if other.selected or other.on_path:
                other.selected = other.on_path = False
                other.refresh()
        normal = QPen(QColor(EDGE_COLOR), 1.4)
        for edge in self.edges.values():
            edge.setPen(normal)
            edge.setZValue(1)

        self.selected_item = item
        item.selected = True
        item.refresh()
        # camino hasta la raíz
        highlight = QPen(QColor(PATH_COLOR), 3.0)
        highlight.setCapStyle(Qt.PenCapStyle.RoundCap)
        node = item.head
        while node is not None and node is not self.root:
            edge = self.edges.get(id(node))
            if edge is not None:
                edge.setPen(highlight)
                edge.setZValue(1.5)
            parent = self.parent.get(id(node))
            node = self.head_of.get(id(parent)) if parent is not None else None
            if node is not None:
                self.items[id(node)].on_path = True
                self.items[id(node)].refresh()
        if center:
            self.view.centerOn(item)
        self._show_info(item)

    def toggle_collapse(self, item):
        head = item.head
        if head is self.root or not self._chain(head)[-1].children:
            return                       # la raíz y las hojas no se contraen
        if id(head) in self.collapsed:
            self.collapsed.discard(id(head))
        else:
            self.collapsed.add(id(head))
        self.rebuild(keep_view=True)
        if id(head) in self.items:
            self.select_item(self.items[id(head)])

    def expand_all(self):
        self.collapsed = set()
        self.rebuild(keep_view=True)

    def _reveal(self, node):
        """Expande los ancestros contraídos para que node quede visible."""
        changed = False
        ancestor = self.parent.get(id(node))
        while ancestor is not None:
            if id(ancestor) in self.collapsed:
                self.collapsed.discard(id(ancestor))
                changed = True
            ancestor = self.parent.get(id(ancestor))
        if changed:
            self.rebuild(keep_view=True)

    def run_search(self, text):
        text = (text or "").strip().lower()
        for item in self.items.values():
            if item.match:
                item.match = False
                item.refresh()
        self.matches, self.match_index = [], -1
        if not text:
            self.match_label.setText("")
            return
        for node in iter_preorder(self.root):
            if text in node.symbol.lower() or (node.lexeme and text in str(node.lexeme).lower()):
                self.matches.append(node)
        heads = set()
        for node in self.matches:
            head = self.head_of.get(id(node))
            if head is not None and id(head) in self.items and id(head) not in heads:
                heads.add(id(head))
                self.items[id(head)].match = True
                self.items[id(head)].refresh()
        self.match_label.setText(f"{len(self.matches)} coincidencia(s)" if self.matches else "Sin coincidencias")

    def next_match(self):
        if not self.matches:
            return
        self.match_index = (self.match_index + 1) % len(self.matches)
        node = self.matches[self.match_index]
        self._reveal(node)
        self.run_search(self.search.text())
        self.match_index = self.matches.index(node) if node in self.matches else 0
        head = self.head_of.get(id(node))
        if head is not None and id(head) in self.items:
            if self.view.transform().m11() < 0.6:
                self.view.set_zoom(0.9)
            self.select_item(self.items[id(head)], center=True)
        self.match_label.setText(f"{self.match_index + 1} de {len(self.matches)}")

    # ------------------------------------------------------------ inspector
    def tooltip_for(self, item):
        tail = item.chain[-1]
        parts = [f"<b>{' ⇒ '.join(n.symbol for n in item.chain)}</b>"]
        if tail.is_terminal and not tail.epsilon:
            parts.append(f"Lexema: <code>{tail.lexeme or tail.symbol}</code>")
            if tail.line != "":
                parts.append(f"Línea {tail.line}")
        if item.chain[0].production:
            parts.append(item.chain[0].production.split("  {")[0])
        if item.chain[0].value not in (None, ""):
            parts.append(f"Valor: <code>{_short(item.chain[0].value, 60)}</code>")
        return "<br>".join(parts)

    def _show_info(self, item):
        if item is None:
            self.info_title.setText("Árbol completo")
            self.info_kind.setText("Haz clic en un nodo para ver su información.")
            node = self.root
            chain = [node]
        else:
            chain = item.chain
            node = chain[-1]
            self.info_title.setText(" ⇒ ".join(n.symbol for n in chain))
            kind = {"root": "Raíz (símbolo inicial)", "nt": "No terminal", "t": "Terminal",
                    "eps": "Cadena vacía (ε)"}[item.kind]
            if len(chain) > 1:
                kind += f" · cadena de {len(chain)} reglas unitarias"
            self.info_kind.setText(kind)
        self.info["Lexema"].setText(str(node.lexeme) if node.is_terminal and node.lexeme else "—")
        lines = sorted({n.line for n in iter_preorder(chain[0])
                        if n.is_terminal and isinstance(n.line, int)})
        if node.is_terminal:
            self.info["Línea"].setText(str(node.line) if node.line != "" else "—")
        elif lines:
            self.info["Línea"].setText(str(lines[0]) if lines[0] == lines[-1]
                                       else f"{lines[0]} a {lines[-1]}")
        else:
            self.info["Línea"].setText("—")
        rules = [n.production.split("  {")[0] for n in chain if n.production]
        self.info["Regla"].setText("<br>".join(rules) if rules else "—")
        self.info["Hijos"].setText(", ".join(c.symbol for c in node.children) or "—")
        sub = tree_stats(chain[0])
        self.info["Subárbol"].setText(f"{sub['nodos']} nodos · altura {sub['altura']}")
        self.info_yield.setPlainText(" ".join(str(x) for x in frontier(chain[0])) or "ε")
        value = chain[0].value
        self.info_value.setPlainText(str(value) if value not in (None, "") else "—")

    def _update_status(self):
        s = self.stats
        zoom = self.view.transform().m11() * 100
        self.status_label.setText(
            f"{s['nodos']} nodos · {s['no_terminales']} no terminales · {s['terminales']} terminales · "
            f"altura {s['altura']} · {len(self.items)} visibles · zoom {zoom:.0f} %")

    # ------------------------------------------------------------- exportar
    def export(self, fmt):
        filters = {"png": "Imagen PNG (*.png)", "svg": "SVG (*.svg)", "pdf": "PDF (*.pdf)"}
        path, _ = QFileDialog.getSaveFileName(self, "Exportar árbol", f"arbol.{fmt}", filters[fmt])
        if not path:
            return
        try:
            self.export_to(path, fmt)
            self.status_label.setText(f"Árbol exportado en {path}")
        except Exception as error:  # noqa: BLE001 - se informa al usuario
            QMessageBox.warning(self, "Exportar árbol", f"No se pudo exportar:\n{error}")

    def export_to(self, path, fmt):
        source = self.scene.itemsBoundingRect().marginsAdded(QMarginsF(24, 24, 24, 24))
        if fmt == "png":
            scale = min(2.0, 16000 / max(source.width(), source.height()))
            image = QImage(int(source.width() * scale), int(source.height() * scale),
                           QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(QColor("#ffffff"))
            painter = QPainter(image)
            painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
            self.scene.render(painter, QRectF(image.rect()), source)
            painter.end()
            if not image.save(path):
                raise OSError("no se pudo escribir la imagen")
        elif fmt == "svg":
            generator = QSvgGenerator()
            generator.setFileName(path)
            generator.setSize(source.size().toSize())
            generator.setViewBox(QRectF(0, 0, source.width(), source.height()))
            generator.setTitle(self.title)
            painter = QPainter(generator)
            self.scene.render(painter, QRectF(0, 0, source.width(), source.height()), source)
            painter.end()
        else:
            # Una sola página del tamaño del árbol (máximo que admite PDF: 14400 pt).
            scale = min(1.0, 14000 / max(source.width(), source.height()))
            writer = QPdfWriter(path)
            writer.setTitle(self.title)
            writer.setResolution(72)
            page = QPageSize(QSizeF(source.width() * scale, source.height() * scale),
                             QPageSize.Unit.Point, "Árbol")
            writer.setPageLayout(QPageLayout(page, QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0)))
            painter = QPainter(writer)
            self.scene.render(painter, QRectF(0, 0, source.width() * scale, source.height() * scale), source)
            painter.end()
        return Path(path)


class ParseTreeWindow(QMainWindow):
    """Muestra un ParseTreeView en una ventana propia (uso opcional)."""

    def __init__(self, root, title="Árbol de análisis", subtitle=None):
        super().__init__(None)
        self.setWindowTitle(title)
        self.setStyleSheet(STYLE)
        self.resize(1280, 820)
        self.tree_view = ParseTreeView(root, title, subtitle)
        self.setCentralWidget(self.tree_view)
