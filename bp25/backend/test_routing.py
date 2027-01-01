"""Offline routing tests using small directed graphs."""

import unittest
from unittest.mock import patch

import networkx as nx
from MultiTSP import simulated_annealing

from MultiTSP import (
    anneal, dist, gen_route_from_pure, get_actual_solution, get_init_solution, nearest_unvisited_node,
)


class TransferTests(unittest.TestCase):
    def test_no_search_needed_for_zero_length_routes(self):
        with patch("MultiTSP.anneal") as move:
            self.assertEqual(simulated_annealing(None, {}, {}), ({}, {}))
            self.assertEqual(simulated_annealing(None, {1: [1]}, {1: 0}), ({1: [1]}, {1: 0}))
            move.assert_not_called()
        for temp in (0, -1, float("nan")):
            with self.assertRaises(ValueError):
                simulated_annealing(None, {1: [1, 2]}, {1: 1}, T=temp)

    def test_reuses_distances_only_within_one_optimization(self):
        graph = nx.MultiDiGraph()
        graph.add_edge(1, 2, length=5)
        graph.add_edge(2, 3, length=5)
        graph.add_edge(1, 3, length=6)
        graph.add_edge(4, 2, length=1)
        with patch("MultiTSP.dist", wraps=dist) as search:
            simulated_annealing(graph, {1: [1, 2, 3], 4: [4]}, {1: 10, 4: 0})
            self.assertLessEqual(search.call_count, 16)
            count = search.call_count
            simulated_annealing(graph, {1: [1, 2, 3], 4: [4]}, {1: 10, 4: 0})
            self.assertGreater(search.call_count, count)

    def test_keeps_best_allocation_after_later_regression(self):
        routes = {1: [1, 2, 3], 4: [4]}
        lengths = {1: 10, 4: 0}
        def move(graph, stops, costs, temperature, distance):
            if costs[1] == 10:
                stops[4].append(stops[1].pop(1))
                costs.update({1: 6, 4: 1})
            elif costs[1] == 6:
                stops[1].insert(1, stops[4].pop())
                costs.update({1: 12, 4: 0})
        with patch("MultiTSP.anneal", side_effect=move):
            best, costs = simulated_annealing(None, routes, lengths)
        self.assertEqual(best, {1: [1, 3], 4: [4, 2]})
        self.assertEqual(costs, {1: 6, 4: 1})

    def test_transfer_runs_when_reversal_is_not_selected(self):
        graph = nx.MultiDiGraph()
        graph.add_edge(1, 2, length=5)
        graph.add_edge(2, 3, length=5)
        graph.add_edge(1, 3, length=6)
        graph.add_edge(4, 2, length=1)
        routes = {1: [1, 2, 3], 4: [4]}
        lengths = {1: 10, 4: 0}
        with patch("MultiTSP.random.random", side_effect=[0.9, 0.1]), patch("MultiTSP.random.choice", return_value=4):
            anneal(graph, routes, lengths, 1)
        self.assertEqual(routes[4], [4, 2])

    def test_reversal_rejects_unreachable_interior_leg(self):
        graph = nx.MultiDiGraph()
        for a, b, length in [(1, 2, 5), (2, 3, 1), (3, 4, 5), (1, 3, 1), (2, 4, 1)]:
            graph.add_edge(a, b, length=length)
        routes = {1: [1, 2, 3, 4]}
        lengths = {1: 11}
        with patch("MultiTSP.random.random", return_value=0.1), patch("MultiTSP.random.randint", side_effect=[1, 2, 1, 1]):
            anneal(graph, routes, lengths, 1)
        self.assertEqual(routes[1], [1, 2, 3, 4])
        self.assertEqual(lengths[1], 11)

    def test_idle_team_can_receive_a_stop(self):
        graph = nx.MultiDiGraph()
        graph.add_edge(1, 2, length=5)
        graph.add_edge(2, 3, length=5)
        graph.add_edge(1, 3, length=6)
        graph.add_edge(4, 2, length=1)
        routes = {1: [1, 2, 3], 4: [4]}
        lengths = {1: 10, 4: 0}
        with patch("MultiTSP.random.random", side_effect=[0.9, 0.1]), patch("MultiTSP.random.choice", return_value=4):
            anneal(graph, routes, lengths, 1)
        self.assertEqual(routes, {1: [1, 3], 4: [4, 2]})
        self.assertEqual(lengths, {1: 6, 4: 1})


class DistanceTests(unittest.TestCase):
    def test_disconnected_nodes_differ_from_missing_nodes(self):
        graph = nx.MultiDiGraph()
        graph.add_nodes_from([1, 2])
        self.assertEqual(dist(graph, 1, 2), float("inf"))
        with self.assertRaises(nx.NodeNotFound):
            dist(graph, 1, 3)


class RouteExpansionTests(unittest.TestCase):
    def test_one_way_route_ends_at_last_reachable_building(self):
        graph = nx.MultiDiGraph()
        graph.add_nodes_from([1, 2], node_type="building")
        graph.add_edge(1, 2, length=3)
        routes, stops, lengths = get_actual_solution(graph, [1])
        self.assertEqual((routes[1], stops[1], lengths[1]), ([1, 2], [1, 2], 3))

    def test_expansion_uses_one_search_per_leg(self):
        from unittest.mock import patch
        graph = nx.MultiDiGraph()
        graph.add_edge(1, 2, length=4)
        graph.add_edge(2, 3, length=6)
        with patch.object(nx, "single_source_dijkstra", wraps=nx.single_source_dijkstra) as search:
            paths, lengths = gen_route_from_pure(graph, {1: [1, 2, 3]})
        self.assertEqual(search.call_count, 2)
        self.assertEqual((paths[1], lengths[1]), ([1, 2, 3], 10))

    def test_empty_team_list_has_empty_solution(self):
        self.assertEqual(get_actual_solution(nx.MultiDiGraph(), []), ({}, {}, {}))

    def test_round_trip_includes_return_distance(self):
        graph = nx.MultiDiGraph()
        graph.add_nodes_from([1, 2], node_type="building")
        graph.add_edge(1, 2, length=3)
        graph.add_edge(2, 1, length=7)
        routes, stops, lengths = get_actual_solution(graph, [1])
        self.assertEqual(routes[1], [1, 2, 1])
        self.assertEqual(lengths[1], 10)

    def test_all_teams_already_at_their_only_buildings(self):
        graph = nx.MultiDiGraph()
        graph.add_nodes_from([1, 2], node_type="building")
        routes, stops, lengths = get_actual_solution(graph, [1, 2])
        self.assertEqual(routes, {1: [1], 2: [2]})
        self.assertEqual(stops, {1: [1, 1], 2: [2, 2]})
        self.assertEqual(lengths, {1: 0, 2: 0})

    def test_expands_stops_by_distance_instead_of_hop_count(self):
        graph = nx.MultiDiGraph()
        graph.add_edge(1, 3, length=20)
        graph.add_edge(1, 2, length=3)
        graph.add_edge(2, 3, length=4)
        graph.add_edge(3, 4, length=1)
        routes, lengths = gen_route_from_pure(graph, {1: [1, 3, 4]})
        self.assertEqual(routes[1], [1, 2, 3, 4])
        self.assertEqual(lengths[1], 8)


class GreedyRoutingTests(unittest.TestCase):
    def test_invalid_starts_cannot_silently_drop_teams(self):
        graph = nx.MultiDiGraph()
        graph.add_node(1, node_type="building")
        with self.assertRaises(ValueError):
            get_actual_solution(graph, [1, 1])
        with self.assertRaises(nx.NodeNotFound):
            get_actual_solution(graph, [1, 2])
        self.assertEqual(get_actual_solution(graph, iter([1]))[1], {1: [1, 1]})

    def test_isolated_start_does_not_stop_other_teams(self):
        graph = nx.MultiDiGraph()
        graph.add_nodes_from([1, 2, 3], node_type="building")
        graph.add_edge(2, 3, length=4)
        routes, lengths, stops = get_init_solution(graph, [1, 2])
        self.assertEqual(routes, {1: [1], 2: [2, 3]})
        self.assertEqual(lengths, {1: 0, 2: 4})
        self.assertEqual(stops, routes)


class NearestBuildingTests(unittest.TestCase):
    def test_search_does_not_scan_unrelated_components(self):
        graph = nx.MultiDiGraph()
        graph.add_edge(1, 2, length=1)
        graph.nodes[2]["node_type"] = "building"
        graph.add_nodes_from(range(10, 1000))
        with patch.object(graph, "nodes", wraps=graph.nodes) as nodes:
            nodes.__getitem__.side_effect = graph._node.__getitem__
            self.assertEqual(nearest_unvisited_node(graph, 1, {1}), (2, 1, [1, 2]))
            nodes.assert_not_called()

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
