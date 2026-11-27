"""
Genera el diagrama de clases UML del compilador leyendo el código fuente.

Uso (desde la raíz del proyecto, requiere Graphviz instalado: comando `dot`):
    python DOCUMENTATION/Diagrama_de_clases/generar_diagrama.py

Produce diagrama_de_clases.dot, .png, .svg y .pdf en esta misma carpeta.
Las clases se agrupan por capa y, dentro de LOGIC y PRESENTATION, por fase
del compilador (léxico, sintáctico, semántico).
"""
import ast
import html
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
LAYERS = ["PRESENTATION", "LOGIC", "PERSISTENCE", "GRAMMAR_MODELS"]
PHASES = {"lexico": "Fase léxica", "sintactico": "Fase sintáctica", "semantico": "Fase semántica"}
COLORS = {"PRESENTATION": "#e8f0fb", "LOGIC": "#eaf6ec", "PERSISTENCE": "#fdf3e3", "GRAMMAR_MODELS": "#f3eaf7"}
MAX_ITEMS = 9


def _attributes(node):
    attrs = []
    for item in node.body:
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            attrs.append(item.target.id)                      # campos de dataclass
        if isinstance(item, ast.FunctionDef) and item.name == "__init__":
            for sub in ast.walk(item):
                if (isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name)
                        and sub.value.id == "self" and isinstance(sub.ctx, ast.Store)
                        and sub.attr not in attrs):
                    attrs.append(sub.attr)
    return attrs


def _methods(node):
    names = [f.name for f in node.body if isinstance(f, ast.FunctionDef)]
    public = [n for n in names if not n.startswith("_")]
    return public or [n for n in names if n not in ("__init__",)][:4]


def collect():
    classes = {}
    for layer in LAYERS:
        for py in sorted((ROOT / layer).rglob("*.py")):
            tree = ast.parse(py.read_text(encoding="utf-8"))
            parts = py.relative_to(ROOT).parts
            phase = parts[1] if len(parts) > 2 and parts[1] in PHASES else None
            for node in tree.body:
                if not isinstance(node, ast.ClassDef) or node.name.startswith("_"):
                    continue
                bases = [b.id if isinstance(b, ast.Name) else getattr(b, "attr", "") for b in node.bases]
                used = {n.func.id for n in ast.walk(node)
                        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
                classes[node.name] = {
                    "layer": layer, "phase": phase, "bases": bases, "used": used,
                    "attrs": _attributes(node), "methods": _methods(node),
                    "module": ".".join(parts)[:-3],
                }
    return classes


def _label(name, info):
    def rows(items, suffix=""):
        shown = items[:MAX_ITEMS] + (["…"] if len(items) > MAX_ITEMS else [])
        return "".join(f'<TR><TD ALIGN="LEFT">{html.escape(i + (suffix if i != "…" else ""))}</TD></TR>'
                       for i in shown) or '<TR><TD> </TD></TR>'
    external = [b for b in info["bases"] if b and b != "object"]
    stereo = f'<BR/><FONT POINT-SIZE="8">«{html.escape(", ".join(external))}»</FONT>' if external else ""
    return (f'<<TABLE BORDER="0" CELLBORDER="1" CELLSPACING="0" CELLPADDING="3" BGCOLOR="white">'
            f'<TR><TD BGCOLOR="#d9e2f1"><B>{name}</B>{stereo}</TD></TR>'
            f'<TR><TD><TABLE BORDER="0" CELLSPACING="0">{rows(["- " + a for a in info["attrs"]])}</TABLE></TD></TR>'
            f'<TR><TD><TABLE BORDER="0" CELLSPACING="0">{rows(["+ " + m for m in info["methods"]], "()")}</TABLE></TD></TR>'
            f'</TABLE>>')


def build_dot(classes):
    out = ['digraph Compilador {', '  rankdir=TB; compound=true;',
           '  graph [fontname="Helvetica", fontsize=12, labelloc=t, nodesep=0.25, ranksep=0.6,'
           ' label="Diagrama de clases · Compilador Pascal → C · Equipo 6"];',
           '  node [shape=plaintext, fontname="Helvetica", fontsize=8];',
           '  edge [fontname="Helvetica", fontsize=7];']
    for layer in LAYERS:
        out.append(f'  subgraph cluster_{layer} {{ label="{layer}"; style="rounded,filled"; '
                   f'fillcolor="{COLORS[layer]}"; fontsize=13;')
        groups = {}
        for name, info in classes.items():
            if info["layer"] == layer:
                groups.setdefault(info["phase"], []).append(name)
        for phase, names in groups.items():
            if phase:
                out.append(f'    subgraph cluster_{layer}_{phase} {{ label="{PHASES[phase]}"; '
                           f'style="rounded,dashed"; fillcolor="white";')
            for name in names:
                out.append(f'      "{name}" [label={_label(name, classes[name])}];')
            if phase:
                out.append('    }')
        out.append('  }')
    for name, info in classes.items():
        for base in info["bases"]:
            if base in classes:
                out.append(f'  "{name}" -> "{base}" [arrowhead=empty];')       # herencia
        for used in sorted(info["used"]):
            if used in classes and used != name and used not in info["bases"]:
                out.append(f'  "{name}" -> "{used}" [style=dashed, arrowhead=vee, color="#7a869a"];')  # usa / crea
    out.append('}')
    return "\n".join(out)


def main():
    dot = build_dot(collect())
    (OUT / "diagrama_de_clases.dot").write_text(dot, encoding="utf-8")
    for fmt in ("png", "svg", "pdf"):
        args = ["dot", f"-T{fmt}", "-o", str(OUT / f"diagrama_de_clases.{fmt}"), str(OUT / "diagrama_de_clases.dot")]
        if fmt == "png":
            args.insert(1, "-Gdpi=130")
        subprocess.run(args, check=True)
    print("Diagrama generado en", OUT)


if __name__ == "__main__":
    main()
