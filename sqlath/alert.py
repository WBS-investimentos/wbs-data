"""Aviso no topo da janela: o mesmo alert do WBS (`src/components/pop-up/alert.tsx`).

Caixa na cor da superfície, no canto superior direito (no WBS fica no meio), que entra
subindo 30px com fade, fica DURATION_MS na tela enquanto um contorno colorido se preenche
em volta dela e sai do mesmo jeito que entrou. Tudo pintado à mão (sem widgets filhos),
assim a opacidade vem do próprio QPainter e não precisa de QGraphicsEffect.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRect, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QFontMetrics, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import theme

DURATION_MS = 5000   # tempo na tela; o contorno se completa nesse mesmo tempo
ANIM_MS = 300        # entrada e saída
TOP = 10             # distância do topo da janela
RIGHT = 16           # distância da borda direita da janela
SLIDE = 30           # deslocamento vertical das animações
PAD_X, PAD_Y = 40, 20
GAP = 10
ICON = 16
BORDER = 2
RADIUS = 8

# tipo → (ícone, papel da cor do contorno e do ícone)
KINDS = {
    "S": ("check", "green"),        # sucesso
    "F": ("alert-circle", "red"),   # falha
}


def _ease() -> QEasingCurve:
    """O `ease` do CSS: cubic-bezier(.25, .1, .25, 1)."""
    e = QEasingCurve(QEasingCurve.BezierSpline)
    e.addCubicBezierSegment(QPointF(0.25, 0.1), QPointF(0.25, 1.0), QPointF(1.0, 1.0))
    return e


def _outline(r: QRectF, rad: float) -> QPainterPath:
    """Contorno arredondado que começa embaixo à esquerda, vai para a direita, sobe, volta
    pelo topo e fecha descendo pela esquerda (o <rect> espelhado com scaleY(-1) do WBS)."""
    p = QPainterPath()
    d = 2 * rad
    p.moveTo(r.left() + rad, r.bottom())
    p.lineTo(r.right() - rad, r.bottom())
    p.arcTo(QRectF(r.right() - d, r.bottom() - d, d, d), 270, 90)
    p.lineTo(r.right(), r.top() + rad)
    p.arcTo(QRectF(r.right() - d, r.top(), d, d), 0, 90)
    p.lineTo(r.left() + rad, r.top())
    p.arcTo(QRectF(r.left(), r.top(), d, d), 90, 90)
    p.lineTo(r.left(), r.bottom() - rad)
    p.arcTo(QRectF(r.left(), r.bottom() - d, d, d), 180, 90)
    return p


def _partial(path: QPainterPath, frac: float) -> QPainterPath:
    """Trecho inicial de `path` com `frac` do comprimento total."""
    if frac >= 1:
        return path
    out = QPainterPath()
    total = path.length()
    n = max(2, int(240 * frac) + 2)
    for i in range(n):
        pt = path.pointAtPercent(path.percentAtLength(total * frac * i / (n - 1)))
        out.moveTo(pt) if i == 0 else out.lineTo(pt)
    return out


class Alert(QWidget):
    def __init__(self, host: QWidget, kind: str, message: str):
        super().__init__(host)
        self.kind = kind if kind in KINDS else "S"
        self.message = message
        self._shown = 0.0      # 0 = fora, 1 = na tela (opacidade e deslize)
        self._progress = 0.0   # quanto do contorno já foi desenhado
        self._leaving = False

        self._font = QFont(self.font())
        self._font.setPointSize(theme.pt(12))   # 16px, como no WBS
        self.setAttribute(Qt.WA_TranslucentBackground)
        self._place()

        self._enter = QVariantAnimation(self, duration=ANIM_MS, startValue=0.0, endValue=1.0)
        self._enter.setEasingCurve(_ease())
        self._enter.valueChanged.connect(self._set_shown)

        self._ring = QVariantAnimation(self, duration=DURATION_MS, startValue=0.0, endValue=1.0)
        self._ring.valueChanged.connect(self._set_progress)

        host.installEventFilter(self)
        self.show()
        self.raise_()
        self._enter.start()
        self._ring.start()
        QTimer.singleShot(DURATION_MS, self, self.leave)

    # ------------------------------------------------------------- tamanho
    def _place(self):
        host = self.parentWidget()
        fm = QFontMetrics(self._font)
        max_w = max(200, host.width() - 32)
        # largura fracionária arredondada para cima (+2px de folga): com o inteiro de
        # horizontalAdvance o texto ficava 1px "maior" que a caixa e era cortado com "…"
        full_w = math.ceil(QFontMetricsF(self._font).horizontalAdvance(self.message)) + 2
        text_w = min(full_w, max_w - 2 * PAD_X - ICON - GAP)
        self._text_w = text_w
        w = 2 * PAD_X + ICON + GAP + text_w
        h = 2 * PAD_Y + max(fm.height(), ICON)
        x = max(0, host.width() - w - RIGHT)
        y = TOP + round(SLIDE * (1 - self._shown))
        self.setGeometry(x, y, w, h)

    def eventFilter(self, obj, ev):
        if obj is self.parentWidget() and ev.type() == QEvent.Resize:
            self._place()
        return False

    # ------------------------------------------------------------- animação
    def _set_shown(self, v):
        self._shown = float(v)
        self._place()
        self.update()

    def _set_progress(self, v):
        self._progress = float(v)
        self.update()

    def leave(self):
        if self._leaving:
            return
        self._leaving = True
        self._enter.stop()
        out = QVariantAnimation(self, duration=ANIM_MS, startValue=self._shown, endValue=0.0)
        out.setEasingCurve(_ease())
        out.valueChanged.connect(self._set_shown)
        out.finished.connect(self.deleteLater)
        out.start()

    # ------------------------------------------------------------- pintura
    def paintEvent(self, _):
        icon_name, ring_role = KINDS[self.kind]
        ring = QColor(theme.c(ring_role))
        track = QColor(ring)
        track.setAlphaF(0.18)   # a borda apagada que serve de trilho (color-mix 18% do WBS)

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(self._shown)

        box = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.skorpa("blackColor")))
        p.drawRoundedRect(box, RADIUS, RADIUS)

        edge = box.adjusted(BORDER / 2, BORDER / 2, -BORDER / 2, -BORDER / 2)
        path = _outline(edge, RADIUS - BORDER / 2)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(track, BORDER))
        p.drawPath(path)
        if self._progress > 0:
            p.setPen(QPen(ring, BORDER, Qt.SolidLine, Qt.FlatCap, Qt.RoundJoin))
            p.drawPath(_partial(path, self._progress))

        h = self.height()
        theme.icon(icon_name, ring_role).paint(p, QRect(PAD_X, (h - ICON) // 2, ICON, ICON))

        p.setFont(self._font)
        p.setPen(QColor(theme.skorpa("whiteColor")))
        text_rect = QRect(PAD_X + ICON + GAP, 0, self._text_w, h)
        text = QFontMetrics(self._font).elidedText(self.message, Qt.ElideRight, self._text_w)
        p.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, text)
        p.end()


def show_alert(widget: QWidget, kind: str, message: str) -> Alert:
    """Mostra o aviso no topo da janela de `widget`; um aviso novo substitui o anterior.

    kind: "S" (sucesso) ou "F" (falha), como no WBS.
    """
    host = widget.window()
    old = getattr(host, "_sqlath_alert", None)
    if old is not None:
        try:
            old.deleteLater()
        except RuntimeError:   # já destruído
            pass
    a = Alert(host, kind, message)
    host._sqlath_alert = a
    return a
