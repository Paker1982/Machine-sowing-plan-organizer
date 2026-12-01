"""Static planning-map rendering for PNG and landscape A3 PDF exports."""
from __future__ import annotations

import math

from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QImage,QPainter,QColor,QPageSize,QPageLayout,QPdfWriter
from shapely import from_wkt

from .imagery import read_preview,crs_label
from .platform_ui import ui_font


def render_map(project,png,pdf):
    """Draw the project's current layout; returns layout bounds used by tests and checks."""
    from PySide6.QtGui import QTransform,QPolygonF,QPen,QBrush
    from PySide6.QtCore import QPointF
    from .canvas import COLORS
    image=QImage(1800,1200,QImage.Format_RGB32);image.fill(QColor("white"));painter=QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    # Measure the same wrapped text we draw, then reserve its actual height.
    painter.setPen(QColor("#164f44"));header_bottom=18.0;header_bounds=[]
    for text,size in [(f"{project.name} · 布局 v{project.revision} · {len(project.all_plots())} 个小区",16),
                      (project.coordinate_source+" | "+crs_label(project.crs),10)]:
        painter.setFont(ui_font(size))
        flags=Qt.AlignLeft|Qt.TextWrapAnywhere
        bounds=painter.boundingRect(QRectF(25,header_bottom,1750,600),flags,text)
        if bounds.bottom()>500:
            painter.end();raise ValueError("规划图标题或坐标来源说明过长，请缩短项目名称或来源说明后导出。完整坐标定义无需修改。")
        painter.drawText(bounds,flags,text);header_bounds.append(bounds)
        header_bottom=bounds.bottom()+8
    map_top=max(110,header_bottom+12);map_height=1050-map_top
    xmin,ymin,xmax,ymax=from_wkt(project.boundary).bounds
    scale=min(1660/(xmax-xmin),map_height/(ymax-ymin))
    transform=QTransform(scale,0,0,-scale,70+(1660-(xmax-xmin)*scale)/2-xmin*scale,map_top+(map_height-(ymax-ymin)*scale)/2+ymax*scale)
    painter.save();painter.setClipRect(QRectF(70,map_top,1660,map_height))
    painter.setWorldTransform(transform)
    if project.image:
        arr,t=read_preview(project.image,(xmin,ymin,xmax,ymax),max_size=2400)
        h,w,_=arr.shape;bitmap=QImage(arr.data,w,h,arr.strides[0],QImage.Format_RGBA8888).copy()
        a,b,c,d,e,f=t;painter.save();painter.setWorldTransform(QTransform(a,d,b,e,c,f),True);painter.drawImage(QPointF(0,0),bitmap);painter.restore()
    def draw(wkt,color,alpha,width=1):
        shape=from_wkt(wkt);p=QPen(QColor(color));p.setWidthF(width);p.setCosmetic(True)
        fill=QColor(color);fill.setAlpha(alpha);painter.setPen(p);painter.setBrush(QBrush(fill))
        painter.drawPolygon(QPolygonF([QPointF(x,y) for x,y in shape.exterior.coords]))
        return shape
    draw(project.boundary,"#314e40",0,3)
    for e in project.exclusions:draw(e["geometry"],"#b64040",100,2)
    for index,r in enumerate(project.regions):
        color=COLORS[index%len(COLORS)]
        draw(r.boundary,color,0,2)
        for plot in r.plots:
            shape=draw(plot.geometry,color,85)
            for start,end in plot.row_lines:painter.drawLine(QPointF(*start),QPointF(*end))
            bounds=shape.bounds
            if min(bounds[2]-bounds[0],bounds[3]-bounds[1])*scale>=13:
                centroid=shape.centroid
                center=transform.map(QPointF(centroid.x,centroid.y))
                painter.save();painter.resetTransform();painter.setFont(ui_font(8));painter.setPen(QColor("#142620"))
                painter.drawText(QRectF(center.x()-40,center.y()-8,80,16),Qt.AlignCenter,str(plot.number));painter.restore()
    painter.restore();painter.setPen(QColor("#164f44"));painter.setFont(ui_font(10))
    painter.drawText(25,1110," | ".join(f"{r.name}：{len(r.plots)} 小区 / {r.parameters.rows_per_plot} 行区" for r in project.regions))
    distance=10**math.floor(math.log10((xmax-xmin)/5))
    painter.drawLine(25,1140,int(25+distance*scale),1140);painter.drawText(int(35+distance*scale),1145,f"{distance:g} m")
    painter.drawText(25,1175,"小区内细线为实际种植行；红色为禁种/道路/地头。+X 向右，+Y 向上。转场与掉头须现场核对。")
    painter.end()
    if not image.save(str(png)):raise OSError("无法保存规划图 PNG。")
    writer=QPdfWriter(str(pdf));writer.setPageSize(QPageSize(QPageSize.A3));writer.setPageOrientation(QPageLayout.Landscape);writer.setResolution(150)
    painter=QPainter(writer);rect=writer.pageLayout().paintRectPixels(150)
    fitted=image.size();fitted.scale(rect.size(),Qt.KeepAspectRatio)
    painter.drawImage(QRectF(rect.x()+(rect.width()-fitted.width())/2,rect.y()+(rect.height()-fitted.height())/2,fitted.width(),fitted.height()),image);painter.end()
    return {"header_bounds":header_bounds,"map_bounds":QRectF(70,map_top,1660,map_height),"coordinate_text":project.coordinate_source+" | "+crs_label(project.crs)}
