"""Flask endpoint checks with the external map provider replaced by a fixture."""

import importlib
import sys
import unittest
from unittest.mock import Mock, patch

import networkx as nx


class AllocationTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock()
        self.provider.features_from_bbox.return_value.empty = True
        with patch.dict(sys.modules, {"osmnx": self.provider, "create_graph": Mock()}):
            sys.modules.pop("app", None)
            self.backend = importlib.import_module("app")
        self.backend.create_graph = Mock(return_value=nx.MultiDiGraph())
        self.client = self.backend.app.test_client()
        self.bbox = [34.1, 34, -118, -118.1]

    def test_invalid_bounds_fail_before_map_download(self):
        for bounds in ([1, 2], [1, 2, 3, 4], [1, 0, 4, 4], [91, 0, 4, 3],
                       [1, 0, None, 3], [1, 0, True, 0], [1, 0, float("nan"), 0]):
            response = self.client.post("/api/process-allocation", json={"bbox": bounds})
            self.assertEqual(response.status_code, 400)
        self.backend.create_graph.assert_not_called()

    def test_station_lookup_uses_the_same_bounds_as_the_road_query(self):
        self.client.post("/api/process-allocation", json={"bbox": self.bbox})
        self.provider.features_from_bbox.assert_called_once_with(
            (-118.1, 34, -118, 34.1), tags={"amenity": "fire_station"}
        )

    def test_negative_building_ids_color_both_directions(self):
        graph = self.backend.create_graph.return_value
        graph.add_node(-1, x=-118.05, y=34.05, node_type="building")
        graph.add_node("proj_-1", x=-118.06, y=34.05)
        graph.add_edge(-1, "proj_-1", length=1)
        graph.add_edge("proj_-1", -1, length=1)
        response = self.client.post("/api/process-allocation", json={"bbox": self.bbox})
        edges = response.json["graph_data"]["edges"]
        self.assertEqual([edge["route_id"] for edge in edges], ["-1", "-1"])

    def test_empty_station_geometry_does_not_erase_other_stations(self):
        from shapely.geometry import Point
        result = self.provider.features_from_bbox.return_value
        result.empty = False
        result.iterrows.return_value = [
            (1, Mock(geometry=Point())), (2, Mock(geometry=Point(-118.05, 34.05)))
        ]
        response = self.client.post("/api/process-allocation", json={"bbox": self.bbox})
        self.assertTrue(response.json["fire_stations_available"])
        self.assertEqual([s["id"] for s in response.json["fire_stations"]], ["2"])
        self.provider.features_from_bbox.side_effect = TimeoutError()
        response = self.client.post("/api/process-allocation", json={"bbox": self.bbox})
        self.assertFalse(response.json["fire_stations_available"])

    def test_missing_station_names_are_json_safe(self):
        from types import SimpleNamespace
        geometry = SimpleNamespace(x=-118.05, y=34.05)
        station = Mock(geometry=geometry)
        station.get.return_value = float("nan")
        result = self.provider.features_from_bbox.return_value
        result.empty = False
        result.iterrows.return_value = [(1, station)]
        response = self.client.post("/api/process-allocation", json={"bbox": self.bbox})
        self.assertEqual(response.json["fire_stations"][0]["name"], "Fire Station")
        self.assertNotIn(b"NaN", response.data)

    def test_route_reports_distance_separately_from_node_count(self):
        graph = self.backend.create_graph.return_value
        graph.add_node(1, x=-118.05, y=34.05, node_type="building")
        response = self.client.post("/api/process-allocation", json={"bbox": self.bbox})
        route = response.json["graph_data"]["routes"][0]
        self.assertEqual(route["length"], 1)
        self.assertEqual(route["distance_meters"], 0)

    def test_pass_through_does_not_reassign_a_building(self):
        graph = self.backend.create_graph.return_value
        for node in (1, 2, 3):
            graph.add_node(node, x=-118.05, y=34.05, node_type="building")
        self.backend.get_actual_solution = Mock(return_value=(
            {1: [1, 1], 2: [2, 1, 3]}, {1: [1, 1], 2: [2, 3]}, {1: 0, 2: 4}
        ))
        response = self.client.post("/api/process-allocation", json={"bbox": self.bbox})
        nodes = response.json["graph_data"]["nodes"]
        self.assertEqual([node["route_id"] for node in nodes], ["1", "2", "2"])

    def test_identifies_unassigned_buildings_and_incomplete_returns(self):
        graph = self.backend.create_graph.return_value
        for node in (1, 2, 3):
            graph.add_node(node, x=-118.05, y=34.05, node_type="building")
        self.backend.get_actual_solution = Mock(return_value=(
            {1: [1, 2]}, {1: [1, 2]}, {1: 7}
        ))
        response = self.client.post("/api/process-allocation", json={"bbox": self.bbox})
        self.assertEqual(response.json["unassigned_buildings"], ["3"])
        self.assertEqual(response.json["open_routes"], ["1"])

    def test_provider_failure_does_not_expose_internal_error_text(self):
        self.backend.create_graph.side_effect = RuntimeError("internal path")
        with patch("traceback.print_exc"):
            response = self.client.post("/api/process-allocation", json={"bbox": self.bbox})
        self.assertEqual(response.status_code, 500)
        self.assertNotIn(b"internal path", response.data)

    def test_valid_empty_region(self):
        response = self.client.post("/api/process-allocation", json={"bbox": self.bbox})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["routes_count"], 0)

    def test_all_invalid_fire_rows_stop_allocation(self):
        response = self.client.post("/api/process-allocation", json={
            "bbox": self.bbox, "fires": [{"latitude": "bad", "longitude": 0}]
        })
        self.assertEqual(response.status_code, 400)
        self.backend.create_graph.assert_not_called()

    def test_invalid_fire_rows_do_not_hide_valid_coordinates(self):
        graph = self.backend.create_graph.return_value
        graph.add_node(1, x=-118.05, y=34.05)
        graph.add_node(2, x=-118.08, y=34.08)
        fires = [None, {"latitude": "na"}, {"latitude": "NaN", "longitude": 0},
                 {"latitude": "34.05", "longitude": "-118.05"}]
        response = self.client.post("/api/process-allocation", json={"bbox": self.bbox, "fires": fires})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(graph), [2])
        self.assertEqual(response.json["ignored_fire_count"], 3)
