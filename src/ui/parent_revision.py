from PyQt5.QtWidgets import QDialog,QVBoxLayout,QLabel,QTableWidget,QTableWidgetItem,QComboBox,QDialogButtonBox,QMessageBox,QAbstractItemView
from ui.interactive_windows import QDialog,QMessageBox
from PyQt5.QtCore import Qt,QTimer

class ParentRevisionDialog(QDialog):
    def __init__(self,service,conflicts,parent=None):
        super().__init__(parent);self.setWindowTitle('BOM变更检查 — 父物料编码需要升版');self.resize(1000,500)
        self.combos={};self.materials={};layout=QVBoxLayout(self)
        label=QLabel('请为以下普通父项选择或输入新的物料编码版本号。表格列出具体差异及其他主料引用方。\n启用物料历史记录后，除名称、规格、等级、供应商（制造商）和P/M外的物料属性及数量均检查父项编码升版；修改等级、位置、备注，以及单纯新增、删除替代料、主替互换及排序不要求升版。\n确认后新版本立即显示在BOM缓存中，保存才写入数据库；SKU不受此自动升版限制。');label.setWordWrap(True);layout.addWidget(label)
        table=QTableWidget(len(conflicts),6);self.table=table;table.setHorizontalHeaderLabels(['父物料','移除子料\n基础编码','新增子料\n基础编码','其他引用SKU\n及历史版本','当前版本号','新版本号']);table.setEditTriggers(QAbstractItemView.NoEditTriggers);table.setWordWrap(True)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        for row,problem in enumerate(conflicts):
            material=service.material_snapshot(problem['material_id']);self.materials[material['id']]=material
            before=set(problem['before']);after=set(problem['after'])
            removed=[code for code in problem['before'] if code not in after]
            added=[code for code in problem['after'] if code not in before]
            usages='\n'.join(f"{sku['base_code']}{sku['version']} {sku['name']} / 历史版本{sku['mirror_version']}" for sku in problem.get('other_skus',[]))
            for col,value in enumerate([problem['label']+('\n'+problem['detail'] if problem.get('detail') else ''),'\n'.join(removed) or '（无）','\n'.join(added) or '（无）',usages or '（无其他SKU引用）',material['version']]):
                item=QTableWidgetItem(value);item.setTextAlignment(Qt.AlignCenter if col==4 else Qt.AlignLeft|Qt.AlignTop);table.setItem(row,col,item)
            combo=QComboBox();combo.setEditable(True);combo.addItem('')
            for other in service.db.conn.execute('SELECT version FROM materials WHERE base_code=? AND id<>? ORDER BY version',(material['base_code'],material['id'])):combo.addItem(other[0])
            combo.lineEdit().setPlaceholderText('输入新版本')
            combo.setToolTip('当前版本：'+material['version']+'，请输入不同且更高的新版本')
            self.combos[material['id']]=combo;table.setCellWidget(row,5,combo)
        table.horizontalHeader().setStretchLastSection(True);layout.addWidget(table,1)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);buttons.accepted.connect(self.validate);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'table'):QTimer.singleShot(0,self.fit_columns)
    def fit_columns(self):
        width=self.table.viewport().width()
        for col,ratio in enumerate((.23,.14,.14,.25,.10,.14)):
            self.table.setColumnWidth(col,max(80,int(width*ratio)))
        self.table.resizeRowsToContents()
        self.table.updateGeometries()
    def versions(self):return {mid:combo.currentText().strip() for mid,combo in self.combos.items()}
    def validate(self):
        from services.snapshot_bom import validate_parent_version
        for mid,version in self.versions().items():
            try:validate_parent_version(self.materials[mid],version)
            except ValueError as error:
                QMessageBox.warning(self,'父物料版本号无效',str(error))
                self.combos[mid].setFocus();self.combos[mid].lineEdit().selectAll()
                return
        self.accept()
