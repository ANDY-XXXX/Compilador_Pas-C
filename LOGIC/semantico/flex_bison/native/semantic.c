#include "compiler.h"
#include <string.h>
#include <stdlib.h>
#include <ctype.h>
#include <errno.h>
#include <limits.h>
#include <stdint.h>

#define EACH(it,items) for (Node *it=(items)?(items)->a:NULL; it; it=it->next)
#define ERROR(n,...) diagnose(ctx,"Semántico",(n)->line,(n)->col,__VA_ARGS__)
static const char *primitive_names[]={"<error>","void","integer","real","boolean","char","string"};
static char *key(CompilerContext *ctx,const char *name) {
    char *result=copy_text(ctx,name,strlen(name));
    for(char *p=result;*p;++p) *p=(char)tolower((unsigned char)*p);
    return result;
}
static int equal_name(const char *a,const char *b) {
    while(*a && *b) { if(tolower((unsigned char)*a++)!=tolower((unsigned char)*b++)) return 0; }
    return *a==*b;
}
static Type *new_type(CompilerContext *ctx,TypeKind kind) {
    Type *t=arena(ctx,sizeof(*t)); t->kind=kind; t->id=++ctx->next_type;
    if(ctx->types_tail) ctx->types_tail->next=t; else ctx->types=t;
    ctx->types_tail=t; return t;
}
int same_type(Type *a,Type *b) {
    if(a==b) return 1;
    if(!a || !b || a->kind!=b->kind) return 0;
    if(a->kind==TY_ARRAY) return a->low==b->low && a->high==b->high && same_type(a->element,b->element);
    return 0;
}
static int compatible(Type *target,Type *source) {
    return target->kind==TY_ERROR || source->kind==TY_ERROR || same_type(target,source) ||
        (target->kind==TY_REAL && source->kind==TY_INT) || (target->kind==TY_STRING && source->kind==TY_CHAR);
}
static int numeric(Type *t) { return t->kind==TY_INT || t->kind==TY_REAL; }
static int ordinal_type(Type *t) { return t->kind==TY_INT || t->kind==TY_CHAR || t->kind==TY_BOOL; }
Scope *frame_scope(Scope *s) { while(s && !s->storage) s=s->parent; return s; }
static Scope *new_scope(CompilerContext *ctx,Scope *parent,const char *name,Symbol *routine) {
    Scope *s=arena(ctx,sizeof(*s)); s->id=++ctx->next_scope; s->parent=parent; s->name=(char *)name; s->routine=routine;
    if(ctx->scopes_tail) ctx->scopes_tail->next=s; else ctx->scopes=s;
    ctx->scopes_tail=s; return s;
}
static Symbol *lookup(CompilerContext *ctx,Scope *scope,const char *name,int current_only) {
    for(Scope *s=scope;s;s=current_only?NULL:s->parent)
        for(size_t i=0;i<ctx->symbol_count;++i) {
            Symbol *sym=ctx->symbols[i];
            if(sym->owner==s && equal_name(sym->key,name)) return sym;
        }
    return NULL;
}
static Symbol *declare(CompilerContext *ctx,Scope *scope,Node *n,SymbolKind kind,Type *type,const char *display) {
    if(lookup(ctx,scope,n->text,1)) ERROR(n,"declaración duplicada de '%s'",n->text);
    if(ctx->symbol_count==ctx->symbol_capacity) {
        size_t cap=ctx->symbol_capacity?ctx->symbol_capacity*2:64;
        if(cap>SIZE_MAX/sizeof(Symbol *)) infrastructure_failure(ctx,"symbol size overflow");
        void *p=realloc(ctx->symbols,cap*sizeof(Symbol *));
        if(!p) infrastructure_failure(ctx,"out of memory");
        ctx->symbols=p;ctx->symbol_capacity=cap;
    }
    Symbol *sym=arena(ctx,sizeof(*sym)); sym->id=(int)ctx->symbol_count+1;
    sym->name=n->text; sym->key=key(ctx,n->text); sym->kind=kind; sym->type=type;
    sym->owner=scope;sym->display=(char *)display;sym->value="";sym->node=n;
    ctx->symbols[ctx->symbol_count++]=sym;n->symbol=sym;
    if(kind==S_VAR || kind==S_PARAM) scope->storage=1;
    return sym;
}
static Type *check_expr(CompilerContext *,Scope *,Symbol *,Node *);
static void check_block(CompilerContext *,Scope *,Symbol *,Node *,int,int);
static void check_statement(CompilerContext *,Scope *,Symbol *,Node *,int);
static void require(CompilerContext *ctx,Node *n,Type *t,TypeKind want,const char *what) {
    if(t->kind!=want && t->kind!=TY_ERROR) ERROR(n,"%s requiere %s",what,primitive_names[want]);
}
static int ordinal_value(CompilerContext *ctx,Node *n,long *value) {
    if(n->kind==N_UNARY) {
        long v;
        if(!ordinal_value(ctx,n->a,&v)) return 0;
        *value=strcmp(n->text,"-")==0?-v:v; return 1;
    }
    if(n->kind==N_BOOL) { *value=!strcmp(n->text,"true"); return 1; }
    if(n->kind==N_STRING) {
        size_t len;char *s=decode_string(ctx,n->text,&len);
        if(len!=1) return 0;
        *value=(unsigned char)s[0];return 1;
    }
    if(n->kind!=N_INT && n->kind!=N_ASCII) return 0;
    errno=0;char *end;long v=strtol(n->text+(n->kind==N_ASCII),&end,10);
    if(errno || *end) return 0;
    *value=v;return 1;
}
static Type *resolve_type(CompilerContext *ctx,Scope *scope,Node *n);
static Type *array_dimensions(CompilerContext *ctx,Scope *scope,Node *range,Type *element) {
    if(!range) return element;
    Type *inner=array_dimensions(ctx,scope,range->next,element);
    Type *low_type=check_expr(ctx,scope,NULL,range->a),*high_type=check_expr(ctx,scope,NULL,range->b);
    long low=0,high=-1;
    if(!ordinal_type(low_type) || !same_type(low_type,high_type) ||
       !ordinal_value(ctx,range->a,&low) || !ordinal_value(ctx,range->b,&high) ||
       high<low || low<INT_MIN || high>INT_MAX || (unsigned long)(high-low)>INT_MAX-1) {
        ERROR(range,"rango inválido: se requieren límites ordinales compatibles y longitud positiva");
        return ctx->primitive[TY_ERROR];
    }
    for(Type *t=ctx->types;t;t=t->next)
        if(t->kind==TY_ARRAY && t->low==low && t->high==high && same_type(t->element,inner)) return t;
    Type *t=new_type(ctx,TY_ARRAY);t->low=low;t->high=high;t->element=inner;
    t->display=format_text(ctx,"array[%ld..%ld] of %s",low,high,inner->display); return t;
}
static Type *resolve_type(CompilerContext *ctx,Scope *scope,Node *n) {
    if(n->type) return n->type;
    Type *t=ctx->primitive[TY_ERROR];
    if(n->kind==N_TYPENAME) {
        for(int i=TY_INT;i<=TY_STRING;++i) if(equal_name(n->text,primitive_names[i])) { n->type=ctx->primitive[i];return n->type; }
        Symbol *sym=lookup(ctx,scope,n->text,0);
        if(!sym || sym->kind!=S_TYPE) ERROR(n,"tipo desconocido '%s'",n->text);
        else t=sym->type;
    } else if(n->kind==N_ARRAY) t=array_dimensions(ctx,scope,n->a->a,resolve_type(ctx,scope,n->b));
    else if(n->kind==N_RECORD) {
        t=new_type(ctx,TY_RECORD);t->fields=n->a;t->display="record";int id=0;
        EACH(group,n->a) {
            Type *field_type=resolve_type(ctx,scope,group->b);
            EACH(field,group->a) {
                EACH(prior_group,n->a) {
                    EACH(prior,prior_group->a) {
                        if(prior==field) goto checked_field;
                        if(equal_name(prior->text,field->text)) ERROR(field,"campo duplicado '%s'",field->text);
                    }
                }
checked_field:
                field->type=field_type;field->id=++id;
            }
        }
    }
    n->type=t;return t;
}
static Type *check_call(CompilerContext *ctx,Scope *scope,Symbol *routine,Node *n) {
    Symbol *sym=lookup(ctx,scope,n->text,0);n->symbol=sym;
    if(!sym || (sym->kind!=S_FUNC && sym->kind!=S_PROC)) {
        ERROR(n,"'%s' no es una función ni un procedimiento declarado",n->text);
        EACH(arg,n->a) check_expr(ctx,scope,routine,arg);
        return ctx->primitive[TY_ERROR];
    }
    Node *param=sym->params?sym->params->a:NULL;int got=0,want=0;
    EACH(p,sym->params) ++want;
    EACH(arg,n->a) {
        Type *t=check_expr(ctx,scope,routine,arg);++got;
        if(param) {
            Symbol *p=param->symbol;
            if(p->mode==1) {
                if(!arg->writable) ERROR(arg,"argumento var de '%s' requiere almacenamiento escribible",n->text);
                if(t->kind!=TY_ERROR && p->type->kind!=TY_ERROR && !same_type(p->type,t)) ERROR(arg,"tipo incompatible en argumento var de '%s'",n->text);
            } else if(!compatible(p->type,t)) ERROR(arg,"tipo incompatible en argumento de '%s'",n->text);
            param=param->next;
        }
    }
    if(got!=want) ERROR(n,"'%s' espera %d argumento(s); recibió %d",n->text,want,got);
    return sym->type;
}
static int integer_magnitude(const char *text,unsigned long long *value) {
    errno=0;char *end;*value=strtoull(text,&end,10);
    return !errno && !*end;
}
static Type *check_expr(CompilerContext *ctx,Scope *scope,Symbol *routine,Node *n) {
    if(n->type) return n->type;
    n->scope=scope;Type *t=ctx->primitive[TY_ERROR];
    switch(n->kind) {
    case N_INT: {
        unsigned long long value;
        if(!integer_magnitude(n->text,&value) || value>(unsigned long long)INT_MAX)
            ERROR(n,"literal integer fuera de rango: %s",n->text);
        else t=ctx->primitive[TY_INT];
        break;
    }
    case N_REAL:t=ctx->primitive[TY_REAL];break;
    case N_BOOL:t=ctx->primitive[TY_BOOL];break;
    case N_STRING: {
        size_t len;decode_string(ctx,n->text,&len);
        if(len>255) ERROR(n,"cadena excede 255 bytes");
        t=ctx->primitive[len==1?TY_CHAR:TY_STRING];break;
    }
    case N_ASCII: {
        long value;
        if(!ordinal_value(ctx,n,&value) || value<0 || value>255) ERROR(n,"código ASCII fuera de 0..255");
        t=ctx->primitive[TY_CHAR];break;
    }
    case N_NAME: {
        Symbol *sym=lookup(ctx,scope,n->text,0);n->symbol=sym;
        if(!sym) ERROR(n,"'%s' no está declarado",n->text);
        else if(sym->kind==S_VAR || sym->kind==S_PARAM || sym->kind==S_CONST) {
            t=sym->type;n->writable=sym->kind!=S_CONST && sym->mode!=2;
        } else if(sym->kind==S_FUNC) {
            if(sym==routine) { t=sym->type;n->writable=1; }
            else { Node *args=list(NULL);n->a=args;t=check_call(ctx,scope,routine,n); }
        } else ERROR(n,"'%s' no es un valor",n->text);
        break;
    }
    case N_CALL:t=check_call(ctx,scope,routine,n);break;
    case N_INDEX: {
        Type *base=check_expr(ctx,scope,routine,n->a),*index=check_expr(ctx,scope,routine,n->b);
        require(ctx,n->b,index,TY_INT,"índice");
        if(base->kind!=TY_ARRAY && base->kind!=TY_STRING) { if(base->kind!=TY_ERROR) ERROR(n,"se requiere arreglo o string"); }
        else {
            t=base->kind==TY_STRING?ctx->primitive[TY_CHAR]:base->element;
            n->writable=n->a->writable;long value;
            if(ordinal_value(ctx,n->b,&value) && (value<(base->kind==TY_STRING?1:base->low) || value>(base->kind==TY_STRING?255:base->high))) ERROR(n->b,"índice literal fuera de rango");
        }break;
    }
    case N_UNARY: {
        unsigned long long magnitude;
        if(!strcmp(n->text,"-") && n->a->kind==N_INT &&
           integer_magnitude(n->a->text,&magnitude) && magnitude==(unsigned long long)INT_MAX+1) {
            n->minimum_integer=1;n->a->type=ctx->primitive[TY_INT];t=ctx->primitive[TY_INT];break;
        }
        Type *arg=check_expr(ctx,scope,routine,n->a);
        if(!strcmp(n->text,"not")) { require(ctx,n,arg,TY_BOOL,"not");t=ctx->primitive[TY_BOOL]; }
        else { if(!numeric(arg) && arg->kind!=TY_ERROR) ERROR(n,"signo unario requiere número");t=arg; }
        break;
    }
    case N_BINARY: {
        Type *a=check_expr(ctx,scope,routine,n->a),*b=check_expr(ctx,scope,routine,n->b);
        const char *op=n->text;
        if(a->kind==TY_ERROR || b->kind==TY_ERROR) break;
        if(!strcmp(op,"and") || !strcmp(op,"or")) {
            require(ctx,n->a,a,TY_BOOL,op);require(ctx,n->b,b,TY_BOOL,op);t=ctx->primitive[TY_BOOL];
        } else if(strchr("=<>!",op[0])) {
            if(!((numeric(a)&&numeric(b)) || (same_type(a,b) && (ordinal_type(a)||a->kind==TY_STRING)) ||
                 (a->kind==TY_CHAR && b->kind==TY_STRING) || (a->kind==TY_STRING && b->kind==TY_CHAR))) ERROR(n,"operandos incompatibles en relación");
            t=ctx->primitive[TY_BOOL];
        } else {
            if(!numeric(a) || !numeric(b)) ERROR(n,"aritmética requiere operandos numéricos");
            if(!strcmp(op,"div") || !strcmp(op,"mod")) {
                require(ctx,n->a,a,TY_INT,op);require(ctx,n->b,b,TY_INT,op);t=ctx->primitive[TY_INT];
            } else t=ctx->primitive[!strcmp(op,"/") || a->kind==TY_REAL || b->kind==TY_REAL?TY_REAL:TY_INT];
        }
        break;
    }
    default:break;
    }
    n->type=t;return t;
}
static void statements(CompilerContext *ctx,Scope *scope,Symbol *routine,Node *items,int loops) {
    EACH(n,items) check_statement(ctx,scope,routine,n,loops);
}
static void check_statement(CompilerContext *ctx,Scope *scope,Symbol *routine,Node *n,int loops) {
    n->scope=scope;
    switch(n->kind) {
    case N_BLOCK:check_block(ctx,scope,routine,n,0,loops);break;
    case N_ASSIGN: {
        Type *a=check_expr(ctx,scope,routine,n->a),*b=check_expr(ctx,scope,routine,n->b);
        if(!n->a->writable && a->kind!=TY_ERROR) ERROR(n->a,"destino '%s' no es escribible",n->a->text);
        if(!compatible(a,b)) ERROR(n->a,"asignación incompatible a '%s'",n->a->text);
        Node *base=n->a->kind==N_INDEX?n->a->a:n->a;
        if(base->symbol && base->symbol->kind!=S_CONST) base->symbol->value=expression_text(ctx,n->b);
        break;
    }
    case N_CALL:
        if(!strcmp(key(ctx,n->text),"break") || !strcmp(key(ctx,n->text),"continue")) {
            if(n->a->a) { ERROR(n,"break/continue son sentencias sin argumentos");break; }
            n->kind=equal_name(n->text,"break")?N_BREAK:N_CONTINUE;
            if(!loops) ERROR(n,"'%s' fuera de un ciclo",n->text);
        } else check_expr(ctx,scope,routine,n);
        break;
    case N_IO: {
        int reading=!strncmp(n->text,"read",4);
        EACH(arg,n->a) {
            Type *t=check_expr(ctx,scope,routine,arg);
            if(reading) {
                if(!arg->writable && t->kind!=TY_ERROR) ERROR(arg,"entrada requiere almacenamiento escribible");
                if(t->kind!=TY_ERROR && t->kind!=TY_INT && t->kind!=TY_REAL && t->kind!=TY_CHAR && t->kind!=TY_STRING) ERROR(arg,"no se puede leer tipo %s",t->display);
            } else if(t->kind!=TY_ERROR && (t->kind==TY_VOID || t->kind==TY_ARRAY || t->kind==TY_RECORD)) ERROR(arg,"no se puede escribir tipo %s",t->display);
        }break;
    }
    case N_IF:
        require(ctx,n->a,check_expr(ctx,scope,routine,n->a),TY_BOOL,"if");
        check_statement(ctx,scope,routine,n->b,loops);
        if(n->c) check_statement(ctx,scope,routine,n->c,loops);
        break;
    case N_WHILE:
        n->id=++ctx->next_label;require(ctx,n->a,check_expr(ctx,scope,routine,n->a),TY_BOOL,"while");
        check_statement(ctx,scope,routine,n->b,loops+1);break;
    case N_REPEAT:
        n->id=++ctx->next_label;statements(ctx,scope,routine,n->a,loops+1);
        require(ctx,n->b,check_expr(ctx,scope,routine,n->b),TY_BOOL,"until");break;
    case N_FOR:
        n->id=++ctx->next_label;
        require(ctx,n->a,check_expr(ctx,scope,routine,n->a),TY_INT,"control for");
        if(!n->a->writable) ERROR(n->a,"control for requiere almacenamiento escribible");
        require(ctx,n->b,check_expr(ctx,scope,routine,n->b),TY_INT,"inicio for");
        require(ctx,n->c,check_expr(ctx,scope,routine,n->c),TY_INT,"límite for");
        if(n->a->symbol) n->a->symbol->value=expression_text(ctx,n->b);
        check_statement(ctx,scope,routine,n->d,loops+1);break;
    case N_CASE: {
        Type *selector=check_expr(ctx,scope,routine,n->a);
        if(!ordinal_type(selector) && selector->kind!=TY_ERROR) ERROR(n->a,"selector case requiere integer/char/boolean");
        EACH(arm,n->b) {
            EACH(label,arm->a) {
                Type *t=check_expr(ctx,scope,routine,label);long value;
                if(!same_type(selector,t) && selector->kind!=TY_ERROR && t->kind!=TY_ERROR) ERROR(label,"etiqueta case incompatible");
                if(!ordinal_type(t) || !ordinal_value(ctx,label,&value)) { ERROR(label,"etiqueta case requiere constante ordinal");continue; }
                EACH(prior_arm,n->b) {
                    EACH(prior,prior_arm->a) {
                        if(prior==label) goto checked_label;
                        long previous;
                        if(ordinal_value(ctx,prior,&previous) && value==previous) ERROR(label,"etiqueta case duplicada");
                    }
                }
checked_label:;
            }
            check_statement(ctx,scope,routine,arm->b,loops);
        }
        statements(ctx,scope,routine,n->c,loops);break;
    }
    default:break;
    }
}
static void check_block(CompilerContext *ctx,Scope *parent,Symbol *routine,Node *block,int reuse,int loops) {
    Scope *scope=reuse?parent:new_scope(ctx,parent,parent->name,routine);block->scope=scope;
    EACH(n,block->a) {
        n->scope=scope;
        if(n->kind==N_CONST) {
            Type *t=check_expr(ctx,scope,routine,n->a);
            Symbol *s=declare(ctx,scope,n,S_CONST,t,t->display);s->value=expression_text(ctx,n->a);
        } else if(n->kind==N_TYPE) {
            Type *t=resolve_type(ctx,scope,n->a);
            declare(ctx,scope,n,S_TYPE,t,expression_text(ctx,n->a));
        } else if(n->kind==N_VAR) {
            Type *t=resolve_type(ctx,scope,n->b);
            EACH(id,n->a) declare(ctx,scope,id,S_VAR,t,expression_text(ctx,n->b));
        } else if(n->kind==N_ROUTINE) {
            Type *result=n->b?resolve_type(ctx,scope,n->b):ctx->primitive[TY_VOID];
            Symbol *sym=declare(ctx,scope,n,n->b?S_FUNC:S_PROC,result,n->b?format_text(ctx,"function: %s",expression_text(ctx,n->b)):"procedure");
            Scope *body=new_scope(ctx,scope,format_text(ctx,"%s.%s",scope->name,n->text),sym);
            sym->body=body;sym->params=list(NULL);body->storage=n->b!=NULL;
            EACH(group,n->a) {
                Type *type=resolve_type(ctx,scope,group->b);
                EACH(id,group->a) {
                    Symbol *p=declare(ctx,body,id,S_PARAM,type,format_text(ctx,"%s%s",group->text[0]?format_text(ctx,"%s ",group->text):"",expression_text(ctx,group->b)));
                    p->mode=!strcmp(group->text,"var")?1:!strcmp(group->text,"const")?2:0;
                    Node *ref=node(N_NAME,id->text,id->line,id->col,0,0,0,0);ref->symbol=p;
                    append(sym->params,ref);
                }
            }
            check_block(ctx,body,sym,n->c,1,0);
        }
    }
    statements(ctx,scope,routine,block->b,loops);
}
int compiler_check(CompilerContext *ctx) {
    size_t before=ctx->error_count;
    for(int i=0;i<=TY_STRING;++i) { ctx->primitive[i]=new_type(ctx,(TypeKind)i);ctx->primitive[i]->display=(char *)primitive_names[i]; }
    Scope *root=new_scope(ctx,NULL,ctx->program->text,NULL);root->storage=1;
    declare(ctx,root,ctx->program,S_PROGRAM,ctx->primitive[TY_VOID],"program");
    ctx->program->scope=root;check_block(ctx,root,NULL,ctx->program->a,1,0);
    return ctx->error_count!=before;
}
