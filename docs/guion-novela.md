# Guion de prueba: "El faro de Punta Gris"

Una historia corta para leer en voz alta en un Meet de prueba con Cicada.

**Cómo leerlo**

- Cada fragmento es **una pulsación**: mantén **Ctrl derecha**, lee el fragmento y suelta.
- Espera a que se oiga la voz en inglés antes de pasar al siguiente.
- Los fragmentos normales duran menos de 15 segundos. El fragmento 7 es largo a propósito (unos 30 segundos) para comprobar el límite de 20 s de la voz.
- Lee a ritmo normal, como si contaras la historia a alguien.

Anota al lado de cada fragmento: ✅ se oyó bien · ⚠️ se oyó con errores · ❌ error o silencio.

---

## Capítulo 1: La llegada

**1.** Marina llegó al pueblo de Punta Gris un martes de lluvia, con una maleta vieja y una carta que no había abierto en diez años.

**2.** El faro estaba en lo alto del acantilado. Nadie lo encendía desde que su abuelo desapareció en el mar.

**3.** En la posada la recibió Tomás, un hombre mayor de barba blanca, que la miró como si ya la conociera.

**4.** —Tu abuelo dejó algo para ti —le dijo—. Pero me pidió que solo te lo diera si subías al faro antes del invierno.

## Capítulo 2: La subida

**5.** Esa misma noche, Marina tomó una linterna y empezó a subir los ciento veinte escalones de piedra.

**6.** A mitad del camino escuchó una campana. Era imposible: la campana del faro llevaba años sin badajo.

**7.** *(Fragmento largo: unos 30 segundos, de una sola vez)*
Cuando por fin llegó a la cima, el viento soplaba tan fuerte que tuvo que agarrarse a la barandilla oxidada con las dos manos. Dentro de la sala de la lámpara todo estaba cubierto de polvo, excepto una mesa de madera en el centro, limpia, como si alguien la hubiera ordenado esa misma tarde. Sobre la mesa había un cuaderno de tapas azules, un reloj de bolsillo detenido a las tres y cuarto, y una llave pequeña de bronce que brillaba con la luz de la linterna.

## Capítulo 3: El cuaderno

**8.** Marina abrió el cuaderno. La primera página tenía la letra de su abuelo y una sola frase: "La luz no se apaga, solo espera".

**9.** Las páginas siguientes eran cuentas del puerto: barcos, pesca y ventas del tercer trimestre de un año que no aparecía escrito.

**10.** En la última página había un mapa dibujado a lápiz, con una cruz roja en una cueva al norte de la playa.

## Capítulo 4: La llave

**11.** Marina bajó del faro al amanecer. Tomás la esperaba en la puerta de la posada con dos tazas de café.

**12.** —¿Encontraste la llave? —preguntó él. Ella asintió y se la mostró en la palma de la mano.

**13.** —Entonces ya sabes adónde tienes que ir. Pero no vayas sola. La marea sube muy rápido en esa cueva.

**14.** Esa tarde, por primera vez en diez años, alguien encendió la luz del faro de Punta Gris.

*Fin.*

---

## Al terminar

1. Termina la reunión en Cicada y espera el acta. Debería resumir la historia: Marina, el faro, el cuaderno, la llave y la cueva.
2. Apunta cuánto tardó en llegar el acta.
3. Si algún fragmento falló, sobre todo el 7, copia las últimas líneas del log:

```powershell
Get-Content "$env:TEMP\cicada-dev-debug.log" -Tail 40
```

**Qué se espera:**
- Los fragmentos 1-6 y 8-14 deberían traducirse y oírse sin errores.
- El fragmento 7 probablemente dé error por el límite de 20 s de Cicada. Es el fallo que vamos a corregir en el fork.
- "Tercer trimestre" (fragmento 9) está en el glosario y debería salir como "third quarter".
