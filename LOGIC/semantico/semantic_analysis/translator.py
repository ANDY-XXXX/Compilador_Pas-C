"""
Tabla de símbolos y funciones auxiliares para la traducción Pascal -> C.

Las acciones semánticas de la gramática (EXAMPLES/semantic_final/Pascal_a_C.grammar.txt)
llaman a estas funciones por su nombre: declarar_variables, variable, asignar,
escribir, leer, etc. El SemanticParser las pone a disposición de cada acción.
"""

# Palabras que, justo antes de un id, abren un nuevo ámbito (función).
SCOPE_KEYWORDS = ("program", "procedure", "function")

# Tipo interno -> formato de printf / scanf
PRINTF_FORMAT = {"int": "%d", "float": "%.2f", "char": "%c", "string": "%s", "bool": "%s"}
SCANF_FORMAT = {"int": "%d", "float": "%f", "char": " %c", "string": " %255[^\\n]"}


def _escape_c(text):
    return text.replace("\\", "\\\\").replace('"', '\\"')


def sangrar(code, level=1):
    """Agrega 4 espacios por nivel al inicio de cada línea."""
    pad = "    " * level
    return "".join(pad + line if line.strip() else line
                   for line in code.splitlines(True))


def cuerpo(code):
    """Cuerpo de un if/while/for: siempre entre llaves y sin llaves dobles."""
    if code.startswith("{\n") and code.endswith("}\n"):
        return code[:-1]
    return "{\n" + sangrar(code) + "}"


class PascalToC:
    def __init__(self, errors):
        self.errors = errors          # lista compartida con SemanticParser
        self.symbols = []             # filas de la tabla de símbolos
        self.scopes = []              # pila de ámbitos (programa, función…)
        self._prev_terminal = None

    # ------------------------------------------------------------------
    # Ámbitos: se abren al desplazar el id que sigue a program/function
    # ------------------------------------------------------------------
    def on_shift(self, terminal, attrs):
        if terminal == "id" and self._prev_terminal in SCOPE_KEYWORDS:
            clase = {"program": "programa", "procedure": "procedimiento",
                     "function": "función"}[self._prev_terminal]
            p = {"programa": "program", "procedimiento": "procedure",
                 "función": "function"}[clase]
            self._add(attrs, clase, p, t=None)
            self.scopes.append(attrs["valex"])
        self._prev_terminal = terminal

    def fin_subprograma(self):
        if len(self.scopes) > 1:
            self.scopes.pop()

    @property
    def scope(self):
        return self.scopes[-1] if self.scopes else ""

    # ------------------------------------------------------------------
    # Tabla de símbolos
    # ------------------------------------------------------------------
    def _add(self, id_attrs, clase, p, t, **extra):
        name = id_attrs["valex"]
        scope = self.scopes[-1] if self.scopes else ""
        for entry in self.symbols:
            if entry["nombre"].lower() == name.lower() and entry["funcion"] == scope:
                self._error(id_attrs, f"'{name}' ya fue declarado en {scope or 'este ámbito'}.")
                return entry
        entry = {
            "nombre": name, "clase": clase, "p": p, "t": t, "valor": "",
            "funcion": scope, "linea": id_attrs.get("linea", ""),
            "pos": id_attrs.get("pos", 0), "valor_pos": -1, "ref": False,
            "lows": [], "elem": None, "params": [],
        }
        entry.update(extra)
        self.symbols.append(entry)
        return entry

    def buscar(self, name):
        """Busca del ámbito actual hacia afuera (Pascal no distingue mayúsculas)."""
        for scope in reversed(self.scopes + [""]):
            for entry in self.symbols:
                if entry["nombre"].lower() == name.lower() and entry["funcion"] == scope:
                    return entry
        # Una función también es visible desde su propio cuerpo.
        for entry in self.symbols:
            if entry["nombre"].lower() == name.lower() and entry["clase"] in ("función", "procedimiento"):
                return entry
        return None

    def _error(self, id_attrs, message):
        line = id_attrs.get("linea", "") if hasattr(id_attrs, "get") else ""
        where = f"Línea {line}: " if line != "" else ""
        self.errors.append(f"{where}Error semántico: {message}")

    def symbol_rows(self):
        rows = [["#Id", "Nombre", "Tipo", "Clase", "Valor", "Función", "Línea"]]
        for i, e in enumerate(sorted(self.symbols, key=lambda e: e["pos"]), 1):
            rows.append([i, e["nombre"], e["p"], e["clase"], e["valor"], e["funcion"], e["linea"]])
        return rows

    # ------------------------------------------------------------------
    # Declaraciones
    # ------------------------------------------------------------------
    def _resolver_tipo(self, tipo):
        """Si el tipo es un nombre definido en 'type', copia su información."""
        info = dict(tipo)
        entry = self.buscar(info.get("t") or "")
        if entry and entry["clase"] == "tipo":
            info["t"], info["elem"], info["lows"] = entry["t"], entry["elem"], entry["lows"]
        return info

    def declarar_variables(self, decls, clase="variable"):
        """decls = [(lista de ids, TIPO), ...] -> líneas de declaración en C."""
        code = ""
        for ids, tipo in decls:
            info = self._resolver_tipo(tipo)
            names = []
            for id_attrs in ids:
                self._add(id_attrs, clase, info.get("p", ""), info.get("t"),
                          elem=info.get("elem"), lows=list(info.get("lows") or []))
                names.append(id_attrs["valex"] + (info.get("suf") or ""))
            code += f"{info.get('c')} {', '.join(names)};\n"
        return code

    def campos(self, decls):
        """Campos de un record (no van a la tabla de símbolos)."""
        code = ""
        for ids, tipo in decls:
            names = [i["valex"] + (tipo.get("suf") or "") for i in ids]
            code += f"{tipo.get('c')} {', '.join(names)};\n"
        return code

    def constante(self, id_attrs, valor):
        t = valor.get("t")
        self._add(id_attrs, "constante", {"int": "integer", "float": "real", "char": "char",
                                          "string": "string", "bool": "boolean"}.get(t, ""),
                  t, valor=valor.get("c"))
        c_type = {"string": "char *", "float": "float", "char": "char", "bool": "bool"}.get(t, "int")
        sep = "" if c_type.endswith("*") else " "
        return f"const {c_type}{sep}{id_attrs['valex']} = {valor.get('c')};\n"

    def tipo_usuario(self, id_attrs, tipo):
        self._add(id_attrs, "tipo", tipo.get("p", ""), tipo.get("t"),
                  elem=tipo.get("elem"), lows=list(tipo.get("lows") or []))
        return f"typedef {tipo.get('c')} {id_attrs['valex']}{tipo.get('suf') or ''};\n"

    def rango(self, low, high):
        """Devuelve (sufijo C, límite inferior, texto Pascal) de un rango a..b."""
        def number(v):
            text = str(v.get("c"))
            return ord(text[1]) if text.startswith("'") else int(text)
        try:
            size = number(high) - number(low) + 1
        except (TypeError, ValueError):
            size = 0
            self._error(low, f"rango no válido {low.get('c')}..{high.get('c')}.")
        return f"[{size}]", str(low.get("c")), f"{low.get('c')}..{high.get('c')}"

    def parametros(self, ids, tipo, ref):
        params = []
        for id_attrs in ids:
            info = self._resolver_tipo(tipo)
            pointer = ref and info.get("t") not in ("string", "array")
            self._add(id_attrs, "parámetro", ("var " if ref else "") + info.get("p", ""),
                      info.get("t"), ref=pointer, elem=info.get("elem"),
                      lows=list(info.get("lows") or []))
            c_name = ("*" if pointer else "") + id_attrs["valex"] + (info.get("suf") or "")
            params.append({"nombre": id_attrs["valex"], "c": f"{info.get('c')} {c_name}", "ref": pointer})
        return params

    def subprograma(self, id_attrs, params, tipo, bloque):
        """Traduce un procedure/function completo y cierra su ámbito."""
        name = id_attrs["valex"]
        entry = self.buscar(name)
        args = ", ".join(p["c"] for p in params) or "void"
        if entry:
            entry["params"] = params
        body = sangrar(bloque.get("dec") or "")
        if tipo:  # function
            if entry:
                entry["t"] = tipo.get("t")
                entry["p"] = "function: " + tipo.get("p", "")
            result = name + "_resultado"
            code = (f"{tipo.get('c')} {name}({args}) {{\n"
                    f"    {tipo.get('c')} {result};\n" + body +
                    sangrar(bloque.get("cuerpo") or "") +
                    f"    return {result};\n}}\n")
        else:
            code = f"void {name}({args}) {{\n" + body + sangrar(bloque.get("cuerpo") or "") + "}\n"
        self.fin_subprograma()
        # Los subprogramas anidados se colocan antes (C no permite anidarlos).
        return (bloque.get("sub") or "") + code

    # ------------------------------------------------------------------
    # Expresiones
    # ------------------------------------------------------------------
    def variable(self, id_attrs):
        """Uso de un identificador en una expresión -> (código C, tipo)."""
        name = id_attrs["valex"]
        entry = self.buscar(name)
        if entry is None:
            self._error(id_attrs, f"la variable '{name}' no está declarada.")
            return name, "int"
        if entry["clase"] == "función":
            if name.lower() == self.scope.lower():
                return entry["nombre"] + "_resultado", entry["t"]
            return entry["nombre"] + "()", entry["t"]
        if entry["ref"]:
            return f"(*{entry['nombre']})", entry["t"]
        return entry["nombre"], entry["t"]

    def elemento(self, id_attrs, indice):
        """a[i] en Pascal -> a[i - inferior] en C."""
        name = id_attrs["valex"]
        entry = self.buscar(name)
        if entry is None:
            self._error(id_attrs, f"el arreglo '{name}' no está declarado.")
            return f"{name}[{indice.get('c')}]", "int"
        if entry["t"] not in ("array", "string"):
            self._error(id_attrs, f"'{name}' no es un arreglo.")
        if entry["t"] == "string":
            return f"{entry['nombre']}[{indice.get('c')} - 1]", "char"
        low = entry["lows"][0] if entry["lows"] else "0"
        index = str(indice.get("c"))
        if index.lstrip("-").isdigit() and low.lstrip("-").isdigit():
            index = str(int(index) - int(low))
        elif low != "0":
            index = f"{index} - {low}"
        return f"{entry['nombre']}[{index}]", entry["elem"] or "int"

    def llamada(self, id_attrs, args):
        name = id_attrs["valex"]
        entry = self.buscar(name)
        if entry is None or entry["clase"] not in ("función", "procedimiento"):
            self._error(id_attrs, f"'{name}' no es una función ni un procedimiento declarado.")
            return f"{name}({', '.join(str(a.get('c')) for a in args)})", "int"
        params = entry["params"]
        if len(params) != len(args):
            self._error(id_attrs, f"'{name}' espera {len(params)} argumento(s) y recibió {len(args)}.")
        c_args = []
        for i, arg in enumerate(args):
            c = str(arg.get("c"))
            if i < len(params) and params[i]["ref"]:
                c = c[2:-1] if c.startswith("(*") else "&" + c
            c_args.append(c)
        return f"{entry['nombre']}({', '.join(c_args)})", entry["t"] or "int"

    def literal(self, attrs):
        """'Hola' -> ("\"Hola\"", "string", "Hola");  'A' -> ("'A'", "char", "A")."""
        text = str(attrs.get("valex"))
        content = text[1:-1].replace("''", "'") if len(text) >= 2 else text
        if len(content) == 1:
            char = {"'": "\\'", "\\": "\\\\"}.get(content, content)
            return f"'{char}'", "char", content
        return f'"{_escape_c(content)}"', "string", content

    def relacion(self, left, op, right):
        if "string" in (left.get("t"), right.get("t")):
            return f"strcmp({left.get('c')}, {right.get('c')}) {op} 0"
        return f"{left.get('c')} {op} {right.get('c')}"

    @staticmethod
    def numerico(left, right):
        return "float" if "float" in (left.get("t"), right.get("t")) else "int"

    # ------------------------------------------------------------------
    # Sentencias
    # ------------------------------------------------------------------
    def asignar(self, id_attrs, expr):
        """x := expr -> "x = expr;" (strcpy para cadenas) y guarda el valor."""
        name = id_attrs["valex"]
        entry = self.buscar(name)
        value = str(expr.get("c"))
        if entry is None:
            self._error(id_attrs, f"la variable '{name}' no está declarada.")
            return f"{name} = {value};\n"
        if entry["clase"] in ("constante", "tipo", "programa", "procedimiento"):
            self._error(id_attrs, f"no se puede asignar un valor a '{name}' ({entry['clase']}).")
        target, t = self.variable(id_attrs)
        if entry["clase"] == "función" and name.lower() != self.scope.lower():
            self._error(id_attrs, f"solo se puede asignar a '{name}' dentro de la función.")
        self._check_types(id_attrs, t, expr.get("t"))
        if id_attrs.get("pos", 0) >= entry["valor_pos"] and entry["clase"] != "función":
            entry["valor"], entry["valor_pos"] = value, id_attrs.get("pos", 0)
        if t == "string":
            if expr.get("t") == "char" and expr.get("lit"):
                value = f'"{_escape_c(expr.get("lit"))}"'
            return f"strcpy({target}, {value});\n"
        return f"{target} = {value};\n"

    def _check_types(self, id_attrs, target, source):
        if not target or not source:
            return
        ok = (target == source
              or (target == "float" and source == "int")
              or (target == "string" and source == "char"))
        if not ok:
            self._error(id_attrs, f"tipos incompatibles: no se puede asignar {source} a "
                                  f"'{id_attrs['valex']}' ({target}).")

    def sentencia_id(self, id_attrs, tail):
        """Sentencia que empieza con id: asignación, a[i] := …, llamada o break/continue."""
        kind = tail.get("k")
        if kind == "asig":
            return self.asignar(id_attrs, tail.get("e"))
        if kind == "arreglo":
            target, t = self.elemento(id_attrs, tail.get("i"))
            self._check_types(id_attrs, t, tail.get("e").get("t"))
            return f"{target} = {tail.get('e').get('c')};\n"
        if kind == "llamada":
            return self.llamada(id_attrs, tail.get("args"))[0] + ";\n"
        name = id_attrs["valex"]
        if name.lower() in ("break", "continue"):
            return name.lower() + ";\n"
        return self.llamada(id_attrs, [])[0] + ";\n"

    def escribir(self, args, salto):
        """write/writeln -> printf con el formato según el tipo de cada argumento."""
        fmt, values = "", []
        for arg in args:
            t, c = arg.get("t"), str(arg.get("c"))
            if arg.get("lit") != "" and arg.get("lit") is not None:
                fmt += _escape_c(str(arg.get("lit"))).replace("%", "%%")
                continue
            fmt += PRINTF_FORMAT.get(t, "%d")
            values.append(f'({c}) ? "TRUE" : "FALSE"' if t == "bool" else c)
        if salto:
            fmt += "\\n"
        if not fmt:
            return ""
        return f'printf("{fmt}"' + "".join(", " + v for v in values) + ");\n"

    def leer(self, args, salto):
        """read/readln -> scanf (con & salvo en cadenas y parámetros var)."""
        if not args:
            return "getchar();\n" if salto else ""
        code = ""
        for arg in args:
            t, c = arg.get("t"), str(arg.get("c"))
            if t not in SCANF_FORMAT:
                self.errors.append(f"Error semántico: no se puede leer '{c}' de tipo {t}.")
                continue
            address = c if t == "string" else (c[2:-1] if c.startswith("(*") else "&" + c)
            code += f'scanf("{SCANF_FORMAT[t]}", {address});\n'
        return code

    def helpers(self):
        """Nombres disponibles dentro de las acciones semánticas."""
        return {
            "sangrar": sangrar, "cuerpo": cuerpo,
            "declarar_variables": self.declarar_variables, "campos": self.campos,
            "constante": self.constante, "tipo_usuario": self.tipo_usuario,
            "rango": self.rango, "parametros": self.parametros,
            "subprograma": self.subprograma, "fin_subprograma": self.fin_subprograma,
            "variable": self.variable, "elemento": self.elemento,
            "llamada": self.llamada, "literal": self.literal,
            "relacion": self.relacion, "numerico": self.numerico,
            "asignar": self.asignar, "sentencia_id": self.sentencia_id,
            "escribir": self.escribir, "leer": self.leer,
        }
