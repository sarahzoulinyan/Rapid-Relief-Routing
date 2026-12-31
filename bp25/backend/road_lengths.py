"""Road graph helpers independent of the map downloader."""

from math import asin, cos, radians, sin, sqrt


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
