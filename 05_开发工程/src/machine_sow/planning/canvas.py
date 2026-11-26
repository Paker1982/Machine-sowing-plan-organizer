from __future__ import annotations

import math
from PySide6.QtCore import Qt, QPointF, Signal, QRectF
from PySide6.QtGui import QColor, QBrush, QPen, QPolygonF, QPainter, QImage, QPixmap, QTransform
from PySide6.QtWidgets import QGraphicsView, QGraphicsScene, QGraphicsItem, QLabel
from shapely import from_wkt


COLORS=["#237f91","#bd7334","#6c62aa","#518148","#b64b6a","#526dab"]

POLYGON_MODES=("field","region","禁种区","道路","地头")
PAIR_MODES=("measure","scale","direction")
MODE_LABELS={"pan":"平移/选择","field":"画田界","region":"画分区","禁种区":"画禁种区","道路":"画道路","地头":"画地头",
             "measure":"测距","scale":"两点尺度标定","direction":"图上两点设置方向","nodes":"编辑节点"}


def mode_hint(mode):
    """One-line instructions for the current map mode, shown on the map and in the status bar."""
    if mode in POLYGON_MODES:return "左键加点 · 右键或 Enter 完成 · 退格退一点 · Esc 取消"
    if mode=="nodes":return "拖动橙色节点调整形状 · 右键或 Enter 应用 · Esc 取消"
    if mode in PAIR_MODES:return "在图上依次点击两点 · Esc 取消"
    return "拖动平移 · 滚轮缩放 · 点击小区查看"


def pen(color,width=1.5):
    p=QPen(QColor(color));p.setWidthF(width);p.setCosmetic(True);return p


class FieldCanvas(QGraphicsView):
    polygonFinished=Signal(str,list)
    pairFinished=Signal(str,list)
    geometryEdited=Signal(str,list)
    plotSelected=Signal(str)
    positionChanged=Signal(float,float)
    viewportChanged=Signal()
    modeChanged=Signal(str)

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.Antialiasing)
        self.setBackgroundBrush(QColor("#edf2ee"))
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setMouseTracking(True)
        self.setTransform(QTransform.fromScale(1,-1))
        self.mode="pan";self.points=[];self.preview=[];self.handles=[];self.edit_key="";self.drag_node=None
        self.plot_items={};self.base_image=None;self.tile=None
        self.scene().selectionChanged.connect(self._selection)
        self.label_mode="编号"
        # Mode chip on the map: users must always see which tool is active.
        self.mode_chip=QLabel(self.viewport());self.mode_chip.setObjectName("modeChip")
        self.mode_chip.setStyleSheet("#modeChip{background:rgba(22,79,68,215);color:white;padding:6px 10px;border-radius:6px;}")
        self.mode_chip.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.mode_chip.move(10,10);self.mode_chip.hide()

    def _selection(self):
        for item in self.scene().selectedItems():
            if item.data(0): self.plotSelected.emit(item.data(0));break

    def set_mode(self,mode):
        self.cancel_drawing()
        self.mode=mode
        self.setDragMode(QGraphicsView.ScrollHandDrag if mode=="pan" else QGraphicsView.NoDrag)
        self.setCursor(Qt.ArrowCursor if mode=="pan" else Qt.CrossCursor)
        self._update_chip();self.modeChanged.emit(mode)

    def _update_chip(self):
        if self.mode=="pan":self.mode_chip.hide();return
        count=f"（已点 {len(self.points)} 点）" if self.mode in POLYGON_MODES+PAIR_MODES else ""
        self.mode_chip.setText(f"{MODE_LABELS.get(self.mode,self.mode)}{count}\n{mode_hint(self.mode)}")
        self.mode_chip.adjustSize();self.mode_chip.show();self.mode_chip.raise_()

    def cancel_drawing(self):
        for item in self.preview+self.handles:
            if item.scene(): self.scene().removeItem(item)
        self.points=[];self.preview=[];self.handles=[];self.edit_key="";self.drag_node=None

    def edit_polygon(self,key,wkt):
        self.set_mode("nodes")
        self.edit_key=key
        self.points=[list(p) for p in from_wkt(wkt).exterior.coords[:-1]]
        self.draw_preview()

    def draw_preview(self):
        for item in self.preview+self.handles:
            if item.scene(): self.scene().removeItem(item)
        self.preview=[];self.handles=[]
        if len(self.points)>1:
            poly=QPolygonF([QPointF(*p) for p in self.points])
            item=self.scene().addPolygon(poly,pen("#df6133",2),QBrush(QColor(255,170,70,25)))
            item.setZValue(100);self.preview.append(item)
        for x,y in self.points:
            item=self.scene().addEllipse(-4,-4,8,8,pen("#ffffff"),QBrush(QColor("#d5522e")))
            item.setFlag(QGraphicsItem.ItemIgnoresTransformations);item.setPos(x,y);item.setZValue(101)
            self.handles.append(item)
        self._update_chip()

    def mousePressEvent(self,event):
        world=self.mapToScene(event.position().toPoint())
        if event.button()==Qt.RightButton and self.mode!="pan":
            self.finish();return
        if event.button()==Qt.LeftButton and self.mode=="nodes":
            if self.points:
                distances=[(self.mapFromScene(QPointF(*p))-event.position().toPoint()).manhattanLength() for p in self.points]
                nearest=min(range(len(distances)),key=lambda i:distances[i])
                if distances[nearest]<16:self.drag_node=nearest
            return
        if event.button()==Qt.LeftButton and self.mode!="pan":
            self.points.append([world.x(),world.y()]);self.draw_preview()
            if self.mode in ("measure","scale","direction") and len(self.points)==2:
                mode,points=self.mode,self.points.copy();self.set_mode("pan");self.pairFinished.emit(mode,points)
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        point=self.mapToScene(event.position().toPoint());self.positionChanged.emit(point.x(),point.y())
        if self.drag_node is not None:
            self.points[self.drag_node]=[point.x(),point.y()];self.draw_preview();return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self,event):
        if self.drag_node is not None:self.drag_node=None;return
        super().mouseReleaseEvent(event)
        if self.mode=="pan":self.viewportChanged.emit()

    def mouseDoubleClickEvent(self,event):
        if self.mode not in ("pan","measure","scale","direction","nodes"):
            self.finish();return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape:self.set_mode("pan");return
        if event.key() in (Qt.Key_Return,Qt.Key_Enter):self.finish();return
        if event.key()==Qt.Key_Backspace and self.points:
            self.points.pop();self.draw_preview();return
        super().keyPressEvent(event)

    def finish(self):
        if len(self.points)<3:return
        points=[]
        for p in self.points:
            if not points or p!=points[-1]:points.append(p)
        mode,key=self.mode,self.edit_key
        self.set_mode("pan")
        if mode=="nodes":self.geometryEdited.emit(key,points)
        else:self.polygonFinished.emit(mode,points)

    def wheelEvent(self,event):
        # Trackpads emit small deltas and zero-delta gesture phase events.
        # Keep a mouse-wheel notch at 1.25x without turning every small move into one.
        delta=event.angleDelta().y() or event.pixelDelta().y()
        if not delta:
            event.ignore();return
        factor=1.25**max(-4.0,min(4.0,delta/120.0))
        self.scale(factor,factor);self.viewportChanged.emit()
        event.accept()

    def fit_all(self):
        rect=self.scene().sceneRect()
        if not rect.isEmpty():self.fitInView(rect.adjusted(-rect.width()*.03,-rect.height()*.03,rect.width()*.03,rect.height()*.03),Qt.KeepAspectRatio)

    def set_image(self,array,affine,tile=False):
        old=self.tile if tile else self.base_image
        if old and old.scene():self.scene().removeItem(old)
        h,w,_=array.shape
        image=QImage(array.data,w,h,array.strides[0],QImage.Format_RGBA8888).copy()
        item=self.scene().addPixmap(QPixmap.fromImage(image))
        a,b,c,d,e,f=affine
        item.setTransform(QTransform(a,d,b,e,c,f));item.setZValue(-9 if tile else -10)
        if tile:self.tile=item
        else:self.base_image=item

    def refresh(self,project):
        was_pan=self.mode=="pan"
        self.cancel_drawing();self.mode="pan";self.setDragMode(QGraphicsView.ScrollHandDrag);self.setCursor(Qt.ArrowCursor)
        self._update_chip()
        if not was_pan:self.modeChanged.emit("pan")
        self.scene().blockSignals(True)
        self.scene().setItemIndexMethod(QGraphicsScene.NoIndex)
        total_plots=len(project.all_plots())
        for item in list(self.scene().items()):
            if item not in (self.base_image,self.tile):self.scene().removeItem(item)
        self.plot_items={}
        if project.boundary:self._polygon(project.boundary,"#314e40",QColor(0,0,0,0),3)
        for exclusion in project.exclusions:
            item=self._polygon(exclusion["geometry"],"#b64040",QColor(190,70,70,100),2)
            item.setToolTip(exclusion["kind"])
        for index,region in enumerate(project.regions):
            color=COLORS[index%len(COLORS)]
            self._polygon(region.boundary,color,QColor(0,0,0,0),2)
            for p in region.plots:
                fill=QColor(color);fill.setAlpha(50 if region.stale else (120 if p.material else 75))
                item=self._polygon(p.geometry,color,fill)
                item.setFlag(QGraphicsItem.ItemIsSelectable)
                item.setData(0,p.uid);self.plot_items[p.uid]=item
                item.setToolTip(f"{region.name} / 小区 {p.number}\n{p.material['name'] if p.material else '未分配'}\n作业块 {p.block}")
                for start,end in p.row_lines:
                    self.scene().addLine(*start,*end,pen(color,.6)).setZValue(2)
                if total_plots<=3000:
                    label=str(p.number) if self.label_mode=="编号" else (p.material["name"] if p.material else "空位")
                    text=self.scene().addSimpleText(label)
                    text.setFlag(QGraphicsItem.ItemIgnoresTransformations)
                    center=from_wkt(p.geometry).centroid
                    text.setPos(center.x,center.y);text.setZValue(4)
                    font=text.font();font.setPointSize(8);text.setFont(font)
        if project.boundary:
            xmin,ymin,xmax,ymax=from_wkt(project.boundary).bounds
            self.scene().setSceneRect(QRectF(xmin,ymin,xmax-xmin,ymax-ymin))
        elif self.base_image:
            self.scene().setSceneRect(self.base_image.sceneBoundingRect())
        else:
            self.scene().setSceneRect(QRectF(0,0,100,100))
        self.scene().setItemIndexMethod(QGraphicsScene.BspTreeIndex)
        self.scene().blockSignals(False)

    def _polygon(self,wkt,color,fill,width=1):
        shape=from_wkt(wkt)
        item=self.scene().addPolygon(QPolygonF([QPointF(x,y) for x,y in shape.exterior.coords]),pen(color,width),QBrush(fill))
        item.setZValue(1);return item

    def select_plot(self,uid):
        self.scene().blockSignals(True);self.scene().clearSelection()
        item=self.plot_items.get(uid)
        if item:item.setSelected(True);self.ensureVisible(item)
        self.scene().blockSignals(False)
