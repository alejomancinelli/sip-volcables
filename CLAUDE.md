# CLAUDE.md

Plantilla de proyectos de visión artificial industrial: captura de una o varias
cámaras GigE, inferencia, publicación del resultado a PLC y a dashboards. Cada
instalación es un fork de este repo; lo que cambia entre forks son los valores de
`config.yaml`, el mapa de registros Modbus y el modelo de inferencia, no la
plomería.

**Este archivo es el mapa, no la documentación.** El contrato de cada módulo está
en su propio docstring, que es la fuente de verdad y se lee antes de tocarlo. Las
convenciones de nombres, comentarios y límites entre módulos están en las skills
de `.claude/skills/` (`nomenclatura`, `comentarios`, `modularidad`) y no se
repiten acá. El orden de trabajo para arrancar un fork y la tabla archivo por
archivo de qué se toca están en `README.md`.

## Cómo se corre

El intérprete del proyecto es el del venv, **no** el `python` del PATH. Lint y tests salen
de un solo punto de entrada, el mismo que corren los hooks de git:

    .venv\Scripts\python.exe ci/check.py           # lint + suite, en paralelo (~15 s)
    .venv/bin/python ci/check.py lint              # Ruff + índice de tests al día
    .venv/bin/python ci/check.py test -- <args>    # pytest con lo que va después de --

Python 3.10 de 64 bits, fijado por el wheel cp310 de stapipy. La suite completa
corre sin hardware, sin GUI y sin red: todo lo externo se reemplaza por dobles
dentro del propio archivo de test. Cómo se escribe un test y qué se hace cuando uno falla
está en la skill `pruebas`; qué prueba cada archivo, en `docs/tests.md`.

Lo que sí necesita hardware —o una pantalla, como la prueba de la interfaz— vive en
`manual_test/<tema>/`, cada uno con su `config.yaml` al lado. La instalación de los
SDK de cámara está en `setup/cameras/{windows,linux}/`; la de la Jetson, en
`setup/jetson/`, y el venv lo arma y lo verifica `setup/venv-setup/`.

## Mapa

    main.py                   nivel 5 — el cableado: instancia todo y conecta las señales

    system/                   la app: subsistemas propios, con Qt y con I/O
      config_manager.py       nivel 0 — singleton thread-safe sobre config.yaml
      env.py                  nivel 0 — carga el .env del equipo en el entorno
      logger.py               nivel 0 — logger único; nadie crea otro
      paths.py                nivel 0 — rutas del proyecto sin depender del CWD
      version.py              nivel 0 — la versión del programa; va en código, no en config
      system_monitor.py       métricas de hardware: CPU, RAM, disco, red, GPU
      gpio_control.py         entradas y salidas digitales sobre libgpiod; sin ella, simulado
      frame_signals.py        nivel 1 — la foto de la planta (GPIO y PLC) y sus flancos
      camera/
        capture_thread.py     un hilo por cámara; entrega frames y telemetría por señales
        capture_scheduler.py  el ciclo de N frames por medición; con `frames_per_cycle: 1`,
                              un pass-through
        lens_health.py        nivel 1 — ¿el vidrio está sucio? nitidez sobre el ROI
      formats/                módulos puros: cada uno arma un bitfield y nadie más corre bits
        camera_health.py      estado de una cámara: adquisición excluyente + lente sucio
        catalog.py            las palabras por nombre, para decodificarlas bit por bit
        com_status.py         un bit por canal de salida que está andando
        gpio_status.py        las dos palabras de GPIO: entradas leídas y salidas comandadas
        pipeline_status.py    una palabra por pipeline: ¿sus números son una medición?
        system_status.py      ¿se puede confiar en las mediciones de proceso?
      image_collector/
        collector.py          dataset en disco, por intervalo o a pedido
        conditions.py         módulo puro: predicados sobre el dict de inferencia
      inference/
        models/               una implementación por framework, detrás del mismo contrato
          abstract_model.py   el contrato del modelo: ciclo de vida y coordenadas propias
          encrypted_weights.py nivel 1 — dueño del formato de los pesos cifrados
          model_key.py        de dónde sale la clave con la que se abren esos pesos
          model_factory.py    único archivo que conoce las clases concretas
          mock_model.py       detecciones sintéticas, sin framework
          yolo_model.py       YOLO de ultralytics en TensorRT: yolo_det, yolo_seg, yolo_cls
          tensorrt_runtime.py un .engine abierto desde bytes; lo único que toca la GPU
          null_model.py       lo que devuelve la fábrica ante una config inválida
        abstract_pipeline.py  maquinaria de las etapas: las crea, las carga y las cronometra
        pipeline.py           los pipelines concretos; es lo que cambia en cada instalación
        pipeline_factory.py   único archivo que conoce esas clases; `type` elige una por slot
        null_pipeline.py      lo que devuelve la fábrica ante un `type` no registrado
        result.py             nivel 1 — Detection e InferenceResult, el dato que cruza
        overlay.py            nivel 1 — dibujado del resultado; también lo lee la UI
        regions.py            nivel 1 — qué región ve cada pipeline en cada cámara, y qué se le avisa
        composer.py           nivel 1 — un anotado por cámara con los overlays de sus pipelines
        annotations.py        nivel 1 — dibujos propios de la planta; se reescribe en cada fork
        analysis.py           nivel 1 — agregaciones genéricas sobre detecciones
        geometry.py           nivel 1 — una máscara contra una altura y la distancia entre dos
        rolling.py            nivel 1 — media móvil por tiempo, y cuánto de la ventana se midió
        presence.py           nivel 1 — presencia filtrada: confirma por frames, libera por tiempo
        person_safety.py      nivel 1 — personas en la zona: el veredicto filtrado que va al PLC
        stopper_check.py      nivel 1 — la regla de las calzas: la usan analyzer, annotator y pestaña
        metrics.py            nivel 1 — las métricas del proceso; se reescribe en cada fork
        engine.py             un hilo por pipeline; fan-in de las cámaras que tiene asignadas
        preprocessing.py      el preprocessor del motor: lente y ajuste de imagen por cámara
        hooks.py              classifier, analyzer y annotator del fork, leídos de `process:`
        offline.py            los pipelines del config sobre imágenes sueltas, como en vivo
      license/                ata el equipo a la máquina para la que se emitió la licencia
        schema.py             nivel 1 — dueño del formato del .lic: campos, token, firma
        verify.py             nivel 0 — Ed25519 contra la clave pública embebida
        public_key.py         nivel 1 — clave pública por `key_id`; la tabla la genera el
                              build en `_public_key.py`, y la privada NO vive acá
        policy.py             nivel 1 — qué hace el equipo cuando la licencia no vale
        fingerprint.py        nivel 0 — huella por componente; nunca levanta excepción
        clock.py              nivel 0 — último-visto firmado; caza el reloj atrasado
        manager.py            la fachada: lo único que importa main.py
        request.py            arma la solicitud que se manda a firmar
        __main__.py           CLI: status | fingerprint | request | install
      modbus/
        schema.py             nivel 1 — maquinaria del mapa: carga, escalas, quién escribe cada fila
        register_map.yaml     el mapa concreto; es lo que cambia en cada instalación
        registers.py          carga el YAML al importar y expone el SCHEMA validado
        server.py             servidor esclavo TCP + RTU sobre un datastore en RAM; cuenta
                              lo que contesta cada transporte
        plc_variables.py      lo que escribe el PLC: la cola, el drenado y el log de cada cambio
        export_map.py         genera docs/modbus_map.{md,csv} desde el YAML
      telemetry/
        persistence.py        junta puntos en una ventana y los escribe en batch
        backends/
          abstract_backend.py el contrato: ciclo de vida, registro y vocabulario de status
          influxdb_backend.py InfluxDB 2.x
          mqtt_backend.py     paho-mqtt
      video/
        abstract_video_server.py  el contrato: modos, status y gating por cliente
        http_server.py        streams MJPEG: uno crudo y uno anotado por cámara
        rtsp_server.py        los mismos streams por RTSP, con GStreamer

    tools/                    librerías portables; no conocen la app
      camera/
        abstract_driver.py    contrato del driver: always-fresh, rotación, fps medido
        camera_factory.py     único archivo que conoce las clases concretas
        basler_driver.py      pypylon
        st_driver.py          stapipy (Sentech / Omron)
        rtsp_driver.py        cámara IP por RTSP
        video_file_driver.py  video grabado en loop, al ritmo del reloj, como cámara en vivo
        decoder.py            quién decodifica a esos dos: OpenCV por CPU o NVDEC + VIC
        mock_driver.py        frames sintéticos, sin hardware
        null_driver.py        lo que devuelve la fábrica ante una config inválida
        camera_catalog.py     modelos por fabricante, para la UI
      jetson/                 la Jetson leída sin root; fuera de una, todo vacío y sin excepciones
        board.py              módulo, L4T, modo de potencia, relojes fijados y sobrecorriente
        capabilities.py       qué motor anda de verdad: un pipeline corto por motor
        tegrastats.py         carga del VIC, NVENC, NVDEC, NVJPG, DLA y la memoria
      image/                  operaciones sobre un frame; no saben de dónde salió
        enhance.py            gamma para mirar; factor de brillo lineal por cámara para medir
        undistort.py          corrección de lente; va en el preprocessor del motor
      net_interfaces.py       las interfaces de red del equipo: nombre, IPv4 y enlace

    ui/                       nivel 4 — presentación; no la importa nadie de system/ ni tools/
      strings.py              tabla de textos por idioma (es/en/pt); nadie escribe un literal
      theme.py                único dueño de colores, tipografías e íconos: los tokens del QSS y
                              las paletas de lo que se dibuja
      service_status.py       estado de un servicio, una cámara o la licencia -> texto y
                              color de su chip; lo comparten el inicio y el detalle
      navigation.py           las páginas de la barra lateral y qué pestañas muestra cada una
      main_window.py          barra lateral, barra superior, las páginas y la barra de estado
      views/
        home_view.py          la página de inicio: placa del equipo, veredictos, cámaras,
                              tiempos de inferencia, servicios y latido; la que se ve al abrir
        monitor_view.py       área central VACÍA y nada más; la llena el fork
        page_view.py          una página: sus pestañas y, si alguna edita, Guardar/Descartar
        config_tabs.py        crea las pestañas de configuración y las persiste una sola vez
        diagnostics_tabs.py   crea las pestañas de diagnóstico y les reparte lo que llega
        gpio_view.py          entradas y salidas; la página existe sólo con controlador
        config/               una pestaña por sección del config; +1 línea en navigation.py
        diagnostics/          hardware, Modbus, video, licencia y logs
      widgets/                sidebar (la marca y la navegación), page_header (rótulo, título y
                              descripción de una página), save_bar (aparece con cambios sin
                              guardar), form, settings_card (secciones con los campos en columnas),
                              status_chip, log_table, realtime_chart,
                              camera_panel (una cámara), camera_grid (N, con foco),
                              region_canvas (el frame con las regiones de los pipelines),
                              pause_button (congela el video de un diálogo de dibujo),
                              interface_picker (por qué interfaz escucha un servidor),
                              sparkline (la tendencia chica, sin ejes),
                              command_palette (la búsqueda de la barra superior, Ctrl+K),
                              field_search (los campos de una pestaña, y llegar a uno)
      dialogs/                roi_dialog, pipeline_regions_dialog, level_dialog,
                              polygon_dialog (una zona con vértices)
      styles/                 app.qss: una plantilla para los dos temas, con los tokens de theme.py
      fonts/                  Exo, Ubuntu y Ubuntu Mono: viajan con la app, con sus licencias

    test/                     espeja el árbol de arriba; conftest.py en la raíz
    manual_test/              pruebas con hardware o pantalla, con su config.yaml al lado
      ui/                     levanta la app entera con cámaras mock; hace de main.py
      license/                emite la solicitud y simula el binario para probar la licencia
      model_protection/       cifra unos pesos y los abre en memoria; mide el costo
      offline_inference/      corre los pipelines sobre una carpeta de imágenes; salida fechada
      decoder_views/          las vistas del decodificador contra cámaras de verdad, en la Jetson
      modbus_write/           el PLC escribe: el servidor solo, la app entera con una
                              compuerta y una medición a pedido, y un cliente que hace de PLC
    calibration/              herramientas de puesta en marcha que producen valores del config;
                              una carpeta por calibrador, con su README para quien calibra.
                              La jerarquía y las reglas, en `calibration/README.md`
      registry.py             la tabla de calibradores; de ahí salen el subcomando, el build
                              y el lanzador. Vacía en el template
      model_export/           exporta un .pt de ultralytics a .engine, cuadrado o rectangular
      jetson_accelerators/    qué motores tiene la Jetson y cuánto CPU libera cada etapa en ellos
    setup/                    instalación (en inglés, ver skill)
      cameras/                SDK de cámara, por fabricante y sistema
      venv-setup/             el venv, y verify_env.py que lo verifica en este equipo
      device-config/          el config.yaml de un equipo: del config completo, deja las
                              cámaras y pipelines que tiene; se corre una vez, desde el repo.
                              La ventana (`device_config_gui.py`) agrega y borra cámaras,
                              elige los modelos y deja los pipelines para la app; sale a
                              `out/` con el cliente, el equipo y la fecha en el nombre
      jetson/                 lo de sistema de la Jetson; el framework de inferencia y
                              sus versiones fijadas son de cada fork
    packages/                 wheels que no están en PyPI (stapipy)
    build/                    compilar con Nuitka y armar el entregable; ver su README
    ci/                       verificación: check.py (lint + tests) y suite_index.py (docs/tests.md)
    .githooks/                pre-commit corre el lint, pre-push corre todo; activados por clon
    docs/                     documentos con público propio: el mapa Modbus generado,
                              ui.md, influxdb.md (la estructura de las series) y
                              licensing.md (cómo se pide y se renueva una licencia)
                              mqtt.md (la misma estructura, en tópicos y JSON),
                              model_protection.md (cómo se protege y se reemplaza un modelo),
                              offline_testing.md (video grabado e imágenes sueltas),
                              calibration.md (cómo se calibra un equipo en la puesta en
                              marcha, con los calibradores del fork),
                              jetson.md (los aceleradores: qué parámetros los controlan, qué
                              le hacen a la imagen y cómo exportar los engines),
                              image_sizes.md (qué tamaño tiene la imagen en cada paso,
                              del video al modelo, y cómo vuelve el ROI al frame),
                              plc_commands.md (qué escribe el PLC y cómo, para el
                              integrador) y tests.md (el índice de la suite, generado)
    recordings/               videos que el driver `video_file` reproduce; no se versionan
    data/                     logs y dataset en runtime

La dirección de las dependencias y las reglas de límites están en la skill
`modularidad`.

## Contratos que cruzan módulos

Son punteros: el contrato vive en el archivo, no acá.

- **Driver de cámara** — `tools/camera/abstract_driver.py`: entrega always-fresh, las
  claves estables de `get_status()` y las vistas de cada frame (`FrameView`, `get_views()`):
  rectángulos del video cortados a resolución nativa, que viajan con su frame y rotan con él.
  Dónde se corta cada una y las reglas que salen de medirlo en la Jetson están en
  `tools/camera/decoder.py`.
- **Backend de telemetría** — `system/telemetry/backends/abstract_backend.py`: la
  forma del registro (`measurement`, `tags`, `fields`, `time`) y los `STATUS_*`.
- **Servidor de video** — `system/video/abstract_video_server.py`: un stream por
  cámara y modo, el vocabulario de `status` y el gating por cliente conectado.
- **Modelo de inferencia** — `system/inference/models/abstract_model.py`: el ciclo de vida,
  las coordenadas en el espacio del frame recibido, el umbral por detección y el
  vocabulario de `task` con el que `_verify_task()` confronta los pesos.
- **Pesos protegidos** — `system/inference/models/encrypted_weights.py`: la disposición
  del contenedor cifrado, qué claves entiende su metadata y qué se levanta cuando no abre.
  De dónde sale la clave es de `model_key.py`, y cómo se protege un modelo está en
  `docs/model_protection.md`.
- **Pipeline de inferencia** — `system/inference/abstract_pipeline.py`: qué es una
  etapa, qué recibe de la anterior, y qué queda en `stage_times_ms` y en `labels`. `_run()`
  recibe `(frame_bgr, camera_slot)`: el pipeline **sí** sabe de qué cámara viene el frame y
  el modelo no, así que lo calibrado por montaje entra ahí. Los pipelines concretos están en
  `system/inference/pipeline.py`, y qué clase corre cada slot lo dice
  `inference.pipelines.<slot>.type`, que resuelve `pipeline_factory.py`: sin `type`, el
  `default`.
- **Resultado de inferencia** — `system/inference/result.py`: los campos de
  `Detection` e `InferenceResult`, el reparto entre `detections`, `labels` y `metrics`,
  el vocabulario de `invalid_reason` y qué significa `is_valid`. Es el objeto que
  consumen la UI, el dataset, la telemetría y el PLC.
- **Annotator del proyecto** — `system/inference/annotations.py`: una función que recibe
  el frame ya anotado y el resultado, y dibuja in-place sus referencias. Se compone con
  `chain()` y entra por el constructor del motor.
- **Preprocessor** — `system/inference/engine.py`: `(frame, camera_slot) -> frame`, y lo
  que devuelve es el frame de referencia del ciclo. Lo cumplen el corrector de lente
  (`tools/image/undistort.py`) y el ajuste de imagen por cámara (`tools/image/enhance.py`),
  que `system/inference/preprocessing.py` encadena en ese orden.
- **Classifier** — `system/inference/engine.py`: `(detections, camera_slot) -> detections`,
  entre el pipeline y el promedio de confianza. Corre **después** de devolver las
  detecciones al espacio del frame completo, así que es donde va lo que necesita posiciones
  absolutas. Lo que alcanza con el recorte del ROI ya lo puede hacer `_run()` del pipeline,
  que también recibe la cámara.
- **Medias móviles** — `system/inference/rolling.py`: `RollingMean` recorta la ventana por
  tiempo y no por cantidad, `tick()` va aparte de `add()` para que una inferencia caída
  drene la ventana en vez de congelarla, y `fill_pct()` dice cuánto de la ventana se llegó
  a medir, que es lo que valida la media. `has_composition()` decide si una muestra sin
  detecciones entra a un promedio de reparto entre clases. Es librería, como
  `analysis.py`: agrega en el tiempo lo que `summarize_metrics` agrega dentro de un ciclo,
  la usa el analyzer del fork que publique tendencias, y en el template no la llama nadie.
- **Mapa de registros Modbus** — `system/modbus/schema.py`: los campos de una fila,
  el vocabulario de `producer`, las escalas, la copia de umbrales del config que se
  publica (`mirror_batch()`) y qué escribe el PLC (`plc_regs()`, `write_ranges()`, y
  `write_range()`, la regla única del rango), y qué fila es una palabra de estado
  (`bitfield`, `bitfields()`). El mapa concreto es `system/modbus/register_map.yaml`.
- **Estadísticas de Modbus** — `system/modbus/server.py`: `get_stats()` por transporte, con
  sus claves estables. Se cuentan las respuestas y no las consultas, así que en un RS-485
  compartido no entra lo que va a otro esclavo, y no hay contador de CRC ni de timeouts.
- **Escrituras del PLC** — el servidor (`system/modbus/server.py`) valida la petición
  entera y avisa a `on_write` bajo su lock; `PlcVariables` (`system/modbus/plc_variables.py`)
  lo encola, y el cableado de `main.py` lo drena cada 100 ms y lo deja en
  `FrameSignals.plc`, que viaja con cada frame a `InferenceResult.signals`
  (`system/inference/result.py`). El fork reacciona a un cambio en
  `_on_signals_changed()` de `main.py`, con las funciones de flanco de
  `system/frame_signals.py`, y pide una medición con `CaptureScheduler.request_round()`
  (`system/camera/capture_scheduler.py`). Lo que tiene que saber el integrador está en
  `docs/plc_commands.md`.
- **Bitfields** — `system/formats/*.py`: cada archivo es el dueño de su palabra y
  documenta qué significa cada bit. Nadie corre bits afuera. `catalog.py` las junta por
  nombre —el que declara el campo `bitfield` de una fila del mapa— y es lo que decodifica
  la tabla de registros de la interfaz.
- **Salud de la óptica** — `system/camera/lens_health.py`: el vocabulario `STATE_*`, qué
  necesita calibrarse y cuándo la ventana habilita a afirmar que el vidrio está sucio. La
  puerta es `LensHealthMonitor`, que guarda **una ventana y una referencia por cámara**;
  las funciones sueltas son sus primitivos. El veredicto sale como estado propio y quien
  cablea lo traduce al bit de lente sucio de `formats/camera_health.py`.
- **GPIO** — `system/gpio_control.py`: dueño único de las líneas del chip, canales
  numerados desde 1 como en el borne, lecturas que son `1`, `0` o `READ_ERROR`, y el modo
  simulado sin `gpiod`, que expone la misma API y lo declara en `hardware_available`. Las
  salidas se informan como eco de lo comandado, no releyendo el hardware. Las dos palabras
  que van al PLC son de `formats/gpio_status.py` y salen siempre, haya GPIO o no: sin
  hardware llevan prendida su marca de «sin GPIO». La página de entradas y salidas aparece
  sólo con `gpio.enabled: true`, y al cerrar el polling se detiene antes de soltar las líneas.
- **Licencia** — `system/license/manager.py`: el vocabulario `STATE_*`, qué habilita cada
  estado y las claves de `get_status()`. Es la única puerta del subsistema. El formato del
  `.lic` es de `schema.py`, qué hace el equipo cuando no vale es de `policy.py`, y cómo se
  pide y se renueva está en `docs/licensing.md`.
- **Configuración** — `system/config_manager.py`: rutas punteadas, copias en la
  entrega, config de rescate.
- **Calibrador** — `calibration/registry.py`: los campos de una fila y qué arma cada uno;
  el calibrador expone `run(config, argv) -> int`. Las reglas que sigue —rutas desde
  `DATA_DIR`, reporte en `out/`, cuándo escribe el config y cuándo propone— están en
  `calibration/README.md`.
- **Pestaña de configuración** — `ui/views/config/abstract_tab.py`: `TITLE_KEY`,
  `load()` y `save()`, y la regla de que `save()` no persiste el archivo.
- **Páginas** — `ui/navigation.py`: qué páginas tiene la barra lateral, agrupadas, y qué
  pestañas muestra cada una. Una pestaña está en una sola página; las de configuración las
  guarda juntas `ui/views/config_tabs.py`, esté donde esté cada una.
- **Área central del monitor** — `ui/views/monitor_view.py`: `set_content()` es el punto
  de extensión de la vista de operador; el resto de la UI no conoce ese widget.
- **Textos de la UI** — `ui/strings.py`: la clave es estable y en inglés, el texto sale
  por `tr()` en el idioma de `ui.language`, que queda fijo por corrida.
- **Señales de Qt** — cada una documenta su payload y su frecuencia donde se declara.

## Decisiones vigentes

Lo que no se deduce leyendo un archivo suelto:

- Las claves de `config.yaml` van en inglés y la jerarquía espeja los módulos, no
  las pantallas de la UI.
- **Las credenciales nunca van al config: salen del entorno**, y al entorno las pone el
  `.env` de la raíz —que no se versiona; el ejemplo con los nombres es `.env.example`—.
  Lo carga `system/env.py` en el arranque y nadie más se entera: cada consumidor sigue
  leyendo `os.environ` (`INFLUXDB_TOKEN`, `MQTT_PASSWORD`, `RTSP_USER` /
  `RTSP_PASSWORD`). Una variable ya definida en el entorno gana sobre el archivo, así
  que un servicio o una prueba a mano mandan sin editarlo. Los scripts de
  `manual_test/` que usan un secreto lo cargan ellos, porque no pasan por `main.py`.
- **Una cámara RTSP con cuenta propia declara `credentials_env`** en su sección y usa
  `RTSP_USER_<sufijo>` / `RTSP_PASSWORD_<sufijo>`; sin esa clave valen las compartidas.
  El sufijo nombra al secreto y no a la cámara —dos cámaras con la misma cuenta apuntan
  al mismo, y una que cambia de slot no obliga a renombrar nada en el equipo—. Si la
  variable falta no se cae a la cuenta compartida: prestarle a una cámara las
  credenciales de otra da un 401 que culpa a lo que no es, o una sesión con una cuenta
  que nadie eligió.
- **La versión del programa va en código** (`system/version.py`), no en `config.yaml`: el
  config declara lo que cambia entre instalaciones y la versión cambia cuando cambia el
  código. En el config, una planta podría decir que corre una versión que no corre, y ese
  número es justo el que el operador lee por teléfono cuando algo anda mal. Se muestra
  abajo a la derecha, junto al `project_id`, y se sube en el commit que cierra el cambio.
- **En las cámaras no se ajusta nada en caliente.** Exposición, ganancia, fps y
  `enabled` se cambian en `config.yaml` —desde la UI o a mano— y se reinicia la app. Lo
  único que la UI aplica sin reiniciar es el tema, y por eso se cambia desde la barra
  superior y no desde una pestaña de configuración.
- **El idioma queda fijo por corrida.** Cada widget resuelve su texto con `tr()` cuando
  se construye, así que cambiarlo en caliente sólo alcanzaba a lo que se armaba después y
  dejaba la pantalla partida en dos idiomas —y con un combo cuyas opciones quedaban en el
  idioma anterior, el `save()` escribía la etiqueta traducida en el `config.yaml`—. Se
  guarda como el resto del config y toma efecto al reiniciar, que es lo que dice la nota
  al pie donde se lo elige. Retraducir en vivo pediría un `retranslate()` en cascada por
  toda la UI: un invariante que cada widget nuevo tendría que recordar, y que al olvidarse
  no falla, sólo queda mezclado.
- Un hilo por cámara, y el ritmo lo pone la cámara (free-run). Si alguna vez se
  captura por trigger, el ritmo y el orden de los disparos son de quien orqueste
  la captura, no del hilo.
- **El video grabado entra como una cámara más, leído del archivo y no por un servidor
  RTSP.** `driver: video_file` se declara en el config —se prueba en la máquina de
  desarrollo, antes de la configuración final, así que no hace falta un flag que lo
  sobreescriba— y el ritmo lo pone el reloj: un consumidor lento pierde frames y el video no
  se estira. Un servidor RTSP probaría además el transporte, pero agrega dos binarios y
  fallas que no son del proyecto justo en la herramienta que tiene que ser la más
  confiable. La cámara va marcada como sintética: es imagen real, pero no la línea ahora, y
  el estado que lee el PLC lo dice. Los videos van en `recordings/`, que no se versiona.
- **Lo que se prueba sin la línea corre el código de la línea.** La corrida de imágenes
  sueltas (`system/inference/offline.py`) arma los pipelines como la app —el mismo
  `Pipeline`, `build_preprocessor()` y `build_hooks()`— y corre el ciclo del motor con
  `InferenceThread.process()`, sin arrancar el hilo. Un segundo camino de inferencia
  podría dar distinto que el primero, y una imagen que pasa la prueba no diría nada de la
  línea. Por eso lo del fork que entra al motor vive en `hooks.py` y no en `main.py`.
- **El tamaño al que sale el video decodificado es de la cámara, no del decodificador.**
  `cameras.<slot>.decode` elige quién decodifica una cámara RTSP o un video —`cpu` o
  `nvdec`, que es NVDEC más el VIC de la Jetson— y a qué tamaño sale el frame. En `nvdec`
  reduce el VIC y en `cpu` un `cv2.resize`, los dos bilineales, así que cambiar de backend
  cambia quién trabaja y no lo que ve la app. Para la app la cámara pasa a ser de ese tamaño:
  el ROI, el dataset y los streams quedan en él. Reducir es lo que ahorra: NVDEC a tamaño
  completo apenas gana, porque copiar el frame grande a numpy cuesta casi lo que
  decodificarlo. `nvdec` en un equipo que no lo tiene no cae a la CPU: la cámara no abre y
  el log dice por qué, porque una planta que cuenta con el VIC no puede pasar a gastar CPU
  sin que se note. El default es `cpu`.
- **Un pipeline que mira una zona chica la recibe a resolución nativa, sin agrandar el frame
  de toda la app.** En una cámara que decodifica video (`rtsp`, `video_file`) el decodificador
  corta siempre el ROI de cada pipeline del video nativo —un segundo `nvvidconv` en paralelo
  al que reduce, apareado por PTS; o OpenCV antes del resize— y lo entrega con el frame como
  una *vista* con el nombre del pipeline. No se pide: lo decide la cámara, y una GigE no lo
  necesita porque su frame ya es el del sensor. Todo sigue en el espacio del frame de referencia: el ROI se dibuja ahí,
  `roi_px` es lo que la vista cubre y las detecciones vuelven escaladas, así que el overlay,
  el composer y el PLC no se enteran. Agrandar el frame de toda la app costaría CPU en cada
  copia —es lo que la reducción ahorra—, y una segunda sesión RTSP como otra cámara movería
  el resultado a otro slot, donde el composer y el analyzer no lo juntan con el de la
  cámara. Un frame que llega sin su vista sale `no_view`: inferir el recorte reducido daría,
  en unos frames sí y en otros no, números de otra imagen. El corte se fija al abrir, así
  que cambiar el rectángulo exige reiniciar, como todo lo de la cámara. La vista no pasa por
  el preprocessor, y por eso en una cámara con corrección de lente o ajuste de imagen todos
  los ROI se recortan del frame de referencia —decidido por cámara al arrancar, nunca por
  frame—. **El tamaño de la vista lo fija el modelo que la lee**: su entrada se lee de la
  metadata del `.engine` antes de abrir las cámaras (`AbstractModel.peek_input()`), y el VIC la
  entrega ya a ese tamaño. No hay clave que lo pise: un número tipeado que tenía que coincidir
  con el engine era un error silencioso esperando, que aparecía al instalar otro modelo.
- El video sale por dos caminos y no compiten: MJPEG por HTTP es el stream liviano
  para mirar en el navegador, y RTSP es el de resolución completa para un NVR o un
  reproductor. El RTSP se publica por interfaz (`video.rtsp.net_interfaces`), y
  necesita GStreamer instalado en el equipo; el HTTP, como el Modbus TCP, escucha en una
  dirección (`video.http.host`, `modbus.tcp.host`). La interfaz no pide tipear ninguna:
  ofrece las que el equipo tiene (`ui/widgets/interface_picker.py`), y un valor del config
  que el equipo no tiene se conserva y se avisa en vez de perderse al guardar.
- **Un calibrador es un subcomando del ejecutable, no un programa aparte.** `main.py
  --calibrate <nombre>` lo despacha antes de la ventana y de la licencia, y el entregable
  lleva un lanzador por cada uno. Así llega compilado a una planta sin Python y lee el
  config de la instalación ya resuelto; un `.exe` por herramienta sería otra compilación,
  otro binario sin firmar para el antivirus y otro lugar que elige qué `config.yaml` leer.
  Lo que dice qué calibradores hay es una tabla (`calibration/registry.py`) y no código en
  la maquinaria, porque el primer fork que lo hizo tuvo que editar `main.py` y
  `make_release.py` por cada herramienta. Sus entradas y reportes viven en
  `calibration/<nombre>/` relativo a `DATA_DIR`, que compilado es `installation/` y
  sobrevive a una actualización; en el repo no se versionan.
- **Un hilo de inferencia por pipeline, no por cámara.** Las cámaras que comparten
  modelo comparten el hilo: entran por una cola con el último frame de cada una, y el
  hilo las atiende por turno. Así los pesos se cargan una sola vez y el acceso a la
  GPU queda serializado por construcción, sin lock ni copia por cámara. Dos pipelines
  distintos son dos hilos y sí corren en paralelo.
- **El orden de las etapas de un pipeline es código, no configuración.** Vive en
  `system/inference/pipeline.py` porque encadenar dos modelos es lógica del proceso:
  qué recorta el segundo, qué hace con lo que encontró el primero. Del config salen qué
  clase corre cada slot, de dónde se carga cada modelo y qué cámaras entran a cada
  pipeline.
- La confianza se juzga en dos niveles y son de dueños distintos: el modelo descarta
  la detección por debajo de su `min_confidence_pct` —bajo a propósito cuando hay que
  contar cientos de objetos—, y el pipeline marca el resultado completo como no
  confiable por `min_result_confidence_pct` y `min_detections`. Un resultado no
  confiable se emite igual, con el motivo: el frame anotado sigue sirviendo, los
  números no son una medición.
- **Del motor sale un resultado por frame y nadie promedia en el camino.** Un proyecto que
  responde con N imágenes por medición declara cuántas en
  `inference.pipelines.<slot>.frames_per_cycle` —que el motor no lee— y quien orquesta el
  ciclo agrega esos N resultados con `analysis.summarize_metrics` (media, desvío y rango,
  plano y con `sample_count`) y elige con `analysis.pick_representative` cuál de los N
  frames se guarda y se muestra. Promediar en el motor escondería la dispersión, que suele
  ser el dato que dice si el proceso está estable.
- Qué significan las detecciones es del proyecto y se inyecta: `metrics.compute_metrics`
  entra por el constructor del motor y su salida viaja en `metrics`, un dict plano.
  Plano porque va sin traducir al panel del anotado, al JSON del dataset, a los fields
  de la telemetría y a los registros del PLC.
- **Los parámetros de lo que se mide viven en la sección `process` del config**, que es la
  única cuya forma cambia entre proyectos. No la lee ningún módulo de la maquinaria: la lee
  `system/inference/hooks.py` y se la pasa al classifier, al analyzer y a los annotators, que así reciben números y se
  testean sin archivo. Un valor que alimenta a dos consumidores —la altura del límite de
  carga, que se dibuja y se mide— se lee una sola vez, para que el operador y el PLC no
  puedan estar mirando cosas distintas.
- El frame anotado se dibuja una sola vez, en el motor, y el mismo array viaja a la UI,
  al stream `annotated` y al dataset. Si nadie mira ese stream no se dibuja: quién está
  conectado lo sabe `main.py`, que se lo pasa al motor como gate. Lo que sale de la
  inferencia lo dibuja `overlay`, que es genérico; las referencias de la planta —un
  límite de carga, una zona— son annotators de `annotations.py` que el motor corre
  después, y su geometría va al config porque cambia con cada montaje.
- **La región de un pipeline se edita en un solo lugar, y se ve en todos con el mismo color.**
  El diálogo de regiones (`pipeline_regions_dialog.py`) se abre sólo desde la sección «Regiones
  (ROI)» de la pestaña Inferencia —una sub-pestaña por cámara— y edita todos los pipelines de
  una cámara juntos, sobre el frame en vivo: la
  de la pestaña activa se mueve y se estira, las demás son referencia. Qué rectángulo rige
  para un par (pipeline, cámara) lo decide `regions.py` y nadie más —el motor mide sobre él, el
  overlay y el panel lo dibujan, el diálogo lo edita—, porque un recuadro dibujado y uno medido
  que salieran de dos reglas serían cosas distintas. El monitor muestra siempre el frame
  completo con los recuadros encima: en anotado los dibuja el overlay, en crudo el panel, nunca
  los dos. Los recuadros llevan el nombre del operador (`inference.pipelines.<slot>.name`, y el
  slot si no tiene) en el diálogo, en el panel y en el anotado, en una etiqueta con un cuadrado
  de su color; `inference.overlay.draw_roi_label: false` la saca en el anotado y en el crudo
  y deja el recuadro, que entonces dice el estado sólo con el color. El color de cada pipeline sale de `overlay.get_pipeline_style()`, por su lugar en
  `inference.pipelines`, y **no usa verde, rojo ni amarillo**: son del estado, y un pipeline que
  los usara de identidad se confundiría con un veredicto, y por eso pueden pintar el borde: el
  pipeline declara `roi_state` (`ok`/`nok`/`warning`, de `result.py`) junto a sus `labels`, porque
  sólo su código sabe qué es «bien» o «mal», y el overlay lo pinta con el texto del veredicto en
  la etiqueta —el color solo no alcanza—, con el mismo trazo en los tres estados: un `nok` más
  grueso hacía saltar el recuadro cada vez que el veredicto cambiaba. Un resultado no confiable nunca
  se pinta de estado: va gris y punteado con el motivo. Una región propia guarda el tamaño
  del frame sobre el que se dibujó, para avisar cuando el que llega es otro. El recorte de
  la interfaz de la cámara no es de la app: lo hace quien instala con la herramienta del
  fabricante, antes de dibujar nada (`docs/jetson.md` §4.4.1).
- **Una cámara que miran varios pipelines muestra un solo anotado, con todas las capas.**
  Mostrar cada anotado tal como llega hace parpadear el overlay de cada uno —personas cada
  100 ms y grano cada 500 ms dan cinco frames de uno por cada uno del otro—. Lo decide
  `system/inference/composer.py`: el frame lo pone el resultado más nuevo de la cámara, y
  encima van los demás pipelines con su último resultado, dibujados por su propio motor
  (`draw_onto()`) y descartados pasado su tiempo de vigencia, para que uno caído no quede
  congelado en pantalla. Uno más viejo que el último mostrado —un ciclo, con el instante
  de su representativo— no pone el frame: el video no salta para atrás. El dataset sigue
  guardando el anotado propio de cada pipeline, porque su JSON trae sólo esas detecciones.
  Una cámara sin ningún resultado vigente —todos sus pipelines cortados o caídos— se ve en
  vivo en vez de congelada en el último anotado; la vigencia mira también el tiempo real
  entre resultados, así que un modelo lento no la hace parpadear entre anotado y vivo. Un
  pipeline que mide a pedido no la mira: entre sus resultados pasa lo que tarda alguien en
  pedir el siguiente, y su última medición quedaría en pantalla tres veces ese tiempo.
- **Una señal de la planta corta los frames de una cámara a un pipeline, no el pipeline.**
  Es la compuerta de frames: la declara el fork en `_build_frame_gates()` de `main.py`
  —`gate(camera_slot, signals) -> bool`— y el template no declara ninguna. Es por cámara
  porque un pipeline cubre varias y cada una puede tener su propia señal —tres
  plataformas, tres señales de volteo—, y no es `enabled` porque ese es config: se guarda
  en el archivo y apaga todas las cámaras. Cortar los frames y no el hilo deja el modelo
  cargado, así que al abrirse el frame siguiente ya se infiere. Se consulta en los dos
  caminos del frame: en el hilo de captura para los pipelines sin ciclo y en el de la GUI,
  antes de pedir el permiso del scheduler, para los que tienen. Por eso recibe
  `FrameSignals`, una foto inmutable que `main.py` **reemplaza entera y nunca modifica**:
  un hilo de captura la lee sin lock y ve la vieja o la nueva, nunca mitad de cada una. Trae
  las entradas del GPIO y las variables que escribe el PLC.
  Va en `main.py` y no en `hooks.py` porque lee el estado vivo de la planta, que la corrida
  de imágenes sueltas no tiene. Mientras está cerrada, los registros del pipeline quedan
  con su último valor, su overlay se va del anotado en el frame siguiente —el composer lo
  olvida, no espera a que venza— y el bit 6 de su palabra lo dice: la señal no siempre es
  del PLC, y sin el bit una pausa se lee como un pipeline sano. Así un veredicto como el
  del grano aparece sólo mientras el proceso corre.
- **La plataforma inclinada corta el grano y la calza, no a las personas.** El PLC escribe
  `ramp_state` (40101: 0 sin información, 1 horizontal, 2 inclinada) y la compuerta de
  `_build_frame_gates()` corta los pipelines de `process.ramp_gate.pipelines` sólo con 2:
  pasado ese ángulo el camión sale del ROI y el polvo vuelve la inferencia no confiable. El
  0 deja medir, para que un equipo con el PLC sin integrar siga andando; cerrarlo con 0 es
  cambiar una comparación. Mientras está cortada sus registros quedan con el último valor y
  el PLC, que es quien manda la señal, sabe que no los tiene que leer. No hay timeout: un
  PLC que deja de escribir deja la plataforma en el último estado, y el latido del PLC
  queda para después.
- **Los veredictos que el PLC usa para decidir salen del analyzer, no del annotator, y valen
  1 OK y 0 cualquier otra cosa.** El annotator sólo corre si alguien mira el anotado, así que
  lo que tiene que llegar al PLC lo calcula el analyzer y el annotator dibuja lo mismo: grano
  `flow_ok` (`metrics.py`), calzas `raised_ok` / `contact_ok` (`stopper_check.py`, la regla
  que comparten analyzer, annotator y pestaña) y personas `safety_ok` (`person_safety.py`). El
  0 es a la vez NOK y «sin veredicto» —sin calibrar, el equipo arrancando, el pipeline
  caído—, así que una falla nunca se lee como OK. Los nombres van sin la cámara: qué
  registro le toca a cada par lo decide el mapa. Para que una fila vuelva a 0 cuando su
  pipeline deja de dar resultados —sin resultados nuevos el analyzer no corre y la fila
  quedaría en 1— la fila declara `max_age_s` (`system/modbus/schema.py`); con la licencia en
  `degrade` queda con su último valor, como el resto del proceso.
- **El veredicto de personas sale filtrado del equipo, no crudo al PLC.** El filtro
  (`presence.py`) confirma con K detecciones en los últimos N frames —no seguidos: una
  persona real que el modelo pierde de a ratos no se confirmaría nunca con N seguidos— y
  libera tras `release_s` sin verla; se edita en la pestaña de proceso. Filtra el equipo y no
  el PLC porque el PLC lee los registros una vez por segundo y vería uno de cada cinco o diez
  frames: no podría contar frames, sólo muestras. Es el único analyzer con estado, uno por
  par (pipeline, cámara). Una persona cuenta si los pies de su caja caen en la zona de
  exclusión de su cámara (`process.person_safety.exclusion_zone_px`), que se dibuja con el
  diálogo de polígono desde la pestaña de proceso; sin zona cuenta todo el frame. En el
  anotado la zona va tramada —tinte, rayas y borde— con el color del veredicto.
- **Un veredicto del frame no es una detección ni una métrica.** Lo que dice una
  clasificación de la imagen entera —el estado de la cinta— viaja en `labels`, que es
  texto: no tiene forma ni posición, y si tiene que llegar al PLC lo traduce a bit el
  analyzer, que es el único que sabe a qué equivale.
- **La tarea de un modelo la declara la implementación, no el archivo de pesos.** Un
  `.pt` y un `.engine` entran por el mismo `type` del config, y cuando el runtime informa
  qué exportó, `load()` lo confronta y un desacuerdo deja el modelo en error antes del
  primer frame. Olfatear el archivo daría números creíbles con el postproceso equivocado.
- **El lente sucio se detecta por cámara y no agrega un solo registro.** La nitidez es un
  techo y no un promedio —lo que pase por delante sólo puede bajarla—, así que el
  veredicto es el máximo de una ventana de horas contra una referencia calibrada, y la
  alarma recién se afirma cuando la ventana pasó entera. Esa referencia va en
  `cameras.<slot>.lens_health.reference` porque depende del lente y del montaje:
  compartirla entre cámaras no da un error, da un equipo que nunca avisa. Sale al PLC por
  el bit 6 de la palabra de estado de esa cámara, que ya existía en el mapa; el índice de
  nitidez es una tendencia y va por telemetría, donde sirve para ver el vidrio ensuciarse
  semanas antes de que el bit se prenda. Sin calibrar, el estado es «no disponible» y
  nunca alarma: un vidrio limpio que nadie midió no se afirma.
- **La cámara no tiene ROI: la región es de cada pipeline.** Se recorta y se mide el brillo
  antes de gastar una pasada del modelo, y las detecciones vuelven al espacio del frame de
  referencia antes de salir. El ROI de un pipeline en una cámara es
  `inference.pipelines.<slot>.roi.<cámara>`; sin él, o con `enabled: false`, ve el frame
  entero: un clasificador del chorro de grano quiere un recorte justo y el detector de
  personas de la misma cámara, la escena entera, y un recorte compartido por cámara obligaba a
  uno a ver lo que no le toca. **El mínimo de iluminación también es del par**
  (`…roi.<cámara>.illumination_min`, en el diálogo de regiones junto al brillo de lo que ve el
  modelo): se compara con el brillo de esa región —o del frame entero, con la región apagada—,
  y uno por cámara se comparaba con dos brillos distintos, una tolva oscura y un patio
  iluminado. El brillo que se **publica** por cámara —PLC, telemetría, monitor— es otro
  número: el del frame entero, porque dice si la escena tiene luz y no salta según qué
  pipeline infirió último. **El recorte de la propia cámara es de su interfaz** —pylon,
  StCamera— y no de la app. Un config viejo, con `cameras.<slot>.roi` o
  `cameras.<slot>.illumination_min`, se migra solo al arrancar (`roi_migration.py`): el ROI
  se copia a los pipelines que lo heredaban y a la óptica, el mínimo a la sección de cada
  pipeline que mira la cámara, y las claves se borran; migrar y no borrar, porque si no el
  pipeline que heredaba el recorte pasaría a medir el frame entero, o a inferir a oscuras,
  sin ningún error. Tampoco existe `crop_to_roi`: el monitor muestra siempre el frame
  completo.
- **El dataset de un pipeline con ROI propio es la región que vio, aparte del de la
  cámara.** Se guarda en `<cámara>-<pipeline>/`, con su tope, su historial de duplicados y
  su último frame del modo interval: es la imagen con la que se reentrena ese modelo, y el
  pipeline que mira el frame entero a 15 fps no le pisa cada guardado. En una cámara que
  decodifica video es la vista nativa, a la entrada del modelo, sin pasar la app entera al
  tamaño nativo. `image_collector.pipelines` elige de qué
  pipelines se guarda. El JSON no cambia: la carpeta y el `pipeline_slot` de la inferencia
  ya dicen de quién es.
- **La geometría se corrige siempre en el frame de referencia; el brillo, sólo si la
  cámara lo declara.** La corrección de lente cambia *dónde está* un píxel, así que entra
  por el `preprocessor` del motor y lo que devuelve es el frame de referencia: el que ve el
  modelo, el que queda en `source_bgr`, el espacio del ROI y el lienzo del overlay. Un solo
  espacio de coordenadas y nada que mapear de vuelta. El brillo cambia *cómo se ve* un
  píxel y no mueve nada, y por eso tiene dos lugares que no se mezclan:
  `video.display` lo ajusta sólo para mirar —streams y UI— con un gamma, que levanta las
  sombras sin saturar los claros, y el modelo y el dataset siguen recibiendo el frame de la
  cámara; `cameras.<slot>.image_adjust` lo mete en el `preprocessor`, después de la
  corrección de lente, y ahí sí cambia lo que se mide. Va por cámara porque la luz es de
  cada montaje, y es una decisión del proceso y no un slider, por tres consecuencias: el
  dataset pasa a guardar la imagen ajustada —y se reentrena con eso—; el brillo de la región
  que se compara con `illumination_min` se mide después del ajuste, así que ese umbral se
  revisa al cambiarlo —el que sale al PLC no, porque es el del frame crudo—; y la vista cruda sigue mostrando lo que entrega el
  sensor mientras la anotada muestra el frame ajustado. La nitidez de la óptica no se
  entera —se mide sobre el frame de la cámara—, y por eso `image_adjust` no está entre las
  condiciones de su referencia.
  Un modelo entrenado con imágenes crudas que necesite mostrarse corregido tiene
  dos salidas honestas —reentrenar con el dataset corregido, o corregir después de anotar
  y aceptar que las etiquetas se deformen con la imagen—; lo que no se hace es medir en un
  espacio y dibujar en otro.
- **El ajuste de medición existe para reproducir, no para afinar.** Su brillo es un factor
  lineal —cada píxel por x0.1 a x5.0, saturado en 255— y no un gamma, porque su caso es un
  equipo o un modelo entrenado sobre imágenes multiplicadas así: otra curva le daría al
  modelo imágenes que no vio al entrenar, y satura a propósito porque el equipo que se
  reproduce también saturaba. **En una instalación nueva va en x1.0.** Una escena
  oscura se arregla con la iluminación, la exposición o la ganancia, que amplifica antes de
  cuantizar y no tira los claros; la tolerancia a la luz se entrena con aumentación de
  brillo, y el modelo aprende sobre lo que entrega el sensor. La razón es que el dataset
  es lo único que no se puede regenerar: desde la imagen cruda se deriva después cualquier
  ajuste, y un píxel saturado no vuelve. Un ajuste fijo ata además el modelo a ese número:
  cambiarlo no da un error, da un equipo que mide peor sin que nada lo diga. Vive en el
  template y no en cada fork porque el preprocessor se arma en maquinaria, y migrar un
  equipo existente va a volver a pasar.
- La telemetría se acumula en una ventana y sale en batch; cada punto viaja con el
  instante en que se midió, no con el de la escritura. El hilo drena la cola de continuo,
  así que el ritmo no lo limita la cola —medido: 50 puntos/s sin descartar—: lo que se
  achica al publicar más seguido es el margen ante un backend trabado (1000 puntos de cola
  = 1000/N segundos a N puntos/s) y el volumen que queda guardado por día. Aun así se
  publica **por tick y no por evento**, porque una serie de salud por evento no agrega
  información. La estructura de las series —measurements, tags y nombres de campo— es un
  contrato con los dashboards y está en `docs/influxdb.md`.
- **La licencia sólo se enforcea en un build compilado.** Corriendo desde fuentes el
  estado es `unlicensed_build`, la política es `off` y no se restringe nada, con una línea
  de log para que nunca sea silencioso: sacar la validación de un `.py` es borrar un `if`,
  y fingir que protege algo sería peor que decir que no protege nada. La marca la pone
  Nuitka (`__compiled__` o `sys.frozen`) y **no hay variable de entorno ni clave de config
  que lo apague**: un `LICENSE_DEV=1` es un string en el binario y es lo primero que se
  busca. Sin compilar, todo esto es un cartel; `build/` ya compila con Nuitka.
- **Lo que ata el equipo es la huella, no los nombres.** `client` y `project_id` se
  comparan contra `project:` del config —que el cliente edita— así que son una alarma de
  archivo equivocado, no un control. El lock es el N-de-M sobre las fuentes de hardware:
  la licencia declara cuántas tienen que seguir coincidiendo, y con eso un disco o una
  placa de red reemplazados no dejan afuera al cliente que pagó. Esa es la falla que
  hunde estos esquemas, y por eso el N-de-M no es un lujo.
- **El N-de-M tiene un piso y por debajo no hay licencia.** Dos fuentes declaradas y dos
  coincidencias exigidas (`schema.FINGERPRINT_MIN_FLOOR`), y el mismo número del otro lado:
  el firmante no la emite y el equipo no la parsea. Una huella vacía coincidía con todas
  las máquinas, así que una sola licencia forjada corría en cualquier equipo —la falla que
  vuelve decorativo todo el resto del subsistema—, y una sola fuente es una sola pieza que
  reemplazar para que la licencia viaje. Un equipo que no llega a dos fuentes **no se puede
  licenciar**: la solicitud ni se genera, con el motivo, porque el problema está en el
  hardware y hay que verlo con el equipo delante y no por mail tres días después.
- **Sin licencia utilizable el equipo abre igual, en modo de puesta en marcha.** `absent`
  e `invalid` ya no frenan el arranque: son los dos estados que MÁS restringen. Ningún
  pipeline arranca y ninguna medición sale, sin importar la política por defecto —no hay
  payload firmado del que leerla, así que la decisión es del build (`NO_LICENSE_STATES`)—;
  las cámaras siguen capturando y la interfaz completa sigue disponible, empezando por la
  pestaña de licencia. La razón es práctica: un binario compilado no tiene un intérprete
  de Python detrás para generar la solicitud o instalar el archivo que vuelve si el
  programa se negara a abrir. Instalar una licencia no reinicia pipelines ni cámaras
  solo: eso se decide una vez al abrir, así que hace falta reiniciar la aplicación.
- **Con la política `degrade` el canal sigue sirviendo y lo que para es la medición.** El
  heartbeat, la salud del equipo y las palabras de estado se publican igual; los registros
  de proceso quedan con su último valor y el bit de licencia dice por qué. Bajar el Modbus
  dejaría al PLC viendo un enlace muerto, indistinguible de un cable cortado, y mandaría
  al integrador a buscar el problema equivocado.
- **El estado inválido se ve en cuatro lados a la vez, con el mismo criterio.** El chip de
  la pestaña, el bit y el registro que van al PLC, la barra de estado pintada de rojo
  —la barra entera y no un chip: en 28 px un chip se pierde, y esto no es algo que se
  pueda pasar por alto— y un cartel modal al abrir la ventana —una sola vez por corrida,
  no en cada recheck horario— salen todos de `should_report_invalid()`: ninguno puede
  decir que está mal mientras otro dice que está bien.
- **Los entitlements restringen distinto según si hay una licencia real que los declare.**
  Sin archivo utilizable (`absent`/`invalid`) el corte es total —nada arranca, nada se
  publica, sin importar la política—: no hay nada que decir qué se compró, así que lo más
  restrictivo es lo que corresponde. Con una licencia que parsea —aunque esté vencida o
  sea de otra máquina— sus entitlements se aplican tal como los declara, porque ahí sí se
  sabe qué se vendió. Una cámara sobre el cupo no desaparece de la pantalla: se publica su
  estado con el motivo, porque un hueco manda a revisar un cable que está bien.
- **Un feature por pipeline, y dos propósitos son dos pipelines.** Medir un proceso y
  vigilar una zona no se juntan aunque miren la misma cámara: son dos hilos, sus
  resultados ya se separan por el par `(cámara, pipeline)`, y se venden por separado.
  Juntarlos haría que el cliente que no compró la vigilancia pierda también la medición
  que sí pagó, porque el pipeline entero no arranca.
- **Contra el reloj atrasado, el equipo solo tiene un techo, y lo que lo completa está en
  el PLC.** El estado firmado de `data/license_state.bin` caza el intento ingenuo, pero
  atrasar la fecha y borrar ese archivo deja el equipo andando: todo lo que guarda vive en
  un disco que el mismo administrador controla. Por eso se publican dos cosas hacia
  afuera, y las dos son requisitos de la integración y no algo que el equipo imponga: el
  bit de licencia, **para que el PLC lo enclave** —el equipo puede levantar la alarma pero
  no borrarla—, y el reloj del equipo como epoch UTC en `clock_epoch_s_high` / `_low`,
  **para que el PLC lo compare con el suyo**, que es el único reloj confiable en una
  instalación sin internet. Acá no se compara ni se juzga: se publica el dato y el integrador arma la
  lógica, como con todo el resto del mapa. Sólo afecta a las licencias con vencimiento;
  una perpetua no tiene fecha que esquivar.
- **La clave privada no vive en este repo y nunca va a vivir acá.** Acá va sólo la pública,
  compilada adentro del binario: si se pudiera cargar de un archivo al lado del ejecutable,
  cualquiera pondría la suya y firmaría sus propias licencias. Hay **una sola clave** para
  todos los proyectos —lo que separa una instalación de otra es la huella, no el nombre de
  la clave— y el `key_id` es un contador (`iea-1`) sin año ni país, porque el verificador
  nunca lo valida como alcance. Rotar es de dos etapas y la segunda —sacar la clave vieja
  de la tabla— es la que cierra el agujero; el procedimiento está en `docs/licensing.md`.
  El repositorio que firma es privado y aparte; su encargo está en
  `.claude/plans/licensing-signer-repo.md`.
- **La clave pública tampoco se escribe a mano: la genera el build**, en un
  `system/license/_public_key.py` gitignoreado, partida en fragmentos enmascarados que se
  rearman al llamarla —el mismo recurso que `_model_key.py`—. Un base64 de 43 caracteres
  adentro del binario se encuentra con un volcado de strings y se reemplaza por otro del
  mismo largo, y con eso cualquiera firma sus propias licencias: la indirección no lo
  impide, lo encarece. `public_key.py` sigue versionado y es sólo la puerta que consulta
  esa tabla; viene vacío, porque un checkout de fuentes no verifica ninguna licencia y no
  tiene por qué —ahí el estado es `unlicensed_build`— y porque los tests inyectan la suya.
- **Los pesos del modelo se protegen con cifrado autenticado, no con un hash.** AES-256-GCM
  da confidencialidad e integridad en una sola pasada: si el archivo abre, es auténtico y
  está íntegro; si le cambiaron un bit, no abre. Por eso **no hay ningún hash que guardar
  ni manifiesto que mantener**, y por eso el campo `model_hashes` de la licencia queda
  vacío en las entregas normales: con el hash adentro de la licencia, cada reentrenamiento
  —que al principio de un proyecto es frecuente— obligaría a reemitirla. Con la clave
  estable, reentrenar es cifrar el modelo nuevo y copiarlo: sin reemitir y sin recompilar.
  El cifrado y la licencia son independientes y no se acoplan: uno frena la extracción del
  archivo, la otra la instalación copiada, y ninguno reemplaza al otro.
- **Que los pesos estén cifrados lo dice el archivo, no el config.** Un encabezado mágico
  lo declara y unos pesos en claro se devuelven tal cual, así que desde fuentes todo anda
  sin clave y sin configuración: la protección aparece en el build entregado y no estorba
  el desarrollo, igual que la licencia. Descifrar es del contrato —`_read_weights()` en
  `AbstractModel`— y no de cada implementación, que carga **desde bytes y nunca desde una
  ruta**: escribir el plano a un archivo temporal para que el framework lo lea tiraría a
  la basura casi todo el beneficio.
- **La metadata del modelo viaja adentro de los pesos y le gana al config.** Los nombres
  de clase, el umbral y la tarea van cifrados en el mismo archivo, porque si no el
  `config.yaml` —un archivo de texto al lado del ejecutable— cuenta qué detecta el modelo.
  Le gana al config porque viaja autenticada y el config lo edita el cliente; las dos
  únicas claves que no puede pisar son `path` y `type`, que serían un archivo diciendo
  cómo abrirse.
- **Una clave de modelo por fork, derivada y no escrita entera.** Una clave sacada del
  binario de un cliente expone el modelo de ese cliente y de ningún otro. No se guarda
  como 32 bytes seguidos —eso se encuentra con un volcado de strings incluso compilado—
  sino que se deriva con HKDF de fragmentos y un salt que el build pone en un
  `_model_key.py` gitignoreado. Sube el costo, no cierra la puerta: los pesos en claro
  existen igual en la memoria del equipo mientras el modelo infiere, y lo que esto termina
  es la extracción casual, que es la amenaza realista. La custodia y la herramienta de
  cifrado son del repositorio de firma; el encargo está en
  `.claude/plans/model-protection-signer-repo.md`.
- **Los dos backends de telemetría publican el mismo dato.** `PersistenceThread` arma el
  registro una sola vez y se lo pasa igual a InfluxDB y a MQTT, así que no hay una lista
  de campos por destino: los nombres se eligen una vez y valen para los dos. Lo que cambia
  es la forma en el cable —MQTT publica un JSON plano en `<topic_base>/<measurement>`, con
  los tags y los fields fusionados—, y eso está en `docs/mqtt.md`, que apunta a
  `docs/influxdb.md` para los campos en vez de repetirlos.
- **La verificación es local y la barrera son los hooks de git, no un servidor.** El
  pre-commit corre Ruff y el índice de tests; el pre-push, además, la suite entera en
  paralelo. Los dos llaman a `ci/check.py`, que es el único lugar donde se decide cómo se
  corre algo. El lint es sólo lint —pyflakes, bugbear y errores de sintaxis—, sin
  formatter ni orden de imports: los forks cross-portean la maquinaria, y reformatear el
  template haría chocar cada línea en el próximo merge. La suite corre en orden aleatorio
  (pytest-randomly) para que un test que deja estado se note acá y no en otra máquina.
  `--no-verify` saltea todo, y por eso no se usa: no hay otra red detrás.
- **El mapa Modbus es un archivo de datos, no código.** Vive en
  `system/modbus/register_map.yaml` porque es lo que cambia en cada instalación, y
  es fuente única: la tabla que lee el integrador se genera con
  `python -m system.modbus.export_map` y no se edita a mano. Direccionamiento
  base-1, regla única **reg N ⇔ 4000N**, y ninguna dirección se escribe como
  literal fuera de `system/modbus/`: se pide con `SCHEMA.addr("nombre")`.
- **El PLC escribe sólo las filas `producer: plc`, y nunca el config.** Están en
  40101-40150 —por convención, no por validación— y se escriben con FC06 o FC16, cada valor
  contra su rango; el resto del mapa se lee con FC03 y nada más. La petición se valida
  **entera** antes de escribir, porque pymodbus dejaba escrita la primera mitad de un FC16
  que se metía en una fila ajena: 0x02 si toca un registro que no es del PLC o usa otra
  función, 0x03 si un valor cae fuera de rango. Un umbral viaja en un solo sentido: una fila
  `config` lo **publica** para que el HMI lo muestre, y el PLC no la puede escribir. Que el
  PLC cambiara el config se diseñó y se descartó —obligaba a aplicar en caliente lo que se
  lee al armar el motor y a resolver el choque con lo que edita el operador—; el porqué está
  en `.claude/plans/plc-commands.md`.
- **Para la maquinaria todo lo que escribe el PLC es una variable.** Una fila `plc` llega por
  nombre a `FrameSignals.plc` y viaja con cada frame a `InferenceResult.signals`; el fork la
  lee como **nivel** —en una compuerta o en el analyzer: «el proceso está OK», la velocidad
  de la cinta— o como **evento** en `_on_signals_changed()`. Entra por evento —comparar
  registros perdería dos escrituras del mismo período— y se aplica cada 100 ms, así que lo
  escrito dentro de ese lapso llega como un solo cambio, con el valor final. Por eso un
  disparo es un contador y no un bit: una sola escritura, reescribir el mismo número no
  vuelve a disparar, y el número queda en el JSON de la medición. Al reiniciar todo vuelve a
  0, así que el 0 es el reposo y el PLC escribe sus variables de forma cíclica. **El equipo
  no le contesta al PLC**: un fork que necesite confirmar un disparo declara su propio
  registro.
- **Medir a pedido es del fork, no del operador.** Con
  `inference.pipelines.<slot>.cycle_trigger: request` un pipeline mide sólo cuando
  `request_round()` se lo pide, y sin el `_on_signals_changed()` del fork que lo llama no
  mide nunca. Por eso no tiene campo en la pestaña de inferencia: se edita en el archivo, y
  el default sigue siendo `interval`, medir por reloj.
- Las escalas son del esquema, no del productor: quien mide entrega el valor físico
  a `SCHEMA.encode()` y el registro sale escalado y saturado a uint16.
- Modbus TCP y RTU comparten el datastore y son independientes: el que no levanta
  deja el motivo en su `status` y no tumba al otro. El RTU es el que se apaga por
  defecto, porque necesita el puerto serie libre.
- Un módulo al que le falta su librería de sistema degrada a no-op adentro y expone
  la misma API. El llamador no pregunta si está disponible.
- **OpenBLAS corre de un solo hilo** (`OPENBLAS_NUM_THREADS=1`, fijado en `main.py` antes
  de importar numpy). Los productos de matrices de la inferencia son chicos —armar una
  máscara, la distancia entre dos— y los llaman varios hilos de inferencia a la vez: con
  el pool, sus cinco hilos giraban en vacío entre llamada y llamada. Medido en la Jetson con
  tres pipelines en lectura continua, el equipo pasó de 87 % a 52 % de CPU y los pipelines
  infirieron más rápido, no más lento. Lo que venga en el entorno manda, para medir con otro
  valor sin tocar el código.
- **Una métrica llega al PLC si tiene una fila con su mismo nombre en el mapa.** El
  cableado publica los registros de salud y, del dict del analyzer, las claves que existen
  como registro; una que no existe no se publica y se avisa una vez. Así el nombre de la
  métrica es el contrato con el integrador y no hay una tabla de traducción que mantener.
  Las métricas se guardan por par (cámara, pipeline), y dos pares que publican la misma se
  pisan en el registro —se avisa una vez, con los dos pares—: ahí el nombre lleva el slot
  adelante.
- **El latido no espera al hardware.** La primera lectura del monitor de sistema bloquea
  unos segundos, así que el ciclo de registros publica el heartbeat y las palabras de
  estado desde el primer tick y agrega las métricas de hardware cuando llegan: un PLC que
  vigila el latido no puede quedarse esperando al primer `nvidia-smi`.
- **La app corre sin ventana con `--headless` o `ui.enabled: false`**, y el cableado no
  cambia: Qt hace falta igual porque las señales son el vínculo entre los hilos, así que
  se arma un `QCoreApplication` y la interfaz la reemplaza un no-op con la misma API —el
  mismo recurso que `NullDriver`—. `main.py` no pregunta en ningún método si hay ventana,
  y en headless el widget del monitor no se construye ni se importa. Sin nadie mirando, el
  gate del anotado queda en manos de los clientes de los streams: sin ninguno, el overlay
  no se dibuja.
- `ui/` no lo importa nadie de `system/` ni de `tools/`.
- **La UI no tiene colores ni textos propios repartidos.** Todos los colores están en
  `ui/theme.py`: los de los widgets estándar como tokens que reemplaza en `app.qss` —una
  sola plantilla para los dos temas, así que una regla no puede faltar en uno— y los de lo
  que se dibuja con QPainter como paleta; los textos, en `ui/strings.py`, con la clave en
  inglés y una columna por idioma. Un color o un texto en dos archivos es el bug que este
  límite evita. La única excepción de estilo inline es una animación, porque el QSS no
  interpola colores.
- **La identidad visual es la del sistema de diseño de IEA**, y donde la guía de
  presentaciones y la propuesta web difieren manda la web. El acento es el celeste IEA; la
  marca vive en la barra lateral, oscura en los dos temas, y el área de trabajo queda sin
  degradés ni pies corporativos. Exo, Ubuntu y Ubuntu Mono viajan en `ui/fonts/` porque un
  equipo de planta no las tiene ni tiene internet, y los íconos son los de Tabler, los
  mismos de la guía. Qué se lleva de cada componente a Qt está en `docs/ui.md`.
- **La barra lateral agrupa las páginas por subsistema, no por tipo de pantalla.** Una
  página junta las pestañas que editan una sección del config con las que muestran ese
  subsistema andando —Modbus tiene las estadísticas, los registros que salen y la
  configuración—, porque quien diagnostica una falla del Modbus la busca en un lugar y no en
  dos. El Modbus tiene página propia porque es el canal principal con el PLC; video y
  telemetría, que publican hacia afuera, comparten la otra. Las pestañas en vivo van antes
  que las que configuran: lo primero que se busca es si anda. El
  guardado sigue siendo uno solo para todas las pestañas de configuración: guardar sólo las
  de una página dejaría lo editado en otra en pantalla y sin persistir, que se lee como
  guardado y no lo está.
- **La página de inicio presenta el equipo y es la que se ve al abrir.** Es la «Inicio» del
  sistema de diseño: una placa con el ícono y el nombre, el equipo, la versión, el tiempo en
  servicio y el anillo de cámaras en línea; los veredictos de cada par (pipeline, cámara); una tarjeta
  con todas las cámaras —dirección, estado y FPS—; y, del mismo tamaño, el ciclo y la
  inferencia del último resultado de cada par junto a los seis canales de salida, la
  licencia y el latido que sale al PLC. Breve a propósito: dice qué hay y si anda, y el
  detalle —el uso del hardware incluido— está en la página de cada subsistema. No muestra la
  IP del equipo: tiene más de una interfaz. **Un veredicto es una métrica `<algo>_ok` del
  analyzer** (`analysis.is_verdict_key()`), y la página no tiene una lista por proyecto: su
  rótulo es `verdict_<nombre>` en `strings.py`. Los arma `main.py` una vez por segundo
  (`_build_verdicts()`) desde el mismo `_metrics_by_pair` que los registros y vencen con el
  mismo `max_age_s` de su fila —o a los 3 s si no tiene—, así que la pantalla no muestra un OK
  que el PLC ya no lee, y un OK que nadie renueva no queda en verde. Los
  tiempos llegan uno por frame y se pintan una vez por segundo, y la edad sigue creciendo
  aunque no llegue nada: es lo que delata un par caído. Los números y las píldoras tienen
  ancho fijo, para que un valor que cambia no corra la columna de al lado. Qué texto y color
  lleva cada estado lo decide `ui/service_status.py`, el mismo que usan el panel de cada
  cámara y las pestañas; el rojo de la placa sale de `should_report_invalid`, como la barra
  de estado, y un NOK no lo toca: es del proceso, no del equipo. La dirección de una cámara
  RTSP es la URL entera, **sin el usuario y la clave** si alguien los escribió en ella. El
  latido es el contador del registro `heartbeat`: el PLC todavía no escribe uno propio.
- **La vista de monitor viene vacía y es a propósito.** Qué se mira mientras la línea
  trabaja es lo más específico de cada instalación: el template no le pone nada propio
  —ni log ni chips de servicios, para que el video tenga todo el espacio; el log tiene su
  página— y el fork le pasa su widget con `set_content()`.
  Para el caso normal ya está `camera_grid`, que muestra **todas** las cámaras
  configuradas —una caída queda con «SIN SEÑAL» en su lugar, para que se vea que falta— y
  no elige qué frame entra: publica el modo crudo/anotado y lo resuelve el cableado. Una
  disposición distinta —tres cámaras por pantalla— no se edita en la grilla: se le pasa
  `camera_slots` y se arman varias dentro del widget del fork, que conserva la misma API
  por slot para que el cableado no cambie.
- **Un valor del config que no está entre las opciones de un combo no se pierde.** Se
  agrega como opción y vuelve al archivo tal como estaba: `setCurrentText()` sobre un
  combo no editable es un no-op silencioso, así que sin eso abrir el panel de
  configuración y guardar alcanzaba para cambiar la marca de una cámara o el tipo de un
  modelo que la fábrica todavía no registra. Lo hace `set_combo_value()`, cuando el texto
  del combo **es** el valor del config.
- **Un combo con el texto traducido guarda el valor en el item, no en la etiqueta.**
  Rotación, modo del dataset, marca de cámara y codec se arman con
  `build_value_combo_box()` y se leen con `currentData()`: reconstruir el valor desde lo
  que se ve lo ataba al idioma con el que se armó el combo, y alcanzaba con cambiar de
  idioma para que el `save()` escribiera «Sob demanda» donde iba `on_demand`. Un valor
  que no está entre las opciones sigue entrando como opción y volviendo al archivo tal
  cual, que es lo que hace `set_combo_data()`.
- **La UI no arma direcciones ni rutas de protocolo.** Las URLs de los streams le llegan
  hechas por `set_stream_urls()` desde el cableado, que las pide a cada servidor: la
  forma de la ruta es del servidor de video, y componerla en la UI la dejaría definida en
  dos lugares.

## Qué se toca en un fork

La regla: **si un archivo describe cómo se hace algo, es maquinaria y se
cross-portea; si describe qué se mide en esta planta, es del fork.**

- **Se reescriben**: `config.yaml` —sección `process:` incluida—,
  `system/modbus/register_map.yaml`, `system/inference/pipeline.py`,
  `system/inference/metrics.py`, `system/inference/hooks.py`, este archivo y el `README.md`.
- **Se agregan sin editar lo que ya está**: el modelo del proyecto en
  `system/inference/` (+1 línea en la fábrica), otra clase de pipeline en `pipeline.py`
  (+1 línea en `pipeline_factory.py`), `annotations.py`, un driver nuevo
  en `tools/camera/` (+1 línea en su fábrica), el widget del área central del monitor
  (lo devuelve `_build_monitor_content()` de `main.py`), un calibrador en
  `calibration/<nombre>/` (+1 línea en `calibration/registry.py`), el ícono de la
  aplicación en `ui/icons/app/` —`icon.svg` e `icon_16.svg` para la ventana y la placa de
  inicio, `icon.ico` para el ejecutable, que se nombra en `_ICON` de `build/build.py`; ver
  `ui/theme.py`—, y lo que corresponda en
  `test/`, `manual_test/` y `docs/`.
- **De `main.py` se completan cuatro métodos**, los del bloque marcado: el widget del
  monitor, el contexto que se guarda con el dataset, las compuertas de frames y la
  reacción a un cambio de señal (`_on_signals_changed()`) —las dos últimas, vacías en el
  template—. Lo que entra al motor —classifier,
  analyzer y annotators— es de `hooks.py`, porque también lo usa la corrida de imágenes
  sueltas. El resto del archivo es cableado y se cross-portea.
- **De `ui/` sólo se agrega**: el widget del monitor, los textos que ese widget necesite
  en `strings.py`, y —si el fork quiere editar `process:` desde la pantalla— una pestaña
  en `views/config/` con +1 línea en la página que la muestra, en `ui/navigation.py`. Las
  pestañas genéricas, los widgets, los temas y las páginas son maquinaria: ver `docs/ui.md`.
- **Todo lo demás es maquinaria.** Si hay que editarla para que el fork funcione,
  el límite está mal puesto: lo que falta es un punto de extensión, no un parche.

Los cinco puntos de extensión del motor de inferencia —`pipeline`, `classifier`,
`analyzer`, `annotator`, `annotate_gate`— entran por su constructor y los cablea `main.py`.
La tabla completa, archivo por archivo, está en `README.md`.

## Qué todavía no existe

- Del template ya no falta el cableado: `main.py` instancia todo y conecta las señales,
  y lo del fork sale de `hooks.py` —classifier, analyzer y annotators— y de los cuatro
  métodos marcados de `main.py`: el widget del monitor, el contexto del dataset, las
  compuertas de frames y la reacción a un cambio de señal. Lo que sigue faltando es el
  contenido: qué se mide y qué se publica.
- **El rango 3-50 está declarado pero todavía no se publica, y el mapa se va a revisar.** Las
  filas van por posición y no por cámara —`grain_1..3`, `person_1..5`, `stopper_1..2`—, para
  que el mapa y el programa del PLC sean los mismos en todas las plantas, y el config de
  cada una diga qué cámara ocupa cada posición (`inference.pipelines.<slot>.plc_prefix`).
  Las métricas ya salen del analyzer (`flow_ok`, `raised_ok`, `contact_ok`, `safety_ok` y los
  conteos de personas); falta la búsqueda `<prefijo>_<métrica>` en `_build_metric_registers()`
  de `main.py` —maquinaria: va al template—, el `max_age_s` de las filas de veredicto y una
  fila para `safety_ok`, que el mapa todavía no tiene. Hasta entonces esas filas quedan en 0.
  Del bloque 40101-40150 que escribe el PLC, la única fila es `ramp_state`.
- **La palabra de cada pipeline se arma pero no tiene dirección.** `formats/pipeline_status.py`
  y el cableado están: cada tick sale `<pipeline_slot>_state_bitfield` por cada slot de
  `inference.pipelines`, y se filtra contra el mapa como las de cámara. El mapa no las
  declara, así que no llegan al PLC; el candidato es uno de los libres de 3-50, cerca de los
  resultados que validan.
- De la salud de la óptica no falta nada: el módulo, el cableado, la sección
  `lens_health:` del config, la pestaña con la calibración por cámara y el bit al PLC
  están. Lo que queda es de cada instalación —calibrar cada cámara con el vidrio limpio,
  que es lo que llena `cameras.<slot>.lens_health.reference`—.
- **El área central de la vista de monitor.** La UI está completa y andando —nueve páginas,
  ocho pestañas de configuración, seis de diagnóstico— salvo un hueco a propósito: el
  widget que va en el centro del monitor lo pone el fork con `set_content()`. Cómo se toca
  eso está en `docs/ui.md`.
- **Del GPIO no falta código: falta probarlo contra un chip de verdad.** El controlador,
  sus dos palabras, el cableado, la sección `gpio:` y el diálogo están; la suite prueba el
  camino con hardware contra un doble de `gpiod` y el equipo de desarrollo corre en
  simulado. Lo que queda es de cada instalación: declarar en `gpio:` los offsets de su
  placa y verlos conmutar en el borne.
- El modelo del proyecto. El template trae el mock —detecciones sintéticas, sin
  framework— y los YOLO de ultralytics exportados a TensorRT (`yolo_det`, `yolo_seg`,
  `yolo_cls`), que corren el engine sin ultralytics y cargan desde bytes. Lo que falta de
  ellos es verlos andar en la Jetson con un engine de verdad: la suite prueba el pre y post
  proceso, no la pasada por la GPU. Un modelo de otro framework lo agrega el fork en
  `system/inference/models/` registrándolo en la fábrica; el pipeline y las métricas son
  los otros dos archivos que se reescriben.
- **De los motores de la Jetson, la app usa hoy el VIC y NVENC en los codecs `_hw` del
  RTSP, y NVDEC + VIC para decodificar las cámaras RTSP y los videos** con
  `decode.backend: nvdec`. La telemetría publica qué motor está en uso, leído de sysfs sin
  root. La decodificación por NVDEC falta verla andar en la Jetson con una cámara de
  verdad. Para un frame que ya está en numpy —el de una cámara GigE— el VIC y NVJPG no
  convienen: copiarlo al motor y de vuelta cuesta más de lo que ahorran. Las mediciones y
  el plan están en `.claude/plans/jetson-accelerators.md`.
- **Las vistas del decodificador falta verlas andar en la app, en la Jetson.** El corte,
  el apareo y sus reglas se midieron con un banco aparte
  (`.claude/plans/decoder-views-jetson-findings.md`); la prueba con el driver de la app es
  `manual_test/decoder_views/`. La pestaña de diagnóstico todavía no muestra el tamaño de
  las vistas ni `view_misses`, que hoy salen en el log y en el estado de la cámara.
- La captura por trigger de software está diseñada y diferida en
  `.claude/plans/software-trigger-capture.md`.
- **De la escritura del PLC falta la prueba contra un PLC de verdad.** Lo demás está y se
  probó con Modbus Poll contra la app (`manual_test/modbus_write/`). El disparo por GPIO no
  tiene código propio: es un `gpio_rose()` en `_on_signals_changed()` del fork. El plan, con
  lo decidido y lo descartado, está en `.claude/plans/plc-commands.md`.
- **El ground truth por fork está diseñado y postergado**: imágenes con el resultado
  esperado, versionadas en el repo del fork, y un comando que dice cuáles pasan. Ya existen
  las dos piezas en las que se apoya —el driver de video y la corrida de imágenes sueltas—;
  el diseño está en `.claude/plans/replay-and-ground-truth.md`.
- **El servidor de tests en la Jetson**, que correría la suite contra el hardware y la GPU
  de producción, está en pausa. Hoy todo corre en la máquina de desarrollo y lo que pide
  hardware sigue en `manual_test/`. La guía de partida es `.claude/plans/ci-testing-guide.md`.
- **De la licencia falta la mitad que no es código.** El subsistema está entero y cableado
  —cupo de cámaras, features por pipeline, vencimiento, huella, modo de puesta en marcha
  sin licencia, bit y reloj al PLC, pestaña de diagnóstico, chip de footer y cartel de
  arranque— pero le faltan dos cosas para servir de algo: la **clave pública real**, que la
  genera el repositorio de firma al compilar y hoy no la trae ningún build, y **compilar**
  (roadmap B3), sin lo cual la validación se saltea borrando un `if`. Falta además el dato
  de hardware que nadie puede sacar de acá: confirmar que una Jetson y un equipo de planta
  lleguen a las dos fuentes de huella que exige el piso. El diseño completo está en
  `.claude/plans/licensing.md`.
- **De la protección de los pesos falta lo mismo que de la licencia: lo que no es código.**
  El formato, el descifrado y la lectura desde el contrato están y se prueban sin GPU, pero
  hacen falta la **clave real de cada fork** —la genera y la custodia el repositorio de
  firma. **Compilar ya no es lo que falta** —`build/` arma el entregable con Nuitka, y
  compilado la clave queda adentro del binario y no en un `.py` suelto— pero sigue
  haciendo falta generarla en el repositorio de firma para cada cliente. El diseño está
  en `.claude/plans/model-protection.md` y lo operativo en `docs/model_protection.md`.
- Las próximas líneas de trabajo —visuales de configuración, lo que falta de la protección
  del entregable (hash del modelo, ahora que compilar ya no es lo pendiente) y
  rendimiento/despliegue (optimización en Jetson, Docker)— están en
  `.claude/plans/roadmap.md`, con qué hay que averiguar antes de empezar cada una.

## Dónde va lo que se escribe

- El contrato de un módulo → su docstring, en la misma edición que el código.
- El mapa, las decisiones y lo que falta → este archivo.
- Un documento con público propio —notas de puesta en marcha, un protocolo nuevo—
  → `docs/`. El mapa de registros ya vive ahí, y es generado: se edita el YAML.
- Cómo se tocan los atributos de la interfaz —colores, textos, medidas, una pestaña
  nueva— → `docs/ui.md`. No se repite en los docstrings de `ui/`: ellos apuntan ahí.
- Convenciones → las skills. No se copian acá.
- Cómo devolver una mejora de maquinaria al template —cuándo es un punto de extensión y
  cuándo un PR, y por qué los commits de maquinaria van separados desde el primer día—
  → la sección «Cómo devolver una mejora al template» del `README.md`.

Un subsistema gana carpeta propia cuando tiene más de un archivo; hasta entonces es
un archivo suelto en `system/`.
