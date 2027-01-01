import networkx as nx
from networkx import MultiDiGraph, shortest_path_length, shortest_path
import heapq
from itertools import count
from functools import lru_cache
from math import *
import random

def nearest_unvisited_node(grf: MultiDiGraph, start, visited):
    # Track only nodes reached during this search.
    distances = {start: 0}
    prev = {start: None}
    # Break ties without comparing or converting arbitrary node identifiers.
    sequence = count()
    pq = [(0, next(sequence), start)]

    while pq:
        curr_dist, _, curr_node = heapq.heappop(pq)

        # print(curr_dist, curr_node)

        # If this node is a building and not yet visited, we've found a candidate.
        if (curr_node not in visited) and (grf.nodes[curr_node].get("node_type") == "building"):
            # Reconstruct path from start to curr_node:
            path = []
            node = curr_node
            while node is not None:
                path.append(node)
                node = prev[node]
            # The path is currently from curr_node back to start, so reverse it.
            path.reverse()
            return curr_node, curr_dist, path

        # If we already found a shorter distance to curr_node, skip.
        if curr_dist > distances[curr_node]:
            continue

        for next_node in grf.neighbors(curr_node):
            edges = grf.get_edge_data(curr_node, next_node)
            new_dist = curr_dist + min(edge["length"] for edge in edges.values())
            if new_dist < distances.get(next_node, float("inf")):
                distances[next_node] = new_dist
                prev[next_node] = curr_node
                heapq.heappush(pq, (new_dist, next(sequence), next_node))
    # If no unvisited building is found:
    return None


def get_init_solution(grf: MultiDiGraph, starting_pts):
    """
    Greedy initialization for multi-party TSP.
    starting_pts: list of nodes that serve as initial starting points for separate routes.

    The algorithm works by maintaining one route per starting point.
    At each iteration, the route with the smallest current length is chosen,
    and extended by connecting (via the shortest path) its last node to the nearest unvisited building.
    """
    starting_pts = list(starting_pts)
    if len(set(starting_pts)) != len(starting_pts):
        raise ValueError("Each team must have a distinct starting point")
    if any(pt not in grf for pt in starting_pts):
        raise nx.NodeNotFound("A starting point is missing from the road graph")

    # Initialize routes and route lengths.
    # routes: dict mapping starting_pt to list of nodes in that route.
    routes = {pt: [pt] for pt in starting_pts}
    pure_routes = {pt: [pt] for pt in starting_pts}
    route_lengths = {pt: 0 for pt in starting_pts}

    # All nodes with node_type "building" that we want to cover.
    building_nodes = {node for node in grf.nodes() if grf.nodes[node].get("node_type") == "building"}
    # Mark starting points as visited.
    visited = set(starting_pts)

    # A stranded route should not prevent other teams from continuing.
    active = dict.fromkeys(routes)
    while active and not building_nodes.issubset(visited):
        # Choose the route with minimal current length.
        best_start = min(active, key=route_lengths.get)
        current_route = routes[best_start]
        last_node = current_route[-1]

        # Find the nearest unvisited building from the last node.
        result = nearest_unvisited_node(grf, last_node, visited)
        if result is None:
            del active[best_start]
            continue
        next_node, dist, sub_path = result
        pure_routes[best_start].append(next_node)
        # sub_path is the shortest path from last_node to next_node.
        # To avoid duplication, remove the first node (which equals last_node).
        extension = sub_path[1:]

        # Extend the chosen route.l
        routes[best_start].extend(extension)
        route_lengths[best_start] += dist

        # Mark all newly added nodes as visited.
        visited.update(extension)

    return routes, route_lengths, pure_routes

def dist(G, a, b):
    if a not in G or b not in G:
        raise nx.NodeNotFound("Route endpoint is missing from the road graph")
    try:
        return shortest_path_length(G, source=a, target=b, weight='length')
    except nx.NetworkXNoPath:
        return float("inf")


def anneal(G, routes, route_lengths, T, distance=dist):
    """
    Performs one annealing step on a set of routes.
    There are two types of moves:
      1. Intra-route reversal (with probability 0.2)
      2. Node transfer (with probability 0.8)

    The route_lengths dictionary is updated in a delta fashion.
    """

    # --- Intra-route reversal move ---
    if random.random() < 0.2:
        # Choose a random route key.
        route_key = random.choice(list(routes.keys()))
        route = routes[route_key]
        L = len(route)
        # Only proceed if the route has at least 4 nodes (to allow nontrivial reversal while keeping endpoints fixed)
        if L >= 4:
            # Choose indices l and r such that 0 < l < r < L-1.
            l = random.randint(1, L - 3)
            r = random.randint(l + 1, L - 2)

            # Interior legs also change cost on directed roads.
            before = route[l - 1:r + 2]
            after = [before[0], *reversed(before[1:-1]), before[-1]]
            removed = sum(distance(G, a, b) for a, b in zip(before, before[1:]))
            added = sum(distance(G, a, b) for a, b in zip(after, after[1:]))
            delta = added - removed  # Delta change in the route's length

            # Update: Accept if improvement (delta < 0) or with probability exp(-delta/T)
            if delta < 0 or random.random() < exp(-delta / T):
                # Reverse the subsegment from index l to r.
                routes[route_key][l:r + 1] = routes[route_key][l:r + 1][::-1]
                # Update the stored route length.
                route_lengths[route_key] += delta
                # [Explanation: New length = old length + (added - removed)]

        return

    # Identify the route with the largest current length (source route for removal).
    largest_key = max(route_lengths, key=lambda k: route_lengths[k])
    # Choose destination route: with 70% probability, pick a random route; otherwise, use the largest route.
    if random.random() < 0.7:
        dest_key = random.choice(list(routes.keys()))
    else:
        dest_key = largest_key

    # Two cases: if the move is within the same route (intra-route relocation) or between different routes.
    if dest_key == largest_key:
        # --- Intra-route relocation ---
        src_route = routes[largest_key]
        L = len(src_route)
        if L < 3:
            return  # Not enough nodes to perform a meaningful move.
        # Choose a random index in the interior (not endpoints) to remove.
        orig_idx = random.randint(1, L - 2)
        node_to_move = src_route[orig_idx]
        # Create a temporary route with the node removed.
        new_route = src_route[:orig_idx] + src_route[orig_idx + 1:]

        # Choose an insertion index in new_route (again, not at endpoints).
        if len(new_route) < 3:
            return  # Safety check.
        dest_idx = random.randint(1, len(new_route) - 1)

        # Compute delta for removal from the original route:
        # Removed edges: (src[orig_idx-1] -> src[orig_idx]) and (src[orig_idx] -> src[orig_idx+1])
        removed_source = distance(G, src_route[orig_idx - 1], src_route[orig_idx]) + \
                         distance(G, src_route[orig_idx], src_route[orig_idx + 1])
        # Added edge: (src[orig_idx-1] -> src[orig_idx+1])
        added_source = distance(G, src_route[orig_idx - 1], src_route[orig_idx + 1])
        delta_remove = added_source - removed_source  # (Typically negative if removal shortens the route)

        # Compute delta for insertion into new_route:
        # In new_route, the edge currently from new_route[dest_idx-1] to new_route[dest_idx] will be removed,
        # and replaced by two edges: (new_route[dest_idx-1] -> node_to_move) and (node_to_move -> new_route[dest_idx]).
        removed_dest = distance(G, new_route[dest_idx - 1], new_route[dest_idx])
        added_dest = distance(G, new_route[dest_idx - 1], node_to_move) + \
                     distance(G, node_to_move, new_route[dest_idx])
        delta_insert = added_dest - removed_dest

        # Total change in route length.
        delta = delta_remove + delta_insert

        # Accept the move if it improves or with probability exp(-delta/T).
        if delta < 0 or random.random() < exp(-delta / T):
            # Update the route: insert the node at the new position.
            routes[largest_key] = new_route[:dest_idx] + [node_to_move] + new_route[dest_idx:]
            # Update the route length.
            route_lengths[largest_key] += delta
    else:
        # --- Inter-route move ---
        source_route = routes[largest_key]
        if len(source_route) < 3:
            return  # Not enough nodes to remove.
        # Choose a random node index (not endpoints) to remove from the source (largest) route.
        orig_idx = random.randint(1, len(source_route) - 2)
        node_to_move = source_route[orig_idx]
        # Compute delta for removal from the source route:
        removed_source = distance(G, source_route[orig_idx - 1], source_route[orig_idx]) + \
                         distance(G, source_route[orig_idx], source_route[orig_idx + 1])
        added_source = distance(G, source_route[orig_idx - 1], source_route[orig_idx + 1])
        delta_remove = added_source - removed_source

        # For the destination route:
        dest_route = routes[dest_key]
        if len(dest_route) == 1:
            dest_idx = 1
            delta_insert = distance(G, dest_route[0], node_to_move)
        else:
            dest_idx = random.randint(1, len(dest_route) - 1)
            removed_dest = distance(G, dest_route[dest_idx - 1], dest_route[dest_idx])
            added_dest = distance(G, dest_route[dest_idx - 1], node_to_move) + \
                         distance(G, node_to_move, dest_route[dest_idx])
            delta_insert = added_dest - removed_dest

        # Total delta change.
        delta = delta_remove + delta_insert

        if delta < 0 or random.random() < exp(-delta / T):
            # Update route lengths:
            route_lengths[largest_key] += delta_remove
            route_lengths[dest_key] += delta_insert
            # Remove the node from the source route.
            del routes[largest_key][orig_idx]
            # Insert the node into the destination route at dest_idx.
            routes[dest_key].insert(dest_idx, node_to_move)

def gen_route_from_pure(G, pure_routes):
    routes = {k: stops[:1] for k, stops in pure_routes.items()}
    route_lengths = {k : 0 for k in pure_routes}
    for i in pure_routes:
        for j in range(len(pure_routes[i]) - 1):
            length, segment = nx.single_source_dijkstra(
                G, source=pure_routes[i][j], target=pure_routes[i][j+1], weight="length"
            )
            routes[i].extend(segment[1:])
            route_lengths[i] += length
    return routes, route_lengths

def simulated_annealing(G, pure_routes, route_lengths, T=10):
    if not pure_routes:
        return {}, {}
    if not isfinite(T) or T <= 0:
        raise ValueError("Temperature must be positive and finite")
    if max(route_lengths.values()) == 0:
        return {key: route.copy() for key, route in pure_routes.items()}, route_lengths.copy()
    distance = lru_cache(maxsize=8192)(dist)
    c = 0.9
    best_routes = {key: route.copy() for key, route in pure_routes.items()}
    best_lengths = route_lengths.copy()
    for i in range(1000):
        if i % 100 == 0:
            T *= c
        anneal(G, pure_routes, route_lengths, T, distance)
        if max(route_lengths.values()) < max(best_lengths.values()):
            best_routes = {key: route.copy() for key, route in pure_routes.items()}
            best_lengths = route_lengths.copy()
    return best_routes, best_lengths

def get_actual_solution(G, starting_pts):
    starting_pts = list(starting_pts)
    if not starting_pts:
        return {}, {}, {}
    routes, route_lengths, pure_routes = get_init_solution(G, starting_pts)
    old_max = max(route_lengths.values())
    new_pure_routes, new_route_lengths = simulated_annealing(G, pure_routes, route_lengths)
    new_max = max(new_route_lengths.values())

    for pt in starting_pts:
        # A one-way road may allow the outward journey but no return.
        if nx.has_path(G, new_pure_routes[pt][-1], pt):
            new_pure_routes[pt].append(pt)
    new_routes, new_route_lengths = gen_route_from_pure(G, new_pure_routes)

    if old_max:
        print(new_max / old_max)
    return new_routes, new_pure_routes, new_route_lengths

# Example usage:
if __name__ == "__main__":
    from create_graph import create_graph

    # Assume create_graph() creates a networkx.MultiDiGraph with proper "node_type" attributes
    north, south, east, west = 34.1418976, 34.13, -118.1330033, -118.14
    bbox = (north, south, east, west)

    print("Creating Graph")

    grf = create_graph(bbox)

    print("Finished Creating Graph")
    # List of starting points (for instance, predetermined nodes)

    starting_pts = random.sample([n for n, dat in grf.nodes(data=True) if dat.get('node_type') == 'building'], 5)

    print("Getting Routes")
    routes, pure_routes, route_lengths = get_actual_solution(grf, starting_pts)

    for start, route in routes.items():
        print(f"Route starting at {start}: {route}")
        print(f"Total length: {route_lengths[start]}")

    # print("STARTING SIMULATED ANNEALING")
    # pure_routes, route_lengths = simulated_annealing(grf, pure_routes, route_lengths)
    # for i in pure_routes:
    #     print(pure_routes[i])
    #     print(route_lengths[i])
