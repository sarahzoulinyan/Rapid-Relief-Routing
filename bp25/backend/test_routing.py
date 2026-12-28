"""Offline routing tests using small directed graphs."""

import unittest

import networkx as nx

from MultiTSP import nearest_unvisited_node


class NearestBuildingTests(unittest.TestCase):
    def test_uses_shortest_parallel_road_without_key_zero(self):
        graph = nx.MultiDiGraph()
        graph.add_edge(1, 2, key=3, length=9)
        graph.add_edge(1, 2, key=5, length=1)
        graph.add_edge(1, 3, length=4)
        for node in (2, 3):
            graph.nodes[node]["node_type"] = "building"
        self.assertEqual(nearest_unvisited_node(graph, 1, {1}), (2, 1, [1, 2]))

    def test_preserves_node_ids_at_equal_distances(self):
        graph = nx.MultiDiGraph()
        graph.add_edge(0, 1, length=2)
        graph.add_edge(0, "001", length=2)
        graph.nodes["001"]["node_type"] = "building"
        self.assertEqual(
            nearest_unvisited_node(graph, 0, {0}), ("001", 2, [0, "001"])
        )
