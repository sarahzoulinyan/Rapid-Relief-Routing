from flask import Flask, jsonify, request
from flask_cors import CORS
import os
import sys
from math import isfinite

current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.append(current_dir)

try:
    from create_graph import create_graph
    from MultiTSP import get_actual_solution
except ImportError:
    from bp25.backend.create_graph import create_graph
    from bp25.backend.MultiTSP import get_actual_solution

import networkx as nx
import random
import osmnx as ox

app = Flask(__name__)
CORS(app)

@app.route('/api/health')
def health_check():
    return jsonify({"status": "healthy"})

@app.route('/api/process-allocation', methods=['POST'])
def process_allocation():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or 'bbox' not in data:
        return jsonify({"error": "Missing bounding box coordinates"}), 400
    bbox = data["bbox"]
    if not isinstance(bbox, list) or len(bbox) != 4 or not all(
        type(value) in (float, int) and -180 <= value <= 180 for value in bbox
    ):
        return jsonify({"error": "Expected four numeric bounding box coordinates"}), 400
    north, south, east, west = bbox
    if not (-90 <= south < north <= 90 and west < east):
        return jsonify({"error": "Invalid bounding box bounds"}), 400
    
    try:
        # Extract bounding box coordinates
        location_name = data.get('location_name', 'Unknown location')
        
        # Get fire data if provided
        fires = data.get('fires', [])
        if not isinstance(fires, list):
            return jsonify({"error": "Expected a list of fires"}), 400
        fire_points = []
        for fire in fires:
            if not isinstance(fire, dict):
                continue
            try:
                lat = float(fire["latitude"])
                lng = float(fire["longitude"])
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            if isfinite(lat) and isfinite(lng) and abs(lat) <= 90 and abs(lng) <= 180:
                fire_points.append((lat, lng))
        
        rejected_fires = len(fires) - len(fire_points)
        if fires and not fire_points:
            return jsonify({"error": "No valid fire coordinates supplied"}), 400
        graph = create_graph(bbox)
        
        # Remove nodes that are too close to fires
        if fire_points:
            DANGER_RADIUS = 0.0005
            nodes_to_remove = []
            
            for node_id, node_data in graph.nodes(data=True):
                if 'x' not in node_data or 'y' not in node_data:
                    continue
                    
                for fire_lat, fire_lng in fire_points:
                    
                    distance = ((node_data['y'] - fire_lat) ** 2 + 
                               (node_data['x'] - fire_lng) ** 2) ** 0.5
                    
                    # If node is too close to any fire, mark for removal
                    if distance < DANGER_RADIUS:
                        nodes_to_remove.append(node_id)
                        break
            
            # Remove the marked nodes from the graph
            for node_id in nodes_to_remove:
                if graph.has_node(node_id):
                    graph.remove_node(node_id)
            
            print(f"Removed {len(nodes_to_remove)} nodes due to proximity to fires")
        
        # Get building nodes for starting points
        building_nodes = [n for n, dat in graph.nodes(data=True) if dat.get('node_type') == 'building']
        
        num_routes = min(5, len(building_nodes))
        if num_routes > 0:
            starting_pts = random.sample(building_nodes, num_routes)
            
            # Get routes using MultiTSP
            routes, pure_routes, route_lengths = get_actual_solution(graph, starting_pts)
            
            routes_converted = {}
            pure_routes_converted = {}
            route_lengths_converted = {}

            for key in routes:
                python_key = key.item() if hasattr(key, 'item') else key
                routes_converted[python_key] = routes[key]
                pure_routes_converted[python_key] = pure_routes[key]
                route_lengths_converted[python_key] = route_lengths[key]

            routes = routes_converted
            pure_routes = pure_routes_converted
            route_lengths = route_lengths_converted
            
            node_to_route = {}
            # A route may pass through another team's assigned building.
            for route_id, nodes in pure_routes.items():
                for node in nodes:
                    node_to_route[node] = route_id
            for route_id, nodes in routes.items():
                for node in nodes:
                    node_to_route.setdefault(node, route_id)

            # Generate colors for each route
            route_colors = {}
            for route_id in routes.keys():
              
                while True:
                    # Generate a random color with more saturated values
                    r = random.randint(20, 180)
                    g = random.randint(20, 180)
                    b = random.randint(20, 180)
                    
                    if max(r, g, b) < 120:
                        continue
                        
                    # Make sure the color isn't too light overall (lower threshold)
                    if (r + g + b) > 450:
                        continue
            
                    color = "#{:02x}{:02x}{:02x}".format(r, g, b)
                    route_colors[route_id] = color
                    break
        else:
            routes = {}
            pure_routes = {}
            route_lengths = {}
            node_to_route = {}
            route_colors = {}
        
        route_display_ids = {}
        for i, route_id in enumerate(routes.keys(), 1):
            route_display_ids[route_id] = i
        
        nodes_data = []
        for node_id, node_data in graph.nodes(data=True):
            if 'x' in node_data and 'y' in node_data:
                node_type = node_data.get('node_type', 'street')
                node_info = {
                    'id': str(node_id),
                    'lat': node_data['y'],
                    'lng': node_data['x'],
                    'type': node_type
                }
                
                if node_id in node_to_route:
                    route_id = node_to_route[node_id]
                    node_info['route_id'] = str(route_id)
                    node_info['route_color'] = route_colors[route_id]
                
                nodes_data.append(node_info)
        
        # Extract edges
        edges_data = []
        for u, v, data in graph.edges(data=True):
            # Skip edges without both nodes having coordinates
            if ('x' in graph.nodes[u] and 'y' in graph.nodes[u] and 
                'x' in graph.nodes[v] and 'y' in graph.nodes[v]):
                edge_type = 'perpendicular' if data.get('is_perpendicular_edge', False) else 'street'
                
                edge_info = {
                    'source': str(u),
                    'target': str(v),
                    'type': edge_type
                }
                
                # Check if either node is a building in a route
                building_node = None
                for node in [u, v]:
                    if node in node_to_route and graph.nodes[node].get('node_type') == 'building':
                        building_node = node
                        break

                if building_node is not None:
                    # This edge connects to a building in a route, color it
                    route_id = node_to_route[building_node]
                    edge_info['route_id'] = str(route_id)
                    edge_info['route_color'] = route_colors[route_id]
                
                edges_data.append(edge_info)
        
        
        # Prepare route data for frontend
        routes_data = []
        for route_id, node_list in routes.items():
            routes_data.append({
                'id': str(route_id),
                'display_id': route_display_ids[route_id],
                'nodes': [str(node) for node in node_list],
                'color': route_colors[route_id],
                'distance_meters': float(route_lengths[route_id]),
                'length': len(node_list)
            })
        
        # Find fire stations within the bounding box
        try:
            # Query for fire stations using OSM tags
            fire_stations = ox.features_from_bbox(
                (west, south, east, north),
                tags={'amenity': 'fire_station'}
            )
            
            fire_station_data = []
            if not fire_stations.empty:
                for idx, station in fire_stations.iterrows():
                    geometry = station.geometry
                    if geometry is None or getattr(geometry, "is_empty", False):
                        continue
                    point = getattr(geometry, "centroid", geometry)
                    if not isfinite(point.x) or not isfinite(point.y):
                        continue
                        
                    name = station.get("name")
                    if not isinstance(name, str) or not name.strip():
                        name = "Fire Station"
                    
                    fire_station_data.append({
                        'id': str(idx),
                        'lat': point.y,
                        'lng': point.x,
                        'name': name
                    })
            stations_available = True
        except Exception as e:
            print(f"Error fetching fire stations: {e}")
            fire_station_data = []
            stations_available = False
        
        return jsonify({
            "status": "success",
            "message": f"Processed allocation for {location_name}",
            "bbox": bbox,
            "nodes_count": len(graph.nodes),
            "edges_count": len(graph.edges),
            "routes_count": len(routes),
            "ignored_fire_count": rejected_fires,
            "unassigned_buildings": [
                str(node) for node in building_nodes if node not in node_to_route
            ],
            "open_routes": [
                str(key) for key, stops in pure_routes.items() if stops[-1] != key
            ],
            "fire_stations": fire_station_data,
            "fire_stations_available": stations_available,
            "graph_data": {
                "nodes": nodes_data,
                "edges": edges_data,
                "routes": routes_data
            }
        })
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": "Unable to process allocation"}), 500

if __name__ == '__main__':
    app.run(debug=True)
