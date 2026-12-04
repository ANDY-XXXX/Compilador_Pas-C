%code requires {
#include "compiler.h"
#define YYLLOC_DEFAULT(Current, Rhs, N) do { \
    if (N) { (Current) = YYRHSLOC(Rhs, 1); (Current).last_line = YYRHSLOC(Rhs, N).last_line; \
        (Current).last_column = YYRHSLOC(Rhs, N).last_column; (Current).end = YYRHSLOC(Rhs, N).end; } \
    else { (Current) = YYRHSLOC(Rhs, 0); (Current).first_line = (Current).last_line; \
        (Current).first_column = (Current).last_column; (Current).start = (Current).end; } \
} while (0)
}
%code {
#include <string.h>
static Node *located(NodeKind k, const char *t, SourceLocation l, Node *a, Node *b, Node *c, Node *d) {
    Node *n = node(k,t,l.first_line,l.first_column,a,b,c,d); n->start=l.start; n->end=l.end; return n;
}
#define M(k,t,l,a,b,c,d) located(k,t,l,a,b,c,d)
}
%locations
%define api.location.type {SourceLocation}
%define parse.error custom
%define parse.lac full
%union { char *text; Node *n; }
%token <text> T_PROGRAM "program" T_VAR "var" T_CONST "const" T_BEGIN "begin" T_END "end"
%token <text> T_IF "if" T_THEN "then" T_ELSE "else" T_WHILE "while" T_DO "do"
%token <text> T_FOR "for" T_TO "to" T_DOWNTO "downto" T_REPEAT "repeat" T_UNTIL "until"
%token <text> T_PROCEDURE "procedure" T_FUNCTION "function" T_INTEGER "integer" T_REAL "real"
%token <text> T_BOOLEAN "boolean" T_CHAR "char" T_STRING_TYPE "string" T_TRUE "true" T_FALSE "false"
%token <text> T_ARRAY "array" T_OF "of" T_AND "and" T_OR "or" T_NOT "not" T_DIV "div" T_MOD "mod"
%token <text> T_TYPE "type" T_RECORD "record" T_CASE "case" T_ID "identificador"
%token <text> T_NUM_INT "entero" T_NUM_REAL "real literal" T_CADENA "cadena" T_ASCII "ASCII"
%token <text> T_ASIGNA ":=" T_MENOR_IGUAL "<=" T_MAYOR_IGUAL ">=" T_DIFERENTE "<>" T_RANGO ".."
%token <text> T_READ "read" T_READLN "readln" T_WRITE "write" T_WRITELN "writeln"
%precedence T_THEN
%precedence T_ELSE
%type <n> program block declarations const_opt type_opt var_opt constants types variables ids routines routine
%type <n> type simple_type ranges range params param param_opt result_type
%type <n> statements statement_tail statement assignment_target arguments args constant
%type <n> expr or_expr and_expr rel_expr add_expr mul_expr factor arms arm arm_tail labels io
%type <text> relation direction
%start program
%%
program: T_PROGRAM T_ID ';' block '.' { compiler->program=M(N_PROGRAM,$2,@2,$4,0,0,0); $$=compiler->program; };
block: declarations T_BEGIN statements T_END { $$=M(N_BLOCK,"",@$, $1,$3,0,0); };
declarations: const_opt type_opt var_opt routines { $$=join(join(join($1,$2),$3),$4); };
const_opt: %empty { $$=list(0); } | T_CONST constants { $$=$2; };
type_opt: %empty { $$=list(0); } | T_TYPE types { $$=$2; };
var_opt: %empty { $$=list(0); } | T_VAR variables { $$=$2; };
constants: T_ID '=' constant ';' { $$=list(M(N_CONST,$1,@1,$3,0,0,0)); }
 | constants T_ID '=' constant ';' { $$=append($1,M(N_CONST,$2,@2,$4,0,0,0)); };
types: T_ID '=' type ';' { $$=list(M(N_TYPE,$1,@1,$3,0,0,0)); }
 | types T_ID '=' type ';' { $$=append($1,M(N_TYPE,$2,@2,$4,0,0,0)); };
variables: ids ':' type ';' { $$=list(M(N_VAR,"",@$, $1,$3,0,0)); }
 | variables ids ':' type ';' { $$=append($1,M(N_VAR,"",@2,$2,$4,0,0)); };
ids: T_ID { $$=list(M(N_NAME,$1,@1,0,0,0,0)); }
 | ids ',' T_ID { $$=append($1,M(N_NAME,$3,@3,0,0,0,0)); };
type: simple_type { $$=$1; }
 | T_ARRAY '[' ranges ']' T_OF type { $$=M(N_ARRAY,"",@$, $3,$6,0,0); }
 | T_RECORD variables T_END { $$=M(N_RECORD,"record",@$, $2,0,0,0); };
simple_type: T_INTEGER { $$=M(N_TYPENAME,"integer",@$,0,0,0,0); }
 | T_REAL { $$=M(N_TYPENAME,"real",@$,0,0,0,0); }
 | T_BOOLEAN { $$=M(N_TYPENAME,"boolean",@$,0,0,0,0); }
 | T_CHAR { $$=M(N_TYPENAME,"char",@$,0,0,0,0); }
 | T_STRING_TYPE { $$=M(N_TYPENAME,"string",@$,0,0,0,0); }
 | T_ID { $$=M(N_TYPENAME,$1,@$,0,0,0,0); };
ranges: range { $$=list($1); } | ranges ',' range { $$=append($1,$3); };
range: constant T_RANGO constant { $$=M(N_RANGE,"",@$, $1,$3,0,0); };
routines: %empty { $$=list(0); } | routines routine { $$=append($1,$2); };
routine: T_PROCEDURE T_ID param_opt ';' block ';' { $$=M(N_ROUTINE,$2,@2,$3,0,$5,0); }
 | T_FUNCTION T_ID param_opt ':' result_type ';' block ';' { $$=M(N_ROUTINE,$2,@2,$3,$5,$7,0); };
result_type: simple_type { $$=$1; };
param_opt: %empty { $$=list(0); } | '(' params ')' { $$=$2; };
params: param { $$=list($1); } | params ';' param { $$=append($1,$3); };
param: ids ':' type { $$=M(N_PARAM,"",@$, $1,$3,0,0); }
 | T_VAR ids ':' type { $$=M(N_PARAM,"var",@$, $2,$4,0,0); }
 | T_CONST ids ':' type { $$=M(N_PARAM,"const",@$, $2,$4,0,0); };
statements: %empty { $$=list(0); } | statement statement_tail { $$=join(list($1),$2); };
statement_tail: %empty { $$=list(0); } | ';' { $$=list(0); }
 | ';' statement statement_tail { $$=join(list($2),$3); };
statement: assignment_target T_ASIGNA expr { $$=M(N_ASSIGN,"",@$, $1,$3,0,0); }
 | T_ID '(' arguments ')' { $$=M(N_CALL,$1,@$, $3,0,0,0); }
 | T_ID { $$=M(N_CALL,$1,@$,list(0),0,0,0); }
 | io { $$=$1; }
 | block { $$=$1; }
 | T_IF expr T_THEN statement %prec T_THEN { $$=M(N_IF,"",@$, $2,$4,0,0); }
 | T_IF expr T_THEN statement T_ELSE statement { $$=M(N_IF,"",@$, $2,$4,$6,0); }
 | T_WHILE expr T_DO statement { $$=M(N_WHILE,"",@$, $2,$4,0,0); }
 | T_REPEAT statements T_UNTIL expr { $$=M(N_REPEAT,"",@$, $2,$4,0,0); }
 | T_FOR T_ID T_ASIGNA expr direction expr T_DO statement { $$=M(N_FOR,$5,@$,M(N_NAME,$2,@2,0,0,0,0),$4,$6,$8); }
 | T_CASE expr T_OF arms T_END { $$=M(N_CASE,"",@$, $2,$4,0,0); }
 | T_CASE expr T_OF arms T_ELSE statements T_END { $$=M(N_CASE,"",@$, $2,$4,$6,0); };
assignment_target: T_ID { $$=M(N_NAME,$1,@$,0,0,0,0); }
 | T_ID '[' expr ']' { $$=M(N_INDEX,"",@$,M(N_NAME,$1,@1,0,0,0,0),$3,0,0); };
direction: T_TO { $$="to"; } | T_DOWNTO { $$="downto"; };
arms: arm arm_tail { $$=join(list($1),$2); };
arm_tail: %empty { $$=list(0); } | ';' { $$=list(0); } | ';' arm arm_tail { $$=join(list($2),$3); };
arm: labels ':' statement { $$=M(N_ARM,"",@$, $1,$3,0,0); };
labels: constant { $$=list($1); } | labels ',' constant { $$=append($1,$3); };
io: T_READ '(' arguments ')' { $$=M(N_IO,"read",@$, $3,0,0,0); }
 | T_READLN '(' arguments ')' { $$=M(N_IO,"readln",@$, $3,0,0,0); }
 | T_READLN { $$=M(N_IO,"readln",@$,list(0),0,0,0); }
 | T_WRITE '(' arguments ')' { $$=M(N_IO,"write",@$, $3,0,0,0); }
 | T_WRITELN '(' arguments ')' { $$=M(N_IO,"writeln",@$, $3,0,0,0); }
 | T_WRITELN { $$=M(N_IO,"writeln",@$,list(0),0,0,0); };
arguments: %empty { $$=list(0); } | args { $$=$1; };
args: expr { $$=list($1); } | args ',' expr { $$=append($1,$3); };
constant: T_NUM_INT { $$=M(N_INT,$1,@$,0,0,0,0); }
 | T_NUM_REAL { $$=M(N_REAL,$1,@$,0,0,0,0); }
 | T_CADENA { $$=M(N_STRING,$1,@$,0,0,0,0); }
 | T_ASCII { $$=M(N_ASCII,$1,@$,0,0,0,0); }
 | T_TRUE { $$=M(N_BOOL,"true",@$,0,0,0,0); }
 | T_FALSE { $$=M(N_BOOL,"false",@$,0,0,0,0); }
 | '-' T_NUM_INT { $$=M(N_UNARY,"-",@$,M(N_INT,$2,@2,0,0,0,0),0,0,0); }
 | '+' T_NUM_INT { $$=M(N_UNARY,"+",@$,M(N_INT,$2,@2,0,0,0,0),0,0,0); };
expr: or_expr { $$=$1; };
or_expr: and_expr { $$=$1; } | or_expr T_OR and_expr { $$=M(N_BINARY,"or",@$, $1,$3,0,0); };
and_expr: rel_expr { $$=$1; } | and_expr T_AND rel_expr { $$=M(N_BINARY,"and",@$, $1,$3,0,0); };
rel_expr: add_expr { $$=$1; } | add_expr relation add_expr { $$=M(N_BINARY,$2,@$, $1,$3,0,0); };
relation: '=' { $$="="; } | T_DIFERENTE { $$="<>"; } | '<' { $$="<"; } | '>' { $$=">"; }
 | T_MENOR_IGUAL { $$="<="; } | T_MAYOR_IGUAL { $$=">="; };
add_expr: mul_expr { $$=$1; } | add_expr '+' mul_expr { $$=M(N_BINARY,"+",@$, $1,$3,0,0); }
 | add_expr '-' mul_expr { $$=M(N_BINARY,"-",@$, $1,$3,0,0); };
mul_expr: factor { $$=$1; } | mul_expr '*' factor { $$=M(N_BINARY,"*",@$, $1,$3,0,0); }
 | mul_expr '/' factor { $$=M(N_BINARY,"/",@$, $1,$3,0,0); }
 | mul_expr T_DIV factor { $$=M(N_BINARY,"div",@$, $1,$3,0,0); }
 | mul_expr T_MOD factor { $$=M(N_BINARY,"mod",@$, $1,$3,0,0); };
factor: T_NUM_INT { $$=M(N_INT,$1,@$,0,0,0,0); }
 | T_NUM_REAL { $$=M(N_REAL,$1,@$,0,0,0,0); }
 | T_CADENA { $$=M(N_STRING,$1,@$,0,0,0,0); }
 | T_ASCII { $$=M(N_ASCII,$1,@$,0,0,0,0); }
 | T_TRUE { $$=M(N_BOOL,"true",@$,0,0,0,0); }
 | T_FALSE { $$=M(N_BOOL,"false",@$,0,0,0,0); }
 | assignment_target { $$=$1; }
 | T_ID '(' arguments ')' { $$=M(N_CALL,$1,@$, $3,0,0,0); }
 | '(' expr ')' { $$=$2; $$->start=@$.start; $$->end=@$.end; }
 | '-' factor { $$=M(N_UNARY,"-",@$, $2,0,0,0); }
 | '+' factor { $$=M(N_UNARY,"+",@$, $2,0,0,0); }
 | T_NOT factor { $$=M(N_UNARY,"not",@$, $2,0,0,0); };
%%
static const char *token_name(yysymbol_kind_t token) {
    return token == YYSYMBOL_YYEOF ? "fin de archivo" : yysymbol_name(token);
}
static int yyreport_syntax_error(const yypcontext_t *ctx) {
    yysymbol_kind_t expected[YYNTOKENS];
    int count = yypcontext_expected_tokens(ctx, expected, YYNTOKENS);
    if (count == YYENOMEM) return YYENOMEM;
    const YYLTYPE *loc = yypcontext_location(ctx);
    const char *unexpected = token_name(yypcontext_token(ctx));
    size_t size = strlen(unexpected) + 64;
    for (int i=0; i<count; ++i) size += strlen(token_name(expected[i])) + 2;
    char *message = arena(compiler,size); char *p=message;
    p += sprintf(p,"Se encontró %s; se esperaba: ",unexpected);
    for (int i=0; i<count; ++i) p += sprintf(p,"%s%s",i ? ", " : "",token_name(expected[i]));
    sprintf(p,".");
    diagnose(compiler,"Sintáctico",loc->first_line,loc->first_column,"%s",message);
    return 0;
}
void yyerror(const char *message) { fprintf(stderr,"Bison: %s\n",message); }
