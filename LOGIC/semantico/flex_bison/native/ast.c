#include "compiler.h"
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdalign.h>

struct Chunk { Chunk *next; size_t used, capacity; max_align_t data[]; };
CompilerContext *compiler;

CompilerContext *compiler_create(void) { return calloc(1, sizeof(CompilerContext)); }
void compiler_destroy(CompilerContext *ctx) {
    if (!ctx) return;
    Chunk *p = ctx->chunks;
    while (p) { Chunk *next = p->next; free(p); p = next; }
    free(ctx->tokens); free(ctx->errors); free(ctx->symbols); free(ctx->input); free(ctx);
}
void infrastructure_failure(CompilerContext *ctx, const char *message) {
    fprintf(stderr, "Compiler infrastructure: %s\n", message);
    longjmp(ctx->failure, 1);
}
void *arena(CompilerContext *ctx, size_t bytes) {
    const size_t alignment = alignof(max_align_t);
    if (bytes > SIZE_MAX - alignment) infrastructure_failure(ctx, "allocation overflow");
    bytes = (bytes + alignment - 1) / alignment * alignment;
    Chunk *p = ctx->chunks;
    if (!p || bytes > p->capacity - p->used) {
        size_t capacity = bytes > 16384 ? bytes : 16384;
        if (capacity > SIZE_MAX - sizeof(Chunk)) infrastructure_failure(ctx, "allocation overflow");
        p = malloc(sizeof(Chunk) + capacity);
        if (!p) infrastructure_failure(ctx, "out of memory");
        p->next = ctx->chunks; p->used = 0; p->capacity = capacity; ctx->chunks = p;
    }
    void *result = (char *)p->data + p->used;
    p->used += bytes; memset(result, 0, bytes); return result;
}
char *copy_text(CompilerContext *ctx, const char *text, size_t length) {
    if (length == SIZE_MAX) infrastructure_failure(ctx, "text size overflow");
    char *copy = arena(ctx, length + 1); memcpy(copy, text, length); return copy;
}
static char *vformat(CompilerContext *ctx, const char *format, va_list args) {
    va_list other; va_copy(other, args);
    int size = vsnprintf(NULL, 0, format, other); va_end(other);
    if (size < 0) infrastructure_failure(ctx, "formatting failure");
    char *result = arena(ctx, (size_t)size + 1);
    vsnprintf(result, (size_t)size + 1, format, args); return result;
}
char *format_text(CompilerContext *ctx, const char *format, ...) {
    va_list args; va_start(args, format); char *result = vformat(ctx, format, args); va_end(args); return result;
}
Node *node(NodeKind kind, const char *text, int line, int col, Node *a, Node *b, Node *c, Node *d) {
    Node *n = arena(compiler, sizeof(*n)); n->kind = kind;
    n->text = (char *)(text ? text : ""); n->line = line; n->col = col;
    n->a = a; n->b = b; n->c = c; n->d = d; return n;
}
Node *list(Node *first) { Node *n = node(N_LIST, "", 0, 0, first, first, NULL, NULL); return n; }
Node *append(Node *items, Node *item) {
    if (!items) items = list(NULL);
    if (!item) return items;
    if (items->b) items->b->next = item; else items->a = item;
    items->b = item; return items;
}
Node *join(Node *left, Node *right) {
    if (!left) return right;
    if (!right || !right->a) return left;
    if (left->b) left->b->next = right->a; else left->a = right->a;
    left->b = right->b; return left;
}
static void grow(CompilerContext *ctx, void **data, size_t *capacity, size_t item_size) {
    if (*capacity > SIZE_MAX / 2 / item_size) infrastructure_failure(ctx, "report size overflow");
    size_t next = *capacity ? *capacity * 2 : 64;
    void *p = realloc(*data, next * item_size);
    if (!p) infrastructure_failure(ctx, "out of memory");
    *data = p; *capacity = next;
}
void record_token(const char *name, const char *text, int line, int col) {
    CompilerContext *ctx = compiler;
    if (ctx->token_count == ctx->token_capacity) grow(ctx, (void **)&ctx->tokens, &ctx->token_capacity, sizeof(Token));
    Token *t = &ctx->tokens[ctx->token_count++];
    t->name = copy_text(ctx, name, strlen(name)); t->lexeme = copy_text(ctx, text, strlen(text)); t->line = line; t->col = col;
}
void diagnose(CompilerContext *ctx, const char *phase, int line, int col, const char *format, ...) {
    if (ctx->error_count == ctx->error_capacity) grow(ctx, (void **)&ctx->errors, &ctx->error_capacity, sizeof(Diagnostic));
    Diagnostic *d = &ctx->errors[ctx->error_count++]; d->phase = (char *)phase; d->line = line; d->col = col;
    va_list args; va_start(args, format); d->message = vformat(ctx, format, args); va_end(args);
}
char *expression_text(CompilerContext *ctx, Node *expr) {
    if (expr->end >= expr->start && expr->end <= ctx->input_size)
        return copy_text(ctx, ctx->input + expr->start, expr->end - expr->start);
    return expr->text;
}
char *decode_string(CompilerContext *ctx, const char *lexeme, size_t *length) {
    size_t size = strlen(lexeme), j = 0;
    char *decoded = arena(ctx, size + 1);
    for (size_t i = 1; i + 1 < size; ++i) {
        decoded[j++] = lexeme[i];
        if (lexeme[i] == '\'' && lexeme[i + 1] == '\'') ++i;
    }
    *length = j; return decoded;
}
