# Avance 3 · Sistema de alarma de detección de gas e incendios domésticos mediante IoT

En el Avance 3 conectamos nuestra estación de Wokwi con el receptor en Python y el dashboard. El ESP32 toma la temperatura y la humedad del DHT22. Para simular el gas usamos un potenciómetro. Cada cinco segundos, el ESP32 manda las lecturas y el nivel de riesgo a HiveMQ por MQTT.

El receptor revisa los datos antes de guardarlos en CSV. También registra si la estación está `ONLINE`, si pasan 15 segundos sin lecturas válidas (`SIN_DATOS`) o si el broker informa que se desconectó (`OFFLINE`). En el dashboard podemos seguir las lecturas en vivo o abrir los CSV de una prueba anterior.

## Lo nuevo del Avance 3

Agregamos el botón azul **Silenciar alarma** para poder pausar el sonido mientras revisamos una alerta. Si la estación está en `PELIGRO`, una pulsación silencia el buzzer por 15 segundos. Durante la pausa, el LED rojo queda fijo y las lecturas siguen llegando. Si el peligro continúa, el buzzer vuelve a sonar. El botón se puede usar una vez por cada episodio de peligro.

## Iniciar el proyecto con doble clic (Windows)

1. Abre **Iniciar-Proyecto.cmd** desde la carpeta principal. Necesitas tener Python instalado.
2. La primera vez, pega el valor completo de `PREFIJO` de tu `main.py` de Wokwi. El inicio guarda ese valor y prepara las dependencias. Si cambias de grupo, actualiza `Avance3_IoT_Silencio/prefijo-local.txt`.
3. El inicio abre Wokwi y el dashboard, que intenta conectarse con el prefijo guardado. En Wokwi, pulsa **Start the simulation**. Deja abierta la ventana del receptor mientras usas el proyecto. Pulsa **Ctrl+C** en esa ventana para detener el receptor y el dashboard.

Los pasos manuales de abajo también sirven para ejecutar cada parte por separado.

## Enviar las lecturas al profesor

El nodo usa el usuario `g2` y el puerto 1883. Al iniciarlo, escribe la IP actual del broker del profesor y su contraseña cuando la terminal las pida. También puedes indicar la dirección en la variable de entorno `MQTT_BROKER`.

1. Inicia el receptor con **Iniciar-Proyecto.cmd** y pulsa Start en Wokwi. Comprueba que el receptor muestra [RX].
2. Abre otra terminal de PowerShell en la carpeta principal del proyecto y ejecuta el comando siguiente.
3. Comprueba la línea `[CONFIG] Telemetría`. El profesor debe suscribirse exactamente a ese tema en el mismo broker. El valor predeterminado de la copia del equipo es `utp/ds8/g2/telemetria`. Para usar `g2/telemetria`, ejecuta `$env:MQTT_TEMA_TELEMETRIA = "g2/telemetria"` en esa terminal antes de iniciar el nodo.
4. Mueve el potenciómetro y comprueba el cambio de gas en los mensajes [TELEMETRÍA CONFIRMADA] y en el cliente del profesor.
5. Pulsa Ctrl+C en la terminal del nodo para detener el envío y publicar OFFLINE.

```powershell
.\Avance3_IoT_Silencio\.venv\Scripts\python.exe .\Avance3_IoT_Silencio\backend\nodo_local.py
```

El nodo toma la última lectura válida de `Avance3_IoT_Silencio/registros/historial_lecturas*.csv` y la publica cada dos segundos. Wokwi publica normalmente cada cinco segundos, así que una lectura puede repetirse en varios envíos. Conserva fecha_recepcion y omite muestras de más de 15 segundos. Si aparece [SIN DATOS RECIENTES], revisa que Wokwi y el receptor sigan funcionando. REGISTROS permite indicar otra carpeta si el receptor usa una salida personalizada.

El JSON conserva los campos del backend e incluye nodo, gas, temperatura, humedad, estado_actuador, actuador y nivel. Gas corresponde a gas_adc y conserva las unidades ADC. Actuador representa alarma_activa. Durante el silencio del buzzer, la alarma sigue activa y buzzer_silenciado informa la pausa. ONLINE en `utp/ds8/g2/estado` describe la conexión del nodo Python.

El profesor puede publicar `{"umbral_gas":2200}` en `utp/ds8/g2/ordenes`. La función on_message valida el mensaje y el bucle principal usa enviar.py para transmitir la orden a Wokwi. El prefijo de Wokwi se toma de prefijo-local.txt. Comprueba [ORDEN APLICADA] en la simulación. También admite `{"accion":"publicar","valor":false}` y el valor true para reanudar la publicación.


## Poner en marcha el circuito en Wokwi

1. Abre nuestro proyecto en Wokwi. Para hacer una prueba aparte, puedes usar **Save a copy**. [Proyecto del equipo](https://wokwi.com/projects/480352064884833281)
2. Para cargar la versión del repositorio, copia `main.py`, `diagram.json` y `mqtt_simple.py` desde `Avance3_IoT_Silencio/dispositivo` a las pestañas del mismo nombre en Wokwi. Si falta `mqtt_simple.py`, crea la pestaña con **New file…**.
3. Revisa `PREFIJO` en `main.py`. Si dice `grupo-demo`, cámbialo por el identificador del grupo. Usa el mismo prefijo en Wokwi, el receptor, el emisor de órdenes y el dashboard.
4. Pulsa **Start the simulation**. Cuando la consola muestre `[MQTT] online`, el ESP32 ya estará conectado al broker.

## Ejecutar el receptor en Visual Studio 2026 o Visual Studio Code

Abre la carpeta principal del repositorio y ejecuta estos comandos en la terminal de PowerShell. En el ejemplo usamos `g01`. Sustitúyelo por el identificador que pusiste en Wokwi. Solo hace falta crear el entorno e instalar las dependencias la primera vez.

```powershell
Set-Location .\Avance3_IoT_Silencio
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$prefijo = "utp/ds8/g01/monitoreo-incendios-a3"
.\.venv\Scripts\python.exe .\backend\receptor.py --prefijo $prefijo
```

Cuando empiecen a llegar mensajes, verás líneas `[RX]`. Con `alarma=True` la estación está en `PELIGRO`. Si además aparece `buzzer_silenciado=True`, el sonido está en pausa.

Las lecturas quedan en `registros/historial_lecturas.csv` y los cambios de comunicación en `registros/eventos_comunicacion.csv`. Si ya existe un historial con el formato anterior, el receptor escribe las nuevas lecturas en `registros/historial_lecturas_con_silencio.csv`.

## Abrir el dashboard

Después de preparar el entorno de Python, abre otra terminal de PowerShell en la carpeta principal del repositorio y ejecuta lo siguiente.

```powershell
Set-Location .\Avance3_IoT_Silencio
.\.venv\Scripts\python.exe -m http.server 8000 --bind 127.0.0.1 --directory ..\dist
```

En **Cambiar fuente → MQTT en vivo**, escribe el mismo prefijo que usaste en Wokwi y en el receptor. También puedes importar los CSV o abrir las lecturas de la prueba incluida. [Abrir el dashboard local](http://127.0.0.1:8000/)

## Probar una orden

Deja Wokwi y el receptor en marcha. En otra terminal de PowerShell, desde la carpeta principal, envía una orden para cambiar el umbral de gas a 2200 ADC. Usa el mismo prefijo que configuraste en Wokwi.

```powershell
Set-Location .\Avance3_IoT_Silencio
$prefijo = "utp/ds8/g01/monitoreo-incendios-a3"
'{"accion":"umbral_gas","valor":2200}' | .\.venv\Scripts\python.exe .\backend\enviar.py orden - --prefijo $prefijo
```

`[ENVIADO]` aparece cuando HiveMQ confirma que recibió el mensaje. En Wokwi, `[ORDEN APLICADA]` confirma que el ESP32 cambió el umbral. También puedes comprobar el valor de 2200 en la siguiente lectura del receptor.

## Probar el botón de silencio

Si cambiaste el umbral en la prueba anterior, reinicia la simulación para volver al valor inicial de 2800 ADC. Deja el DHT22 en 27 °C.

1. Sube el potenciómetro a 800. La estación pasa a `PELIGRO`, el LED rojo parpadea y se escucha el buzzer.
2. Mantén pulsado **Silenciar alarma** alrededor de 0,2 segundos. También puedes usar la tecla **S** con el circuito enfocado. El buzzer se apaga y el LED rojo queda fijo. En el receptor debe aparecer `buzzer_silenciado=True` en la siguiente lectura.
3. Deja el potenciómetro en 800 y pulsa otra vez antes de que terminen los 15 segundos. Comprueba que el buzzer vuelva a sonar al terminar la pausa original.
4. Baja el potenciómetro a 200 y espera a que aparezca `NORMAL`. Súbelo otra vez a 800. Ahora puedes volver a usar el botón porque empezó otro episodio de peligro.
5. En ese nuevo episodio, pulsa el botón y baja el potenciómetro a 200 antes de que termine la pausa. La estación vuelve a `NORMAL` y el buzzer queda apagado.

## Cómo funciona el botón en el código

Conectamos el pulsador entre GPIO23 y GND. Con `Pin.PULL_UP`, el ESP32 lee `1` cuando el botón está suelto y `0` cuando lo presionamos. Esperamos que el valor se mantenga estable durante 30 ms para evitar que el rebote del contacto registre una pulsación varias veces.

Para contar los 15 segundos usamos `ticks_add` y `ticks_diff`. Revisamos el tiempo en cada vuelta del programa, así el ESP32 puede seguir leyendo los sensores y enviando datos durante la pausa. [Referencia del pulsador en Wokwi](https://docs.wokwi.com/parts/wokwi-pushbutton)

## Pruebas del avance

Probamos la lectura normal, una orden válida y una inválida, el rechazo de datos incorrectos y la recuperación después de un corte de Wi-Fi. También comprobamos qué pasa al reiniciar, al dejar de publicar con la estación conectada y al detener la simulación.


## Laboratorio de persistencia con SQLite

El receptor principal guarda las lecturas de Wokwi en CSV. En la carpeta [laboratorio_persistencia_api](laboratorio_persistencia_api/) está la práctica independiente de SQLite. Su API y su ingestor MQTT guardan lecturas en la tabla `registros` y el ingestor guarda los cambios de estado y rechazos en `eventos`.

1. Desde Windows, abre `laboratorio_persistencia_api/Iniciar-Laboratorio.cmd`. Se preparan las dependencias y se abre el panel local en el puerto 5000. La API crea `proyecto.db` en la carpeta del laboratorio al consultar o guardar datos.
2. Con el panel abierto, ejecuta estos comandos en PowerShell desde la raíz del repositorio. El cliente envía una lectura de prueba a la API y el último comando consulta los datos guardados.

```powershell
Set-Location .\laboratorio_persistencia_api
..\.venv\Scripts\python.exe cliente.py --cantidad 1
..\.venv\Scripts\python.exe consultas.py ultimos -n 1
..\.venv\Scripts\python.exe pruebas_locales.py
```

El ingestor del laboratorio usa el tema `utp/ds8/<grupo>/monitoreo-incendios-a3/telemetria`. Su formato representa la alarma y el silencio del buzzer con los enteros `0` y `1`. Puedes ver los campos y restricciones en el [esquema SQL](laboratorio_persistencia_api/evidencias/esquema.sql).
