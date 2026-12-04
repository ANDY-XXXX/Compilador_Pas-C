#include "compiler.h"
#include <string.h>

static const char *classes[]={"programa","variable","constante","tipo","parámetro","procedimiento","función"};
static void cell(FILE *out,const char *value) {
    for(const unsigned char *p=(const unsigned char *)value;*p;++p) {
        switch(*p) {
        case '\\':fputs("\\\\",out);break;
        case '\t':fputs("\\t",out);break;
        case '\r':fputs("\\r",out);break;
        case '\n':fputs("\\n",out);break;
        default:fputc(*p,out);break;
        }
    }
}
static FILE *open_report(CompilerContext *ctx,const char *directory,const char *name) {
    char *path=format_text(ctx,"%s/%s",directory,name);FILE *out=fopen(path,"wb");
    if(!out) fprintf(stderr,"Cannot open report: %s\n",path);
    return out;
}
static int close_report(FILE *out) {
    int error=ferror(out);if(fclose(out)) error=1;
    if(error) fputs("Cannot write/close compiler report\n",stderr);
    return error;
}
int compiler_write_reports(CompilerContext *ctx,const char *directory,int accepted) {
    FILE *out=open_report(ctx,directory,"tiraTokens.tsv");if(!out) return 1;
    fputs("Línea\tCol\tLexema\tToken\n",out);
    for(size_t i=0;i<ctx->token_count;++i) {
        Token *t=&ctx->tokens[i];fprintf(out,"%d\t%d\t",t->line,t->col);cell(out,t->lexeme);fputc('\t',out);cell(out,t->name);fputc('\n',out);
    }
    if(close_report(out)) return 1;
    out=open_report(ctx,directory,"simbolos.tsv");if(!out) return 1;
    fputs("#Id\tNombre\tTipo\tClase\tValor\tFunción\tLínea\n",out);
    for(size_t i=0;i<ctx->symbol_count;++i) {
        Symbol *s=ctx->symbols[i];fprintf(out,"%d\t",s->id);cell(out,s->name);fputc('\t',out);cell(out,s->display);fputc('\t',out);
        cell(out,classes[s->kind]);fputc('\t',out);cell(out,s->value);fputc('\t',out);cell(out,s->owner->name);fprintf(out,"\t%d\n",s->node->line);
    }
    if(close_report(out)) return 1;
    out=open_report(ctx,directory,"errores.tsv");if(!out) return 1;
    fputs("Tipo\tLínea\tCol\tDescripción\n",out);
    for(size_t i=0;i<ctx->error_count;++i) {
        Diagnostic *d=&ctx->errors[i];cell(out,d->phase);fprintf(out,"\t%d\t%d\t",d->line,d->col);cell(out,d->message);fputc('\n',out);
    }
    if(close_report(out)) return 1;
    out=open_report(ctx,directory,"estado.tsv");if(!out) return 1;
    fprintf(out,"Aceptado\tExitoso\n%d\t%d\n",accepted,accepted && !ctx->error_count);
    return close_report(out);
}
