"""Offline routing tests using small directed graphs."""

import unittest

import networkx as nx

from MultiTSP import nearest_unvisited_node


class NearestBuildingTests(unittest.TestCase):
    def test_preserves_node_ids_at_equal_distances(self):
        graph = nx.MultiDiGraph()
        graph.add_edge(0, 1, length=2)
        graph.add_edge(0, "001", length=2)
        graph.nodes["001"]["node_type"] = "building"
        self.assertEqual(
            nearest_unvisited_node(graph, 0, {0}), ("001", 2, [0, "001"])
        )
