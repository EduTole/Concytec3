"""catalogos.py — nombres cortos y agrupaciones usados en el informe OS5."""

# Siete grandes sectores (g7), iguales a etiq_g7 del informe
G7 = {1: "Agro y pesca", 2: "Minería", 3: "Manufactura", 4: "Electricidad y agua",
      5: "Construcción", 6: "Comercio", 7: "Otros servicios"}


def g7_de_ciiu2(c):
    """División CIIU (texto 2 díg.) -> gran sector g7 (None para la 99)."""
    try:
        d = int(c)
    except (TypeError, ValueError):
        return None
    if d == 99:
        return None
    if d <= 3:
        return 1
    if d <= 9:
        return 2
    if d <= 33:
        return 3
    if d <= 39:
        return 4
    if d <= 43:
        return 5
    if d <= 47:
        return 6
    return 7


# 14 sectores INEI -> 7 grandes sectores (encaje exacto)
S14_A_G7 = {1: 1, 2: 1, 3: 2, 4: 3, 5: 4, 6: 5, 7: 6,
            8: 7, 9: 7, 10: 7, 11: 7, 12: 7, 13: 7, 14: 7}


def s14_de_s7_label(k):
    return S14_A_G7.get(int(k))


INEI14_CORTO = {
    1: "Agricultura", 2: "Pesca", 3: "Extracción (minería e hidrocarburos)", 4: "Manufactura",
    5: "Electricidad, gas y agua", 6: "Construcción", 7: "Comercio", 8: "Transporte",
    9: "Alojamiento y restaurantes", 10: "Telecomunicaciones", 11: "Servicios financieros",
    12: "Servicios prestados a empresas", 13: "Administración pública", 14: "Otros servicios",
}

ASJC = {
    10: "Multidisciplinaria", 11: "Ciencias agrícolas y biológicas", 12: "Artes y humanidades",
    13: "Bioquímica y genética", 14: "Negocios y gestión", 15: "Ingeniería química", 16: "Química",
    17: "Ciencias de la computación", 18: "Ciencias de la decisión", 19: "Ciencias de la Tierra",
    20: "Economía y finanzas", 21: "Energía", 22: "Ingeniería", 23: "Ciencias ambientales",
    24: "Inmunología y microbiología", 25: "Ciencia de materiales", 26: "Matemáticas",
    27: "Medicina", 28: "Neurociencia", 29: "Enfermería", 30: "Farmacología y toxicología",
    31: "Física y astronomía", 32: "Psicología", 33: "Ciencias sociales", 34: "Veterinaria",
    35: "Odontología", 36: "Profesiones de la salud",
}
# Ciencias sociales y humanidades (variante ssh = 0)
ASJC_SSH = {12, 14, 18, 20, 32, 33}

CIIU_CORTO = {
    "01": "Agricultura y ganadería", "02": "Silvicultura", "03": "Pesca y acuicultura",
    "05": "Carbón", "06": "Petróleo y gas", "07": "Minerales metalíferos",
    "08": "Otras minas y canteras", "09": "Servicios de apoyo a la minería",
    "10": "Productos alimenticios", "11": "Bebidas", "12": "Tabaco", "13": "Textiles",
    "14": "Prendas de vestir", "15": "Cuero y calzado", "16": "Madera", "17": "Papel",
    "18": "Impresión", "19": "Refinación de petróleo", "20": "Sustancias químicas",
    "21": "Productos farmacéuticos", "22": "Caucho y plástico", "23": "Minerales no metálicos",
    "24": "Metales comunes", "25": "Productos de metal", "26": "Informática y electrónica",
    "27": "Equipo eléctrico", "28": "Maquinaria y equipo", "29": "Vehículos automotores",
    "30": "Otro equipo de transporte", "31": "Muebles", "32": "Otras manufacturas",
    "33": "Reparación de maquinaria", "35": "Electricidad y gas", "36": "Agua",
    "37": "Aguas residuales", "38": "Desechos", "39": "Descontaminación",
    "41": "Edificios", "42": "Ingeniería civil", "43": "Construcción especializada",
    "45": "Comercio de vehículos", "46": "Comercio al por mayor", "47": "Comercio al por menor",
    "49": "Transporte terrestre", "50": "Transporte acuático", "51": "Transporte aéreo",
    "52": "Almacenamiento", "53": "Correo y mensajería", "55": "Alojamiento",
    "56": "Restaurantes", "58": "Edición", "59": "Cine, video y música",
    "60": "Radio y televisión", "61": "Telecomunicaciones", "62": "Programación informática",
    "63": "Servicios de información", "64": "Servicios financieros", "65": "Seguros y pensiones",
    "66": "Auxiliares financieros", "68": "Inmobiliarias",
    "69": "Actividades jurídicas y de contabilidad", "70": "Consultoría de gestión",
    "71": "Arquitectura e ingeniería", "72": "Investigación y desarrollo",
    "73": "Publicidad", "74": "Otras actividades profesionales", "75": "Veterinaria",
    "77": "Alquiler", "78": "Empleo", "79": "Agencias de viaje", "80": "Seguridad",
    "81": "Servicios a edificios", "82": "Apoyo de oficina", "84": "Administración pública",
    "85": "Enseñanza", "86": "Salud", "87": "Atención en instituciones",
    "88": "Asistencia social", "90": "Artes", "91": "Bibliotecas y museos",
    "92": "Juegos de azar", "93": "Deportes y recreación", "94": "Asociaciones",
    "95": "Reparación de enseres", "96": "Servicios personales",
    "97": "Hogares como empleadores", "98": "Hogares productores", "99": "Extraterritoriales",
}
