"""GUI-independent Flex/Bison backend. Report columns count UTF-8 bytes."""
import csv
import hashlib
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PERSISTENCE.text_files import read_tsv

ROOT = Path(__file__).resolve().parents[3]
NATIVE = Path(__file__).resolve().parent / 'native'
DEFAULT_SOURCE = NATIVE / 'lexico.l'
DEFAULT_GRAMMAR = NATIVE / 'semantico.y'


class CompilerError(RuntimeError):
    """Build, process or report failure (not an ordinary source diagnostic)."""


@dataclass
class CompilerResult:
    tokens: list[list[str]]
    symbols: list[list[str]]
    errors: list[list[str]]
    translation: str
    accepted: bool
    success: bool
    log: str


class CompilerRunner:
    def __init__(self, source=DEFAULT_SOURCE, grammar=DEFAULT_GRAMMAR, build_dir=None):
        self.source = Path(source).resolve()
        self.grammar = Path(grammar).resolve()
        self.build_dir = Path(build_dir or ROOT / 'BUILD' / 'flex_bison').resolve()
        self.executable = self.build_dir / ('compilador.exe' if os.name == 'nt' else 'compilador')
        self.ready = False
        self._inputs = {}
        self._executable_digest = None

    def _snapshot(self):
        return {p: p.read_bytes() for p in (
            self.source, self.grammar, *sorted(NATIVE.glob('*.c')), *sorted(NATIVE.glob('*.h'))
        )}

    def _run(self, command, cwd):
        try:
            return subprocess.run(command, cwd=cwd, capture_output=True, text=True,
                                  encoding='utf-8', errors='replace', timeout=30)
        except (OSError, UnicodeError, subprocess.TimeoutExpired) as exc:
            raise CompilerError(f'{command[0]} in {cwd}: {exc}') from exc

    def compile(self) -> str:
        self.ready = False
        for tool in ('bison', 'flex', 'gcc'):
            if not shutil.which(tool):
                raise CompilerError(f'{tool!r} not found in PATH; see INSTALL.')
        try:
            self.build_dir.mkdir(parents=True, exist_ok=True)
            inputs = self._snapshot()
            parser = self.build_dir / 'semantico.tab.c'
            header = self.build_dir / 'semantico.tab.h'
            lexer = self.build_dir / 'lex.yy.c'
            commands = [
                ['bison', '-d', '-Werror=conflicts-sr', '-Werror=conflicts-rr',
                 f'--defines={header}', '-o', str(parser), str(self.grammar)],
                ['flex', '-o', str(lexer), str(self.source)],
                ['gcc', '-std=c11', '-Wall', '-Wextra', '-I', str(NATIVE), '-I', str(self.build_dir),
                 str(lexer), str(parser), *[str(NATIVE / f'{name}.c') for name in
                 ('ast', 'semantic', 'emitter', 'reports', 'main')], '-o', str(self.executable)],
            ]
            log = ''
            for command in commands:
                result = self._run(command, self.build_dir)
                log += result.stdout + result.stderr
                if result.returncode != 0:
                    raise CompilerError(f'{command[0]} failed ({result.returncode}):\n{log}')
            if self._snapshot() != inputs:
                raise CompilerError('Native inputs changed during build; recompile.')
            self._inputs = inputs
            self._executable_digest = hashlib.sha256(self.executable.read_bytes()).digest()
            self.ready = True
            return log or 'Compilation successful.'
        except (OSError, UnicodeError) as exc:
            raise CompilerError(f'Build in {self.build_dir}: {exc}') from exc

    @staticmethod
    def _table(path, header):
        try:
            rows = read_tsv(path)
        except csv.Error as exc:
            raise CompilerError(f'Cannot read report {path}: {exc}') from exc
        if not rows or rows[0] != header or any(len(row) != len(header) for row in rows):
            raise CompilerError(f'Invalid report structure: {path}')
        return rows

    def analyze(self, code: str) -> CompilerResult:
        if not self.ready or not self.executable.is_file():
            self.ready = False
            raise CompilerError('Compile the Flex/Bison backend first.')
        try:
            if self._snapshot() != self._inputs:
                self.ready = False
                raise CompilerError('Native inputs changed; recompile before analyzing.')
            if hashlib.sha256(self.executable.read_bytes()).digest() != self._executable_digest:
                self.ready = False
                raise CompilerError('Compiler executable replaced; recompile before analyzing.')
        except OSError as exc:
            self.ready = False
            raise CompilerError(f'Cannot read native inputs: {exc}') from exc
        try:
            with tempfile.TemporaryDirectory(prefix='run_', dir=self.build_dir) as folder:
                path = Path(folder)
                source = path / 'entrada.pas'
                source.write_text(code, encoding='utf-8')
                run = self._run([str(self.executable), str(source)], path)
                log = run.stdout + run.stderr
                if run.returncode not in (0, 1):
                    raise CompilerError(f'{self.executable} exited {run.returncode}: {log}')
                tokens = self._table(path / 'tiraTokens.tsv', ['Línea', 'Col', 'Lexema', 'Token'])
                symbols = self._table(path / 'simbolos.tsv',
                                      ['#Id', 'Nombre', 'Tipo', 'Clase', 'Valor', 'Función', 'Línea'])
                errors = self._table(path / 'errores.tsv', ['Tipo', 'Línea', 'Col', 'Descripción'])
                status = self._table(path / 'estado.tsv', ['Aceptado', 'Exitoso'])
                if len(status) != 2 or any(cell not in ('0', '1') for cell in status[1]):
                    raise CompilerError(f'Invalid compiler status: {path}')
                accepted, success = (cell == '1' for cell in status[1])
                if (success != (accepted and len(errors) == 1) or
                        success != (run.returncode == 0) or
                        any(row[0] not in ('Léxico', 'Sintáctico', 'Semántico') for row in errors[1:])):
                    raise CompilerError(f'Inconsistent compiler reports: {path}')
                c_file = path / 'programa.c'
                translation = c_file.read_text(encoding='utf-8') if c_file.exists() else ''
                if success != bool(translation) or (not success and c_file.exists()):
                    raise CompilerError(f'Inconsistent generated C: {c_file}')
                return CompilerResult(tokens, symbols, errors, translation, accepted, success, log)
        except (OSError, UnicodeError) as exc:
            raise CompilerError(f'Analyze/report failure in {self.build_dir}: {exc}') from exc
