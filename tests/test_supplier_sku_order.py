import unittest
import test_material_history as fixture
from services import material_history as h
from ui.main_window import MainWindow

class SupplierSkuOrderTests(unittest.TestCase):
 setUpClass=classmethod(fixture.MaterialHistoryTests.setUpClass.__func__)
 setUp=fixture.MaterialHistoryTests.setUp
 tearDown=fixture.MaterialHistoryTests.tearDown
 rows=fixture.MaterialHistoryTests.rows
 def test_supplier_name_edit_keeps_material_and_parent_codes(self):
  edits={self.c:{**self.new.material_snapshot(self.c),'name':'新名称','manufacturer':'新供应商'}}
  self.assertFalse(h.collect_conflicts(self.new,self.r,self.rows(),edits,'fork'))
  self.assertEqual(h.save(self.new,self.r,self.rows(),edits,'fork'),{})
  for mid in (self.c,self.p):self.assertEqual(self.new.material_snapshot(mid)['version'],'100')
  self.assertEqual(self.new.material_snapshot(self.c)['manufacturer'],'新供应商')
  self.assertNotEqual(self.old.material_snapshot(self.c)['manufacturer'],'新供应商')
 def test_manual_order_persists_without_changing_bom_dates(self):
  before={r['id']:r['updated_at'] for r in self.s.skus()}
  window=MainWindow(self.s)
  def ids():return [int(window.table.item(r,6).text()) for r in range(window.table.rowCount())]
  try:
   original=ids();window.table.selectRow(1);window.move_sku(original[1],-1)
   expected=[original[1],original[0],*original[2:]]
   self.assertEqual(ids(),expected)
   self.assertEqual(int(window.table.item(window.table.currentRow(),6).text()),original[1])
   window.move_sku(original[1],-1);self.assertEqual(ids(),expected)
   self.assertEqual([r['id'] for r in self.s.skus()],expected)
   window.close();window=MainWindow(self.s);self.assertEqual(ids(),expected)
   window.move_sku(original[1],1);self.assertEqual(ids(),original)
   self.assertEqual({r['id']:r['updated_at'] for r in self.s.skus()},before)
  finally:window.close()

 def test_filtered_move_keeps_hidden_rows_and_sort_can_be_overridden(self):
  window=MainWindow(self.s)
  def ids():return [int(window.table.item(r,6).text()) for r in range(window.table.rowCount())]
  try:
   window.sort_skus(1);original=ids()
   window.table.setRowHidden(1,True);window.table.selectRow(2)
   window.move_sku(original[2],-1)
   self.assertEqual(ids(),[original[2],original[1],original[0]])
   self.assertIsNone(window._sku_sort)
   self.assertEqual(int(window.table.item(window.table.currentRow(),6).text()),original[2])
  finally:window.close()
