import unittest

from PySide6.QtWidgets import QApplication, QTreeWidgetItem
from main import PartsTree, Qt


class SelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tree = PartsTree()
        self.group = QTreeWidgetItem(self.tree, ["Group"])
        self.a = QTreeWidgetItem(self.group, ["A"])
        self.b = QTreeWidgetItem(self.group, ["B"])
        self.c = QTreeWidgetItem(self.tree, ["C"])
        self.tree.set_visibility(None, 0)

    def states(self):
        return [item.data(1, Qt.UserRole)
                for item in (self.group, self.a, self.b, self.c)]

    def test_isolate_across_groups(self):
        self.tree.set_visibility([self.a, self.c], 0, isolate=True)
        self.assertEqual(self.states(), [3, 0, 2, 0])
        self.tree.set_visibility(None, 0)
        self.assertEqual(self.states(), [0, 0, 0, 0])

    def test_siblings_and_overlapping_selection(self):
        self.tree.set_visibility([self.a, self.b], 1)
        self.assertEqual(self.states(), [1, 1, 1, 0])
        self.tree.set_visibility([self.group, self.a, self.c], 2)
        self.assertEqual(self.states(), [2, 2, 2, 2])
