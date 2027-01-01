import unittest

import networkx as nx

from road_lengths import add_missing_reverse_roads, distance_meters, split_road, valid_point


class SplitRoadTests(unittest.TestCase):
    def test_reversed_geometry_still_connects_correct_endpoint(self):
        from shapely.geometry import LineString, Point
        graph = nx.MultiDiGraph()
        graph.add_node(1, x=0, y=0)
        graph.add_node(2, x=1, y=0)
        graph.add_edge(1, 2, length=100, geometry=LineString([(1, 0), (0, 0)]))
        split_road(graph, 1, 2, 0, 3, Point(0.25, 0))
        self.assertEqual(graph[1][3][0]["length"], 25)
        self.assertEqual(graph[3][2][0]["length"], 75)

    def test_curved_road_retains_length_and_bends(self):
        from shapely.geometry import LineString, Point
        graph = nx.MultiDiGraph()
        shape = LineString([(0, 0), (1, 1), (2, 0)])
        graph.add_edge(1, 2, length=200, geometry=shape)
        split_road(graph, 1, 2, 0, 3, Point(1, 1))
        self.assertEqual(nx.shortest_path_length(graph, 1, 2, weight="length"), 200)
        self.assertEqual(list(graph[3][1][0]["geometry"].coords), [(1, 1), (0, 0)])
        self.assertEqual(graph[1][3][0]["length"], 100)


class DistanceTests(unittest.TestCase):
    def test_empty_centroids_are_not_routable(self):
        from shapely.geometry import Point
        self.assertFalse(valid_point(None))
        self.assertFalse(valid_point(Point()))
        self.assertFalse(valid_point(Point(0, float("inf"))))
        self.assertTrue(valid_point(Point(-118, 34)))

    def test_distance_uses_meters_and_accounts_for_latitude(self):
        self.assertEqual(distance_meters(-118, 34, -118, 34), 0)
        self.assertAlmostEqual(distance_meters(0, 0, 0.001, 0), 111.2, places=1)
        self.assertAlmostEqual(distance_meters(0, 60, 0.001, 60), 55.6, places=1)


class ReverseRoadTests(unittest.TestCase):
    def test_preserves_curved_road_shape_in_reverse_direction(self):
        from shapely.geometry import LineString
        graph = nx.MultiDiGraph()
        shape = LineString([(0, 0), (1, 2), (3, 0)])
        graph.add_edge(1, 2, length=7, geometry=shape)
        add_missing_reverse_roads(graph)
        self.assertEqual(list(graph[2][1][0]["geometry"].coords), list(shape.coords)[::-1])
        self.assertEqual(graph[1][2][0]["geometry"], shape)

    def test_mirrors_lengths_not_edge_keys(self):
        graph = nx.MultiDiGraph()
        graph.add_edge(1, 2, key=0, length=145.5)
        graph.add_edge(1, 2, key=3, length=63)
        graph.add_edge(3, 4, length=1)
        graph.add_edge(4, 3, length=2)
        add_missing_reverse_roads(graph)
        self.assertEqual([d["length"] for d in graph[2][1].values()], [145.5, 63])
        self.assertEqual(graph[2][1][3]["length"], 63)
        self.assertEqual(graph.number_of_edges(4, 3), 1)
        self.assertEqual(graph[4][3][0]["length"], 2)
