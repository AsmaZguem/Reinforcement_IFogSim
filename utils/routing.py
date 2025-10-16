# In utils/routing.py
def get_ancestors(node):
    ancestors = []
    current = node
    while current:
        ancestors.append(current)
        current = current.parent
    return ancestors

def path_between(src_node, dst_node):
    if src_node == dst_node:
        return []

    anc_src = get_ancestors(src_node)
    anc_dst = get_ancestors(dst_node)

    # Find LCA (last common in reversed ancestors)
    lca = None
    min_len = min(len(anc_src), len(anc_dst))
    for i in range(1, min_len + 1):
        if anc_src[-i] == anc_dst[-i]:
            lca = anc_src[-i]
        else:
            break
    if lca is None:
        raise ValueError("No path between nodes (no common ancestor)")

    # Path from src to LCA (src ... lca)
    idx_lca_src = anc_src.index(lca)
    path_up = anc_src[:idx_lca_src + 1]

    # Path from LCA to dst (lca ... dst)
    idx_lca_dst = anc_dst.index(lca)
    path_down = anc_dst[:idx_lca_dst + 1][::-1]

    # Full path: src ... lca ... dst (no duplicate lca)
    full_path = path_up[:-1] + path_down

    # Hops as list of (u, v)
    hops = [(full_path[i], full_path[i + 1]) for i in range(len(full_path) - 1)]
    return hops