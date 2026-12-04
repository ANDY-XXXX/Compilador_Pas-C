#include "compiler.h"
#include <string.h>
#include <stdlib.h>
#include <limits.h>

#define EACH(it,items) for(Node *it=(items)?(items)->a:NULL;it;it=it->next)
typedef struct { CompilerContext *ctx; FILE *out; Scope *scope; int loop; } Emitter;
static void expression(Emitter *,Node *);
static void statement(Emitter *,Node *);
static void ctype(FILE *out,Type *type) {
    static const char *names[]={"void","void","int","float","bool","char"};
    if(type->kind<TY_STRING) fprintf(out,"%s",names[type->kind]); else fprintf(out,"p_type_%d",type->id);
}
static void environment(Emitter *e,Scope *target) {
    Scope *current=frame_scope(e->scope); target=frame_scope(target);
    if(!current || !target) infrastructure_failure(e->ctx,"missing lexical frame");
    fprintf(e->out,"p_frame_%d",current->id);
    while(current!=target) {
        current=frame_scope(current->parent);
        if(!current) infrastructure_failure(e->ctx,"invalid lexical frame chain");
        fputs("->up",e->out);
    }
}
static void storage(Emitter *e,Symbol *sym,int result) {
    int reference=sym->kind==S_PARAM && sym->mode==1;
    if(reference) fputs("(*",e->out);
    environment(e,result?sym->body:sym->owner);
    if(result) fputs("->result",e->out); else fprintf(e->out,"->v%d",sym->id);
    if(reference) fputc(')',e->out);
}
static void converted(Emitter *e,Node *n,Type *target) {
    if(target->kind==TY_STRING && n->type->kind==TY_CHAR) {
        fputs("p_char_string(",e->out);expression(e,n);fputc(')',e->out);
    } else expression(e,n);
}
static void quoted_bytes(FILE *out,const char *data,size_t length) {
    fputc('"',out);
    for(size_t i=0;i<length;++i) {
        unsigned char c=(unsigned char)data[i];
        if(c=='"' || c=='\\' || c=='?') fprintf(out,"\\%c",c);
        else if(c>=32 && c<127) fputc(c,out);
        else fprintf(out,"\\%03o",c);
    }
    fputc('"',out);
}
static void call(Emitter *e,Node *n) {
    Symbol *sym=n->symbol;
    fprintf(e->out,"p_routine_%d(",sym->id);environment(e,sym->owner);
    Node *param=sym->params?sym->params->a:NULL;
    EACH(arg,n->a) {
        Symbol *p=param->symbol; fputs(", ",e->out);
        if(p->mode==1) fputs("&(",e->out);
        converted(e,arg,p->type);
        if(p->mode==1) fputc(')',e->out);
        param=param->next;
    }
    fputc(')',e->out);
}
static void expression(Emitter *e,Node *n) {
    FILE *out=e->out;
    switch(n->kind) {
    case N_INT: {
        /* Pascal decimal leading zeros must not become C octal literals. */
        const char *p=n->text;while(p[0]=='0' && p[1]) ++p;fputs(p,out);break;
    }
    case N_REAL:case N_BOOL:fputs(n->text,out);break;
    case N_ASCII: {
        const char *p=n->text+1;while(p[0]=='0' && p[1]) ++p;
        fprintf(out,"((char)%s)",p);break;
    }
    case N_STRING: {
        size_t length;char *data=decode_string(e->ctx,n->text,&length);
        if(length==1) fprintf(out,"((char)%u)",(unsigned char)data[0]);
        else { fprintf(out,"((p_type_%d){.data=",n->type->id);quoted_bytes(out,data,length);fputs("})",out); }
        break;
    }
    case N_NAME:
        if(n->symbol->kind==S_CONST) expression(e,n->symbol->node->a);
        else if(n->symbol->kind==S_FUNC && !n->writable) call(e,n);
        else storage(e,n->symbol,n->symbol->kind==S_FUNC);
        break;
    case N_CALL:call(e,n);break;
    case N_INDEX: {
        fputc('(',out);expression(e,n->a);fputs(").data[(",out);expression(e,n->b);
        fprintf(out,") - (%ld)]",n->a->type->kind==TY_STRING?1:n->a->type->low);break;
    }
    case N_UNARY:
        if(n->minimum_integer) { fprintf(out,"(-%d - 1)",INT_MAX);break; }
        fprintf(out,"(%s(",!strcmp(n->text,"not")?"!":n->text);expression(e,n->a);fputs("))",out);break;
    case N_BINARY: {
        const char *op=n->text;
        const char *c_op=!strcmp(op,"=")?"==":!strcmp(op,"<>")?"!=":!strcmp(op,"and")?"&&":!strcmp(op,"or")?"||":!strcmp(op,"div")?"/":!strcmp(op,"mod")?"%":op;
        int string_relation=(n->a->type->kind==TY_STRING || n->b->type->kind==TY_STRING) && n->type->kind==TY_BOOL;
        int char_relation=n->a->type->kind==TY_CHAR && n->b->type->kind==TY_CHAR && n->type->kind==TY_BOOL;
        fputc('(',out);
        if(string_relation) {
            fputs("strcmp((",out);converted(e,n->a,e->ctx->primitive[TY_STRING]);fputs(").data, (",out);
            converted(e,n->b,e->ctx->primitive[TY_STRING]);fprintf(out,").data) %s 0",c_op);
        } else {
            if(!strcmp(op,"/")) fputs("(float)(",out);
            if(char_relation) fputs("(unsigned char)(",out);
            expression(e,n->a);
            if(!strcmp(op,"/")) fputc(')',out);
            if(char_relation) fputc(')',out);
            fprintf(out," %s ",c_op);
            if(char_relation) fputs("(unsigned char)(",out);
            expression(e,n->b);
            if(char_relation) fputc(')',out);
        }
        fputc(')',out);break;
    }
    default:infrastructure_failure(e->ctx,"unexpected expression node");
    }
}
static void statements(Emitter *e,Node *items) { EACH(n,items) statement(e,n); }
static void frame_declaration(Emitter *e,Scope *scope,int routine) {
    FILE *out=e->out;Scope *parent=frame_scope(scope->parent);
    if(!scope->storage) {
        if(routine) { Scope *inherited=frame_scope(scope);fprintf(out,"struct p_scope_%d *p_frame_%d = p_env;\n(void)p_frame_%d;\n",inherited->id,inherited->id,inherited->id); }
        return;
    }
    fprintf(out,"struct p_scope_%d p_storage_%d;\nstruct p_scope_%d *p_frame_%d = &p_storage_%d;\n(void)p_frame_%d;\n",scope->id,scope->id,scope->id,scope->id,scope->id,scope->id);
    if(parent) {
        fprintf(out,"p_frame_%d->up = ",scope->id);
        if(routine) fputs("p_env",out); else { Scope *save=e->scope;e->scope=scope->parent;environment(e,parent);e->scope=save; }
        fputs(";\n",out);
    }
    if(routine && scope->routine) {
        EACH(param,scope->routine->params) fprintf(out,"p_frame_%d->v%d = p_arg_%d;\n",scope->id,param->symbol->id,param->symbol->id);
    }
}
static void block(Emitter *e,Node *n,int instantiate) {
    Scope *saved=e->scope;e->scope=n->scope;fputs("{\n",e->out);
    if(instantiate) frame_declaration(e,n->scope,0);
    statements(e,n->b);fputs("}\n",e->out);e->scope=saved;
}
static void io(Emitter *e,Node *n) {
    FILE *out=e->out;int reading=!strncmp(n->text,"read",4);
    EACH(arg,n->a) {
        if(reading) {
            const char *helper=arg->type->kind==TY_INT?"p_read_int":arg->type->kind==TY_REAL?"p_read_real":arg->type->kind==TY_CHAR?"p_read_char":"p_read_string";
            fprintf(out,"%s(&(",helper);expression(e,arg);fputs("));\n",out);
        } else {
            const char *fmt=arg->type->kind==TY_INT?"%d":arg->type->kind==TY_REAL?"%.2f":arg->type->kind==TY_CHAR?"%c":"%s";
            fprintf(out,"printf(\"%s\", ",fmt);
            if(arg->type->kind==TY_STRING) fputc('(',out);
            expression(e,arg);
            if(arg->type->kind==TY_STRING) fputs(").data",out);
            if(arg->type->kind==TY_BOOL) fputs(" ? \"TRUE\" : \"FALSE\"",out);
            fputs(");\n",out);
        }
    }
    if(!strcmp(n->text,"readln")) fputs("p_readln();\n",out);
    if(!strcmp(n->text,"writeln")) fputs("putchar('\\n');\n",out);
}
static void statement(Emitter *e,Node *n) {
    FILE *out=e->out;
    switch(n->kind) {
    case N_BLOCK:block(e,n,1);break;
    case N_ASSIGN:expression(e,n->a);fputs(" = ",out);converted(e,n->b,n->a->type);fputs(";\n",out);break;
    case N_CALL:call(e,n);fputs(";\n",out);break;
    case N_IO:io(e,n);break;
    case N_IF:
        fputs("if (",out);expression(e,n->a);fputs(") {\n",out);statement(e,n->b);fputs("}\n",out);
        if(n->c) { fputs("else {\n",out);statement(e,n->c);fputs("}\n",out); }break;
    case N_WHILE:case N_REPEAT:case N_FOR: {
        int previous=e->loop;e->loop=n->id;
        if(n->kind==N_WHILE) {
            fputs("while (",out);expression(e,n->a);fputs(") {\n",out);statement(e,n->b);
            fprintf(out,"p_continue_%d: ;\n}\n",n->id);
        } else if(n->kind==N_REPEAT) {
            fputs("do {\n",out);statements(e,n->a);fprintf(out,"p_continue_%d: ;\n} while (!(",n->id);
            expression(e,n->b);fputs("));\n",out);
        } else {
            fputs("{\n",out);expression(e,n->a);fputs(" = ",out);expression(e,n->b);fputs(";\n",out);
            fprintf(out,"int p_limit_%d = ",n->id);expression(e,n->c);fputs(";\nwhile (",out);
            expression(e,n->a);fprintf(out," %s p_limit_%d) {\n",!strcmp(n->text,"to")?"<=":">=",n->id);
            statement(e,n->d);fprintf(out,"p_continue_%d: ;\n",n->id);
            /* Avoid signed overflow on the final increment/decrement. */
            fputs("if (",out);expression(e,n->a);fprintf(out," == p_limit_%d) goto p_exit_%d;\n",n->id,n->id);
            expression(e,n->a);fprintf(out,"%s;\n}\n}\n",!strcmp(n->text,"to")?"++":"--");
        }
        fprintf(out,"p_exit_%d: ;\n",n->id);e->loop=previous;break;
    }
    case N_BREAK:fprintf(out,"goto p_exit_%d;\n",e->loop);break;
    case N_CONTINUE:fprintf(out,"goto p_continue_%d;\n",e->loop);break;
    case N_CASE:
        fputs("switch (",out);expression(e,n->a);fputs(") {\n",out);
        EACH(arm,n->b) {
            EACH(label,arm->a) { fputs("case ",out);expression(e,label);fputs(":\n",out); }
            fputs("{\n",out);statement(e,arm->b);fputs("break;\n}\n",out);
        }
        if(n->c) { fputs("default: {\n",out);statements(e,n->c);fputs("break;\n}\n",out); }
        fputs("}\n",out);break;
    default:infrastructure_failure(e->ctx,"unexpected statement node");
    }
}
static void emit_type(CompilerContext *ctx,FILE *out,Type *t,unsigned char *state) {
    if(t->kind<TY_STRING || state[t->id]==2) return;
    if(state[t->id]==1) infrastructure_failure(ctx,"cyclic native type");
    state[t->id]=1;
    if(t->kind==TY_ARRAY) emit_type(ctx,out,t->element,state);
    if(t->kind==TY_RECORD) EACH(group,t->fields) EACH(field,group->a) emit_type(ctx,out,field->type,state);
    fputs("typedef struct {\n",out);
    if(t->kind==TY_STRING) fputs("char data[256];\n",out);
    else if(t->kind==TY_ARRAY) { ctype(out,t->element);fprintf(out," data[%ld];\n",t->high-t->low+1); }
    else EACH(group,t->fields) EACH(field,group->a) { ctype(out,field->type);fprintf(out," field_%d;\n",field->id); }
    fprintf(out,"} p_type_%d;\n",t->id);state[t->id]=2;
}
static void signature(FILE *out,Symbol *routine) {
    ctype(out,routine->type);fprintf(out," p_routine_%d(struct p_scope_%d *p_env",routine->id,frame_scope(routine->owner)->id);
    EACH(param,routine->params) {
        Symbol *sym=param->symbol;fputs(", ",out);ctype(out,sym->type);
        fprintf(out," %sp_arg_%d",sym->mode==1?"*":"",sym->id);
    }
    fputc(')',out);
}
int compiler_emit(CompilerContext *ctx,FILE *out) {
    Emitter e={ctx,out,ctx->program->scope,0};
    fputs("/* Generated from Pascal; compile as C11. */\n#include <stdio.h>\n#include <string.h>\n#include <stdbool.h>\n",out);
    unsigned char *state=arena(ctx,(size_t)ctx->next_type+1);
    for(Type *t=ctx->types;t;t=t->next) emit_type(ctx,out,t,state);
    for(Scope *s=ctx->scopes;s;s=s->next) if(s->storage) fprintf(out,"struct p_scope_%d;\n",s->id);
    for(Scope *s=ctx->scopes;s;s=s->next) if(s->storage) {
        fprintf(out,"struct p_scope_%d {\n",s->id);Scope *parent=frame_scope(s->parent);
        if(parent) fprintf(out,"struct p_scope_%d *up;\n",parent->id);
        int fields=parent!=NULL;
        for(size_t i=0;i<ctx->symbol_count;++i) {
            Symbol *sym=ctx->symbols[i];
            if(sym->owner==s && (sym->kind==S_VAR || sym->kind==S_PARAM)) {
                ctype(out,sym->type);fprintf(out," %sv%d;\n",sym->kind==S_PARAM && sym->mode==1?"*":"",sym->id);++fields;
            }
        }
        if(s->routine && s->routine->kind==S_FUNC) { ctype(out,s->routine->type);fputs(" result;\n",out);++fields; }
        if(!fields) fputs("char unused;\n",out);
        fputs("};\n",out);
    }
    fprintf(out,
        "static inline p_type_%d p_char_string(char c) { p_type_%d s = {{0}}; s.data[0]=c; return s; }\n"
        "static inline void p_read_int(int *v) { if (scanf(\"%%d\",v)!=1) return; }\n"
        "static inline void p_read_real(float *v) { if (scanf(\"%%f\",v)!=1) return; }\n"
        "static inline void p_read_char(char *v) { if (scanf(\" %%c\",v)!=1) return; }\n"
        "static inline void p_read_string(p_type_%d *v) { int c; size_t n=0; while ((c=getchar())!=EOF) { if(c=='\\n') { ungetc(c,stdin); break; } if(n<255) v->data[n++]=(char)c; else { ungetc(c,stdin); break; } } v->data[n]=0; }\n"
        "static inline void p_readln(void) { int c; do { c=getchar(); } while(c!=EOF && c!='\\n'); }\n",
        ctx->primitive[TY_STRING]->id,ctx->primitive[TY_STRING]->id,ctx->primitive[TY_STRING]->id);
    for(size_t i=0;i<ctx->symbol_count;++i) {
        Symbol *sym=ctx->symbols[i];if(sym->kind==S_FUNC || sym->kind==S_PROC) { signature(out,sym);fputs(";\n",out); }
    }
    for(size_t i=0;i<ctx->symbol_count;++i) {
        Symbol *sym=ctx->symbols[i];if(sym->kind!=S_FUNC && sym->kind!=S_PROC) continue;
        signature(out,sym);fputs(" {\n",out);e.scope=sym->body;e.loop=0;frame_declaration(&e,sym->body,1);
        statements(&e,sym->node->c->b);
        if(sym->kind==S_FUNC) fprintf(out,"return p_frame_%d->result;\n",sym->body->id);
        fputs("}\n",out);
    }
    fputs("int main(void) {\n",out);e.scope=ctx->program->scope;e.loop=0;
    frame_declaration(&e,e.scope,0);statements(&e,ctx->program->a->b);fputs("return 0;\n}\n",out);
    return ferror(out)?1:0;
}
