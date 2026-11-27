/* Traducido de Pascal: program Programa_Pascal */
#include <stdio.h>
#include <string.h>
#include <stdbool.h>

int a, b, c;
float resultado;
int numero;
char letra;
int edad;
float promedio;
char inicial;
bool activo;
char nombre[256];
int numeros[5];
float notas[3];
char letras[4];
int matriz[2][3];
int i;
int contador;
int mayor, menor;
bool resultadoBool;
int valor;

int main(void) {
    a = 10;
    b = 5;
    c = 2;
    resultado = a + b * c - ((float)a / b);
    printf("Resultado: %.2f\n", resultado);
    numero = 3;
    switch (numero) {
        case 1:
            letra = 'A';
            break;
        case 2:
            letra = 'B';
            break;
        case 3:
            letra = 'C';
            break;
        case 4:
            letra = 'D';
            break;
        default:
            letra = '?';
            break;
    }
    printf("Numero: %d  Letra: %c\n", numero, letra);
    printf("Nombre: ");
    scanf(" %255[^\n]", nombre);
    printf("Nombre: %s\n", nombre);
    printf("numeros[%d] = %d\n", i, numeros[i - 1]);
    printf("Numeros ingresados:\n");
    for (contador = 1; contador <= 10; contador++) {
        printf("Contador: %d\n", contador);
    }
    a = 8;
    b = 3;
    c = 5;
    if ((a == 0) && (b == 0) && (c == 0)) {
        printf("Los tres numeros son 0\n");
    } else {
        if (a >= b) {
            if (a >= c) {
                mayor = a;
            } else {
                mayor = c;
            }
        } else {
            if (b >= c) {
                mayor = b;
            } else {
                mayor = c;
            }
        }
        if (a <= b) {
            if (a <= c) {
                menor = a;
            } else {
                menor = c;
            }
        } else {
            if (b <= c) {
                menor = b;
            } else {
                menor = c;
            }
        }
        printf("Mayor: %d\n", mayor);
        printf("Menor: %d\n", menor);
    }
    numero = 7;
    if (numero > 5) {
        resultadoBool = true;
    } else {
        resultadoBool = false;
    }
    if (resultadoBool) {
        printf("Verdadero\n");
    } else {
        printf("Falso\n");
    }
    valor = 1;
    if (valor == 1) {
        printf("El valor es 1\n");
    }
    if (valor == 0) {
        printf("El valor es 0\n");
    }
    contador = 0;
    do {
        contador = contador + 1;
        if (contador == 4) {
            continue;
        }
        printf("Contador: %d\n", contador);
    } while (!(contador >= 10));
    contador = 1;
    while (contador <= 10) {
        if (contador == 9) {
            break;
        }
        printf("Contador: %d\n", contador);
        contador = contador + 1;
    }
    printf("Fin del ciclo\n");
    return 0;
}
