#ifndef COMPILER_H
#define COMPILER_H
#include <stdio.h>
#include <stddef.h>
#include <setjmp.h>

typedef struct Node Node;
typedef struct Type Type;
typedef struct Symbol Symbol;
typedef struct Scope Scope;
typedef struct Chunk Chunk;
typedef struct CompilerContext CompilerContext;

typedef struct {
    int first_line, first_column, last_line, last_column;
    size_t start, end;
} SourceLocation;
typedef enum {
    N_LIST, N_PROGRAM, N_BLOCK, N_CONST, N_TYPE, N_VAR, N_ROUTINE, N_PARAM,
    N_TYPENAME, N_ARRAY, N_RECORD, N_RANGE, N_INT, N_REAL, N_BOOL, N_STRING,
    N_ASCII, N_NAME, N_CALL, N_INDEX, N_UNARY, N_BINARY, N_ASSIGN, N_IO,
    N_IF, N_WHILE, N_REPEAT, N_FOR, N_CASE, N_ARM, N_BREAK, N_CONTINUE
} NodeKind;
typedef enum { TY_ERROR, TY_VOID, TY_INT, TY_REAL, TY_BOOL, TY_CHAR, TY_STRING, TY_ARRAY, TY_RECORD } TypeKind;
typedef enum { S_PROGRAM, S_VAR, S_CONST, S_TYPE, S_PARAM, S_PROC, S_FUNC } SymbolKind;

struct Node {
    NodeKind kind;
    char *text;
    int line, col;
    size_t start, end;
    Node *a, *b, *c, *d, *next;
    Type *type;
    Symbol *symbol;
    Scope *scope;
    int writable, id;
    int minimum_integer; /* Unary minus applied to INT_MAX + 1. */
};
struct Type {
    TypeKind kind;
    int id;
    long low, high;
    Type *element, *next;
    Node *fields;
    char *display;
};
struct Scope {
    int id, storage;
    char *name;
    Scope *parent, *next;
    Symbol *routine;
};
struct Symbol {
    int id, mode;
    char *name, *key, *display, *value;
    SymbolKind kind;
    Type *type;
    Scope *owner, *body;
    Node *node, *params;
};
typedef struct { int line, col; char *lexeme, *name; } Token;
typedef struct { int line, col; char *phase, *message; } Diagnostic;
struct CompilerContext {
    Chunk *chunks;
    jmp_buf failure;
    Node *program;
    char *input;
    size_t input_size;
    Token *tokens;
    size_t token_count, token_capacity;
    Diagnostic *errors;
    size_t error_count, error_capacity;
    Symbol **symbols;
    size_t symbol_count, symbol_capacity;
    Scope *scopes, *scopes_tail;
    Type *types, *types_tail, *primitive[7];
    int next_scope, next_type, next_label;
};
extern CompilerContext *compiler;

CompilerContext *compiler_create(void);
void compiler_destroy(CompilerContext *ctx);
void *arena(CompilerContext *ctx, size_t bytes);
char *copy_text(CompilerContext *ctx, const char *text, size_t length);
char *format_text(CompilerContext *ctx, const char *format, ...);
void infrastructure_failure(CompilerContext *ctx, const char *message);
Node *node(NodeKind kind, const char *text, int line, int col, Node *a, Node *b, Node *c, Node *d);
Node *list(Node *first);
Node *append(Node *items, Node *item);
Node *join(Node *left, Node *right);
void record_token(const char *name, const char *text, int line, int col);
void diagnose(CompilerContext *ctx, const char *phase, int line, int col, const char *format, ...);
char *expression_text(CompilerContext *ctx, Node *expr);
char *decode_string(CompilerContext *ctx, const char *lexeme, size_t *length);
int same_type(Type *left, Type *right);
Scope *frame_scope(Scope *scope);
int compiler_check(CompilerContext *ctx);
int compiler_emit(CompilerContext *ctx, FILE *out);
int compiler_write_reports(CompilerContext *ctx, const char *directory, int accepted);
int yyparse(void);
int yylex(void);
int yylex_destroy(void);
void yyerror(const char *message);
extern FILE *yyin;
#endif
