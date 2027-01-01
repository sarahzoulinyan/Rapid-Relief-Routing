"""Road graph helpers independent of the map downloader."""

from math import asin, cos, isfinite, radians, sin, sqrt


def valid_point(point):
    """An empty footprint can have an empty centroid."""
    return point is not None and not point.is_empty and isfinite(point.x) and isfinite(point.y)


def distance_meters(x1, y1, x2, y2):
    """Great-circle distance for longitude/latitude pairs in degrees."""
    lat1, lat2 = radians(y1), radians(y2)
    a = sin((lat2 - lat1) / 2) ** 2
    a += cos(lat1) * cos(lat2) * sin(radians(x2 - x1) / 2) ** 2
    return 2 * 6371000 * asin(sqrt(min(1, a)))


def add_missing_reverse_roads(graph):
    """Mirror one-way roads for the project's bidirectional routing model."""
    missing = [
        (v, u, key, data)
        for u, v, key, data in graph.edges(keys=True, data=True)
        if not graph.has_edge(v, u)
    ]
    for u, v, key, data in missing:
        attributes = {"length": data["length"]}
        if "geometry" in data:
            # Keep the road shape and orient it from the new source to the target.
            attributes["geometry"] = data["geometry"].reverse()
        graph.add_edge(u, v, key=key, **attributes)


def split_road(graph, u, v, key, projection, point):
    """Split the selected road while retaining its geometry and total length."""
    from shapely.geometry import LineString
    from shapely.ops import substring

    edge = graph.edges[u, v, key]
    shape = edge.get("geometry")
    if shape is None:
        shape = LineString([(graph.nodes[node]["x"], graph.nodes[node]["y"]) for node in (u, v)])
    # A reverse edge can share its forward neighbor's coordinate order.
    if "x" in graph.nodes[u] and "y" in graph.nodes[u]:
        start = (graph.nodes[u]["x"], graph.nodes[u]["y"])
        if distance_meters(*start, *shape.coords[-1][:2]) < distance_meters(*start, *shape.coords[0][:2]):
            shape = shape.reverse()
    position = shape.project(point)
    fraction = position / shape.length if shape.length else 0
    first = substring(shape, 0, position)
    second = substring(shape, position, shape.length)
    length = edge["length"]
    graph.remove_edge(u, v, key)
    if graph.has_edge(v, u, key):
        graph.remove_edge(v, u, key)
    for start, end, geometry, cost in (
        (u, projection, first, length * fraction),
        (projection, v, second, length * (1 - fraction)),
    ):
        if geometry.geom_type == "Point":
            geometry = LineString([geometry.coords[0], geometry.coords[0]])
        graph.add_edge(start, end, length=cost, geometry=geometry)
        graph.add_edge(end, start, length=cost, geometry=geometry.reverse())
