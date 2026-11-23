import unittest
from unittest.mock import patch
from PyQt5.QtWidgets import QApplication,QDialog
import test_material_history as fixture
from ui.parent_revision import ParentRevisionDialog,QMessageBox
from services.snapshot_bom import validate_parent_version

class ParentRevisionValidationTests(unittest.TestCase):
 setUpClass=classmethod(fixture.MaterialHistoryTests.setUpClass.__func__)
 setUp=fixture.MaterialHistoryTests.setUp
 tearDown=fixture.MaterialHistoryTests.tearDown
 def test_dialog_rejects_same_lower_and_empty_then_accepts_higher(self):
  material=self.new.material_snapshot(self.p)
  problem=dict(material_id=self.p,label='P100',before=['C'],after=[])
  dialog=ParentRevisionDialog(self.new,[problem]);combo=dialog.combos[self.p]
  self.assertEqual(dialog.table.horizontalHeaderItem(4).text(),'当前版本号')
  self.assertEqual(dialog.table.item(0,4).text(),'100')
  self.assertIs(dialog.table.cellWidget(0,5),combo)
  before=list(self.db.conn.iterdump())
  try:
   for value in ('','100','099','0100'):
    combo.setEditText(value)
    with patch.object(QMessageBox,'warning') as warning:
     dialog.validate();warning.assert_called_once()
    self.assertEqual(dialog.result(),QDialog.Rejected)
   combo.setEditText('101');dialog.validate()
   self.assertEqual(dialog.result(),QDialog.Accepted)
   self.assertEqual(dialog.versions(),{self.p:'101'})
   self.assertEqual(list(self.db.conn.iterdump()),before)
  finally:dialog.close()
 def test_leading_zero_revision_is_not_a_new_version(self):
  material=dict(base_code='BC2-0100965',version='061',name='碳板组件')
  for version in ('061','61','060'):
   with self.assertRaises(ValueError):validate_parent_version(material,version)
  self.assertEqual(validate_parent_version(material,' 062 '),'062')
