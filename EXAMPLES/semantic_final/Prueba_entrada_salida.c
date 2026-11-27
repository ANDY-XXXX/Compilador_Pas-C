/* Traducido de Pascal: program EntradaSalida */
#include <stdio.h>
#include <string.h>
#include <stdbool.h>

char nombre[256];
int edad;

int main(void) {
    printf("Escribe tu nombre: ");
    scanf(" %255[^\n]", nombre);
    printf("Escribe tu edad: ");
    scanf("%d", &edad);
    printf("Hola\n");
    printf("%s\n", nombre);
    printf("%d\n", edad);
    return 0;
}
