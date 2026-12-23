# Tablero OS5 — Capacidades científicas y tecnológicas y estructura productiva del Perú

Tablero en Streamlit del Producto 5. Por defecto reproduce el informe (7 grandes sectores y los
parámetros de `main_OS5.do`). También abre el análisis a las **14 actividades del INEI**, que
suman exactamente los 7 sectores. Cada tabla se descarga en CSV o Excel. Los gráficos son **interactivos** (Plotly): al pasar el mouse se ven el nombre y el valor, se puede hacer zoom y el ícono de cámara descarga la figura en PNG.

## Secciones
| Sección | Contenido (identificador del informe) |
|---|---|
| Universo | Serie anual 2010-2025 (F01, F02), conciliación de artículos y solicitudes (T03, T04), series por sector |
| Sectores y VAB | Ciencia, tecnología y VAB por sector (T08); **artículos y solicitudes abiertos por división CIIU (2 dígitos)**: volumen, % del total y % dentro del sector, mapa interactivo sector → división y barras; serie del VAB (T27); correspondencia INEI 14 ↔ 7 sectores ↔ CIIU |
| Capacidades y RCA | Fórmulas, mapa de RCA sector × área ASJC o campo WIPO (F05), capacidades (T09), rankings (T10, T11) |
| Complejidad | Método paso a paso, complejidad de campos (F06, F07), complejidad heredada por sector (T13), F08 |
| Correspondencia | ICR (T14, F09), solicitudes por área (T15), distribución tecnológica (T16, F10), rezagos (T17) |
| Intensidad y alineamiento | IntCient, IntTec, IEC, IET, IACEP y tipología (T18, F12, F13), ventanas, perspectivas (T19) |
| Potencial y tipología | IPI y tipología de divisiones (T20, T23, F14) |
| Sensibilidad sin la 72 | Por qué y cuánto cambia la especialización sin la división 72 |
| Bases | Bases totales a nivel de registro, descarga en CSV, Excel o ZIP |

## Estructura
```
lanzar_app.ipynb  notebook: instala, arranca la app, enlace temporal y publicación en GitHub
app.py          tablero
os5lib.py       cálculos (réplica en Python de main_OS5.do)
catalogos.py    nombres cortos CIIU, áreas ASJC, 7 y 14 sectores
wipo35.py       concordancia IPC -> 35 campos WIPO (Schmoch)
prep_data.py    genera data/ desde los insumos del OS5
data/           bases en parquet que lee la app (~5 MB)
```

## Forma más fácil: el notebook
Abre `lanzar_app.ipynb` en Jupyter y ejecuta las celdas en orden. Las celdas 1-6 abren la app en tu PC
(y un enlace temporal); las celdas 7-10 suben la carpeta a GitHub y explican cómo publicarla en Streamlit.

## Correr en local (sin notebook)
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Publicar en Streamlit Community Cloud
1. Sube esta carpeta a un repositorio de GitHub (puede ser privado). Incluye `data/`; los
   insumos originales (`.dta`, `.xlsx`) no hacen falta.
2. En share.streamlit.io: *Create app* → elige el repositorio → *Main file path*: `app.py` → *Deploy*.
3. Para actualizar los datos, corre `python prep_data.py ruta/a/insumos`, haz commit de `data/` y la app se
   redespliega sola.

## Regenerar los datos
`prep_data.py` lee los mismos insumos que `main_OS5.do`: `base_articulos_P3.dta` (con las columnas
`sector_inei14/54`), `patentes.dta`, `fraccional.dta`, `7_pbi_act_econ_n14_kte_1994-2025.xlsx`,
`ipc4_to_isic_rev4_4.txt`, `ISIC_Rev4_Spanish.txt` y `etiqueta_ciiu_inei.xlsx`.

## Validación frente al informe
Con los parámetros oficiales, la app reproduce exactamente las Tablas 8 y 18 (participaciones,
IEC, IET, intensidades), las conciliaciones, la Tabla 15, la Tabla 17, el ICR (Tabla 14) y la
composición de la Tabla 20. En la dimensión tecnológica (campos WIPO, complejidad tecnológica,
ICap-T) puede haber diferencias de décimas, porque la concordancia IPC→WIPO se aplica a nivel
de subclase.
