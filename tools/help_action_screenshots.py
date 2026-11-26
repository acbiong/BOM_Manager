"""Capture actual controls and annotate their measured rectangles at build time."""
import json, math
from pathlib import Path
from unittest.mock import patch
from PyQt5.QtCore import Qt,QPoint,QRect,QPointF
from PyQt5.QtGui import QPainter,QPen,QColor,QPolygonF
from PyQt5.QtWidgets import QApplication,QDialogButtonBox,QMenu,QToolBar,QComboBox,QLineEdit,QAbstractItemView,QScrollArea


def generate(out,main,materials,bom,svc):
    from ui.main_window import ProjectDialog,CreateMaterialDialog,NewSkuDialog,MaterialHeaderMappingDialog
    from ui.interactive_windows import QFileDialog,QInputDialog
    from ui.material_search import MaterialSearchDialog
    from ui.help_guides import GUIDE_KEYS
    from services.services import MATERIAL_IMPORT_HEADERS
    manifest={};dialogs=[]
    def shown(w):
        w.show();QApplication.processEvents();return w
    def dialog(w):
        dialogs.append(w);return shown(w)
    def action(menu,text):
        return next(a for a in menu.actions() if a.text()==text)
    def snap(key,w,target=None,rect=None):
        shown(w)
        if target is not None:
            for area in w.findChildren(QScrollArea):
                if area.widget() is not None and area.widget().isAncestorOf(target):area.ensureWidgetVisible(target)
            QApplication.processEvents()
            rect=QRect(target.mapTo(w,QPoint(0,0)),target.size())
        rect=rect.adjusted(-2,-2,2,2).intersected(w.rect().adjusted(2,2,-2,-2))
        if rect.isEmpty():raise RuntimeError('截图目标不可见：'+key)
        pix=w.grab();ratio=pix.devicePixelRatio();pix.setDevicePixelRatio(1)
        r=QRect(round(rect.x()*ratio),round(rect.y()*ratio),round(rect.width()*ratio),round(rect.height()*ratio))
        painter=QPainter(pix);painter.setRenderHint(QPainter.Antialiasing);painter.setPen(QPen(QColor('#ed1826'),3));painter.setBrush(Qt.NoBrush);painter.drawRect(r)
        end=QPointF(r.center().x(),r.top())
        if r.top()>75:start=end+QPointF(55,-60)
        elif r.bottom()+75<pix.height():end=QPointF(r.center().x(),r.bottom());start=end+QPointF(55,60)
        else:end=QPointF(r.right(),r.center().y());start=end+QPointF(55,30)
        start.setX(max(12,min(pix.width()-12,start.x())));start.setY(max(12,min(pix.height()-12,start.y())))
        painter.drawLine(start,end);angle=math.atan2(end.y()-start.y(),end.x()-start.x());head=[end]
        for delta in (-.48,.48):head.append(end-QPointF(13*math.cos(angle+delta),13*math.sin(angle+delta)))
        painter.setBrush(QColor('#ed1826'));painter.drawPolygon(QPolygonF(head));painter.end()
        name='action_'+key
        if not pix.save(str(out/(name+'.png'))):raise RuntimeError('无法写入'+name)
        manifest[name]=dict(window=w.windowTitle(),target=[rect.x(),rect.y(),rect.width(),rect.height()],size=[pix.width(),pix.height()])
    def bar(key,w,text):
        menu=w.menuBar();a=action(menu,text);r=menu.actionGeometry(a);r.translate(menu.mapTo(w,QPoint()));snap(key,w,rect=r)
    def ok(key,w):snap(key,w,w.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok));w.hide()
    def save_button(w):
        return next(b for b in w.findChild(QDialogButtonBox).buttons() if w.findChild(QDialogButtonBox).buttonRole(b)==QDialogButtonBox.AcceptRole)
    def file_dialog(title,save,filename):
        w=QFileDialog(main,title,str(out), 'Excel (*.xlsx)' if filename.endswith('xlsx') else 'SQLite (*.db)')
        w.setOption(QFileDialog.DontUseNativeDialog,True);w.setOption(QFileDialog.DontConfirmOverwrite,True)
        w.setAcceptMode(QFileDialog.AcceptSave if save else QFileDialog.AcceptOpen);w.selectFile(filename);return dialog(w)
    bar('project_menu',main,'项目');menu=action(main.menuBar(),'项目').menu();shown(menu)
    snap('project_new',menu,rect=menu.actionGeometry(action(menu,'新增项目')));menu.hide()
    project=dialog(ProjectDialog(main,svc.project()));project.setWindowTitle('请填写新项目信息')
    for field,key in [('project_code','project_code'),('project_name','project_name'),('product_name','product_name'),('product_model','product_model')]:snap(key,project,project.e[field])
    ok('project_ok',project)
    f=file_dialog('创建新项目数据库',True,'新项目.db');snap('database_name',f,f.findChild(QLineEdit,'fileNameEdit'));snap('database_save',f,save_button(f));f.hide()
    bar('library_open',main,'物料库');bar('material_new',materials,'新建物料')
    data=dict(svc.db.conn.execute('SELECT * FROM materials ORDER BY id LIMIT 1').fetchone())
    new_code=data['base_code']+'-NEW'
    while svc.db.conn.execute('SELECT 1 FROM materials WHERE base_code=? AND version=?',(new_code,data['version'])).fetchone():new_code+='-NEW'
    material=dialog(CreateMaterialDialog(main,data={**data,'base_code':new_code}))
    for field in ('base_code','version','name','description','grade','manufacturer','mpn'):
        snap('material_'+field,material,material.e[field])
    snap('material_unit',material,material.unit);snap('material_mp_flag',material,material.mp_flag)
    material.e['base_code'].setText(data['base_code'])
    if not material.check_duplicate_code():raise RuntimeError('重复物料截图未触发查重')
    snap('material_duplicate',material,material.duplicate_notice)
    material.e['base_code'].setText(new_code);ok('material_ok',material)
    bar('import_open',materials,'导入物料')
    from openpyxl import Workbook
    book=Workbook();book.active.title='物料清单';book.active.append(MATERIAL_IMPORT_HEADERS);book.create_sheet('填写说明');book.save(out/'物料清单.xlsx');book.close()
    f=file_dialog('导入物料清单',False,'物料清单.xlsx');snap('import_file',f,f.findChild(QLineEdit,'fileNameEdit'));snap('import_file_ok',f,save_button(f));f.hide()
    sheet=QInputDialog(main);sheet.setWindowTitle('选择物料工作表');sheet.setLabelText('请选择物料所在的工作表（Sheet）：');sheet.setComboBoxItems(['物料清单','填写说明']);dialog(sheet)
    snap('import_sheet',sheet,sheet.findChild(QComboBox));ok('import_sheet_ok',sheet)
    rows=[tuple(data.get(k,'') or '' for k in ('base_code','version','name','description','unit','grade','mp_flag','manufacturer','mpn'))]
    mapping=dialog(MaterialHeaderMappingDialog('物料清单.xlsx',MATERIAL_IMPORT_HEADERS,[],main,preview_rows=rows))
    for i,field in enumerate(MATERIAL_IMPORT_HEADERS):
        mapping.mapping_table.scrollToItem(mapping.mapping_table.item(0,i),QAbstractItemView.PositionAtCenter);QApplication.processEvents();snap('mapping_'+str(i),mapping,mapping.combos[field])
    snap('mapping_preview',mapping,mapping.preview);ok('mapping_ok',mapping)
    shown(main.sku_menu);snap('sku_list_export',main.sku_menu,rect=main.sku_menu.actionGeometry(action(main.sku_menu,'导出SKU清单')));main.sku_menu.hide()
    project_info=svc.project();f=file_dialog('导出SKU清单',True,(project_info['project_code']+' '+project_info['project_name']+' SKU清单.xlsx').strip())
    snap('sku_list_filename',f,f.findChild(QLineEdit,'fileNameEdit'));snap('sku_list_save',f,save_button(f));f.hide()
    shown(main.sku_menu);snap('sku_new',main.sku_menu,rect=main.sku_menu.actionGeometry(action(main.sku_menu,'新建SKU')));main.sku_menu.hide();sku=dialog(NewSkuDialog(svc,main))
    candidate=next((i for i in range(sku.model.rowCount()) if sku.model.item(i).isEnabled()),None)
    if candidate is None:raise RuntimeError('截图数据库没有可用于新建SKU的物料')
    sku.combo.setCurrentIndex(candidate);snap('sku_input',sku,sku.combo)
    sku.combo.showPopup();QApplication.processEvents();view=sku.combo.view();view.scrollTo(view.model().index(candidate,0),QAbstractItemView.PositionAtCenter);QApplication.processEvents()
    popup=view.window();r=view.visualRect(view.model().index(candidate,0));r.translate(view.viewport().mapTo(popup,QPoint()));snap('sku_pick',popup,rect=r);sku.combo.hidePopup();ok('sku_ok',sku)
    sid=next((key for key,value in main._bom_windows.items() if value is bom),None)
    row=next((i for i in range(main.table.rowCount()) if int(main.table.item(i,6).text())==sid),0)
    main.table.selectRow(row);rect=main.table.visualItemRect(main.table.item(row,1));rect.translate(main.table.viewport().mapTo(main,QPoint()));snap('bom_open',main,rect=rect)
    if bom is None or bom.root_item.childCount()==0:raise RuntimeError('截图BOM必须包含子物料')
    # All edits below affect only the SQLite backup and in-memory demo.
    sid=getattr(bom.svc,'sku_id',None)
    if sid:svc.set_sku_locked(sid,False)
    else:
        svc.db.conn.execute('UPDATE skus SET locked=0 WHERE material_id=?',(bom.root,));svc.db.conn.commit()
    bom.apply_lock_state();bom.tree.expandToDepth(1);node=bom.root_item.child(0);bom.tree.setCurrentItem(node);bom.show_item_info(node)
    r=bom.tree.visualItemRect(node);r.translate(bom.tree.viewport().mapTo(bom,QPoint()));snap('bom_select',bom,rect=r)
    changed=svc.material_snapshot(node.data(0,Qt.UserRole)['material_id'])
    bom._material_edits[changed['id']]={**changed,'name':changed['name']+'（新版名称）'};bom.show_item_info(node)
    snap('bom_material_pending',bom,bom.fields['name'])
    bom._material_edits.clear();bom.show_item_info(node)
    for field in ('quantity','position','remark'):
        bom.info_scroll.ensureWidgetVisible(bom.fields[field]);QApplication.processEvents();snap('bom_'+field,bom,bom.fields[field])
    bom.fields['remark'].setText('帮助示例：核对装配位置');QApplication.processEvents()
    toolbar=bom.findChild(QToolBar);snap('bom_save',bom,toolbar.widgetForAction(bom.save_action))
    if not bom.undo_action.isEnabled():raise RuntimeError('撤销截图缺少编辑操作')
    snap('bom_undo',bom,toolbar.widgetForAction(bom.undo_action));bom.history.undo()
    if not bom.redo_action.isEnabled():raise RuntimeError('恢复截图缺少撤销操作')
    snap('bom_redo',bom,toolbar.widgetForAction(bom.redo_action));bom.history.redo();bom.dirty=False;bom.load()
    snap('export_bom',bom,toolbar.widgetForAction(bom.export_action));snap('export_purchase',bom,toolbar.widgetForAction(bom.purchase_export_action))
    f=file_dialog('导出BOM',True,'SKU BOM.xlsx');snap('export_name',f,f.findChild(QLineEdit,'fileNameEdit'));snap('export_save',f,save_button(f));f.hide()
    bar('search_open',materials,'查找物料');search=dialog(MaterialSearchDialog(materials));search.fields['code'].setText(data['base_code']);snap('search_code',search,search.fields['code']);search.fields['name'].setText(data['name']);snap('search_name',search,search.fields['name']);snap('search_run',search,search.search_button);search.search()
    r=search.table.visualItemRect(search.table.item(0,1));r.translate(search.table.viewport().mapTo(search,QPoint()));snap('search_result',search,rect=r);search.hide()
    snap('sku_context',main,rect=rect)
    pos=main.table.visualItemRect(main.table.item(0,1)).center();sid=int(main.table.item(0,6).text());svc.set_sku_locked(sid,False)
    def menu_capture(menu,*args):
        menu.setStyleSheet('QMenu {font-size:12px;} QMenu::item {padding:2px 12px;}')
        shown(menu)
        for text,key in [('复制BOM','sku_copy'),('锁定SKU','sku_lock'),('取消锁定','sku_unlock')]:
            matches=[a for a in menu.actions() if a.text()==text]
            if matches:snap(key,menu,rect=menu.actionGeometry(matches[0]))
        menu.hide();return None
    with patch.object(QMenu,'exec_',menu_capture):main.sku_context_menu(pos)
    svc.set_sku_locked(sid,True)
    with patch.object(QMenu,'exec_',menu_capture):main.sku_context_menu(pos)
    from ui.sku_ecn import EcnDialog
    from services.sku_ecn import values as ecn_values
    sample=next((r for r in svc.skus() if r['ecn_content']),svc.skus()[0])
    main.refresh();row=next(i for i in range(main.table.rowCount()) if int(main.table.item(i,6).text())==sample['id'])
    main.table.scrollToItem(main.table.item(row,8));QApplication.processEvents()
    rect=main.table.visualItemRect(main.table.item(row,8));rect.translate(main.table.viewport().mapTo(main,QPoint()))
    snap('sku_ecn_cell',main,rect=rect)
    ecn=dialog(EcnDialog(ecn_values(sample),main));snap('sku_ecn_form',ecn,ecn.editor);ecn.hide()
    from ui.material_history import MaterialHistoryDialog,MaterialHistoryChoiceDialog
    from services.material_history import versions
    column=materials._base_column_labels.index('物料历史版本')
    materials.t.scrollToItem(materials.t.item(0,column));QApplication.processEvents()
    rect=materials.t.visualItemRect(materials.t.item(0,column));rect.translate(materials.t.viewport().mapTo(materials,QPoint()))
    snap('material_history_column',materials,rect=rect)
    mid=bom.root_item.child(0).data(0,Qt.UserRole)['material_id']
    from services.current_catalog import latest_skus
    from services.material_history import definitions,affected
    choice_service=bom.svc;choice_mid=mid
    for sku in latest_skus(svc):
        candidate=svc.for_sku(sku['id'])
        match=next((m for m in definitions(candidate) if affected(candidate,[m])),None)
        if match is not None:choice_service=candidate;choice_mid=match;break
    # Demonstrate the deletion filter with actual project content, on the
    # generator's disposable copy. No synthetic material data is introduced.
    from services.history_state import pending,matching_skus
    from services.history_selection import references
    choice_options={};choice_title='编辑此物料'
    for sku in latest_skus(svc):
        candidate=svc.for_sku(sku['id'])
        rows=[dict(r,alternate_material_ids=[a['material_id'] for a in candidate.alternates(r['id'])],replace_children=True) for r in candidate.bom(sku['material_id'])]
        selected=next((r for r in rows if r['alternate_material_ids'] and references(candidate,r['material_id']) and references(candidate,r['parent_material_id'])),None)
        if selected is None:continue
        subject=selected['material_id'];removed=selected['alternate_material_ids'][0]
        for row in rows:
            if row['material_id']==subject:row['alternate_material_ids']=[a for a in row['alternate_material_ids'] if a!=removed]
        comparison=pending(candidate,subject,rows);refs=references(candidate,subject)
        matching=matching_skus(candidate,subject,comparison,refs)
        if len(matching)==len(refs):continue
        choice_service=candidate;choice_mid=subject;choice_title='删除替代料'
        choice_options=dict(impact_mid=selected['parent_material_id'],comparison=comparison,scope=(refs,matching));break
    if choice_options:
        from services.pending_history_diff import compare as pending_diff
        choice_mid=choice_options['impact_mid'];choice_title='保存子BOM变更'
        choice_options=dict(preview=pending_diff(choice_service,choice_mid,rows))
    else:
        # Some projects only have alternates directly below SKU roots. Show a
        # quantity edit under a genuinely shared sub-BOM in that case.
        from services.pending_history_diff import compare as pending_diff
        for sku in latest_skus(svc):
            candidate=svc.for_sku(sku['id'])
            rows=[dict(r,alternate_material_ids=[a['material_id'] for a in candidate.alternates(r['id'])],replace_children=True) for r in candidate.bom(sku['material_id'])]
            selected=next((r for r in rows if references(candidate,r['parent_material_id'])),None)
            if selected is None:continue
            selected['quantity']=float(selected['quantity'])+1
            choice_service=candidate;choice_mid=selected['parent_material_id'];choice_title='保存子BOM变更'
            choice_options=dict(preview=pending_diff(candidate,choice_mid,rows));break
    choice=dialog(MaterialHistoryChoiceDialog(choice_service,choice_mid,choice_title,bom,**choice_options));snap('material_history_choose',choice,getattr(choice,'diff_table',choice.table));choice.hide()
    sample=svc.db.conn.execute('SELECT b.material_id,b.history_version,COUNT(*) n FROM material_history_bindings b JOIN skus s ON s.id=b.sku_id WHERE EXISTS (SELECT 1 FROM material_histories h WHERE h.material_id=b.material_id AND h.history_version<b.history_version) AND (s.material_id=b.material_id OR EXISTS (SELECT 1 FROM mirror_material_usage u WHERE u.sku_id=b.sku_id AND u.material_id=b.material_id AND u.role="main")) GROUP BY b.material_id,b.history_version ORDER BY b.history_version DESC,n DESC LIMIT 1').fetchone()
    view_mid=sample['material_id'] if sample else mid;view_version=sample['history_version'] if sample else versions(svc,mid)[0]['history_version']
    viewer=dialog(MaterialHistoryDialog(svc,view_mid,view_version,materials));snap('material_history_view',viewer,viewer.tree)
    snap('material_history_switch',viewer,viewer.version_combo);snap('material_history_references',viewer,viewer.references_group);viewer.hide()
    from help_more_screenshots import generate as generate_more
    generate_more(locals())
    bar('settings_open',main,'设置')
    from ui.settings_dialog import SettingsDialog
    settings=dialog(SettingsDialog(svc.config_service,main))
    snap('settings_font',settings,settings.font_size)
    snap('settings_colors',settings,settings.color_buttons[0].parentWidget())
    snap('settings_save',settings,settings.buttons.button(QDialogButtonBox.Save));settings.hide()
    for w in dialogs:w.close();w.deleteLater()
    (out/'物料清单.xlsx').unlink(missing_ok=True)
    if set(manifest)!=set(GUIDE_KEYS):raise RuntimeError('教程标注资源不匹配：'+str(set(GUIDE_KEYS)^set(manifest)))
    (out/'actions.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
