# Camioneta 3D — pickup doble cabina de diseño propio

Modelo 3D realista de una pickup doble cabina de alto desempeño, hecho **desde cero con código**
(Blender 5.2 + Python, render con Cycles) para piezas publicitarias de Technical Work.

Tomé como referencia el diseño de una pickup de alto desempeño de 2.ª generación (2017-2020) y sus
**medidas reales**, pero el vehículo es **original**: no lleva logos, nombres ni piezas de ninguna
marca. En la parrilla y el portalón dice **TECHNICAL** (se cambia con un parámetro, ver abajo).

## Imágenes

Todas en 1080×1350 (4:5, formato de publicación de Instagram/Facebook), en `renders/`:

| Estudio blanco | Noche (luces encendidas) |
| --- | --- |
| `estudio_heroe.jpg` — 3/4 delantero | `noche_frontal.jpg` — frente, como la foto de referencia |
| `estudio_frontal.jpg` — frente | `noche_heroe.jpg` — 3/4 delantero |
| `estudio_trasera34.jpg` — 3/4 trasero | `noche_faro.jpg` — faro encendido |
| `estudio_perfil.jpg` — perfil | |
| `estudio_rueda.jpg` — rueda y suspensión | |
| `estudio_faro.jpg` — faro y parrilla | |
| `estudio_cola.jpg` — foco trasero y portalón | |

Las de la versión 1 (con el frente anterior) quedan en `renders/v1/`.

## Medidas (iguales a la referencia real)

| Medida | Referencia (ficha técnica 2019) | Modelo |
| --- | --- | --- |
| Distancia entre ejes | 3708 mm | 3708 mm |
| Largo total | 5890 mm | 5890 mm de parachoques a parachoques (6016 mm con el gancho del cabrestante) |
| Ancho (en las salpicaderas) | 2192 mm | 2203 mm |
| Ancho con espejos | 2459 mm | 2459 mm |
| Alto | 1994 mm | 1994 mm (2096 mm con la barra LED) |
| Trocha delantera / trasera | 1877 / 1869 mm | 1877 / 1869 mm |
| Neumáticos | LT315/70R17 (873 mm) | LT315/70R17, con la huella aplastada por el peso |
| Llantas | 17 × 8,5" | 17 × 8,5" con aro beadlock |
| Voladizo delantero / trasero | 942 / 1240 mm | 942 / 1240 mm (a la cara de cada parachoques) |
| Caja: ancho interior / profundidad | 1656 / 544 mm | 1656 / 543 mm |
| Altura de carga | 925 mm | 925 mm |

## Cómo está hecho (para que no se vea "cuadrado")

Seguí el método de los diseñadores de autos (superficies **Clase A**, como en Autodesk Alias), no el
de una caja con bordes biselados:

- Cada panel nace de **secciones transversales** con curvatura continua (C2), que se barren a lo
  largo del auto. Así las **líneas de carácter** (hombro marcado a lo largo de guardabarros, puertas
  y caja, domo del capó, salpicaderas) atrapan la luz y el ojo las sigue.
- Los paneles son piezas separadas, con **juntas reales de 4 mm** y bordes doblados hacia adentro
  (como la chapa estampada), así cada puerta, el capó y el portalón se leen como piezas.
- Unos 3,8 millones de triángulos: parrilla de panal real con letras en relieve de aluminio
  satinado (las mismas del portalón), faros en forma de ojo (ver abajo); tres
  luces ámbar en la parrilla; neblineros LED; parachoques de acero con ganchos naranjos y esquinas
  traseras con pisaderas de goma; protector inferior de aluminio; salpicaderas apernadas; espejos
  bicolor (tapa color carrocería y carcasa negro piano); manillas; pisaderas; limpiaparabrisas;
  focos traseros con tres barras LED, luz de retroceso y ámbar; tercera luz de freno; cámara y
  manilla del portalón; patente;
  sensores de estacionamiento; enganche con pasador; neumáticos con banda de rodado y flancos
  detallados; llantas beadlock con pernos; frenos con disco, caliper naranjo y guardapolvo; chasis completo
  (largueros, suspensión delantera de doble horquilla con resortes naranjos y amortiguadores con
  depósito, eje trasero con ballestas, cardanes, escape doble, rueda de repuesto) e interior
  (tablero, volante, asientos con ribete naranjo, consola, puertas, techo).

Colores de marca: naranjo `#F06E30` (ganchos, calipers, resortes, depósitos de amortiguador,
ribetes de los asientos, tablas de rescate) y azul `#336799` (patente). Medidos en las fotos de
estudio de la versión 2, en la parte iluminada: ganchos, argolla del enganche y tablas a ΔE00 0,3-3,2
del naranjo de marca (la mayoría bajo 2); el "WORK" de la patente a 1,7-4,8, y el azul de la patente
a 2,1-3,0 en el frontal y el faro. Pintura gris oscuro metalizado con barniz.

**Detalles cambiados respecto de la referencia:** nombre propio en parrilla y portalón, frente
redondeado con faros en forma de ojo, salpicaderas negras apernadas a la vista, firma de tres barras
LED atrás, espejos bicolor, llantas beadlock, accesorios todo terreno y detalles de color de marca.

### Frente (versión 2)

El frente de la primera versión se veía cuadrado. Ahora:

- **El capó termina en una curva que mira hacia abajo:** desde 75 cm antes del canto la superficie
  cae cada vez más (curva de potencia 3) y entra en la cara a unos 28°, con un borde enrollado. El
  hombro de los guardabarros sigue la misma línea y se redondea hacia adelante, así las esquinas de
  arriba del frente quedan redondas.
- **La cara se curva en planta** (radio de 3,7 m a la altura de los faros y 4,6 m abajo, con
  esquinas de 0,15-0,24 m), en vez de ser una pared plana.
- **Faros como un ojo humano:** lagrimal junto a la parrilla, esquina exterior en punta que sube y
  dobla la esquina, párpado de arriba más arqueado que el de abajo y metido bajo la "ceja" del capó.
  Adentro: fondo de plata satinada (el blanco del ojo), proyector redondo como iris (aro de cromo oscuro, lente
  esférica y aro cromado), guía de luz diurna a lo largo del párpado de arriba y una banda ámbar con
  siete LED en el de abajo. Diseño propio.
- **Parachoques esculpido en "V"** visto de lado: la cara de arriba (patente y neblineros) mira un
  poco al suelo y la de abajo se recoge hacia atrás (ángulo de ataque), con las puntas que suben y
  se van hacia atrás. Tomas de aire con panal bajo los ojos, como pómulos.

### Accesorios (`scripts/accessories.py`)

Todos genéricos, sin marcas, con medidas de piezas reales:

- **Cabrestante:** guía "hawse" de aluminio de 254 mm con ranura de 152 × 32 mm y embudo, placa de
  montaje con pernos, cuerda sintética de 10 mm, tope de goma y gancho forjado naranja con pestillo.
- **Barra LED curva** de doble fila (~1,3 m, 74 copas cromadas) sobre el techo, con aletas de
  disipación atrás, mica, tapas y patas apernadas con pies de goma.
- **Focos auxiliares** cúbicos de 3" en la base de los pilares A, con horquilla y escuadra en L:
  caja con aletas, bisel, cuatro copas con LED y mica. De noche (`--barra 1`) brillan los LED y las
  copas enteras (con solo el chip de 5,6 mm se veían apagados).
- **Parrilla de carga** a la altura de la cabina (tubo de 40 × 40 mm, cartelas y pletinas de
  amarre) sobre **torres de montaje** de 56 mm apernadas al riel de la caja (placa con dos pernos,
  cuerpo con tapa escalonada y perno de la mordaza), con **dos tablas de rescate naranjas** de
  plástico mate (nervios en V, asas y pasadores con perilla) en el costado izquierdo.
- **Tapa del portalón:** plástico negro texturado sobre el canto de arriba, como en las camionetas
  de trabajo (`details_rear.tailgate_cap`).
- **Faldones de barro** detrás de las cuatro ruedas, con letras naranjas y pletina de peso.
- `rack_cargo(..., can=True)` agrega un bidón azul de 20 L (queda fuera de las fotos porque
  sobresale ~6 cm del ancho de la caja).

## Uso

Requiere Blender 5.2 (o el módulo `bpy` 5.2.3 de Python) y `numpy`, `scipy`, `triangle`, `pillow`.

```bash
cd scripts
# armar el modelo (~1 min) -> .blend
python build_truck.py camioneta.blend
python build_truck.py camioneta.blend --clay          # versión arcilla para revisar formas
# fotos en estudio blanco (las 7 tomas) a 1080x1350 con 96 muestras
python render_final.py camioneta.blend ../renders_png heroe,frontal,trasera34,perfil,rueda,faro,cola 1080x1350 96
# versión de noche con luces encendidas (el faro con 512 muestras: la cabina queda en penumbra y
# con 128 el eliminador de ruido dejaba una textura de laberinto sobre los asientos)
# (--barra 1 enciende también la barra LED del techo y los focos de los pilares;
#  COPA_K=6 es el brillo de las copas de esos focos)
python render_final.py camioneta.blend ../renders_png frontal,heroe 1080x1350 128 --noche --luces 1 --barra 1
python render_final.py camioneta.blend ../renders_png faro 1080x1350 512 --noche --luces 1 --barra 1
# exportar a .glb (visores 3D, web, otros programas)
python export_glb.py camioneta.blend camioneta.glb
# escenas listas para abrir en Blender y renderizar con F12 (no renderiza; la carpeta "-" no se usa)
python render_final.py camioneta.blend - heroe 1080x1350 96 --guardar camioneta_estudio_blanco.blend
python render_final.py camioneta.blend - heroe 1080x1350 128 --noche --luces 1 --barra 1 --guardar camioneta_noche.blend
```

- **Texto de la parrilla y el portalón:** `build(text='TECHNICAL')` en `build_truck.py`.
- **Color de la pintura:** `build(paint_color=(r, g, b))` (lineal) o `render_final.py ... --paint r,g,b`.
- **Estudio blanco** (`studio.py`): ciclorama real, banco de luz cenital, tiras de luz con
  degradado (de una sola cara y con puntas suaves) y banderas negras que giran con el auto: dibujan
  los brillos de la pintura sin franjas duras. El fondo sale blanco en la foto, pero en los reflejos
  la parte baja se ve más oscura (la pintura, los neumáticos y los plásticos negros conservan su
  color) y la parte alta clara (capó y techo se ven como bajo un techo de luz). A través de los
  vidrios el fondo se ve con el blanco justo: detrás de un vidrio oscuro queda gris oscuro, como en
  un estudio real. Los vidrios y las micas de los faros no reflejan las tiras suaves (como con un
  polarizador; `TS_EXCL=` lo desactiva): la mica del faro se veía empañada y la base de las
  ventanas, con un velo. Vista Khronos PBR Neutral.
- **Ajustes por toma** (`SHOTS` en `render_final.py`):
  - `strips`: tira con degradado (`soft`, en casi todas; las tiras finas `hard` se veían como
    franjas pintadas) o sin tiras (`off`, en el frontal: de frente se reflejaban como una raya
    blanca junto a los faros).
  - `ts_k`: intensidad de la tira (0,7 en el perfil).
  - `pol`: polarizador de los vidrios (0,06 en el frontal y el faro; el parabrisas queda cerca del
    ángulo de Brewster y un polarizador real borra el reflejo del banco de luz).
  - `ts_excl`: objetos que no reflejan las tiras suaves (por omisión `Vidrios`; en el héroe también
    `Luces`, para que el faro cercano conserve su fondo negro como el otro, y `Accesorios` en el héroe
    y el faro, para que la mica de la barra LED no se vea lavada).
  - El acercamiento del faro usa un teleobjetivo de 85 mm desde 5,7 m: con 55 mm la punta del ojo
    lejano entraba por el borde del cuadro como una cuña blanca.
  - `cen_excl`: objetos que no reflejan el banco de luz cenital (`Carroceria` en el frontal y el
    perfil: de frente la nariz curva del capó lo reflejaba entero como una franja blanca, y de perfil
    el canto del capó y el techo se fundían con el fondo).
  - `board_k`: brillo de las tablas de rescate en el estudio blanco (0,65 en el héroe, donde quedan
    de frente al relleno y se lavaban a salmón).
  - `refl_k`: cuánto se refleja la parte baja del estudio (0,10 en el faro, como una bandera negra
    al costado; si no, el costado rasante se veía plateado).

  Como haría un retocador, en el estudio los espejos no se reflejan en la pintura.
- **Noche**: piso y pared negros brillantes, luz cenital, luz fría desde el lado de la cámara,
  contraluces y dos tiras suaves de 20 m que solo se reflejan en el auto (light linking de Cycles:
  la curva del estudio las reflejaba como dos arcos blancos en los bordes de la toma). `TN_LL=0`
  lo desactiva.
- `--border x0,y0,x1,y1` renderiza solo un recorte de la foto (para revisar un detalle rápido).
  `--pol`, `--strips`, `--refl` y `--reflhi` cambian esos ajustes en todas las tomas.

## Abrir en Blender

Los `.blend` y el `.glb` no se guardan en el repositorio (pesan 61-74 MB): se arman con los comandos
de arriba.

- **Escenas listas** (`--guardar`): el auto con el estudio, las luces, la cámara de la toma héroe y
  los mismos ajustes de las imágenes finales. Se abren en Blender 5.2 o más nuevo y se renderizan
  con **F12**; la foto se guarda con *Image > Save As*.
  - **Tarjeta de video:** *Edit > Preferences > System > Cycles Render Devices > OptiX*, y marcar la
    tarjeta. La escena ya viene en GPU; sin tarjeta configurada, Cycles usa el procesador.
  - **Otro ángulo:** el auto, las tiras de luz y las banderas van sobre el objeto `Tornamesa`.
    Girarlo (tecla R, luego Z y los grados) muestra otro lado del auto con la misma luz. Las tomas de
    las fotos finales tienen ajustes propios: se arman con `render_final.py`, cambiando `heroe` por
    `frontal`, `perfil`, etc.
- **`.glb`**: solo el auto, en glTF binario, para visores 3D, la web u otros programas.

## Archivos

| Archivo | Contenido |
| --- | --- |
| `scripts/dims.py` | medidas reales del vehículo |
| `scripts/geo.py` | biblioteca de superficies: secciones, superficies maestras, bordes doblados, juntas |
| `scripts/body_front.py`, `body_cab.py`, `body_bed.py` | carrocería: guardabarros y capó, cabina y puertas, caja y portalón |
| `scripts/face.py`, `front_end.py`, `details_front.py` | frente: fascia, faros, parrilla, letras, parachoques, neblineros, ganchos |
| `scripts/flares.py`, `details_body.py`, `details_rear.py` | salpicaderas, espejos, manillas, pisaderas, focos y cola (con la tapa del portalón) |
| `scripts/accessories.py` | accesorios: cabrestante, barra LED, focos de pilar, parrilla de carga con torres de montaje, tablas de rescate, faldones |
| `scripts/wheels.py`, `chassis.py`, `interior.py` | ruedas, chasis y suspensión, interior |
| `scripts/materials.py` | materiales (pintura metalizada con barniz, vidrios, micas, LED, goma) |
| `scripts/studio.py`, `render_final.py` | estudio blanco y de noche, cámaras y render |
| `scripts/export_glb.py` | exportación a glTF binario |

## Fuentes de las medidas

- Ford Media, *2019 Ford F-150 Raptor Technical Specifications* (PDF):
  https://media.lincoln.com/content/dam/fordmedia/North%20America/US/product/2019/f-150/2019-ford-raptor-tech-specs.pdf
- Catálogo F-150 2019: https://cdn.dealereprocess.org/cdn/brochures/ford/2019-f150.pdf
- Auto123: https://www.auto123.com/en/specs/ford/f-150/ford-f-150-2019-raptor-4wd-supercrew-55
- J.D. Power: https://www.jdpower.com/cars/2017/ford/f150/crew-cab-raptor-4wd/specs
- Edmunds: https://www.edmunds.com/ford/f-150/2020/trims/
- Truck Dimensions: https://truckdimensions.com/database/ford/f150-raptor-2/supercrew

Las marcas citadas pertenecen a sus dueños y se usan solo como referencia de medidas; el modelo no
reproduce logos ni elementos de marca.
