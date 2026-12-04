#include "compiler.h"
#include <stdlib.h>
#include <errno.h>
#include <stdint.h>

static FILE *generated;
static int finish(int status) {
    if(yyin) { if(fclose(yyin)) status=2; yyin=NULL; }
    if(generated) { if(fclose(generated)) status=2;generated=NULL; }
    yylex_destroy();compiler_destroy(compiler);compiler=NULL;return status;
}
int main(int argc,char **argv) {
    if(argc!=2) { fputs("Usage: compilador <UTF-8 Pascal file>\n",stderr);return 2; }
    compiler=compiler_create();
    if(!compiler) { fputs("Cannot allocate compiler context\n",stderr);return 2; }
    if(setjmp(compiler->failure)) return finish(2);
    yyin=fopen(argv[1],"rb");
    if(!yyin) { fprintf(stderr,"Cannot open input: %s\n",argv[1]);return finish(2); }
    if(fseek(yyin,0,SEEK_END)) infrastructure_failure(compiler,"cannot seek input");
    long size=ftell(yyin);
    if(size<0 || (uintmax_t)size>=SIZE_MAX) infrastructure_failure(compiler,"invalid input size");
    rewind(yyin);compiler->input_size=(size_t)size;compiler->input=malloc((size_t)size+1);
    if(!compiler->input) infrastructure_failure(compiler,"out of memory reading input");
    if(fread(compiler->input,1,(size_t)size,yyin)!=(size_t)size || ferror(yyin)) infrastructure_failure(compiler,"cannot read input");
    compiler->input[size]=0;rewind(yyin);
    if(remove("programa.c") && errno!=ENOENT) infrastructure_failure(compiler,"cannot remove stale generated C");
    int parsed=yyparse();
    if(parsed==2) return finish(2);
    while(yylex()!=0) { }
    if(ferror(yyin)) infrastructure_failure(compiler,"cannot read source tokens");
    int accepted=parsed==0;
    if(accepted) compiler_check(compiler);
    int success=accepted && compiler->error_count==0;
    if(success) {
        generated=fopen("programa.c","wb");
        if(!generated) infrastructure_failure(compiler,"cannot open generated C");
        if(compiler_emit(compiler,generated)) infrastructure_failure(compiler,"cannot write generated C");
        int closed=fclose(generated);generated=NULL;
        if(closed) infrastructure_failure(compiler,"cannot close generated C");
    }
    if(compiler_write_reports(compiler,".",accepted)) return finish(2);
    return finish(success?0:1);
}
