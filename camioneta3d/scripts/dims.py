"""dims.py - medidas generales (metros).

Proporciones tomadas de la ficha tecnica oficial de la camioneta de referencia
(pickup grande doble cabina 5,5 pies, 2017-2020):
  distancia entre ejes 146,0 in (3708 mm), largo 231,9 in (5890 mm),
  ancho sin espejos 86,3 in (2192 mm), con espejos 96,8 in (2459 mm),
  alto 78,5 in (1994 mm), trocha 73,9 / 73,6 in (1877 / 1869 mm),
  voladizo delantero 37,1 in (942 mm), trasero 48,8 in (1240 mm),
  parachoques a la parte trasera de la cabina 155,9 in (3960 mm),
  neumatico LT315/70R17 (872,8 mm), llanta 17x8,5, piso de carga a 925 mm,
  caja: 1704 mm de largo en el piso, 544 mm de profundidad, 1285 mm entre pasos de rueda.
El diseno de la carroceria es propio (sin marcas ni piezas de la referencia).
"""
WB = 3.708
XF = WB / 2            # eje delantero
XR = -WB / 2           # eje trasero
TRACK_F = 1.877
TRACK_R = 1.869
TIRE_D = 0.8728
TIRE_R = TIRE_D / 2
TIRE_W = 0.315
WHEEL_Z = 0.427        # centro de rueda con la camioneta cargada (deflexion ~10 mm)
RIM_D = 17 * 0.0254
RIM_W = 8.5 * 0.0254

X_FRONT = XF + 0.942   # punta del parachoques delantero
# linea base del parachoques trasero: su cara sale ~12 mm sobre ella (front_end.rear_bumper), asi la
# punta queda a 1240 mm del eje trasero, como en la ficha
X_REAR = XR - 1.240 + 0.012
HALF_W = 2.192 / 2     # ancho en las salpicaderas
MIRROR_HALF_W = 2.459 / 2
ROOF_Z = 1.994

X_CAB_BACK = X_FRONT - 3.960
X_BED_FRONT = X_CAB_BACK - 0.028
X_TAILGATE = -3.000
Z_LOAD = 0.925
Z_RAIL = 1.468

# cabina
X_DOOR_F = 1.168       # junta delantera de la puerta delantera (abajo)
X_BPILLAR = 0.100      # junta entre puertas
X_DOOR_R_END = -0.930  # fin de la puerta trasera
Z_DOOR_BOT = 0.548
Y_CAB = 1.008          # costado de la cabina (bajo)

# arcos de rueda
ARCH_TOP = 0.995
ARCH_HALF = 0.565

# junta de panel
GAP = 0.0042
ROLL_R = 0.0022
