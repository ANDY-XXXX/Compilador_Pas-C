"""
Árbol de análisis sintáctico: recorrido, estadísticas y acomodo para dibujarlo.

No depende de Qt: la ventana gráfica (PRESENTATION/parse_tree_window.py) solo
le pasa el tamaño de cada nodo y recibe las coordenadas.

Algoritmo de acomodo (árbol ordenado "tidy tree", por contornos):
  1. Recorrido en postorden. Una hoja ocupa su propio ancho.
  2. Los subárboles hijos se colocan de izquierda a derecha; cada uno se
     desplaza lo mínimo para que, nivel por nivel, su contorno izquierdo no
     choque con el contorno derecho de los hermanos ya colocados.
  3. El padre se centra sobre su primer y último hijo.
  4. Un recorrido en preorden suma los desplazamientos relativos y da la
     posición absoluta de cada nodo.
Así el árbol nunca se encima, respeta el orden de los hijos y queda simétrico.
"""

EPSILON = "ε"


def iter_preorder(root):
    """Recorre el árbol en preorden sin recursión (árboles muy profundos)."""
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(node.children))


def _postorder(root, children_of):
    order, stack = [], [(root, False)]
    while stack:
        node, done = stack.pop()
        if done:
            order.append(node)
            continue
        stack.append((node, True))
        for child in reversed(children_of(node)):
            stack.append((child, False))
    return order


def frontier(root):
    """Hojas de izquierda a derecha (sin ε): la cadena que generó el árbol."""
    leaves = []
    for node in iter_preorder(root):
        if not node.children and not node.epsilon:
            leaves.append(node.lexeme or node.symbol)
    return leaves


def tree_stats(root):
    """Número de nodos, hojas, terminales, altura y producciones aplicadas."""
    nodes = leaves = terminals = 0
    height = 0
    stack = [(root, 1)]
    while stack:
        node, depth = stack.pop()
        nodes += 1
        height = max(height, depth)
        if not node.children:
            leaves += 1
        if node.is_terminal and not node.epsilon:
            terminals += 1
        stack.extend((child, depth + 1) for child in node.children)
    return {"nodos": nodes, "hojas": leaves, "terminales": terminals,
            "no_terminales": nodes - leaves, "altura": height}


def node_label(node):
    """Texto de un nodo: E, id (a), E = 14."""
    label = node.symbol
    if node.is_terminal and node.lexeme and node.lexeme != node.symbol:
        label += f" ({node.lexeme})"
    if node.value not in (None, "") and not node.is_terminal:
        value = str(node.value).strip().splitlines()[0] if str(node.value).strip() else ""
        if value:
            label += f" = {value[:40]}{'…' if len(value) > 40 else ''}"
    return label


def tree_text_lines(root):
    """Árbol en texto con ramas (├── └──), para la tabla de resultados."""
    lines = [node_label(root)]
    stack = [(child, "", i == len(root.children) - 1)
             for i, child in reversed(list(enumerate(root.children)))]
    while stack:
        node, prefix, last = stack.pop()
        lines.append(prefix + ("└── " if last else "├── ") + node_label(node))
        child_prefix = prefix + ("    " if last else "│   ")
        for i, child in reversed(list(enumerate(node.children))):
            stack.append((child, child_prefix, i == len(node.children) - 1))
    return lines


def unit_chain(node):
    """Cadena de reglas unitarias A -> B -> C … que empieza en node."""
    chain = [node]
    while len(chain[-1].children) == 1 and not chain[-1].children[0].is_terminal:
        chain.append(chain[-1].children[0])
    return chain


def layout_tree(root, size_of, sibling_gap=18.0, level_gap=46.0,
                children_of=None):
    """
    Calcula la posición de cada nodo.

    size_of(node)     -> (ancho, alto) del dibujo del nodo.
    children_of(node) -> hijos visibles (permite contraer subárboles y
                         compactar cadenas); por defecto node.children.
    Devuelve {id(node): (x_centro, y_arriba)} y el tamaño total (ancho, alto).
    """
    children_of = children_of or (lambda n: n.children)
    order = _postorder(root, children_of)

    contour = {}   # id -> [(izq, der) por nivel, relativo al centro del nodo]
    offset = {}    # id -> desplazamiento x relativo al centro del padre
    for node in order:
        width, _ = size_of(node)
        kids = children_of(node)
        if not kids:
            contour[id(node)] = [(-width / 2, width / 2)]
            continue
        merged, positions = [], []
        for kid in kids:
            kid_contour = contour.pop(id(kid))
            if not merged:
                shift = 0.0
            else:
                shift = max(merged[d][1] - kid_contour[d][0] + sibling_gap
                            for d in range(min(len(merged), len(kid_contour))))
                shift = max(shift, positions[-1])
            positions.append(shift)
            for d, (left, right) in enumerate(kid_contour):
                if d < len(merged):
                    merged[d] = (min(merged[d][0], left + shift), max(merged[d][1], right + shift))
                else:
                    merged.append((left + shift, right + shift))
        center = (positions[0] + positions[-1]) / 2
        for kid, pos in zip(kids, positions):
            offset[id(kid)] = pos - center
        contour[id(node)] = [(-width / 2, width / 2)] + [
            (left - center, right - center) for left, right in merged]

    # Altura de cada nivel = el nodo más alto de ese nivel.
    level_height = {}
    stack = [(root, 0)]
    depth_of = {}
    while stack:
        node, depth = stack.pop()
        depth_of[id(node)] = depth
        level_height[depth] = max(level_height.get(depth, 0), size_of(node)[1])
        stack.extend((kid, depth + 1) for kid in children_of(node))
    level_top, y = {}, 0.0
    for depth in sorted(level_height):
        level_top[depth] = y
        y += level_height[depth] + level_gap

    positions, stack = {}, [(root, 0.0)]
    min_x, max_x = float("inf"), float("-inf")
    while stack:
        node, x = stack.pop()
        positions[id(node)] = (x, level_top[depth_of[id(node)]])
        width = size_of(node)[0]
        min_x, max_x = min(min_x, x - width / 2), max(max_x, x + width / 2)
        for kid in children_of(node):
            stack.append((kid, x + offset[id(kid)]))

    # Se recorre todo para que el árbol empiece en x = 0.
    positions = {key: (x - min_x, top) for key, (x, top) in positions.items()}
    return positions, (max_x - min_x, y - level_gap)
