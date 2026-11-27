/* Traducido de Pascal: program Arreglos */
#include <stdio.h>
#include <string.h>
#include <stdbool.h>

int numeros[10];
int i;

int main(void) {
    for (i = 1; i <= 10; i++) {
        numeros[i - 1] = i * 2;
    }
    printf("%d\n", numeros[0]);
    printf("%d\n", numeros[4]);
    return 0;
}
