%option noyywrap nounput noinput never-interactive caseless
%{
/* Adapted from PLAYGROUND/lexico.l; token types come exclusively from Bison. */
#include "semantico.tab.h"
#include <string.h>
static int line=1, column=1, comment_line, comment_column, eof_recorded;
static size_t offset;
#define YY_USER_ACTION do { \
    yylloc.first_line=line; yylloc.first_column=column; yylloc.start=offset; \
    for (int i=0; i<yyleng; ++i) { if (yytext[i]=='\n') { ++line; column=1; } else ++column; } \
    offset+=(size_t)yyleng; yylloc.last_line=line; yylloc.last_column=column; yylloc.end=offset; \
} while (0);
#define TOK(name,code) do { record_token(name,yytext,yylloc.first_line,yylloc.first_column); \
    yylval.text=copy_text(compiler,yytext,(size_t)yyleng); return code; } while(0);
static int eof_token(void) {
    yylloc.first_line=yylloc.last_line=line; yylloc.first_column=yylloc.last_column=column;
    yylloc.start=yylloc.end=offset;
    if (!eof_recorded) { record_token("EOF","",line,column); eof_recorded=1; }
    return 0;
}
%}
%x COMENTARIO_LLAVE COMENTARIO_PARENTESIS
UTF8 ([\xC2-\xDF][\x80-\xBF]|\xE0[\xA0-\xBF][\x80-\xBF]|[\xE1-\xEC\xEE-\xEF][\x80-\xBF]{2}|\xED[\x80-\x9F][\x80-\xBF]|\xF0[\x90-\xBF][\x80-\xBF]{2}|[\xF1-\xF3][\x80-\xBF]{3}|\xF4[\x80-\x8F][\x80-\xBF]{2})
%%
[ \t\r\n]+ ;
"//".* ;
"{" { comment_line=yylloc.first_line; comment_column=yylloc.first_column; BEGIN(COMENTARIO_LLAVE); }
<COMENTARIO_LLAVE>"}" { BEGIN(INITIAL); }
<COMENTARIO_LLAVE><<EOF>> { diagnose(compiler,"Léxico",comment_line,comment_column,"comentario sin cerrar, falta }"); BEGIN(INITIAL); return eof_token(); }
<COMENTARIO_LLAVE>(.|\n) ;
"(*" { comment_line=yylloc.first_line; comment_column=yylloc.first_column; BEGIN(COMENTARIO_PARENTESIS); }
<COMENTARIO_PARENTESIS>"*)" { BEGIN(INITIAL); }
<COMENTARIO_PARENTESIS><<EOF>> { diagnose(compiler,"Léxico",comment_line,comment_column,"comentario sin cerrar, falta *)"); BEGIN(INITIAL); return eof_token(); }
<COMENTARIO_PARENTESIS>(.|\n) ;
\'([^'\n]|\'\')*\' { TOK("CADENA",T_CADENA) }
\'([^'\n]|\'\')* { diagnose(compiler,"Léxico",yylloc.first_line,yylloc.first_column,"cadena sin cerrar, falta la comilla final"); }
"#"[0-9]+ { TOK("ASCII",T_ASCII) }
":=" TOK("Asignacion",T_ASIGNA)
"<=" TOK("Menor_igual",T_MENOR_IGUAL)
">=" TOK("Mayor_igual",T_MAYOR_IGUAL)
"<>" TOK("Diferente",T_DIFERENTE)
".." TOK("Rango",T_RANGO)
[0-9]+"."[0-9]+ TOK("Real_LITERAL",T_NUM_REAL)
[0-9]+ TOK("Entero_LITERAL",T_NUM_INT)
"program" TOK("PROGRAM",T_PROGRAM)
"var" TOK("VAR",T_VAR)
"const" TOK("CONST",T_CONST)
"begin" TOK("BEGIN",T_BEGIN)
"end" TOK("END",T_END)
"if" TOK("IF",T_IF)
"then" TOK("THEN",T_THEN)
"else" TOK("ELSE",T_ELSE)
"while" TOK("WHILE",T_WHILE)
"do" TOK("DO",T_DO)
"for" TOK("FOR",T_FOR)
"to" TOK("TO",T_TO)
"downto" TOK("DOWNTO",T_DOWNTO)
"repeat" TOK("REPEAT",T_REPEAT)
"until" TOK("UNTIL",T_UNTIL)
"procedure" TOK("PROCEDURE",T_PROCEDURE)
"function" TOK("FUNCTION",T_FUNCTION)
"integer" TOK("INTEGER",T_INTEGER)
"real" TOK("REAL",T_REAL)
"boolean" TOK("BOOLEAN",T_BOOLEAN)
"char" TOK("CHAR",T_CHAR)
"string" TOK("STRING_TYPE",T_STRING_TYPE)
"true" TOK("TRUE",T_TRUE)
"false" TOK("FALSE",T_FALSE)
"array" TOK("ARRAY",T_ARRAY)
"of" TOK("OF",T_OF)
"and" TOK("AND",T_AND)
"or" TOK("OR",T_OR)
"not" TOK("NOT",T_NOT)
"div" TOK("DIV",T_DIV)
"mod" TOK("MOD",T_MOD)
"type" TOK("TYPE",T_TYPE)
"record" TOK("RECORD",T_RECORD)
"case" TOK("CASE",T_CASE)
"read" TOK("READ",T_READ)
"readln" TOK("READLN",T_READLN)
"write" TOK("WRITE",T_WRITE)
"writeln" TOK("WRITELN",T_WRITELN)
[A-Za-z_][A-Za-z0-9_]* TOK("IDENTIFIER",T_ID)
[-+*/=<>()\[\];:,.@^] { char name[4]={'\'',yytext[0],'\'',0}; TOK(name,yytext[0]) }
{UTF8} { diagnose(compiler,"Léxico",yylloc.first_line,yylloc.first_column,"'%s' no pertenece al lenguaje",yytext); }
[\x80-\xFF] { diagnose(compiler,"Léxico",yylloc.first_line,yylloc.first_column,"byte \\x%02X no pertenece al lenguaje",(unsigned char)yytext[0]); }
. { diagnose(compiler,"Léxico",yylloc.first_line,yylloc.first_column,"'%s' no pertenece al lenguaje",yytext); }
<<EOF>> { return eof_token(); }
%%
