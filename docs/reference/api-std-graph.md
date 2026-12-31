# `std/graph.nx`

Import: `import "std/graph.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 40 methods.

- `function graph_max_nodes` — `function graph_max_nodes():long long {return 1000000;}`
- `function graph_max_edges` — `function graph_max_edges():long long {return 4000000;}`
- `class Graph` — `class Graph {`

## Methods

- `directed_graph():Graph`
- `undirected_graph():Graph`
- `is_directed():bool`
- `node_count():long long`
- `edge_count():long long`
- `is_empty():bool`
- `add_node():long long`
- `add_nodes(count:long long) :Result<long long,int>`
- `add_weighted_edge(from:long long, to:long long,weight:long long) :Result<bool,int>`
- `add_edge(from:long long,to:long long) :Result<bool,int>`
- `remove_edge(from:long long, to:long long):bool`
- `clear_edges():void`
- `has_edge(from:long long, to:long long):bool`
- `edge_weight(from:long long, to:long long):Option<long long>`
- `neighbors(node:long long) :Result<Vector<long long>,int>`
- `out_degree(node:long long) :Result<long long,int>`
- `in_degree(node:long long) :Result<long long,int>`
- `degree(node:long long) :Result<long long,int>`
- `edge_from(i:long long) :Option<long long>`
- `edge_to(i:long long) :Option<long long>`
- `edge_weight_at(i:long long) :Option<long long>`
- `clone():Graph`
- `transpose():Graph`
- `bfs(start:long long) :Result<Vector<long long>,int>`
- `bfs_distances(start:long long) :Result<Vector<long long>,int>`
- `dfs(start:long long) :Result<Vector<long long>,int>`
- `dfs_postorder(start:long long) :Result<Vector<long long>,int>`
- `reachable(from:long long, to:long long):Result<bool,int>`
- `shortest_path(from:long long, to:long long) :Result<Vector<long long>,int>`
- `dijkstra(start:long long) :Result<Vector<long long>,int>`
- `dijkstra_path(from:long long, to:long long) :Result<Vector<long long>,int>`
- `has_cycle():bool`
- `is_dag():bool`
- `topo_sort() :Result<Vector<long long>,int>`
- `connected_components() :Vector<long long>`
- `component_count():long long`
- `is_connected():bool`
- `scc():Vector<long long>`
- `scc_count():long long`
- `is_strongly_connected() :bool`
