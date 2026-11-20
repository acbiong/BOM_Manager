"""发布包自检：临时数据库、Qt窗口与Excel往返，不触碰用户数据。"""
import json
import tempfile
import traceback
from contextlib import ExitStack
from pathlib import Path


def run_smoke_test(report_path):
    report = {'passed': False}
    db = None
    windows = []
    def close_resources():
        nonlocal db, windows
        try:
            for window in windows:window.close()
        finally:
            windows=[]
            if db is not None:
                db.close();db=None
    try:
        from PyQt5.QtWidgets import QApplication
        from database.database import Database
        from services.services import Services
        from ui.main_window import MainWindow, MaterialWindow, BomWindow
        from ui.about_dialog import AboutDialog
        from version import get_version
        from infrastructure.build_info import load_build_info
        from infrastructure.project_lock import ProjectLock
        from openpyxl import load_workbook
        import xlrd
        from services.external_bom import ExcelSource,build_external_bom,ALIASES
        owns_app = QApplication.instance() is None
        app = QApplication.instance() or QApplication([])
        with ExitStack() as resources:
            tmp=resources.enter_context(tempfile.TemporaryDirectory(prefix='bom-smoke-'))
            # Windows cannot remove an open SQLite database. Release windows and
            # its connection before TemporaryDirectory, including failed checks.
            resources.callback(close_resources)
            lock_target=Path(tmp)/'lock-test.db';lock_target.touch()
            guard = ProjectLock(lock_target)
            other = ProjectLock(lock_target)
            try:
                assert guard.acquire() and not other.acquire(), '项目数据库互斥失败'
            finally:
                other.close(); guard.close()
            db = Database(str(Path(tmp)/'测试.db'))
            svc = Services(db)
            root, child = [svc.create_material(dict(base_code=code,version='1',name=code,unit='pcs')) for code in ('SKU','子物料')]
            sid = svc.create_sku(root)
            svc.save_bom(root,[dict(material_id=child,quantity=1.5,unit='pcs')])
            path = Path(tmp)/'BOM.xlsx'
            svc.export_sku(sid,path)
            wb = load_workbook(path)
            try:assert wb['SKU'].cell(3,10).value==1.5
            finally:wb.close()
            external=ExcelSource(path)
            try:external_rows=external.rows('SKU')
            finally:external.close()
            headers=external_rows[0];mapping={h:h for h in headers}
            for field,aliases in ALIASES.items():
                if field not in mapping:
                    for alias in aliases:
                        if alias in headers:mapping[field]=alias;mapping.pop(alias,None);break
            tree=build_external_bom(external_rows,mapping)
            assert tree['children'][0]['quantity']==1.5 and xlrd.__version__, '外部Excel读取依赖不可用'
            mirror_id=svc.copy_sku_bom(sid);mirror=svc.for_sku(mirror_id)
            mirror.save_bom(root,[dict(material_id=child,quantity=2.5,unit='pcs')])
            assert svc.bom(root)[0]['quantity']==1.5 and mirror.bom(root)[0]['quantity']==2.5, '历史版本BOM未隔离'
            from services.snapshot_bom import migrate
            from services.current_catalog import initialize,synchronization_plan,save_confirmed,selection_tree
            migrate(db);initialize(db);mirror=svc.for_sku(mirror_id)
            second=svc.create_material(dict(base_code='SECOND',version='1',name='同步SKU',unit='pcs'))
            second_id=svc.create_sku(second);second_service=svc.for_sku(second_id)
            second_service.save_bom(second,[dict(material_id=root,quantity=1,unit='pcs'),dict(material_id=child,parent_material_id=root,quantity=2.5,unit='pcs')])
            rows=[dict(material_id=child,quantity=3.5,unit='pcs')]
            plan=synchronization_plan(mirror,root,rows)
            assert plan and plan[0]['other_skus'][0]['id']==second_id
            save_confirmed(mirror,root,rows,plan,{root:{second_id}},{})
            assert second_service.bom(root)[0]['quantity']==3.5 and svc.for_sku(sid).bom(root)[0]['quantity']==1.5
            assert selection_tree(mirror,root)[0]['data']['quantity']==3.5
            windows = [BomWindow(mirror,root),MainWindow(svc,get_version()),MaterialWindow(svc),BomWindow(svc,root),AboutDialog(get_version())]
            for window in windows:window.show()
            app.processEvents()
            from infrastructure.ui_smoke import exercise_windows
            ui_checks=exercise_windows(svc,windows[1],windows[2])
            from services import material_history as material_history
            material_history.initialize(db)
            history_id=svc.copy_sku_bom(sid);history_scope=svc.for_sku(history_id)
            previous=svc.for_sku(sid).material_snapshot(child)['name']
            material_history.save(history_scope,root,history_scope.bom(root),{child:{**history_scope.material_snapshot(child),'name':'物料历史冒烟验证'}},'fork')
            assert svc.for_sku(sid).material_snapshot(child)['name']==previous
            assert history_scope.material_snapshot(child)['name']=='物料历史冒烟验证'
            from ui.material_history import MaterialHistoryDialog,MaterialHistoryChoiceDialog
            history_view=MaterialHistoryDialog(svc,child,material_history.versions(svc,child)[0]['history_version']);windows.append(history_view);history_view.show();app.processEvents()
            from ui.bom_change_style import MODIFIED
            from PyQt5.QtGui import QColor
            history_item=history_view.tree.topLevelItem(0)
            assert history_view.previous_version is not None and history_item.font(1).bold()
            assert history_item.foreground(1).color()==QColor(MODIFIED)
            assert history_view.attribute_values['name'].font().bold()
            assert previous in history_view.attribute_values['name'].toolTip()
            assert history_view.grab().save(str(Path(report_path).with_suffix('.history_diff.png')))
            history_view.version_combo.setCurrentIndex(history_view.version_combo.findData(history_view.previous_version));app.processEvents()
            assert not history_view.tree.topLevelItem(0).font(1).bold()
            history_view.close();ui_checks.append('material_history_previous_diff')
            ui_checks.extend(['material_history_migration','material_history_metadata_isolation','material_history_readonly_window'])
            choice=MaterialHistoryChoiceDialog(history_scope,child,'新增替代料',impact_mid=root)
            choice.show();app.processEvents()
            assert choice.table.rowCount()>=1
            from services import history_selection
            from PyQt5.QtCore import Qt
            expected={s['id'] for s in history_selection.references(history_scope,child)}
            assert {choice.table.item(row,0).data(Qt.UserRole) for row in range(choice.table.rowCount())}==expected
            assert history_id not in expected and sid in expected
            choice.select_all(True);assert choice.mode().sku_ids==expected
            choice.select_all(False);assert not choice.mode().sku_ids
            if app.platformName() not in ('offscreen','minimal'):
                from PyQt5.QtTest import QTest
                assert QTest.qWaitForWindowExposed(choice,3000)
            assert choice.grab().save(str(Path(report_path).with_suffix('.history_owners.png')))
            choice.close();ui_checks.append('material_history_choice_all_boms')
            # A shared ordinary parent must keep its code when only an alternate
            # is removed; the unselected SKU history keeps the original list.
            ar,ap,ac,aa=[svc.create_material(dict(base_code=code,version='100',name=code,unit='pcs')) for code in ('ALTROOT','ALTPARENT','ALTCHILD','ALTBACKUP')]
            aid=svc.create_sku(ar);asvc=svc.for_sku(aid)
            arows=[dict(material_id=ap,quantity=1,unit='pcs'),dict(material_id=ac,parent_material_id=ap,quantity=1,unit='pcs',alternate_material_ids=[aa])]
            asvc.save_bom(ar,arows);other_id=svc.copy_sku_bom(aid)
            arows=[dict(r,alternate_material_ids=[]) for r in asvc.bom(ar)]
            amode=history_selection.select(asvc,ac,impact_mid=ap)
            assert not material_history.collect_conflicts(asvc,ar,arows,{},amode)
            assert material_history.save(asvc,ar,arows,{},amode)=={}
            assert asvc.bom(ar)[0]['material_id']==ap and not asvc.alternates(asvc.bom(ap)[0]['id'])
            other_svc=svc.for_sku(other_id)
            assert [a['material_id'] for a in other_svc.alternates(other_svc.bom(ap)[0]['id'])]==[aa]
            ui_checks.append('alternate_removal_keeps_parent_code_and_other_bom')
            # A target already at the pending content must not be offered again.
            from services.history_state import pending
            before=list(db.conn.iterdump())
            desired=[dict(r,alternate_material_ids=[],replace_children=True) for r in other_svc.bom(ar)]
            choice=MaterialHistoryChoiceDialog(other_svc,ac,'删除替代料',impact_mid=ap,comparison=pending(other_svc,ap,desired))
            choice.show();app.processEvents()
            assert choice.table.rowCount()==0 and choice.mode().matching_sku_ids=={aid}
            assert history_selection.current(other_svc,choice.mode(),desired,{})
            assert before==list(db.conn.iterdump())
            if app.platformName() not in ('offscreen','minimal'):
                assert QTest.qWaitForWindowExposed(choice,3000)
            assert choice.grab().save(str(Path(report_path).with_suffix('.history_filter.png')))
            choice.close();ui_checks.append('alternate_removal_excludes_identical_boms')
            from services.pending_history_diff import compare as pending_diff
            preview=pending_diff(other_svc,ap,desired)
            assert preview['changes'] and preview['changes'][0]['field']=='替代料'
            choice=MaterialHistoryChoiceDialog(other_svc,ap,'保存子BOM变更',preview=preview)
            windows.append(choice);choice.show();app.processEvents()
            assert choice.diff_table.rowCount()==1
            assert choice.diff_table.item(0,0).text()=='删除'
            assert 'ALTBACKUP' in choice.diff_table.item(0,3).text()
            assert not pending_diff(asvc,ap,[dict(r,alternate_material_ids=[],replace_children=True) for r in asvc.bom(ar)])['changes']
            assert choice.grab().save(str(Path(report_path).with_suffix('.pending_history.png')))
            choice.close();ui_checks.append('pending_subbom_history_diff_and_noop')
            only_alt=svc.create_material(dict(base_code='ALTONLYROOT',version='100',name='仅替代料引用',unit='pcs'))
            only_id=svc.create_sku(only_alt);only_svc=svc.for_sku(only_id)
            only_svc.save_bom(only_alt,[dict(material_id=aa,quantity=1,unit='pcs',alternate_material_ids=[ap])])
            assert only_id not in {s['id'] for s in history_selection.references(asvc,ap)}
            assert only_id not in {s['id'] for s in material_history.sku_references(svc,ap,asvc.material_snapshot(ap)['history_version'])}
            assert only_svc.material_snapshot(ap)['history_version'] is not None
            ui_checks.append('material_history_main_references_only')
            swapped=[dict(r,alternate_material_ids=[a['material_id'] for a in other_svc.alternates(r['id'])],replace_children=True) for r in other_svc.bom(ar)]
            swapped[-1].update(material_id=aa,alternate_material_ids=[ac])
            swap_choice=history_selection.select(other_svc,ap)
            assert not material_history.collect_conflicts(other_svc,ar,swapped,{},swap_choice)
            assert material_history.save(other_svc,ar,swapped,{},swap_choice)=={}
            assert other_svc.material_snapshot(ap)['version']=='100'
            assert other_svc.bom(ap)[0]['material_id']==aa
            ui_checks.append('main_alternate_swap_keeps_parent_code')
            from unittest.mock import patch
            from ui.parent_revision import ParentRevisionDialog
            from ui.bom_snapshot import draft_snapshot
            draft=BomWindow(asvc,ar);windows.append(draft);draft.show();app.processEvents()
            edits={ac:{**asvc.material_snapshot(ac),'name':'父级缓存升版验证','manufacturer':'新版制造商'}}
            before=list(db.conn.iterdump())
            with patch.object(ParentRevisionDialog,'exec_',return_value=ParentRevisionDialog.Accepted),patch.object(ParentRevisionDialog,'versions',return_value={ap:'101'}):
                assert draft.check_history_rules(edits=edits,mode=history_selection.select(asvc,ac))
            assert draft.root_item.child(0).data(0,Qt.UserRole)['version']=='101'
            assert draft_snapshot(draft)['children'][0]['version']=='101'
            assert before==list(db.conn.iterdump())
            draft.dirty=False;draft.close()
            ui_checks.append('parent_revision_immediate_draft_without_database_write')
            sr,sp,sc,sa=[svc.create_material(dict(base_code=code,version='100',name=code,unit='pcs')) for code in ('SWAPROOT','SWAPPARENT','SWAPCHILD','SWAPALT')]
            ssid=svc.create_sku(sr);ssvc=svc.for_sku(ssid)
            ssvc.save_bom(sr,[dict(material_id=sp,quantity=1,unit='pcs'),dict(material_id=sc,parent_material_id=sp,quantity=1,unit='pcs',alternate_material_ids=[sa])])
            svc.copy_sku_bom(ssid)
            editor=BomWindow(ssvc,sr);windows.append(editor)
            selected=editor.promote_alternate(editor.root_item.child(0).child(0),sa)
            editor.stage_alternate_change(selected,[]);editor.mark_dirty();editor.tree.setCurrentItem(selected)
            from ui.main_window import QMessageBox
            with patch.object(ParentRevisionDialog,'exec_',side_effect=AssertionError('Unexpected parent revision after swap/delete')),patch.object(MaterialHistoryChoiceDialog,'exec_',return_value=MaterialHistoryChoiceDialog.Accepted),patch.object(QMessageBox,'information'):
                assert editor.save()
            assert editor.tree.currentItem().data(0,Qt.UserRole)['material_id']==sa
            assert ssvc.material_snapshot(sp)['version']=='100' and not ssvc.alternates(ssvc.bom(sp)[0]['id'])
            editor.dirty=False;editor.close()
            ui_checks.append('unsaved_swap_delete_and_save_selection')
            from infrastructure.ecn_smoke import exercise_ecn
            ui_checks.extend(exercise_ecn(svc,report_path))
            # A same-identity conflicting file must never enter a fresh SKU draft.
            from services.services import BomImportError
            from openpyxl import Workbook
            check=Workbook();check.active.append(svc.BOM_HEADERS)
            check.active.append(['SECOND','1','SKU','1',1,''])
            check.active.append(['SKU','1','子物料','1',9876,''])
            source_path=Path(tmp)/'conflicting.xlsx';check.save(source_path);check.close()
            before_import=list(db.conn.iterdump())
            try:svc.for_sku(second_id).import_bom(source_path,second,persist=False,conflict_resolver=lambda _: 'incoming')
            except BomImportError as error:
                assert error.comparisons and '禁止导入' in str(error)
            else:raise AssertionError('Conflicting same-code BOM import was allowed')
            assert before_import==list(db.conn.iterdump())
            ui_checks.append('bom_import_same_identity_conflict_blocked')
            from ui.settings_dialog import SettingsDialog
            from config.config_service import ConfigService
            from config.appearance import load as load_appearance
            from ui.theme import apply_font_size,apply_theme
            from openpyxl import Workbook
            cfg=ConfigService(tmp);settings=SettingsDialog(cfg,windows[1]);windows.append(settings)
            old_size=app.font().pointSizeF();settings.show();app.processEvents()
            before_config=cfg.path.read_bytes();settings.font_size.setValue(16)
            assert app.font().pointSize()==16 and cfg.path.read_bytes()==before_config
            settings.reject();assert app.font().pointSizeF()==old_size
            settings.show()
            ui_checks.append('settings_font_live_preview_cancel')
            settings.font_size.setValue(12);settings.set_color(0,'#123456');settings.accept()
            assert load_appearance(cfg)[0]==12 and app.font().pointSize()==12
            svc.config_service=cfg;book=Workbook();svc.write_bom_sheet(book.active,root)
            assert book.active['A2'].fill.fgColor.rgb[-6:]=='123456'
            assert book.active['A2'].font.color.rgb[-6:]=='ffffff';book.close()
            apply_theme(True);app.processEvents();assert 'gridline-color:#7e899c' in app.styleSheet()
            apply_theme(False);apply_font_size(old_size)
            ui_checks.extend(['settings_font_persistence','bom_export_level_color','dark_theme_contrast'])
            report.update(passed=True,version=get_version(),build=load_build_info(),qt_platform=app.platformName(),checks=['project_ownership','sqlite','excel','sku_window','material_window','bom_window','about_window','independent_sku_mirror','external_bom_excel','xls_reader','latest_catalog_sync_confirmation','historical_snapshot_preserved']+ui_checks)
            for window in windows:window.close()
            windows=[];db.close();db=None
    except Exception:
        report['error']=traceback.format_exc()
    finally:
        close_resources()
        # Destroy native windows while QApplication is still alive, rather than
        # relying on Python/Qt shutdown order with pending widget timers.
        if locals().get('owns_app',False):
            from PyQt5.QtCore import QEvent
            for window in app.topLevelWidgets():window.deleteLater()
            app.sendPostedEvents(None,QEvent.DeferredDelete)
        from ui.operation_progress import RECENT_OPERATIONS
        report['operation_timings']=list(RECENT_OPERATIONS)
        Path(report_path).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
