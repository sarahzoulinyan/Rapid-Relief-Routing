"""Road graph helpers independent of the map downloader."""


def add_missing_reverse_roads(graph):
    """Mirror one-way roads for the project's bidirectional routing model."""
    missing = [
        (v, u, data["length"])
        for u, v, data in graph.edges(data=True)
        if not graph.has_edge(v, u)
    ]
    for u, v, length in missing:
        graph.add_edge(u, v, length=length)
