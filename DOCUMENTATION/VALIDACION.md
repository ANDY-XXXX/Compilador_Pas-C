# Validación de la base

Entorno probado: Linux, Python 3.12.14, PyQt6 6.11.0, Qt 6.11.0, Flex 2.6.4 y GCC.
La GUI se ejecutó con Qt offscreen y se revisaron las capturas generadas.

Resultado: **20 pruebas aprobadas, 0 fallos, 0 omitidas** con Flex/GCC disponibles.

- Arranque de las tres pestañas.
- Botón Analizar de Python: actualización de tablas y limpieza al editar.
- Ausencia simulada de Flex: mensaje comprensible y Python sigue disponible.
- Análisis Python de un programa conocido y errores por caracteres inválidos.
- Ejecución de los ejemplos Python recibidos sin fallo de integración.
- Lectura de Grammar con sus objetos Symbol y Production.
- Rechazo de símbolos desconocidos y símbolo inicial inválido.
- FOLLOW esperado para expresiones, D -> D D, arreglos S -> T V ; y sufijos anulables.
- Validación del contrato de FIRST con terminales incorrectos.
- Lectura de TSV sin interpretar comillas de lexemas como comillas CSV.
- Compilación real de la fuente Flex incluida y ejecución del ejemplo recibido.
- Análisis sucesivos sin reciclar TSV anteriores.
- Error controlado al superar 5000 tokens.
- Tabulación dentro de cadena sin desplazar columnas de resultados.
- Error de compilación que impide usar un ejecutable anterior en esa sesión.

También se verificó el flujo real Compilar/Analizar de la pestaña Flex, con el
programa iniciado desde un directorio diferente a la raíz del proyecto. Se
capturaron las tres pestañas en `capturas/`. Se comprobó la sintaxis de los
archivos Python.

Límites: no se probó en el equipo Windows ni se auditó toda la
semántica léxica de Pascal. Los FIRST utilizados en las pruebas de
FOLLOW son conjuntos esperados escritos explícitamente para esas gramáticas.

Comando reproducible (desde la raíz del proyecto):

```bash
python -m unittest discover -s TESTS -v
```

## Backend semántico Flex/Bison

El backend independiente de Qt está en `LOGIC/semantico/flex_bison/`.
No reemplaza los analizadores educativos Python ni conecta widgets de la GUI.
Requiere Python 3.10+, Bison con LAC/errores personalizados, Flex y GCC en `PATH`.
Los instaladores de `INSTALL/` incluyen Bison junto con Flex/GCC.

```python
from LOGIC.semantico.flex_bison.compiler_runner import CompilerRunner, CompilerError

runner = CompilerRunner()  # BUILD/flex_bison por defecto; admite build_dir
print(runner.compile())
result = runner.analyze(
    "program Demo; var x: integer; begin x := 2 + 3; writeln(x); end."
)
print(result.accepted, result.success)
print(result.tokens, result.symbols, result.errors)
print(result.translation)  # C11; analyze nunca lo ejecuta
```

`compile()` debe ejecutarse explícitamente. Cambiar/eliminar el `.l`, el `.y`
seleccionado o un `.c/.h` nativo invalida la compilación; recompilar con errores
no permite reutilizar el ejecutable anterior. Cada análisis usa reportes nuevos
en un directorio temporal dentro del directorio de compilación.
Si otro runner reemplaza el ejecutable en el mismo directorio, su huella
SHA-256 invalida también la instancia anterior; debe recompilarse.

`CompilerError` identifica problemas de herramientas, procesos, E/S o reportes.
El código Pascal inválido devuelve `CompilerResult`, no una excepción:
`accepted` indica aceptación sintáctica; `success` exige además cero diagnósticos.
`translation` contiene C solamente si `success` es verdadero. Las tablas incluyen
encabezados y celdas de presentación TSV: `\\`, `\t`, `\r`, `\n` permanecen
escapados, y las comillas no se interpretan como CSV. Línea/columna son
1-based; las columnas cuentan **bytes UTF-8**, no caracteres visuales.
`Valor` muestra el literal constante o la última expresión asignada en orden
de fuente; no es una simulación ni el valor final en tiempo de ejecución.

El ejecutable nativo acepta un nombre de archivo Pascal y escribe en su
directorio de trabajo `tiraTokens.tsv`, `simbolos.tsv`, `errores.tsv`,
`estado.tsv` y, solo en éxito, `programa.c`. Salidas: 0 éxito, 1 diagnósticos
del lenguaje, 2 fallo de infraestructura (detalle en stderr). Incluye EOF sin
necesitar `$` en el fuente. No hay límite fijo de 5,000 tokens.

Se conservan declaraciones, tipos/alias/arreglos/records, procedimientos,
funciones recursivas y anidadas con captura léxica, parámetros por valor/`var`/
`const`, entrada/salida y los controles de la gramática final. No se agregan
punteros, acceso a campos, índices separados por coma ni anchos de formato.
No hay comprobación dinámica de límites ni análisis de asignación definida.
La entrada booleana sigue siendo un error semántico.

Los literales `integer` deben ser representables por el `int` del compilador
nativo, incluido su mínimo negativo. Los caracteres `#0..#255` se comparan
como bytes sin signo, aunque su almacenamiento C sea `char`. Las cadenas
escapan también posibles trígrafos de C11. Un carácter Unicode no reconocido
devuelve diagnósticos léxicos UTF-8 válidos, manteniendo columnas por byte.

Verificación sin Qt (las pruebas nativas se omiten si faltan herramientas;
una validación completa requiere **cero omisiones**):

```bash
python3 -m unittest discover -s TESTS -p 'test_flex_bison_backend.py' -v
python3 -m unittest discover -s TESTS -v
```

Se ejercitaron en Linux los ejemplos anteriores, la aceptación de la rúbrica,
compilación/ejecución del C, diagnósticos, aislamiento y obsolescencia del build.
El smoke directo de la API produjo `5\n`; un uso de `y` no declarado devolvió
un diagnóstico semántico sin excepción. Windows/MSYS2 requiere verificación
en Windows; el instalador se actualizó, pero no se ejecutó aquí.
