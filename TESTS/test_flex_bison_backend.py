"""Real-process Pascal backend acceptance and lifecycle tests (no Qt)."""
import unittest
from pathlib import Path
import tempfile
import os
import shutil
import subprocess


class LifecycleTests(unittest.TestCase):
    def test_analysis_requires_explicit_build(self):
        from LOGIC.semantico.flex_bison.compiler_runner import CompilerRunner, CompilerError
        with tempfile.TemporaryDirectory() as folder:
            runner = CompilerRunner(build_dir=folder)
            with self.assertRaises(CompilerError):
                runner.analyze('program Demo; begin end.')

@unittest.skipUnless(all(shutil.which(t) for t in ('bison', 'flex', 'gcc')), 'native tools required')
class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from LOGIC.semantico.flex_bison.compiler_runner import CompilerRunner
        cls.folder = tempfile.TemporaryDirectory(prefix='backend test # ')
        cls.addClassCleanup(cls.folder.cleanup)
        cls.path = Path(cls.folder.name)
        cls.runner = CompilerRunner(build_dir=cls.path / 'build')
        cls.runner.compile()

    def result(self, source):
        return self.runner.analyze(source)

    def execute(self, source, expected, stdin=''):
        result = self.result(source)
        self.assertTrue(result.accepted, result.errors)
        self.assertTrue(result.success, result.errors)
        self.assertEqual(result.errors, [['Tipo', 'Línea', 'Col', 'Descripción']])
        c_file = self.path / 'programa.c'
        exe = self.path / ('programa.exe' if os.name == 'nt' else 'programa')
        c_file.write_text(result.translation, encoding='utf-8')
        build = subprocess.run(['gcc', '-std=c11', '-Wall', '-Wextra', str(c_file), '-o', str(exe)],
                               capture_output=True, text=True, timeout=30)
        self.assertEqual(build.returncode, 0, build.stderr)
        if expected is not None:
            run = subprocess.run([str(exe)], input=stdin, capture_output=True, text=True, timeout=10)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout, expected)
        return result

    def test_rubric_acceptance(self):
        self.execute("""program Acceptance;
var i, j, total: integer;
function Twice(n: integer): integer;
begin Twice := n * 2; end;
begin
  total := 0;
  for i := 1 to 2 do
    for j := 1 to 3 do total := total + Twice(i + j);
  while total < 44 do total := total + 1;
  repeat total := total - 1 until total = 42;
  if total = 42 then writeln('ok') else writeln('bad');
  case total of
    42: writeln(total);
    else writeln(0)
  end;
end.""", 'ok\n42\n')

    def test_prior_language_examples(self):
        examples = Path(__file__).resolve().parents[1] / 'EXAMPLES' / 'semantic_final'
        for file in sorted(examples.glob('*.pas')):
            with self.subTest(file=file.name):
                expected, stdin = None, ''
                if file.name == 'Prueba_arreglos.pas':
                    expected = '2\n10\n'
                if file.name == 'Prueba_programa_completo.pas':
                    menu = '1. Sumar\n2. Restar\n3. Multiplicar\nSelecciona una opcion: '
                    expected, stdin = menu + '5\n' + menu, '1\n2\n3\n0\n'
                self.execute(file.read_text(encoding='utf-8'), expected, stdin)

    def test_runtime_semantic_edges(self):
        cases = [
            ("function Fact(n: integer): integer; begin if n = 0 then Fact := 1 else Fact := n * Fact(n - 1); end;",
             'writeln(Fact(5))', '120\n'),
            ("var n: integer; procedure Outer(var a: integer); var local: integer; procedure Inc; begin local := local + 1; a := a + local end; begin local := 2; Inc end;",
             'n := 4; Outer(n); writeln(n)', '7\n'),
            ('var a,b: array[1..2] of integer;', 'a[1] := 6; b[2] := 7; writeln(a[1] + b[2])', '13\n'),
            ("function Greeting: string; begin Greeting := 'hello'; end;", 'writeln(Greeting())', 'hello\n'),
            ('', 'writeln(5 div 2 / 2)', '1.00\n'),
            ('var i,total: integer;', 'total := 0; for i := 3 downto 1 do total := total+i; writeln(total)', '6\n'),
            ('var i,total: integer;', 'i := 0; total := 0; repeat i := i+1; if i=2 then continue; total := total+i until i=3; writeln(total)', '4\n'),
            ('var i,total: integer;', 'i := 0; total := 0; while i<3 do begin i := i+1; case i of 1: break end; total := 99 end; writeln(i)', '1\n'),
            ('var i,n: integer;', 'n:=3; for i:=1 to n do begin write(i); n:=0 end; writeln', '123\n'),
            ('var s: string; c: char;', "c:='x'; s:=c; if s='x' then writeln(true); s:='hola'; if s='hola' then writeln(s)", 'TRUE\nhola\n'),
            ('var a,b: array[-1..1,2..3] of integer; r:array[2..3] of integer;', 'r[2]:=8; r[3]:=9; a[-1]:=r; r:=a[-1]; b[-1]:=r; r:=b[-1]; writeln(r[2]+r[3])', '17\n'),
            ('var x: integer;', 'x:=1; var x: integer; begin x:=2; writeln(x) end; writeln(x)', '2\n1\n'),
        ]
        for declarations, body, expected in cases:
            with self.subTest(body=body):
                self.execute(f'program Edge; {declarations} begin {body}; end.', expected)

    def test_io_preserves_spaces_and_readln_consumes_line(self):
        self.execute('program IO; var n: integer; s: string; begin readln(n); readln(s); write(s); writeln(n+1); end.',
                     'hola mundo5\n', '4\nhola mundo\n')

    def test_native_infrastructure_failures_are_not_language_diagnostics(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            source = path / 'input.pas'
            source.write_text('program P; begin end.')
            commands = [[str(self.runner.executable)], [str(self.runner.executable), str(path/'missing.pas')]]
            for command in commands:
                run = subprocess.run(command, cwd=path, capture_output=True, text=True, timeout=10)
                self.assertEqual(run.returncode, 2)
                self.assertTrue(run.stderr)
            (path / 'errores.tsv').mkdir()
            run = subprocess.run([str(self.runner.executable), str(source)], cwd=path,
                                 capture_output=True, text=True, timeout=10)
            self.assertEqual(run.returncode, 2)
            self.assertIn('report', run.stderr)

    def test_report_read_failure_raises_compiler_error(self):
        from LOGIC.semantico.flex_bison.compiler_runner import CompilerError
        with self.assertRaises(CompilerError):
            self.result("program P; begin writeln('" + 'a'*150000 + "') end.")

    def test_pascal_decimal_literals_with_leading_zeros(self):
        self.execute('program P; begin writeln(00009); writeln(#00065) end.', '9\nA\n')

    def test_non_ascii_invalid_source_returns_utf8_diagnostics(self):
        result = self.result('program P; begin é🙂 end.')
        self.assertTrue(result.accepted, result.errors)
        self.assertFalse(result.success)
        self.assertEqual(result.translation, '')
        lexical = [row for row in result.errors[1:] if row[0] == 'Léxico']
        self.assertEqual([row[1:3] for row in lexical], [['1', '18'], ['1', '20']])
        self.assertIn('é', lexical[0][-1])
        self.assertIn('🙂', lexical[1][-1])

    def test_trigraph_strings_preserve_literal_bytes(self):
        self.execute("program P; begin writeln('??/'); writeln('??=??(??)??!??< ??>??-') end.",
                     '??/\n??=??(??)??!??< ??>??-\n')

    def test_character_relations_use_unsigned_byte_order(self):
        self.execute('program P; var a,b:char; begin a:=#255; b:=#127; writeln(a>b); writeln(#255>#0); writeln(a=#255); case a of #255:writeln(1); else writeln(0) end end.',
                     'TRUE\nTRUE\nTRUE\n1\n')

    def test_integer_literals_fit_c_int_including_signed_minimum(self):
        for literal in ('2147483648', '4294967296', '-2147483649', '9999999999999999999999999999'):
            with self.subTest(literal=literal):
                result = self.result(f'program P; begin writeln({literal}) end.')
                self.assertTrue(result.accepted)
                self.assertFalse(result.success)
                self.assertEqual(result.translation, '')
                self.assertTrue(any(r[0] == 'Semántico' and literal.lstrip('-') in r[-1]
                                    for r in result.errors[1:]), result.errors)
        self.execute('program P; var x:integer; begin x:=-2147483648; writeln(x); writeln(-2147483648); writeln(2147483647) end.',
                     '-2147483648\n-2147483648\n2147483647\n')

    def test_another_runner_cannot_replace_a_ready_build(self):
        from LOGIC.semantico.flex_bison.compiler_runner import CompilerRunner, CompilerError, DEFAULT_SOURCE
        with tempfile.TemporaryDirectory(prefix='shared build # ') as folder:
            path = Path(folder)
            source = path / 'selected.l'
            # A real alternate scanner recognizes a different program keyword.
            source.write_text(DEFAULT_SOURCE.read_text().replace('"program" TOK', '"alternate" TOK'))
            original = CompilerRunner(build_dir=path / 'build')
            alternate = CompilerRunner(source=source, build_dir=path / 'build')
            original.compile()
            self.assertTrue(original.analyze('program P; begin end.').success)
            alternate.compile()
            self.assertTrue(alternate.analyze('alternate P; begin end.').success)
            with self.assertRaises(CompilerError):
                original.analyze('program P; begin end.')
            self.assertFalse(original.ready)

    def test_diagnostics_and_status(self):
        cases = [
            ('program P; begin $ end.', 'Léxico', '$', True, 1, 18),
            ('program P; begin {oops', 'Léxico', 'comentario', False, 1, 18),
            ('program P; begin (*oops', 'Léxico', 'comentario', False, 1, 18),
            ("program P; begin 'oops", 'Léxico', 'cadena', False, 1, 18),
            ('program P begin end.', 'Sintáctico', 'se esperaba', False, 1, 11),
            ('program P; begin', 'Sintáctico', 'fin de archivo', False, 1, 17),
            ('', 'Sintáctico', 'program', False, 1, 1),
            ('program P; begin y:=1 end.', 'Semántico', 'y', True, 1, 18),
            ('program P; var x,X:integer; begin end.', 'Semántico', 'X', True, 1, 18),
            ("program P; var x:integer; begin x:='hi' end.", 'Semántico', 'incompatible', True, 1, 33),
            ('program P; procedure F(a:integer); begin end; begin F() end.', 'Semántico', 'argumento', True, 1, 53),
            ("program P; procedure F(a:integer); begin end; begin F('hi') end.", 'Semántico', 'incompatible', True, 1, 55),
            ('program P; begin read(1+2) end.', 'Semántico', 'escribible', True, 1, 23),
            ('program P; procedure F(var a:integer); begin end; begin F(1+2) end.', 'Semántico', 'var', True, 1, 59),
            ('program P; begin writeln(#256) end.', 'Semántico', '255', True, 1, 26),
        ]
        for source, phase, detail, accepted, line, col in cases:
            with self.subTest(source=source):
                result = self.result(source)
                self.assertEqual(result.accepted, accepted, result.errors)
                self.assertFalse(result.success)
                self.assertEqual(result.translation, '')
                found = [r for r in result.errors[1:] if r[0] == phase and detail in r[-1]]
                self.assertTrue(found, result.errors)
                self.assertEqual(found[0][1:3], [str(line), str(col)])
        draft = Path(__file__).resolve().parents[1] / 'EXAMPLES' / 'flex_bison' / 'prueba.pas'
        self.assertTrue(any(r[0] == 'Léxico' and '$' in r[-1]
                            for r in self.result(draft.read_text()).errors[1:]))

    def test_semantic_rejections(self):
        cases = [
            'var x:Missing; begin end',
            'var x:array[3..1] of integer; begin end',
            'const x=2; begin x:=3 end',
            'type X=integer; begin X:=3 end',
            'var x:integer; begin x:=true+1 end',
            'begin if 1 then writeln end',
            'var x:real; begin x:=1 div 2.0 end',
            'var a:array[1..2] of integer; begin a[3]:=1 end',
            'var s:string; begin s[0]:=\'x\' end',
            'begin case 1 of 1:writeln; 1:writeln end end',
            'begin break end',
            'begin continue end',
            'var b:boolean; begin read(b) end',
            'var x:real; procedure F(var a:integer); begin end; begin F(x) end',
            'procedure F(const a:integer); begin a:=2 end; begin end',
            'procedure F; begin Later end; procedure Later; begin end; begin end',
            'function F:integer; procedure Inner; begin F:=2 end; begin F:=1 end; begin end',
            'var a:array[1..2,1..2] of integer; begin a[1]:=2 end',
            'var a,b:record x:integer; end; begin if a=b then writeln end',
            "begin writeln('" + 'a'*256 + "') end",
        ]
        for fragment in cases:
            with self.subTest(fragment=fragment):
                result = self.result('program Reject; '+fragment+'.')
                self.assertTrue(result.accepted, result.errors)
                self.assertFalse(result.success, fragment)
                self.assertTrue(any(r[0] == 'Semántico' for r in result.errors[1:]), result.errors)
                self.assertEqual(result.translation, '')

    def test_isolation_escaping_and_complete_token_strip(self):
        self.assertFalse(self.result('program Bad; begin y:=1 end.').success)
        result = self.execute("program Good; begin writeln('a\t''b\\c'); end.", "a\t'b\\c\n")
        self.assertEqual(result.tokens[-1][2:], ['', 'EOF'])
        self.assertTrue(all(len(row) == 4 for row in result.tokens))
        self.assertIn("'a\\t''b\\\\c'", [row[2] for row in result.tokens])
        source = 'program Big; var x:integer; begin ' + 'x:=0;'*1300 + 'x:=42; writeln(x) end.'
        big = self.execute(source, '42\n')
        self.assertGreater(len(big.tokens), 5000)
        self.assertEqual(next(r[4] for r in big.symbols[1:] if r[1] == 'x'), '42')
        rejected = self.result('program P begin end. $ {unclosed')
        self.assertEqual(rejected.tokens[-1][3], 'EOF')
        self.assertTrue(any('$' in row[-1] for row in rejected.errors[1:]))

    def test_stale_grammar_and_failed_rebuild_disable_old_executable(self):
        from LOGIC.semantico.flex_bison.compiler_runner import CompilerRunner, CompilerError, DEFAULT_GRAMMAR
        with tempfile.TemporaryDirectory(prefix='copied grammar # ') as folder:
            path = Path(folder)
            grammar = path / 'copy.y'
            grammar.write_bytes(DEFAULT_GRAMMAR.read_bytes())
            runner = CompilerRunner(grammar=grammar, build_dir=path / 'build')
            runner.compile()
            grammar.write_text(grammar.read_text() + '\n%invalid\n')
            with self.assertRaises(CompilerError):
                runner.analyze('program P; begin end.')
            with self.assertRaises(CompilerError):
                runner.compile()
            with self.assertRaises(CompilerError):
                runner.analyze('program P; begin end.')
            self.assertFalse(runner.ready)

    def test_api_from_another_working_directory(self):
        repo = Path(__file__).resolve().parents[1]
        env = dict(os.environ, PYTHONPATH=str(repo))
        command = (
            'from LOGIC.semantico.flex_bison.compiler_runner import CompilerRunner; '
            f'r=CompilerRunner(build_dir={str(self.runner.build_dir)!r}); r.compile(); '
            'v=r.analyze("program P; begin writeln(3) end."); '
            'assert v.success, v.errors; print(v.tokens[-1][3])'
        )
        result = subprocess.run([os.sys.executable, '-c', command], cwd=self.path,
                                env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, 'EOF\n')



if __name__ == '__main__':
    unittest.main()
