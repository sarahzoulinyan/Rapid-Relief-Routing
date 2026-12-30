import unittest

import networkx as nx

from road_lengths import add_missing_reverse_roads


class ReverseRoadTests(unittest.TestCase):
    def test_mirrors_lengths_not_edge_keys(self):
        graph = nx.MultiDiGraph()
        graph.add_edge(1, 2, key=0, length=145.5)
        graph.add_edge(1, 2, key=3, length=63)
        graph.add_edge(3, 4, length=1)
        graph.add_edge(4, 3, length=2)
        add_missing_reverse_roads(graph)
        self.assertEqual([d["length"] for d in graph[2][1].values()], [145.5, 63])
        self.assertEqual(graph.number_of_edges(4, 3), 1)
        self.assertEqual(graph[4][3][0]["length"], 2)
