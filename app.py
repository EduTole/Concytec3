"""
app.py — Tablero del Producto 5 (OS5): capacidades científicas y tecnológicas
vinculadas a la estructura productiva del Perú.

Ejecutar:   streamlit run app.py
Datos:      carpeta data/ (generada con prep_data.py a partir de los insumos del OS5)

Por defecto muestra exactamente la versión del informe (7 grandes sectores y los
parámetros de main_OS5.do). Las opciones de la barra lateral permiten abrir el
análisis a las 14 actividades del INEI y probar variantes; cualquier cambio respecto
del informe se señala con un aviso.
"""
import io
import zipfile

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import os5lib as L
import wipo35
from catalogos import ASJC, G7, INEI14_CORTO, S14_A_G7  # noqa: F401

st.set_page_config(page_title="OS5 · Capacidades CTI y estructura productiva", layout="wide")

NAR, AZUL, VERDE, GRIS, ESP = "#E87722", "#1F588C", "#1B7837", "#787878", "#BEBEBE"
AZUL_CLARO = "#8FB3D4"
PALETA = px.colors.qualitative.Safe + px.colors.qualitative.Pastel


# =============================================================================
# Utilidades
# =============================================================================
@st.cache_data(show_spinner=False)
def datos():
    return L.cargar()


def clave(P):
    return tuple(sorted((k, tuple(v) if isinstance(v, (list, tuple)) else v) for k, v in P.items()))


def _P(k):
    return dict(k)


@st.cache_data(show_spinner="Calculando…")
def c_base(k):
    return L.base_metodoA(datos(), _P(k))


@st.cache_data(show_spinner="Calculando capacidades…")
def c_sectores(k):
    return L.sectores(datos(), _P(k), c_base(k))


@st.cache_data(show_spinner="Calculando complejidad…")
def c_cx_campos(k, red):
    return L.complejidad_campos(datos(), _P(k), red)


@st.cache_data(show_spinner=False)
def c_cx_sectores(k, nivel):
    return L.complejidad_sectores(datos(), _P(k), nivel, c_cx_campos(k, "S")[0], c_cx_campos(k, "T")[0])


@st.cache_data(show_spinner=False)
def c_icr(k):
    return L.icr(datos(), _P(k), c_base(k))


@st.cache_data(show_spinner=False)
def c_potencial(k):
    return L.potencial(datos(), _P(k), c_sectores(k)[0], c_cx_sectores(k, "ciiu2"), c_icr(k))


@st.cache_data(show_spinner=False)
def c_matriz(k, nivel, a1, a2):
    return L.matriz_sector(datos(), _P(k), nivel, (a1, a2))


@st.cache_data(show_spinner=False)
def c_rca(k, nivel, dim):
    return L.rca_sector_campo(datos(), _P(k), nivel, dim)


def a_excel(tablas):
    b = io.BytesIO()
    with pd.ExcelWriter(b, engine="openpyxl") as w:
        for nombre, df in tablas.items():
            df.to_excel(w, sheet_name=str(nombre)[:31], index=False)
    return b.getvalue()


@st.cache_data(show_spinner=False, max_entries=20)
def _csv(df):
    return df.to_csv(index=False).encode("utf-8-sig")


def descargas(df, nombre, key=None):
    c1, c2, _ = st.columns([1, 1, 6])
    c1.download_button("⬇ CSV", _csv(df), f"{nombre}.csv", "text/csv", key=f"csv_{key or nombre}")
    if len(df) <= 20000:
        c2.download_button("⬇ Excel", a_excel({nombre: df}), f"{nombre}.xlsx", key=f"xls_{key or nombre}")
    elif c2.button("Preparar Excel", key=f"px_{key or nombre}"):
        c2.download_button("⬇ Excel", a_excel({nombre: df}), f"{nombre}.xlsx", key=f"xls_{key or nombre}")


def figura(fig, nombre, key=None, alto=None, titulo=None):
    """Muestra un gráfico interactivo de Plotly: al pasar el mouse se ven el nombre y el valor.
    El ícono de cámara (arriba a la derecha del gráfico) lo descarga como PNG."""
    fig.update_layout(
        template="simple_white", font=dict(size=12), hovermode="closest",
        hoverlabel=dict(bgcolor="white", font_size=12),
        margin=dict(l=10, r=10, t=50 if (titulo or fig.layout.title.text) else 20, b=10),
        legend=dict(font=dict(size=11)),
    )
    if titulo:
        fig.update_layout(title=dict(text=titulo, font=dict(size=14)))
    if alto:
        fig.update_layout(height=alto)
    st.plotly_chart(fig, key=f"fig_{key or nombre}", config={
        "displaylogo": False,
        "toImageButtonOptions": {"filename": nombre, "format": "png", "scale": 2},
        "modeBarButtonsToRemove": ["lasso2d", "select2d"],
    })


def fmt_es(x, dec=0):
    """Número con espacio como separador de miles (estilo del informe)."""
    return f"{x:,.{dec}f}".replace(",", " ")


def barras_h(df, y, series, colores, titulo, xlab, nombre, fmt=".1f", texto=False, alto=None, extra=None):
    """Barras horizontales agrupadas con valor y nombre al pasar el mouse.
    series: {columna: etiqueta}; extra: {columna: etiqueta} que se muestran también en el recuadro."""
    fig = go.Figure()
    extra = extra or {}
    cd = df[list(extra)].values if extra else None
    ext = "".join(f"<br>{lab}: %{{customdata[{i}]:,.1f}}" for i, lab in enumerate(extra.values()))
    for (col, lab), color in zip(series.items(), colores):
        fig.add_trace(go.Bar(
            y=df[y], x=df[col], name=lab, orientation="h", marker_color=color, customdata=cd,
            text=df[col].map(lambda v: f"{v:{fmt}}" if pd.notna(v) and abs(v) >= 0.05 else "") if texto else None,
            textposition="outside", textfont=dict(size=10),
            hovertemplate=f"<b>%{{y}}</b><br>{lab}: %{{x:{fmt}}}{ext}<extra></extra>"))
    fig.update_layout(barmode="group", xaxis_title=xlab, yaxis_title=None,
                      legend=dict(orientation="h", y=-0.12 if len(df) > 10 else -0.25),
                      yaxis=dict(categoryorder="array", categoryarray=list(df[y]), autorange="reversed"))
    figura(fig, nombre, alto=alto or max(320, 30 * len(df) * max(1, len(series) / 2) + 120), titulo=titulo)


def dispersion(df, x, y, nombre_col, titulo, xlab, ylab, nombre, color=None, size=None, log_x=False, log_y=False,
               hover=None, etiquetas=True, lineas=None, alto=560, color_map=None, simbolo=None):
    """Gráfico de dispersión interactivo: el recuadro muestra el nombre de la división y sus valores."""
    hover = hover or {}
    d = df.copy()
    d["_etq"] = d[nombre_col] if etiquetas is True else (d[etiquetas] if isinstance(etiquetas, str) else "")
    fig = px.scatter(d, x=x, y=y, color=color, size=size, symbol=simbolo, text="_etq", hover_name=nombre_col,
                     hover_data={**{k: v for k, v in hover.items()}, x: ":.2f", y: ":.2f", "_etq": False,
                                 **({size: False} if size and size not in hover else {}),
                                 **({color: True} if color else {})},
                     log_x=log_x, log_y=log_y, color_discrete_map=color_map,
                     color_discrete_sequence=PALETA, labels={x: xlab, y: ylab})
    fig.update_traces(textposition="top center", textfont=dict(size=9, color="#444"),
                      marker=dict(line=dict(width=0.5, color="white"), opacity=0.8))
    for tr in fig.data:                                   # "Etiqueta: valor" en vez de "Etiqueta=valor"
        if tr.hovertemplate:
            tr.hovertemplate = tr.hovertemplate.replace("=%{", ": %{")
    for eje, v in (lineas or []):
        (fig.add_vline if eje == "x" else fig.add_hline)(v, line_dash="dash", line_color="#999", line_width=1)
    fig.update_layout(legend=dict(title=None))
    figura(fig, nombre, alto=alto, titulo=titulo)


def tabla(df, nombre, fmt=None, key=None, alto=None):
    st.dataframe(df.style.format(fmt or {}, na_rep=""), width="stretch", hide_index=True, height=alto or "auto")
    descargas(df, nombre, key)


def nota(txt):
    st.caption(txt)


# =============================================================================
# Barra lateral: vista y parámetros
# =============================================================================
try:
    D = datos()
except FileNotFoundError as e:
    st.error(f"**Faltan los datos de la app.** {e}")
    st.markdown("En GitHub, el repositorio debe tener esta estructura:\n\n"
                "```\napp.py\nos5lib.py\ncatalogos.py\nwipo35.py\nrequirements.txt\n"
                "data/\n   art.parquet\n   ciiu.parquet\n   pat.parquet\n   pat_ciiu.parquet\n"
                "   pat_ipc.parquet\n   puente.parquet\n   vab14.parquet\n   vab_tot.parquet\n```\n"
                "Para subir la carpeta: en el repositorio, **Add file → Upload files** y **arrastre la carpeta "
                "`data` completa** desde el explorador de archivos (si se eligen los archivos uno por uno, GitHub "
                "no crea la carpeta).")
    st.stop()
OF = L.PARAM

st.sidebar.title("OS5 · Tablero")
nivel = st.sidebar.radio("Vista sectorial", ["g7", "s14"], format_func=lambda x: L.NIVELES[x],
                         help="7 grandes sectores = informe. 14 actividades del INEI = apertura del tablero; "
                              "suman exactamente los 7 sectores.")
NIV = L.NIVELES[nivel]

with st.sidebar.expander("Periodo", expanded=False):
    a1, a2 = st.slider("Años del análisis", 2010, 2025, (OF["anio_ini"], OF["anio_fin"]))
    st.caption("Informe: 2010-2024 (2025 es año especial y se reporta aparte).")

with st.sidebar.expander("Opciones metodológicas", expanded=False):
    excl72 = st.checkbox("Excluir la división 72 (Investigación y desarrollo)", OF["excluir72"])
    alp = st.radio("Perspectiva de asignación de patentes", [False, True],
                   format_func=lambda x: "ALP sin restringir" if x else "Fabricante (informe)", index=0)
    pat_baja = st.checkbox("Incluir solicitudes de baja confianza", OF["pat_baja"])
    pat_dup = st.checkbox("Incluir posibles duplicados", OF["pat_dup"])
    pat_otor = st.checkbox("Solo solicitudes otorgadas", OF["pat_otor"])
    modal = st.selectbox("Modalidad", [0, 1, 2], format_func={0: "Todas (informe)", 1: "Solo invención",
                                                               2: "Solo modelos de utilidad"}.get)
    scoremin = st.selectbox("Artículos por puntaje del modelo", [1, 2, 3],
                            format_func={1: "Todos (informe)", 2: "Puntaje ≥ p10", 3: "Puntaje ≥ p50"}.get)
    ssh = st.checkbox("Incluir ciencias sociales y humanidades", OF["ssh"])
    rca_u = st.number_input("Umbral de RCA", 0.5, 2.0, float(OF["rca_u"]), 0.1)
    mult = st.number_input("Múltiplo de N efectivo", 1.0, 5.0, float(OF["mult"]), 0.5)
    min_cel = st.number_input("Mínimo de registros por celda", 1, 30, int(OF["min_cel"]), 1)

P = dict(OF, excluir72=excl72, alp=alp, pat_baja=pat_baja, pat_dup=pat_dup, pat_otor=pat_otor,
         modal=modal, scoremin=scoremin, ssh=ssh, rca_u=rca_u, mult=mult, min_cel=min_cel)
K = clave(P)
distinto = [k for k in P if P[k] != OF[k]] + (["periodo"] if (a1, a2) != (OF["anio_ini"], OF["anio_fin"]) else [])

st.sidebar.markdown("---")
if distinto:
    st.sidebar.warning("Parámetros distintos del informe: " + ", ".join(distinto))
else:
    st.sidebar.success("Parámetros oficiales del informe")
st.sidebar.caption("Fuentes: Scopus (Producto 3), INDECOPI (Producto 4), INEI (VAB a precios de 2007). "
                   "Elaboración: DIE-CONCYTEC.")

st.title("Capacidades científicas y tecnológicas y estructura productiva del Perú")
st.markdown(f"**Vista:** {NIV} · **Periodo:** {a1}-{a2}"
            + ("  ·  ⚠️ *Parámetros distintos del informe*" if distinto else "  ·  ✅ *Versión del informe*"))

SECCIONES = ["Universo", "Sectores y VAB", "Capacidades y RCA", "Complejidad", "Correspondencia",
             "Intensidad y alineamiento", "Potencial y tipología", "Sensibilidad sin la 72", "Bases"]
SEC = st.segmented_control("Sección", SECCIONES, default="Universo", label_visibility="collapsed") or "Universo"

# =============================================================================
# 1. Universo
# =============================================================================
if SEC == SECCIONES[0]:
    st.subheader("Universo de datos del estudio")
    st.markdown("Periodo principal **2010-2024** en dos ventanas (2010-2017 y 2018-2024). **2025** es un año "
                "especial: las solicitudes llegan al corte del 31/10/2025 y los artículos aún se indexan; se "
                "reporta aparte y no entra en los indicadores. En todas las tablas, 2010-2024 + 2025 = total.")
    art, pat = D["art"], D["pat"]
    ppa, ppp = art["year"].between(2010, 2024), pat["year"].between(2010, 2024)
    c = st.columns(5)
    c[0].metric("Artículos (P3)", f"{len(art):,}".replace(",", " "))
    c[1].metric("Artículos 2010-2024", f"{ppa.sum():,}".replace(",", " "))
    c[2].metric("Solicitudes (P4)", f"{len(pat):,}".replace(",", " "))
    c[3].metric("Solicitudes 2010-2024", f"{ppp.sum():,}".replace(",", " "))
    c[4].metric("Modelos de utilidad", f"{100 * (pat.modalidad == 2).mean():.1f} %")

    s = L.serie_anual(D)
    col1, col2 = st.columns(2)
    with col1:
        fig = go.Figure(go.Bar(
            x=s["Año"], y=s["Artículos"], marker_color=[NAR if y <= 2024 else ESP for y in s["Año"]],
            text=[fmt_es(v) for v in s["Artículos"]], textposition="outside", textfont=dict(size=9),
            hovertemplate="<b>%{x}</b><br>Artículos: %{y:,}<extra></extra>"))
        fig.add_vline(2017.5, line_dash="dash", line_color="#aaa", line_width=1)
        fig.add_vline(2024.5, line_color="#666", line_width=1)
        fig.update_xaxes(dtick=1, tickangle=-45)
        figura(fig, "F01_articulos_anio", alto=380, titulo="F01. Artículos con afiliación peruana por año")
    with col2:
        mu = s["Solicitudes"] - s["Patentes de invención"]
        fig = go.Figure()
        fig.add_trace(go.Bar(x=s["Año"], y=s["Patentes de invención"], name="Patentes de invención",
                             marker_color=[AZUL if y <= 2024 else "#999" for y in s["Año"]],
                             customdata=s["Solicitudes"],
                             hovertemplate="<b>%{x}</b><br>Patentes de invención: %{y:,}<br>Total: %{customdata:,}<extra></extra>"))
        fig.add_trace(go.Bar(x=s["Año"], y=mu, name="Modelos de utilidad",
                             marker_color=[AZUL_CLARO if y <= 2024 else ESP for y in s["Año"]],
                             customdata=s["Solicitudes"], text=s["Solicitudes"], textposition="outside",
                             textfont=dict(size=9),
                             hovertemplate="<b>%{x}</b><br>Modelos de utilidad: %{y:,}<br>Total: %{customdata:,}<extra></extra>"))
        fig.add_vline(2017.5, line_dash="dash", line_color="#aaa", line_width=1)
        fig.add_vline(2024.5, line_color="#666", line_width=1)
        fig.update_layout(barmode="stack", legend=dict(orientation="h", y=-0.25))
        fig.update_xaxes(dtick=1, tickangle=-45)
        figura(fig, "F02_solicitudes_anio", alto=380, titulo="F02. Solicitudes por año y modalidad")
    tabla(s, "serie_anual_articulos_solicitudes")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**T03. Conciliación del universo de artículos**")
        tabla(L.conciliacion_articulos(D), "T03_conciliacion_articulos", {c: "{:,.0f}" for c in ["2010-2024", "2025", "Total"]})
    with c2:
        st.markdown("**T04. Conciliación del universo de solicitudes**")
        tabla(L.conciliacion_patentes(D), "T04_conciliacion_patentes", {c: "{:,.0f}" for c in ["2010-2024", "2025", "Total"]})

    st.markdown(f"**Artículos y solicitudes por año y sector ({NIV})**")
    aa = L.agrega_nivel(L.articulos(D, P, periodo=None), nivel, D).groupby(["year", "sector"]).size().unstack(fill_value=0)
    pp = L.agrega_nivel(L.pat_ciiu(D, P, periodo=None), nivel, D).groupby(["year", "sector"])["peso"].sum().unstack(fill_value=0)
    for nom, x, col in (("Artículos", aa, "art"), ("Solicitudes (fraccional)", pp, "pat")):
        x.columns = [L.etiqueta(nivel, k, D) for k in x.columns]
        lg = x.reset_index().melt(id_vars="year", var_name="Sector", value_name="Valor")
        lg["% del año"] = 100 * lg["Valor"] / lg.groupby("year")["Valor"].transform("sum")
        fig = px.bar(lg, x="year", y="Valor", color="Sector", color_discrete_sequence=PALETA,
                     custom_data=["Sector", "% del año"], labels={"year": "", "Valor": nom})
        fig.update_traces(hovertemplate="<b>%{customdata[0]}</b><br>Año: %{x}<br>" + nom
                          + ": %{y:,.1f}<br>% del año: %{customdata[1]:.1f} %<extra></extra>")
        fig.update_layout(barmode="stack", legend=dict(orientation="h", y=-0.2, title=None))
        fig.update_xaxes(dtick=1, tickangle=-45)
        figura(fig, f"{col}_anio_sector_{nivel}", alto=440, titulo=f"{nom} por año y sector")
        tabla(x.reset_index().rename(columns={"year": "Año"}), f"{col}_anio_sector_{nivel}", key=f"tab_{col}")

# =============================================================================
# 2. Sectores y VAB
# =============================================================================
if SEC == SECCIONES[1]:
    st.subheader(f"Ciencia, tecnología y producción por sector — {NIV}")
    m = c_matriz(K, nivel, a1, a2)
    t = m[["nombre", "art", "sh_art", "pat", "sh_pat", "vab", "sh_vab", "iec", "iet"]].rename(columns={
        "nombre": "Sector", "art": "Artículos", "sh_art": "% art.", "pat": "Solicitudes", "sh_pat": "% sol.",
        "vab": "VAB (mill. S/ 2007)", "sh_vab": "% VAB", "iec": "Ciencia/VAB", "iet": "Tecnología/VAB"})
    if nivel == "s14":
        t.insert(1, "Gran sector (informe)", m["g7"])
    tabla(t, f"T08_matriz_{nivel}", {"Artículos": "{:,.0f}", "Solicitudes": "{:,.1f}", "VAB (mill. S/ 2007)": "{:,.0f}",
                                     "% art.": "{:.1f}", "% sol.": "{:.1f}", "% VAB": "{:.1f}",
                                     "Ciencia/VAB": "{:.2f}", "Tecnología/VAB": "{:.2f}"})
    nota("Artículos: universo sectorial (sin división 99). Solicitudes: conteo fraccional (pesos que suman 1). "
         "VAB sin impuestos a los productos ni derechos de importación. Ciencia/VAB = IEC; Tecnología/VAB = IET.")

    x = m.sort_values("sh_vab", ascending=False)
    barras_h(x, "nombre", {"sh_vab": "% VAB", "sh_art": "% artículos", "sh_pat": "% solicitudes"},
             [GRIS, NAR, AZUL], "Participación en VAB, artículos y solicitudes (pase el mouse para ver el valor)",
             "%", f"participaciones_{nivel}", texto=True, extra={"art": "Artículos", "pat": "Solicitudes"})

    # -------------------------------------------------------------------------
    # Apertura por división CIIU (2 dígitos)
    # -------------------------------------------------------------------------
    st.markdown("---")
    st.markdown(f"### Artículos y solicitudes abiertos por división CIIU (2 dígitos) · {a1}-{a2}")
    st.markdown("Cada sector de la tabla anterior abierto en sus divisiones CIIU: volumen y porcentaje de "
                "artículos y de solicitudes. **% del total** = peso de la división en el total nacional; "
                "**% del sector** = peso de la división dentro de su sector.")
    ad = L.articulos(D, P, periodo=None)
    ad = ad[ad["year"].between(a1, a2)]
    sd = L.pat_ciiu(D, P, periodo=None)
    sd = sd[sd["year"].between(a1, a2)]
    divs = [c for c in D["ciiu"]["ciiu2"] if c != "99" and not (P.get("excluir72") and c == "72")]
    dv = pd.DataFrame({"art": ad.groupby("ciiu2").size(), "pat": sd.groupby("ciiu2")["peso"].sum()}) \
        .reindex(divs).fillna(0).rename_axis("ciiu2").reset_index()
    dv = L.agrega_nivel(dv, nivel, D)
    dv["Sector"] = [L.etiqueta(nivel, k, D) for k in dv["sector"]]
    dv["División"] = dv["ciiu2"] + " " + dv["ciiu2"].map(D["nom"]).fillna("")
    dv["% art."] = 100 * dv["art"] / dv["art"].sum()
    dv["% art. en el sector"] = 100 * dv["art"] / dv.groupby("Sector")["art"].transform("sum").replace(0, np.nan)
    dv["% sol."] = 100 * dv["pat"] / dv["pat"].sum()
    dv["% sol. en el sector"] = 100 * dv["pat"] / dv.groupby("Sector")["pat"].transform("sum").replace(0, np.nan)
    dv["Art. por solicitud"] = dv["art"] / dv["pat"].replace(0, np.nan)
    dv = dv.rename(columns={"art": "Artículos", "pat": "Solicitudes", "ciiu2": "CIIU"})

    c1, c2 = st.columns([3, 1])
    fsec = c1.multiselect(f"Sectores a mostrar ({NIV})", sorted(dv["Sector"].unique()), key="fsec_div",
                          placeholder="Todos los sectores")
    orden = c2.radio("Ordenar por", ["Artículos", "Solicitudes"], horizontal=True, key="ord_div")
    dvf = dv[dv["Sector"].isin(fsec)] if fsec else dv

    # Treemaps: clic en un sector para abrirlo en sus divisiones; doble clic para volver
    st.markdown("**Mapa de sectores y divisiones** — haga clic en un sector para abrirlo en sus divisiones "
                "(clic en el borde superior para volver). Al pasar el mouse se ve el volumen y los porcentajes.")
    t1, t2 = st.columns(2)
    for col, var, colr, dec in ((t1, "Artículos", NAR, ",.0f"), (t2, "Solicitudes", AZUL, ",.1f")):
        z = dvf[dvf[var] > 0]
        if z.empty:
            col.info(f"Sin {var.lower()} para esta selección.")
            continue
        fig = px.treemap(z, path=[px.Constant("Total"), "Sector", "División"], values=var,
                         color_discrete_sequence=PALETA)
        fig.update_traces(
            hovertemplate=f"<b>%{{label}}</b><br>{var}: %{{value:{dec}}}<br>% del total: %{{percentRoot:.1%}}"
                          "<br>% del nivel superior: %{percentParent:.1%}<extra></extra>",
            texttemplate=f"%{{label}}<br>%{{value:{dec}}} (%{{percentRoot:.1%}})", root_color="#f4f4f4")
        with col:
            figura(fig, f"treemap_{var.lower()}_division_{nivel}", alto=520, titulo=f"{var} por sector y división")

    # Barras: divisiones con más artículos o solicitudes
    n = st.slider("Divisiones en el gráfico de barras", 10, len(dvf), min(25, len(dvf)), key="n_div") \
        if len(dvf) > 10 else len(dvf)
    top = dvf.sort_values(orden, ascending=False).head(n)
    barras_h(top, "División", {"% art.": "% del total de artículos", "% sol.": "% del total de solicitudes"},
             [NAR, AZUL], f"Divisiones con más {orden.lower()}: % del total nacional", "% del total",
             f"barras_division_{orden.lower()}_{nivel}", texto=True,
             extra={"Artículos": "Artículos", "Solicitudes": "Solicitudes"})

    tdv = dvf.sort_values(["Sector", orden], ascending=[True, False])[
        ["Sector", "CIIU", "División", "Artículos", "% art.", "% art. en el sector", "Solicitudes", "% sol.",
         "% sol. en el sector", "Art. por solicitud"]]
    st.markdown("**Tabla por división CIIU** (use el filtro de sectores de arriba para abrir uno o varios)")
    tabla(tdv, f"articulos_solicitudes_division_{nivel}_{a1}_{a2}",
          {"Artículos": "{:,.0f}", "Solicitudes": "{:,.1f}", "% art.": "{:.2f}", "% art. en el sector": "{:.1f}",
           "% sol.": "{:.2f}", "% sol. en el sector": "{:.1f}", "Art. por solicitud": "{:.1f}"}, alto=420)
    sub = dvf.groupby("Sector")[["Artículos", "Solicitudes", "% art.", "% sol."]].sum().reset_index()
    st.markdown("**Subtotales por sector** (deben coincidir con la tabla del inicio de esta sección)")
    tabla(sub, f"subtotales_sector_{nivel}_{a1}_{a2}",
          {"Artículos": "{:,.0f}", "Solicitudes": "{:,.1f}", "% art.": "{:.1f}", "% sol.": "{:.1f}"})
    nota(f"Total: {fmt_es(dv['Artículos'].sum())} artículos y {fmt_es(dv['Solicitudes'].sum(), 1)} solicitudes "
         "(fraccionales) en el periodo. Mismo universo que la tabla del inicio: sin la división 99; las solicitudes "
         "se reparten entre divisiones con los pesos de la concordancia (por eso tienen decimales).")
    st.markdown("---")

    st.markdown("**Serie del VAB (millones de soles de 2007, sin impuestos)**")
    v = L.vab_nivel(D, nivel).pivot(index="year", columns="sector", values="vab")
    v.columns = [L.etiqueta(nivel, k, D) for k in v.columns]
    v["VAB"] = v.sum(axis=1)
    est = D["vab14"].drop_duplicates("year").set_index("year")["estado"]
    v.insert(0, "Estado INEI", est)
    tabla(v.loc[2007:2025].reset_index().rename(columns={"year": "Año"}), f"T27_vab_{nivel}",
          {c: "{:,.0f}" for c in v.columns if c != "Estado INEI"})
    tot = D["vab_tot"].set_index("year")
    yrs = range(a1, min(a2, 2025) + 1)
    pimp = 100 * (tot.loc[yrs, "Impuestos a los productos"].sum() + tot.loc[yrs, "Derechos de Importación"].sum()) \
        / tot.loc[yrs, "Producto Bruto Interno"].sum()
    nota(f"Fuente: INEI, PBI por 14 actividades a precios de 2007. D definitivo, P preliminar, E estimado. "
         f"Impuestos y derechos de importación = {pimp:.1f} % del PBI en {a1}-{a2}; no se asignan a ninguna actividad.")

    st.markdown("**Correspondencia: 14 actividades del INEI, 7 grandes sectores y divisiones CIIU**")
    cat = D["ciiu"].copy()
    cat["g7_nom"] = cat["g7"].map(G7)
    corr = (cat[cat["ciiu2"] != "99"].groupby(["s14", "s14_label", "g7_nom"])["ciiu2"]
            .agg(lambda s: ", ".join(sorted(s))).reset_index()
            .rename(columns={"s14": "Código INEI", "s14_label": "Actividad INEI (nivel 14)",
                             "g7_nom": "Gran sector del informe", "ciiu2": "Divisiones CIIU Rev.4"}))
    tabla(corr, "correspondencia_inei14_g7_ciiu", {"Código INEI": "{:.0f}"})
    nota("La división 99 (organizaciones extraterritoriales) se excluye de los indicadores sectoriales.")

# =============================================================================
# 3. Capacidades y RCA
# =============================================================================
if SEC == SECCIONES[2]:
    st.subheader("Capacidades relativas, absolutas y combinadas")
    st.latex(r"\mathrm{RCA}_{cf}=\frac{y_{cf}/\sum_f y_{cf}}{\sum_c y_{cf}/\sum_c\sum_f y_{cf}}\qquad "
             r"N^{ef}_f=\Big(\sum_c s_{cf}^2\Big)^{-1}\qquad "
             r"M_{cf}=1\iff\big(R_{cf}\le N^{ef}_f\ \text{o}\ (\mathrm{RCA}_{cf}\ge 1\ \text{y}\ R_{cf}\le 3N^{ef}_f)\big)\ \text{y}\ y_{cf}\ge 5")
    st.markdown("RCA ≥ 1: el campo pesa en el sector más que en el país. Capacidad absoluta: el sector está entre "
                "los N efectivos que concentran el campo. Capacidad combinada: cualquiera de las dos, con masa crítica.")
    dim = st.radio("Dimensión", ["S", "T"], horizontal=True,
                   format_func={"S": "Ciencia (áreas ASJC)", "T": "Tecnología (campos WIPO)"}.get)
    niv_rca = st.radio("Unidad", [nivel, "ciiu2"], horizontal=True, format_func=lambda x: L.NIVELES[x], key="nr")
    r = c_rca(K, niv_rca, dim)
    if niv_rca == "ciiu2":
        sec = c_sectores(K)[0]
        top = sec.sort_values(f"rk{dim}").head(20)["ciiu2"].tolist()
        r = r[r["sector"].isin(top)]
        r["orden"] = r["sector"].map({c: i for i, c in enumerate(top)})
        st.caption("Veinte divisiones con mayor índice de capacidad (como la Figura 5 del informe).")
    else:
        r["orden"] = r["sector"].astype(float)
    piv = r.pivot_table(index=["orden", "sector_nom"], columns="campo", values="rsca")
    capm = r.pivot_table(index=["orden", "sector_nom"], columns="campo", values="cap").reindex_like(piv)
    nomc = dict(zip(r["campo"], r["campo_nom"]))
    rcam = r.pivot_table(index=["orden", "sector_nom"], columns="campo", values="rca").reindex_like(piv)
    ym = r.pivot_table(index=["orden", "sector_nom"], columns="campo", values="y").reindex_like(piv)
    filas = [i[1] for i in piv.index]
    cols_n = [nomc[c] for c in piv.columns]
    fig = go.Figure(go.Heatmap(
        z=piv.values, x=cols_n, y=filas, zmin=-1, zmax=1, colorscale="RdBu_r", xgap=1, ygap=1,
        customdata=np.dstack([rcam.values, ym.values, capm.values]),
        colorbar=dict(title="RCA<br>simétrica", thickness=12),
        hovertemplate="<b>%{y}</b><br>%{x}<br>RCA: %{customdata[0]:.2f}<br>RCA simétrica: %{z:.2f}"
                      "<br>Producción: %{customdata[1]:,.1f}<br>Capacidad combinada (1 = sí): %{customdata[2]:.0f}<extra></extra>"))
    yy, xx = np.where(capm.values == 1)
    fig.add_trace(go.Scatter(x=[cols_n[i] for i in xx], y=[filas[i] for i in yy], mode="markers",
                             marker=dict(color="black", size=5), name="Capacidad combinada", hoverinfo="skip"))
    fig.update_layout(plot_bgcolor="#e6e6e6", legend=dict(orientation="h", y=1.02, x=0),
                      yaxis=dict(autorange="reversed"), xaxis=dict(tickangle=-60, tickfont=dict(size=10)))
    figura(fig, f"mapa_rca_{dim}_{niv_rca}", alto=max(420, 26 * len(filas) + 220),
           titulo="Especialización (rojo: RCA>1; azul: RCA<1; gris: sin registros). Punto: capacidad combinada")
    tt = r[["sector_nom", "campo_nom", "y", "rca", "neff", "rango", "cap_rel", "cap_abs", "cap"]].rename(columns={
        "sector_nom": "Sector", "campo_nom": "Campo", "y": "Producción", "rca": "RCA", "neff": "N efectivo",
        "rango": "Rango", "cap_rel": "Relativa", "cap_abs": "Absoluta", "cap": "Combinada"})
    tabla(tt.sort_values(["Sector", "RCA"], ascending=[True, False]), f"rca_{dim}_{niv_rca}",
          {"Producción": "{:,.1f}", "RCA": "{:.2f}", "N efectivo": "{:.1f}", "Rango": "{:.0f}"})

    st.markdown("**T09. Capacidades identificadas según el método (divisiones CIIU)**")
    c0 = c_sectores(K)[1]
    c0 = c0[c0["per"] == 0]
    t9 = c0.groupby("dim").agg(celdas=("y", "size"), relativas=("cap_rel", "sum"), absolutas=("cap_abs", "sum"),
                               combinadas=("cap", "sum")).reset_index()
    ne = c0.drop_duplicates(["dim", "campo"]).groupby("dim")["neff"].agg(["mean", "min", "max"]).reset_index()
    t9 = t9.merge(ne, on="dim").replace({"dim": {"S": "Ciencia", "T": "Tecnología"}})
    tabla(t9.rename(columns={"dim": "Dimensión", "mean": "N efectivo medio", "min": "Mín.", "max": "Máx."}),
          "T09_capacidades", {"N efectivo medio": "{:.1f}", "Mín.": "{:.1f}", "Máx.": "{:.1f}"})

    st.markdown("**T10 / T11. Rankings de capacidad por división**")
    sec = c_sectores(K)[0].copy()
    sec["sector"] = [L.etiqueta(nivel, k, D) for k in sec[nivel]]
    filtro = st.multiselect(f"Filtrar por sector ({NIV})", sorted(sec["sector"].dropna().unique()))
    for d, nom in (("S", "científica"), ("T", "tecnológica")):
        x = sec[sec[f"icap{d}"].notna()]
        if filtro:
            x = x[x["sector"].isin(filtro)]
        x = x.sort_values(f"rk{d}")
        cols = ["ciiu2", "ciiu_nom", "sector", f"vol{d}", f"sh{d}", f"ncap{d}", f"div_ef{d}", f"crec{d}", f"icap{d}", f"rk{d}"]
        if d == "T":
            cols[-2:-2] = ["tasa_otorg", "pct_univ"]
        xx = x[cols].rename(columns={f"vol{d}": "Volumen", f"sh{d}": "%", f"ncap{d}": "Capac.", f"div_ef{d}": "Div. ef.",
                                     f"crec{d}": "Crec.", f"icap{d}": f"ICap-{d}", f"rk{d}": "N.º",
                                     "tasa_otorg": "Otorg. (%)", "pct_univ": "Univ. (%)", "ciiu_nom": "División",
                                     "sector": "Sector"})
        xx["Crec."] = 100 * xx["Crec."]
        st.markdown(f"Capacidad {nom}")
        tabla(xx, f"ranking_{d}", {"Volumen": "{:,.1f}", "%": "{:.1f}", "Div. ef.": "{:.1f}", "Crec.": "{:.1f}",
                                    f"ICap-{d}": "{:.1f}", "N.º": "{:.0f}", "Otorg. (%)": "{:.1f}",
                                    "Univ. (%)": "{:.1f}", "Capac.": "{:.0f}"}, alto=320)
    nota("ICap = promedio de los rangos percentiles (0-100) de volumen (log), capacidades combinadas y diversidad "
         "efectiva, entre divisiones con al menos 30 registros.")

# =============================================================================
# 4. Complejidad
# =============================================================================
if SEC == SECCIONES[3]:
    st.subheader("Complejidad relativa de la base de conocimiento")
    st.markdown("Se estima con **redes de actores** (instituciones peruanas con ≥ 20 artículos × áreas ASJC; "
                "solicitantes con ≥ 5 solicitudes × campos WIPO), no con sectores: la división de una patente se "
                "deriva de su IPC y la matriz sector × campo sería casi diagonal por construcción.")
    st.latex(r"\tilde M = U^{-1}M'D^{-1}M,\quad D=\mathrm{diag}(k),\ U=\mathrm{diag}(u)\quad"
             r"\Rightarrow\ PCI_f=\text{2.º vector propio (estandarizado, signo opuesto a la ubicuidad)}")
    st.latex(r"CX^S_c=\sum_f \frac{y_{cf}}{\sum_f y_{cf}}PCI^S_f\qquad CX^T_c=\sum_t\frac{y_{ct}}{\sum_t y_{ct}}PCI^T_t")
    st.markdown("**Cómo se calcula, paso a paso.** (1) Matriz binaria actor × campo con la capacidad combinada. "
                "(2) Diversidad del actor $k_a$ y ubicuidad del campo $u_f$. (3) Segundo vector propio de "
                "$\\tilde M$ (Hidalgo y Hausmann, 2009) = complejidad del campo; se estandariza. (4) Cada sector "
                "hereda el promedio de la complejidad de sus campos, ponderado por su producción. Robustez: "
                "Fitness-Complexity (Tacchella et al., 2012). Es una medida **relativa al ecosistema peruano**: "
                "no mide sofisticación ni es comparable con la complejidad internacional.")
    fS, aS, iS = c_cx_campos(K, "S")
    fT, aT, iT = c_cx_campos(K, "T")
    c1, c2 = st.columns(2)
    for col, f, i, nom, colr, fid in ((c1, fS, iS, "áreas científicas (ASJC)", NAR, "F06"),
                                      (c2, fT, iT, "campos tecnológicos (WIPO)", AZUL, "F07")):
        with col:
            x = f.sort_values("fx")
            fig = go.Figure(go.Bar(
                y=x["nombre"], x=x["fx"], orientation="h",
                marker_color=[colr if v >= 0 else ESP for v in x["fx"]],
                customdata=np.column_stack([x["Yf"], x["cx_ubi"]]),
                hovertemplate="<b>%{y}</b><br>Complejidad (z): %{x:.2f}<br>Producción: %{customdata[0]:,.1f}"
                              "<br>Ubicuidad: %{customdata[1]:.0f}<extra></extra>"))
            fig.add_vline(0, line_color="#888", line_width=1)
            fig.update_layout(xaxis_title="z", yaxis=dict(tickfont=dict(size=10)))
            figura(fig, f"{fid}_complejidad_campos", alto=22 * len(x) + 140,
                   titulo=f"{fid}. Complejidad relativa de las {nom}")
            st.caption(f"{i['actores']} actores · {i['campos']} campos · λ₂ = {i['lambda2']:.2f} · "
                       f"Spearman PCI-Fitness = {i['spear_pf']:.2f} · PCI-ubicuidad = {i['spear_pu']:.2f}")
            tabla(f[["campo", "nombre", "Yf", "cx_ubi", "fx", "cx_cpx"]].rename(columns={
                "Yf": "Producción", "cx_ubi": "Ubicuidad", "fx": "Complejidad (z)", "cx_cpx": "Fitness (log Q)"}),
                f"{fid}_datos", {"Producción": "{:,.1f}", "Complejidad (z)": "{:.2f}", "Fitness (log Q)": "{:.2f}"},
                alto=260)

    st.markdown(f"**Complejidad heredada por sector — {NIV}**")
    cs = c_cx_sectores(K, nivel)
    tabla(cs[["nombre", "volS", "volT", "cxS", "cxT", "zS", "zT", "cx_base"]].rename(columns={
        "nombre": "Sector", "volS": "Artículos", "volT": "Solicitudes", "cxS": "CX ciencia", "cxT": "CX tecnología",
        "zS": "Compl. S (z)", "zT": "Compl. T (z)", "cx_base": "Índice"}), f"complejidad_{nivel}",
        {c: "{:.2f}" for c in ["CX ciencia", "CX tecnología", "Compl. S (z)", "Compl. T (z)", "Índice"]} |
        {"Artículos": "{:,.0f}", "Solicitudes": "{:,.1f}"})
    nota("CX: promedio ponderado de la complejidad (z) de los campos en que produce el sector; z estandariza entre "
         "los sectores de la vista.")

    st.markdown("**F08. Complejidad científica y tecnológica por división**")
    cd = c_cx_sectores(K, "ciiu2")
    cd = cd[cd["cx_tipo"] == "S y T"].copy()
    cd["grupo"] = [L.etiqueta(nivel, k, D) for k in L.agrega_nivel(cd.rename(columns={"sector": "ciiu2"}), nivel, D)["sector"]]
    cd["tam"] = np.sqrt(cd["volS"] + cd["volT"])
    cd = cd.rename(columns={"grupo": "Sector", "volS": "Artículos", "volT": "Solicitudes"})
    ver_n = st.checkbox("Mostrar los nombres de las divisiones en el gráfico", True, key="nom_f08")
    dispersion(cd, "zS", "zT", "nombre", "F08. Complejidad científica y tecnológica por división (pase el mouse)",
               "Complejidad relativa de la base científica (z)", "Complejidad relativa de la base tecnológica (z)",
               f"F08_complejidad_S_T_{nivel}", color="Sector", size="tam", etiquetas=ver_n,
               hover={"Artículos": ":,.0f", "Solicitudes": ":,.1f"}, lineas=[("x", 0), ("y", 0)], alto=640)

# =============================================================================
# 5. Correspondencia
# =============================================================================
if SEC == SECCIONES[4]:
    st.subheader("Correspondencia entre publicaciones y solicitudes")
    st.markdown("Describe correspondencias; **no** mide transferencia, conversión ni causalidad.")
    st.latex(r"\rho_a^{(-c)}=\frac{\sum_{d\ne c}S_{da}r_d}{\sum_{d\ne c}S_{da}},\quad \hat T_c=\sum_a S_{ca}\rho_a^{(-c)},"
             r"\quad \mathrm{ICR}_c=\frac{T_c}{\hat T_c}")
    ic = c_icr(K)
    ic["sector"] = [L.etiqueta(nivel, k, D) for k in L.agrega_nivel(ic, nivel, D)["sector"]]
    x = ic[ic["icr"].notna()].sort_values("dif75", ascending=False)
    st.markdown(f"**T14. ICR por división** (divisiones de bienes 01-39 con ≥ 30 artículos: {len(x)}; "
                f"con ICR < 1: {(x['icr'] < 1).sum()}). Escenarios: p50 = {x['k50'].iloc[0]:.2f}, "
                f"p75 = {x['k75'].iloc[0]:.2f}, p90 = {x['k90'].iloc[0]:.2f}.")
    tabla(x[["ciiu2", "ciiu_nom", "sector", "S", "T", "pat100", "That", "icr", "icr_nac", "ref75", "dif75"]].rename(columns={
        "ciiu_nom": "División", "sector": "Sector", "S": "Artículos", "T": "Solicitudes", "pat100": "Sol./100 art.",
        "That": "Referencia", "icr": "ICR", "icr_nac": "ICR nac.", "ref75": "Escenario p75", "dif75": "Diferencia"}),
        "T14_icr", {"Artículos": "{:,.0f}", "Solicitudes": "{:,.1f}", "Sol./100 art.": "{:.1f}", "Referencia": "{:,.1f}",
                    "ICR": "{:.2f}", "ICR nac.": "{:.2f}", "Escenario p75": "{:,.1f}", "Diferencia": "{:,.1f}"})
    mm = x[x["ciiu2"].astype(int).between(10, 33)].sort_values("icr")
    etq9 = mm["ciiu2"] + " " + mm["ciiu_nom"]
    fig = go.Figure(go.Scatter(
        x=np.maximum(mm["icr"], .01), y=etq9, mode="markers",
        marker=dict(size=11, color=[NAR if v < 1 else AZUL for v in mm["icr"]]),
        customdata=np.column_stack([mm["icr"], mm["S"], mm["T"], mm["That"]]),
        hovertemplate="<b>%{y}</b><br>ICR: %{customdata[0]:.2f}<br>Artículos: %{customdata[1]:,.0f}"
                      "<br>Solicitudes: %{customdata[2]:,.1f}<br>Referencia: %{customdata[3]:,.1f}<extra></extra>"))
    fig.add_vline(1, line_dash="dash", line_color="#888")
    fig.update_layout(xaxis=dict(type="log", title="ICR (escala logarítmica; ICR = 0 se muestra en 0,01)"),
                      yaxis=dict(categoryorder="array", categoryarray=list(etq9), tickfont=dict(size=10)))
    figura(fig, "F09_icr_manufactura", alto=26 * len(mm) + 140,
           titulo="F09. ICR de las divisiones manufactureras (naranja: ICR < 1)")

    st.markdown("**T15. Solicitudes vinculadas por cada 100 artículos, por área ASJC**")
    ca = L.correspondencia_area(D, P)
    tabla(ca[["area", "art", "pct_b", "rho_all", "rho_b"]].rename(columns={
        "area": "Área ASJC", "art": "Artículos", "pct_b": "% en divisiones de bienes", "rho_all": "Sol./100 art. (todas)",
        "rho_b": "Sol./100 art. (bienes)"}), "T15_correspondencia_area",
        {"Artículos": "{:,.0f}", "% en divisiones de bienes": "{:.1f}", "Sol./100 art. (todas)": "{:.1f}",
         "Sol./100 art. (bienes)": "{:.1f}"})

    st.markdown("**T16 / F10. Distribución tecnológica estimada desde el perfil científico**")
    dt = L.distribucion_tecnologica(D, P, c_cx_campos(K, "T")[0])
    tabla(dt[["nombre", "sh_d", "sh_t", "ref", "T", "razon", "fx"]].rename(columns={
        "nombre": "Campo", "sh_d": "% estimado desde la ciencia", "sh_t": "% solicitudes", "ref": "Referencia",
        "T": "Solicitudes", "razon": "Observadas/referencia", "fx": "Complejidad"}), "T16_distribucion_tecnologica",
        {"% estimado desde la ciencia": "{:.2f}", "% solicitudes": "{:.2f}", "Referencia": "{:,.0f}",
         "Solicitudes": "{:,.0f}", "Observadas/referencia": "{:.2f}", "Complejidad": "{:.2f}"}, alto=300)
    x = dt.head(20)
    barras_h(x, "nombre", {"ref": "Referencia según el perfil científico", "T": "Solicitudes observadas"},
             ["#F3B27A", AZUL], "F10. Solicitudes observadas y referencia, 20 campos con mayor referencia",
             "Solicitudes", "F10_distribucion_tecnologica", fmt=",.0f", extra={"razon": "Observadas/referencia"})

    st.markdown("**T17. Asociación entre publicaciones y solicitudes según el rezago**")
    tabla(L.rezagos(D, P).rename(columns={"k": "Rezago (años)", "obs": "Obs. división-año", "rho_pool": "Spearman",
                                          "rho_within": "Dentro de la división"}), "T17_rezagos",
          {"Spearman": "{:.2f}", "Dentro de la división": "{:.2f}"})

# =============================================================================
# 6. Intensidad y alineamiento
# =============================================================================
if SEC == SECCIONES[5]:
    st.subheader(f"Intensidad y alineamiento con la estructura productiva — {NIV}")
    st.latex(r"IntCient_i=\frac{Art_i}{VAB_i/1000},\ IntTec_i=\frac{Pat_i}{VAB_i/1000},\quad "
             r"IEC_i=\frac{s_i}{w_i},\ IET_i=\frac{p_i}{w_i},\ IACEP_i=\sqrt{IEC_i\cdot IET_i}")
    st.markdown("**Cómo se ajusta.** $s_i$, $p_i$ y $w_i$ son las participaciones del sector en artículos, solicitudes "
                "(fraccionales) y VAB del periodo. IACEP es una media geométrica: vale 1 si el sector pesa lo mismo en "
                "ciencia, tecnología y economía, y **0 si no tiene solicitudes** (un valor alto en una dimensión no "
                "compensa un cero en la otra). Por eso se reportan también IEC, IET y las distancias "
                "$d_S=s_i-w_i$, $d_T=p_i-w_i$. Tipología con cortes IEC = 1 e IET = 1; *alto peso* si $w_i$ ≥ mediana. "
                "Con 14 sectores, la mayoría de los servicios tiene IET ≈ 0 porque la concordancia asigna las patentes "
                "al sector que **fabrica** la tecnología.")
    m = c_matriz(K, nivel, a1, a2)
    t = m[["nombre", "sh_vab", "sh_art", "sh_pat", "int_c", "int_t", "iec", "iet", "iacep", "dS", "dT", "tipologia"]].rename(
        columns={"nombre": "Sector", "sh_vab": "VAB (%)", "sh_art": "Art. (%)", "sh_pat": "Sol. (%)", "int_c": "Int. cient.",
                 "int_t": "Int. tecn.", "iec": "IEC", "iet": "IET", "iacep": "IACEP", "dS": "d_S", "dT": "d_T",
                 "tipologia": "Tipología"}).sort_values("VAB (%)", ascending=False)
    if nivel == "s14":
        t.insert(1, "Gran sector (informe)", m.set_index("nombre").loc[t["Sector"], "g7"].values)
    tabla(t, f"T18_intensidad_alineamiento_{nivel}",
          {c: "{:.1f}" for c in ["VAB (%)", "Art. (%)", "Sol. (%)", "Int. cient.", "Int. tecn.", "d_S", "d_T"]}
          | {c: "{:.2f}" for c in ["IEC", "IET", "IACEP"]})
    c1, c2 = st.columns(2)
    with c1:
        x = m.sort_values("int_c", ascending=False)
        barras_h(x, "nombre", {"int_c": "Intensidad científica", "int_t": "Intensidad tecnológica"}, [NAR, AZUL],
                 "F12. Intensidad científica y tecnológica", "Registros por 1 000 millones de S/ de VAB (2007)",
                 f"F12_intensidad_{nivel}", texto=True, extra={"art": "Artículos", "pat": "Solicitudes"})
    with c2:
        mm = m.assign(iacep_g=np.maximum(m["iacep"], .01), Sector=m["nombre"])
        dispersion(mm, "sh_vab", "iacep_g", "nombre", "F13. IACEP y peso en el VAB (IACEP = 0 se muestra en 0,01)",
                   "Participación en el VAB (%, log)", "IACEP (log)", f"F13_iacep_{nivel}", log_x=True, log_y=True,
                   hover={"iacep": ":.2f", "iec": ":.2f", "iet": ":.2f", "tipologia": True},
                   lineas=[("y", 1), ("x", float(m["sh_vab"].median()))], alto=520)

    st.markdown("**IEC frente a IET (cuadrantes de la tipología)** — pase el mouse sobre un punto para ver el sector "
                "y sus valores")
    mm = m.assign(iec_g=np.maximum(m["iec"], .01), iet_g=np.maximum(m["iet"], .005), tam=m["sh_vab"])
    dispersion(mm, "iec_g", "iet_g", "nombre", "Tamaño del punto: peso en el VAB",
               "IEC (participación en artículos / en el VAB)", "IET (participación en solicitudes / en el VAB)",
               f"iec_iet_{nivel}", size="tam", log_x=True, log_y=True, color="tipologia",
               hover={"iec": ":.2f", "iet": ":.2f", "sh_vab": ":.1f", "sh_art": ":.1f", "sh_pat": ":.1f"},
               lineas=[("x", 1), ("y", 1)], alto=560)
    nota("Escala logarítmica: los sectores con IEC o IET = 0 se dibujan en el borde del gráfico (0,01 y 0,005).")

    st.markdown("**Cambio entre ventanas (2010-2017 y 2018-2024)**")
    w1 = c_matriz(K, nivel, 2010, 2017).set_index("nombre")
    w2 = c_matriz(K, nivel, 2018, 2024).set_index("nombre")
    cmb = pd.DataFrame({"IEC 2010-17": w1["iec"], "IEC 2018-24": w2["iec"], "IET 2010-17": w1["iet"],
                        "IET 2018-24": w2["iet"], "IACEP 2010-17": w1["iacep"], "IACEP 2018-24": w2["iacep"],
                        "Int. cient. 2010-17": w1["int_c"], "Int. cient. 2018-24": w2["int_c"]}).reset_index()
    tabla(cmb.rename(columns={"nombre": "Sector"}), f"cambio_ventanas_{nivel}", {c: "{:.2f}" for c in cmb.columns[1:]})

    st.markdown("**T19. Participación tecnológica según la perspectiva de asignación**")
    pf = L.matriz_sector(D, dict(P, alp=False), nivel, (a1, a2)).set_index("nombre")
    pa = L.matriz_sector(D, dict(P, alp=True), nivel, (a1, a2)).set_index("nombre")
    t19 = pd.DataFrame({"% fabricante": pf["sh_pat"], "% ALP": pa["sh_pat"], "IET fabricante": pf["iet"],
                        "IET ALP": pa["iet"]}).reset_index().rename(columns={"nombre": "Sector"})
    tabla(t19, f"T19_perspectivas_{nivel}", {c: "{:.2f}" for c in t19.columns[1:]})
    nota("La vista usuario del Producto 4 (base_uso.dta) está disponible solo por gran sector y no se incluye aquí.")

# =============================================================================
# 7. Potencial y tipología
# =============================================================================
if SEC == SECCIONES[6]:
    st.subheader("Índice de potencial (IPI) y tipología de divisiones")
    st.markdown("IPI (0-100) = promedio simple de ICap-S, ICap-T y los rangos percentiles de la complejidad y del "
                "crecimiento entre ventanas. Ordena divisiones según capacidades **observadas**; no predice innovación.")
    pt = c_potencial(K).copy()
    pt["sector"] = [L.etiqueta(nivel, k, D) for k in pt[nivel]]
    st.markdown(" · ".join(f"**{k}**: {v}" for k, v in pt["tipologia"].value_counts().items()))
    filtro = st.multiselect(f"Filtrar por sector ({NIV})", sorted(pt["sector"].dropna().unique()), key="fpt")
    x = pt[pt["sector"].isin(filtro)] if filtro else pt
    tabla(x[["rk_ipi", "ciiu2", "ciiu_nom", "sector", "volS", "volT", "icS", "icT", "zS", "zT", "pc_cx", "pc_crec", "icr",
             "ipi", "tipologia"]].rename(columns={
        "rk_ipi": "N.º", "ciiu_nom": "División", "sector": "Sector", "volS": "Art.", "volT": "Sol.", "icS": "ICap-S",
        "icT": "ICap-T", "zS": "Compl. S", "zT": "Compl. T", "pc_cx": "Compl. (pct.)", "pc_crec": "Crec. (pct.)",
        "icr": "ICR", "ipi": "IPI", "tipologia": "Tipología"}), "T20_T23_potencial_tipologia",
        {"N.º": "{:.0f}", "Art.": "{:,.0f}", "Sol.": "{:,.1f}", "ICap-S": "{:.0f}", "ICap-T": "{:.0f}",
         "Compl. S": "{:.2f}", "Compl. T": "{:.2f}", "Compl. (pct.)": "{:.0f}", "Crec. (pct.)": "{:.0f}",
         "ICR": "{:.2f}", "IPI": "{:.0f}"})
    xx = x.copy()
    xx["División"] = xx["ciiu2"] + " " + xx["ciiu_nom"]
    eti = st.radio("Nombres en el gráfico", ["12 primeras del IPI", "Todas", "Ninguna"], horizontal=True, key="eti14",
                   help="Con '12 primeras' se rotulan las que tienen capacidad tecnológica > 0. "
                        "Cualquier punto muestra su nombre al pasar el mouse.")
    xx["_n"] = np.where((xx["rk_ipi"] <= 12) & (xx["icT"] > 0), xx["ciiu_nom"], "") if eti.startswith("12") else \
        (xx["ciiu_nom"] if eti == "Todas" else "")
    col_t = {L.TIPOS[1]: VERDE, L.TIPOS[2]: NAR, L.TIPOS[3]: "#F3B27A", L.TIPOS[4]: AZUL, L.TIPOS[5]: GRIS,
             L.TIPOS[6]: "#cccccc"}
    dispersion(xx, "icS", "icT", "División", "F14. Capacidades por tipología (pase el mouse sobre una división)",
               "Índice de capacidad científica (0-100)", "Índice de capacidad tecnológica (0-100)", "F14_tipologia",
               color="tipologia", etiquetas="_n", color_map=col_t,
               hover={"sector": True, "ipi": ":.0f", "rk_ipi": ":.0f", "volS": ":,.0f", "volT": ":,.1f", "icr": ":.2f"},
               lineas=[("x", 50), ("y", 50)], alto=620)
    if nivel != "ciiu2":
        st.markdown(f"**Tipologías por sector ({NIV})**")
        ct = pd.crosstab(pt["sector"], pt["tipologia"]).reset_index().rename(columns={"sector": "Sector"})
        tabla(ct, f"tipologia_por_sector_{nivel}")

# =============================================================================
# 8. Sensibilidad sin la división 72
# =============================================================================
if SEC == SECCIONES[7]:
    st.subheader("Sensibilidad: resultados sin la división 72 (Investigación y desarrollo)")
    a72 = D["art"][(D["art"]["year"].between(2010, 2024)) & (D["art"]["ciiu2"] == "72")]
    a_ok = D["art"][(D["art"]["year"].between(2010, 2024)) & (D["art"]["ciiu2"] != "99")]
    st.markdown(f"""
**Por qué.** La división 72 de la CIIU (*Investigación científica y desarrollo*) reúne {f"{len(a72):,}".replace(",", " ")} artículos en
2010-2024 ({100 * len(a72) / len(a_ok):.1f} % del universo sectorial), la tercera más numerosa. El modelo de lenguaje la
asigna a títulos de investigación que no nombran un sector productivo: funciona como **destino por defecto de la
investigación**, no como una actividad económica en sí. Como el INEI la incluye en *Servicios prestados a empresas*,
infla la ciencia de ese sector (y de Otros servicios en los 7 grandes sectores) frente a su VAB. Además, la división
casi no recibe solicitudes, porque la concordancia asigna las patentes al sector que fabrica la tecnología.
Quitarla muestra cuánto de la especialización científica de los servicios depende de esa asignación.
""")
    base = c_matriz(clave(dict(P, excluir72=False)), nivel, a1, a2).set_index("nombre")
    sin = c_matriz(clave(dict(P, excluir72=True)), nivel, a1, a2).set_index("nombre")
    cmp = pd.DataFrame({"Art. (%) con 72": base["sh_art"], "Art. (%) sin 72": sin["sh_art"],
                        "IEC con 72": base["iec"], "IEC sin 72": sin["iec"],
                        "IACEP con 72": base["iacep"], "IACEP sin 72": sin["iacep"],
                        "Tipología con 72": base["tipologia"], "Tipología sin 72": sin["tipologia"]}).reset_index()
    cmp["¿Cambia la tipología?"] = np.where(cmp["Tipología con 72"] != cmp["Tipología sin 72"], "Sí", "")
    tabla(cmp.rename(columns={"nombre": "Sector"}), f"sensibilidad_72_{nivel}",
          {c: "{:.2f}" for c in cmp.columns if "(%)" in c or "IEC" in c or "IACEP" in c})
    x = cmp.sort_values("IEC con 72", ascending=False)
    barras_h(x, "nombre", {"IEC con 72": "Con la división 72", "IEC sin 72": "Sin la división 72"},
             [NAR, "#F3B27A"], "Especialización científica (IEC) con y sin la división 72", "IEC",
             f"sensibilidad_72_iec_{nivel}", fmt=".2f", texto=True)
    st.markdown("**Divisiones de 'Servicios prestados a empresas' (INEI 12) en el universo sectorial 2010-2024**")
    s12 = a_ok[a_ok["s14"] == 12].groupby(["ciiu2"]).size().rename("Artículos").reset_index()
    s12["División"] = s12["ciiu2"].map(D["nom"])
    s12["% del sector"] = 100 * s12["Artículos"] / s12["Artículos"].sum()
    tabla(s12.sort_values("Artículos", ascending=False)[["ciiu2", "División", "Artículos", "% del sector"]],
          "divisiones_servicios_empresas", {"% del sector": "{:.1f}"})

# =============================================================================
# 9. Bases
# =============================================================================
if SEC == SECCIONES[8]:
    st.subheader("Bases totales del estudio")
    st.markdown("Bases a nivel de registro, sin filtros (incluyen 2025 y la división 99 con sus marcas), para que "
                "cualquier cifra del tablero se pueda reproducir.")
    bases = {
        "articulos": (D["art"], "1 fila por artículo (Producto 3): año, división CIIU (XLM-RoBERTa, título), sector "
                                "INEI 14 y 54, área ASJC (primera subárea), institución peruana y puntaje."),
        "solicitudes": (D["pat"], "1 fila por solicitud (Producto 4): modalidad, estado, primer solicitante, IPC y "
                                  "división CIIU principal."),
        "solicitud_ciiu": (D["pat_ciiu"], "Solicitud × división CIIU con pesos fraccionales: w (fabricante) y w_alp."),
        "solicitud_wipo": (D["pat_ipc"].assign(campo=D["pat_ipc"]["wipo35"].map(wipo35.nombre)),
                           "Solicitud × campo WIPO, peso v = 1 / n.º de IPC de la solicitud."),
        "vab_inei14": (D["vab14"], "VAB del INEI por 14 actividades, millones de soles de 2007."),
        "catalogo_ciiu": (D["ciiu"], "Divisiones CIIU Rev.4 con nombre corto, gran sector (g7) y sector INEI 14/54."),
        "puente_ciiu_wipo": (D["puente"].assign(campo=D["puente"]["wipo35"].map(wipo35.nombre)),
                             "P(campo WIPO | división CIIU), concordancia ALP (Lybbert y Zolas, 2014)."),
    }
    eleg = st.selectbox("Base", list(bases), format_func=lambda k: k.replace("_", " ").capitalize())
    df, desc = bases[eleg]
    st.caption(desc + f"  ·  {len(df):,} filas × {df.shape[1]} columnas".replace(",", " "))
    st.dataframe(df.head(1000), width="stretch", hide_index=True, height=360)
    descargas(df, f"base_{eleg}", key=f"b_{eleg}")

    st.markdown("---")
    if st.button("Preparar todas las bases en un ZIP"):
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
            for k, (d, _) in bases.items():
                f.writestr(f"{k}.csv", d.to_csv(index=False).encode("utf-8-sig"))
        st.download_button("⬇ Descargar ZIP de bases", z.getvalue(), "bases_OS5.zip", "application/zip")
    if st.button(f"Preparar Excel con las tablas principales ({NIV})"):
        m = c_matriz(K, nivel, a1, a2)
        x = a_excel({
            "T03_articulos": L.conciliacion_articulos(D), "T04_solicitudes": L.conciliacion_patentes(D),
            "T08_T18_matriz": m, "complejidad_sector": c_cx_sectores(K, nivel), "complejidad_S": c_cx_campos(K, "S")[0],
            "complejidad_T": c_cx_campos(K, "T")[0], "T14_icr": c_icr(K), "T15_area": L.correspondencia_area(D, P),
            "T17_rezagos": L.rezagos(D, P), "T20_T23_potencial": c_potencial(K),
            "parametros": pd.DataFrame([(k, str(v)) for k, v in P.items()], columns=["parametro", "valor"])})
        st.download_button("⬇ Descargar Excel de tablas", x, f"OS5_tablas_{nivel}.xlsx")

st.markdown("---")
st.caption("Réplica en Python de main_OS5.do (mismas reglas y parámetros). Las cifras oficiales son las del "
           "informe; en la dimensión tecnológica pueden diferir en décimas porque el catálogo IPC→WIPO se "
           "aplica a nivel de subclase.")
