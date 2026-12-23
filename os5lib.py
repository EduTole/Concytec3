"""
os5lib.py — Cálculos del Producto 5 (OS5) en Python, con las mismas reglas que main_OS5.do.

Todas las funciones reciben un diccionario `D` (salida de `cargar`) y parámetros
explícitos. Los valores por defecto son los OFICIALES del informe (PARAM).
Nivel sectorial: "ciiu2" (división), "g7" (7 grandes sectores del informe) o
"s14" (14 actividades del INEI).
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import kendalltau, pearsonr, spearmanr

import wipo35
from catalogos import ASJC, ASJC_SSH, G7, INEI14_CORTO, S14_A_G7, g7_de_ciiu2

DATA = Path(__file__).resolve().parent / "data"

PARAM = dict(
    anio_ini=2010, anio_fin=2024, anio_esp=2025, corte=2017,
    rca_u=1.0, mult=3.0, min_cel=5, min_uni=30, div_pat=(1, 39),
    ssh=True, scoremin=1, pat_baja=True, pat_dup=True, pat_otor=False, alp=False, modal=0,
    minact_s=20, minact_t=5, mincel_s=2, mincel_t=1, iter=100,
    excluir72=False,
)
NIVELES = {"g7": "7 grandes sectores (informe)", "s14": "14 actividades del INEI", "ciiu2": "Divisiones CIIU"}


# =============================================================================
# Carga
# =============================================================================
ARCHIVOS = ("art", "pat", "pat_ciiu", "pat_ipc", "vab14", "vab_tot", "puente", "ciiu")


def buscar_datos(carpeta=DATA):
    """Devuelve la carpeta con los .parquet: data/ o, si no está, la carpeta de la app (raíz del repositorio)."""
    for c in (Path(carpeta), Path(__file__).resolve().parent):
        if all((c / f"{k}.parquet").exists() for k in ARCHIVOS):
            return c
    faltan = [f"{k}.parquet" for k in ARCHIVOS if not (Path(carpeta) / f"{k}.parquet").exists()]
    raise FileNotFoundError(
        f"No se encontraron los datos de la app. Faltan en la carpeta data/: {', '.join(faltan)}. "
        "Suba la carpeta data/ completa (8 archivos .parquet) junto a app.py.")


def cargar(carpeta=DATA):
    c = buscar_datos(carpeta)
    D = {k: pd.read_parquet(c / f"{k}.parquet") for k in ARCHIVOS}
    cat = D["ciiu"]
    D["nom"] = dict(zip(cat["ciiu2"], cat["ciiu_nom"]))
    D["c2s14"] = dict(zip(cat["ciiu2"], cat["s14"].astype("Int64")))
    D["s14lab"] = dict(zip(D["vab14"]["s14"], D["vab14"]["s14_label"]))
    return D


def etiqueta(nivel, k, D=None):
    if pd.isna(k):
        return "Sin sector"
    if nivel == "g7":
        return G7.get(int(k), str(k))
    if nivel == "s14":
        return INEI14_CORTO.get(int(k), str(k))
    return f"{k} {D['nom'].get(k, '')}" if D else str(k)


def agrega_nivel(df, nivel, D, col="ciiu2"):
    """Agrega la columna de nivel (g7 / s14) a partir de la división CIIU."""
    df = df.copy()
    if nivel == "g7":
        df["sector"] = df[col].map(g7_de_ciiu2)
    elif nivel == "s14":
        df["sector"] = df[col].map(D["c2s14"]).astype("float")
    else:
        df["sector"] = df[col]
    return df


def ventana(year, P=PARAM):
    return np.where(year <= P["corte"], 1, 2)


# =============================================================================
# Bases de trabajo (equivalentes a art.dta, art_asjc.dta, pat_ciiu*.dta)
# =============================================================================
def articulos(D, P=PARAM, periodo="ppal", campo_ciiu="ciiu2"):
    """Artículos del universo sectorial (sin división 99) del periodo pedido."""
    a = D["art"].copy()
    if campo_ciiu != "ciiu2":
        a["ciiu2"] = a[campo_ciiu]
    a = a[a["ciiu2"] != "99"]
    if P.get("excluir72"):
        a = a[a["ciiu2"] != "72"]
    if periodo == "ppal":
        a = a[a["year"].between(P["anio_ini"], P["anio_fin"])]
    elif periodo == "esp":
        a = a[a["year"] == P["anio_esp"]]
    if P.get("scoremin", 1) > 1:                       # bandas por percentil (sensibilidad)
        ref = D["art"][(D["art"]["year"].between(P["anio_ini"], P["anio_fin"])) & (D["art"]["ciiu2"] != "99")]
        p10, p50 = np.percentile(ref["score"], [10, 50])
        corte = p10 if P["scoremin"] == 2 else p50
        a = a[a["score"] >= corte]
    return a


def art_asjc(D, P=PARAM, periodo="ppal", campo_ciiu="ciiu2"):
    a = articulos(D, P, periodo, campo_ciiu)
    a = a[a["asjc2"].notna()].copy()
    a["asjc2"] = a["asjc2"].astype(int)
    if not P.get("ssh", True):
        a = a[~a["asjc2"].isin(ASJC_SSH)]
    a["w"] = 1.0                                         # una sola área por artículo
    return a


def solicitudes(D, P=PARAM, periodo="ppal"):
    p = D["pat"]
    if periodo == "ppal":
        p = p[p["year"].between(P["anio_ini"], P["anio_fin"])]
    elif periodo == "esp":
        p = p[p["year"] == P["anio_esp"]]
    if not P.get("pat_baja", True):
        p = p[p["baja_confianza"] == 0]
    if not P.get("pat_dup", True):
        p = p[p["posible_duplicado"] == 0]
    if P.get("pat_otor", False):
        p = p[p["otorgado"] == 1]
    if P.get("modal", 0):
        p = p[p["modalidad"] == P["modal"]]
    return p


def pat_ciiu(D, P=PARAM, periodo="ppal"):
    p = solicitudes(D, P, periodo)
    pc = D["pat_ciiu"].merge(p[["pid", "year"]], on="pid")
    pc["peso"] = pc["w_alp"] if P.get("alp") else pc["w"]
    if P.get("excluir72"):
        pc = pc[pc["ciiu2"] != "72"]
    return pc


def pat_ciiu_wipo(D, P=PARAM, periodo="ppal"):
    pc = pat_ciiu(D, P, periodo)
    x = pc.merge(D["pat_ipc"], on="pid")
    x["y"] = x["peso"] * x["v"]
    return x


def base_metodoA(D, P=PARAM, periodo="ppal"):
    """Base larga per | ciiu2 | dim | campo | y  (per 0 total, 1 y 2 ventanas)."""
    s = art_asjc(D, P, periodo)
    s = s.assign(dim="S", campo="S" + s["asjc2"].astype(str), y=s["w"])[["year", "ciiu2", "dim", "campo", "y"]]
    t = pat_ciiu_wipo(D, P, periodo)
    t = t[t["wipo35"] != 99]
    t = t.assign(dim="T", campo="T" + t["wipo35"].astype(int).map("{:02d}".format))[["year", "ciiu2", "dim", "campo", "y"]]
    b = pd.concat([s, t], ignore_index=True)
    b["per"] = ventana(b["year"], P)
    tot = b.groupby(["ciiu2", "dim", "campo"], as_index=False)["y"].sum().assign(per=0)
    v = b.groupby(["per", "ciiu2", "dim", "campo"], as_index=False)["y"].sum()
    return pd.concat([tot, v], ignore_index=True)


# =============================================================================
# Capacidades (ec. 1-4 del informe)
# =============================================================================
def capacidades(b, unidad="ciiu2", campo="campo", y="y", grupo=None,
                min_cel=5, rca_u=1.0, mult=3.0):
    """RCA, N efectivo, rango y capacidades relativa, absoluta y combinada."""
    g = list(grupo or [])
    d = b[b[y] > 0].copy()
    d["Yc"] = d.groupby(g + [unidad])[y].transform("sum")
    d["Yf"] = d.groupby(g + [campo])[y].transform("sum")
    d["Y"] = d.groupby(g)[y].transform("sum") if g else d[y].sum()
    d["rca"] = (d[y] / d["Yc"]) / (d["Yf"] / d["Y"])
    d["s"] = d[y] / d["Yf"]
    d["neff"] = 1 / d.groupby(g + [campo])["s"].transform(lambda s: (s ** 2).sum())
    d["rango"] = d.groupby(g + [campo])[y].rank(ascending=False, method="first")
    ok = d[y] >= min_cel
    d["cap_rel"] = (ok & (d["rca"] >= rca_u)).astype(int)
    d["cap_abs"] = (ok & (d["rango"] <= d["neff"])).astype(int)
    d["cap"] = (ok & ((d["rango"] <= d["neff"]) | ((d["rca"] >= rca_u) & (d["rango"] <= mult * d["neff"])))).astype(int)
    d["rsca"] = (d["rca"] - 1) / (d["rca"] + 1)
    return d


def pctrank(x):
    """Rango percentil 0-100 entre los valores no faltantes."""
    r = x.rank(method="average")
    n = x.notna().sum()
    return 100 * (r - 1) / (n - 1) if n > 1 else r * np.nan


# =============================================================================
# Complejidad (Hidalgo-Hausmann y Fitness-Complexity)
# =============================================================================
def complejidad(cap, unidad, campo="campo", iteraciones=100):
    """Complejidad de campos y actores sobre la matriz binaria de capacidades."""
    m = cap[cap["cap"] == 1].pivot_table(index=unidad, columns=campo, values="cap", aggfunc="max", fill_value=0)
    m = m.loc[m.sum(axis=1) > 0, m.sum(axis=0) > 0]
    M = m.values.astype(float)
    k = M.sum(axis=1)
    u = M.sum(axis=0)
    Mt = (M.T / u[:, None]) @ (M / k[:, None])            # U^-1 M' D^-1 M
    val, vec = np.linalg.eig(Mt)
    o = np.argsort(-np.abs(val.real))
    l2 = float(val.real[o[1]])
    pci = vec[:, o[1]].real
    if np.corrcoef(pci, u)[0, 1] > 0:
        pci = -pci
    pci = (pci - pci.mean()) / pci.std(ddof=1)
    # Actores (ECI)
    eci = (M @ pci[:, None]).ravel() / k
    # Fitness-Complexity
    F = np.ones(M.shape[0])
    Q = np.ones(M.shape[1])
    for _ in range(iteraciones):
        F1 = M @ Q
        Q1 = 1 / (M.T @ (1 / F))
        F, Q = F1 / F1.mean(), Q1 / Q1.mean()
    campos = pd.DataFrame({campo: m.columns, "cx_ubi": u, "cx_pci": pci, "cx_cpx": np.log(Q)})
    actores = pd.DataFrame({unidad: m.index, "cx_div": k, "cx_eci": eci, "cx_fit": np.log(F)})
    return campos, actores, l2


def red_actores(D, P=PARAM, red="S", umbral=None):
    if red == "S":
        a = art_asjc(D, P)
        a = a[a["inst_id"].notna()]
        d = a.groupby(["inst_id", "asjc2"], as_index=False)["w"].sum().rename(columns={"w": "y", "inst_id": "actor"})
        d["campo"] = "S" + d["asjc2"].astype(str)
        um = P["minact_s"] if umbral is None else umbral
        mc = P["mincel_s"]
    else:
        t = pat_ciiu_wipo(D, P)
        t = t[(t["wipo35"] != 99)].merge(D["pat"][["pid", "titular"]], on="pid")
        t = t[t["titular"] != ""]
        d = t.groupby(["titular", "wipo35"], as_index=False)["y"].sum().rename(columns={"titular": "actor"})
        d["campo"] = "T" + d["wipo35"].astype(int).map("{:02d}".format)
        um = P["minact_t"] if umbral is None else umbral
        mc = P["mincel_t"]
    d = d[d.groupby("actor")["y"].transform("sum") >= um]
    return d, mc


def complejidad_campos(D, P=PARAM, red="S", umbral=None):
    d, mc = red_actores(D, P, red, umbral)
    c = capacidades(d, unidad="actor", min_cel=mc, rca_u=P["rca_u"], mult=P["mult"])
    campos, actores, l2 = complejidad(c, "actor", iteraciones=P["iter"])
    yf = d.groupby("campo")["y"].sum().rename("Yf")
    campos = campos.merge(yf, on="campo", how="left")
    campos["fx"] = (campos["cx_pci"] - campos["cx_pci"].mean()) / campos["cx_pci"].std(ddof=1)
    if red == "S":
        campos["nombre"] = campos["campo"].str[1:].astype(int).map(ASJC)
    else:
        campos["nombre"] = campos["campo"].str[1:].astype(int).map(wipo35.nombre)
    info = dict(actores=len(actores), actores_red=d["actor"].nunique(), campos=len(campos), lambda2=l2,
                pear_pf=pearsonr(campos["cx_pci"], campos["cx_cpx"])[0],
                spear_pf=spearmanr(campos["cx_pci"], campos["cx_cpx"])[0],
                kend_pf=kendalltau(campos["cx_pci"], campos["cx_cpx"])[0],
                spear_pu=spearmanr(campos["cx_pci"], campos["cx_ubi"])[0])
    return campos.sort_values("fx", ascending=False, ignore_index=True), actores, info


# =============================================================================
# Indicadores por división (04_capacidades_ranking.do)
# =============================================================================
def sectores(D, P=PARAM, b=None):
    b = base_metodoA(D, P) if b is None else b
    c = capacidades(b, grupo=["per", "dim"], min_cel=P["min_cel"], rca_u=P["rca_u"], mult=P["mult"])
    c["_s2"] = (c["y"] / c["Yc"]) ** 2
    x = c.groupby(["per", "dim", "ciiu2"]).agg(vol=("y", "sum"), ncap=("cap", "sum"),
                                               ncap_rel=("cap_rel", "sum"), ncap_abs=("cap_abs", "sum"),
                                               hhi=("_s2", "sum")).reset_index()
    x["div_ef"] = 1 / x["hhi"]
    n1 = P["corte"] - P["anio_ini"] + 1
    n2 = P["anio_fin"] - P["corte"]
    w = x.pivot_table(index=["dim", "ciiu2"], columns="per", values="vol").reset_index()
    w["crec"] = np.where(w.get(1, 0).fillna(0) >= 10, (w.get(2).fillna(0) / n2) / (w.get(1) / n1) - 1, np.nan)
    t = x[x["per"] == 0].merge(w[["dim", "ciiu2", "crec"]], on=["dim", "ciiu2"], how="left")
    t = t.pivot_table(index="ciiu2", columns="dim", values=["vol", "ncap", "ncap_rel", "ncap_abs", "div_ef", "crec"])
    t.columns = [f"{a}{b}" for a, b in t.columns]
    t = t.reset_index()
    for v in ["volS", "volT", "ncapS", "ncapT"]:
        if v not in t:
            t[v] = 0.0
        t[v] = t[v].fillna(0)
    t = t[t["ciiu2"] != "99"]
    for d in "ST":
        ok = t[f"vol{d}"] >= P["min_uni"]
        comp = pd.DataFrame({
            "p1": pctrank(np.log(t[f"vol{d}"].where(ok))),
            "p2": pctrank(t[f"ncap{d}"].where(ok)),
            "p3": pctrank(t[f"div_ef{d}"].where(ok))})
        t[f"icap{d}"] = comp.mean(axis=1).where(ok)
        t[f"rk{d}"] = t[f"icap{d}"].rank(ascending=False, method="first")
        t[f"sh{d}"] = 100 * t[f"vol{d}"] / t[f"vol{d}"].sum()
    # Otorgamiento y universidades (fraccional)
    pc = pat_ciiu(D, P).merge(D["pat"][["pid", "otorgado", "concluido", "tipo_sol", "modalidad"]], on="pid")
    pc["univ"] = (pc["tipo_sol"] == "Universidad").astype(int)
    g = pc.assign(o=pc["peso"] * pc["otorgado"], c=pc["peso"] * pc["concluido"], u=pc["peso"] * pc["univ"],
                  mu=pc["peso"] * (pc["modalidad"] == 2)).groupby("ciiu2")[["peso", "o", "c", "u", "mu"]].sum()
    g["tasa_otorg"] = np.where(g["c"] >= 5, 100 * g["o"] / g["c"], np.nan)
    g["pct_univ"] = 100 * g["u"] / g["peso"]
    g["pct_mu"] = 100 * g["mu"] / g["peso"]
    t = t.merge(g[["tasa_otorg", "pct_univ", "pct_mu"]].reset_index(), on="ciiu2", how="left")
    t["ciiu_nom"] = t["ciiu2"].map(D["nom"])
    t["g7"] = t["ciiu2"].map(g7_de_ciiu2)
    t["s14"] = t["ciiu2"].map(D["c2s14"]).astype("float")
    return t, c


# =============================================================================
# Complejidad heredada por sector (05_complejidad.do, ec. 6)
# =============================================================================
def complejidad_sectores(D, P=PARAM, nivel="ciiu2", fxS=None, fxT=None, sec=None):
    fxS = complejidad_campos(D, P, "S")[0] if fxS is None else fxS
    fxT = complejidad_campos(D, P, "T")[0] if fxT is None else fxT
    s = art_asjc(D, P).assign(campo=lambda d: "S" + d["asjc2"].astype(str))
    s = agrega_nivel(s, nivel, D).merge(fxS[["campo", "fx"]], on="campo", how="left")
    s["wc"] = s["w"] * s["fx"].notna()
    s["wfx"] = s["w"] * s["fx"].fillna(0)
    S = s.groupby("sector")[["wfx", "wc", "w"]].sum()
    S["cxS"] = S["wfx"] / S["wc"]
    t = pat_ciiu_wipo(D, P)
    t = agrega_nivel(t[t["wipo35"] != 99].assign(campo=lambda d: "T" + d["wipo35"].astype(int).map("{:02d}".format)),
                     nivel, D).merge(fxT[["campo", "fx"]], on="campo", how="left")
    t["yc"] = t["y"] * t["fx"].notna()
    t["yfx"] = t["y"] * t["fx"].fillna(0)
    T = t.groupby("sector")[["yfx", "yc", "y"]].sum()
    T["cxT"] = T["yfx"] / T["yc"]
    r = S[["cxS", "w"]].join(T[["cxT", "y"]], how="outer").reset_index()
    r = r.rename(columns={"w": "volS", "y": "volT"}).fillna({"volS": 0, "volT": 0})
    r = r[r["sector"].notna()]
    m = P["min_uni"] if nivel == "ciiu2" else 0
    for d in "ST":
        v = r[f"cx{d}"].where(r[f"vol{d}"] >= max(m, 1e-9))
        r[f"z{d}"] = (v - v.mean()) / v.std(ddof=1)
    r["cx_base"] = r[["zS", "zT"]].mean(axis=1)           # como egen rowmean (componentes disponibles)
    r["cx_tipo"] = np.select([r["zS"].notna() & r["zT"].notna(), r["zS"].notna(), r["zT"].notna()],
                             ["S y T", "Solo S", "Solo T"], "")
    r["nombre"] = [etiqueta(nivel, k, D) for k in r["sector"]]
    return r.sort_values("cx_base", ascending=False, ignore_index=True)


# =============================================================================
# Correspondencia (06_correspondencia.do)
# =============================================================================
def icr(D, P=PARAM, b=None):
    """
    ICR por división (06_correspondencia.do / nucleo_sector). La tasa de referencia de
    cada área se calcula con las DEMÁS divisiones de bienes (div_pat) con al menos
    min_uni artículos; T_c son las solicitudes fraccionales de la base del Método A.
    """
    b = base_metodoA(D, P) if b is None else b
    b0 = b[b["per"] == 0]
    Sca = b0[b0["dim"] == "S"].groupby(["ciiu2", "campo"])["y"].sum().unstack(fill_value=0)
    Tc = b0[b0["dim"] == "T"].groupby("ciiu2")["y"].sum()
    Sc = Sca.sum(axis=1)
    T = Tc.reindex(Sca.index).fillna(0)
    r = T / Sc
    d0, d1 = P["div_pat"]
    nuc = Sca.index.astype(int).to_series(index=Sca.index).between(d0, d1) & (Sc >= P["min_uni"])
    Sn = Sca[nuc]
    num, den = Sn.mul(r[nuc], axis=0).sum(), Sn.sum()
    That, That_nac = {}, {}
    for c in Sca.index:
        nc, dc = (num - Sca.loc[c] * r[c], den - Sca.loc[c]) if nuc[c] else (num, den)
        That[c] = (Sca.loc[c] * (nc / dc).replace([np.inf, -np.inf], np.nan).fillna(0)).sum()
        That_nac[c] = (Sca.loc[c] * (num / den).fillna(0)).sum()
    out = pd.DataFrame({"S": Sc, "T": T, "That": pd.Series(That), "That_nac": pd.Series(That_nac)})
    out = out.rename_axis("ciiu2").reset_index()
    ok = nuc.reindex(out["ciiu2"]).values
    out["icr"] = np.where(ok, out["T"] / out["That"], np.nan)
    out["icr_nac"] = np.where(ok, out["T"] / out["That_nac"], np.nan)
    for q in (50, 75, 90):
        k = np.nanpercentile(out["icr"], q)
        out[f"k{q}"] = k
        out[f"ref{q}"] = np.where(ok, k * out["That"], np.nan)
        out[f"dif{q}"] = out[f"ref{q}"] - out["T"]
    out["pat100"] = 100 * out["T"] / out["S"]
    out["ciiu_nom"] = out["ciiu2"].map(D["nom"])
    return out


def correspondencia_area(D, P=PARAM):
    t = pat_ciiu_wipo(D, P).groupby("ciiu2")["y"].sum()
    a = art_asjc(D, P).groupby(["ciiu2", "asjc2"])["w"].sum().rename("Sca").reset_index()
    a["Sc"] = a.groupby("ciiu2")["Sca"].transform("sum")
    a["T"] = a["ciiu2"].map(t).fillna(0)
    a["r"] = a["T"] / a["Sc"]
    d0, d1 = P["div_pat"]
    a["bienes"] = a["ciiu2"].astype(int).between(d0, d1) & (a["Sc"] >= P["min_uni"])
    g = a.assign(num=a["Sca"] * a["r"], num_b=a["Sca"] * a["r"] * a["bienes"], Sb=a["Sca"] * a["bienes"]) \
         .groupby("asjc2")[["Sca", "Sb", "num", "num_b"]].sum()
    g["pct_b"] = 100 * g["Sb"] / g["Sca"]
    g["rho_all"] = 100 * g["num"] / g["Sca"]
    g["rho_b"] = 100 * g["num_b"] / g["Sb"]
    g = g.reset_index().rename(columns={"Sca": "art"})
    g["area"] = g["asjc2"].map(ASJC)
    return g.sort_values("rho_all", ascending=False, ignore_index=True)


def distribucion_tecnologica(D, P=PARAM, fxT=None):
    a = articulos(D, P).groupby("ciiu2").size().rename("art").reset_index()
    d = a.merge(D["puente"], on="ciiu2")
    d = d.assign(d=d["art"] * d["p"]).groupby("wipo35")["d"].sum()
    t = pat_ciiu_wipo(D, P)
    t = t[t["wipo35"] != 99].groupby("wipo35")["y"].sum()
    x = pd.DataFrame({"T": t, "d": d}).fillna(0)
    x["ref"] = x["d"] / x["d"].sum() * x["T"].sum()
    x["razon"] = x["T"] / x["ref"]
    x["sh_d"] = 100 * x["d"] / x["d"].sum()
    x["sh_t"] = 100 * x["T"] / x["T"].sum()
    x = x.reset_index()
    x["campo"] = "T" + x["wipo35"].astype(int).map("{:02d}".format)
    x["nombre"] = x["wipo35"].map(wipo35.nombre)
    if fxT is not None:
        x = x.merge(fxT[["campo", "fx"]], on="campo", how="left")
    return x.sort_values("ref", ascending=False, ignore_index=True)


def rezagos(D, P=PARAM):
    a = articulos(D, P).groupby(["ciiu2", "year"]).size().rename("S")
    t = pat_ciiu(D, P).groupby(["ciiu2", "year"])["peso"].sum().rename("T")
    idx = pd.MultiIndex.from_product([sorted(set(a.index.get_level_values(0)) | set(t.index.get_level_values(0))),
                                      range(P["anio_ini"], P["anio_fin"] + 1)], names=["ciiu2", "year"])
    x = pd.concat([a, t], axis=1).reindex(idx).fillna(0).reset_index()
    d0, d1 = P["div_pat"]
    x = x[x.groupby("ciiu2")["S"].transform("sum") >= P["min_uni"]]
    x = x[x["ciiu2"].astype(int).between(d0, d1)].sort_values(["ciiu2", "year"])
    x["lS"], x["lT"] = np.log1p(x["S"]), np.log1p(x["T"])
    x["mS"] = x.groupby("ciiu2")["lS"].transform("mean")
    x["mT"] = x.groupby("ciiu2")["lT"].transform("mean")
    filas = []
    for k in (0, 1, 3, 5):
        x["lSk"] = x.groupby("ciiu2")["lS"].shift(k)
        z = x.dropna(subset=["lSk"])
        filas.append(dict(k=k, obs=len(z), rho_pool=spearmanr(z["lT"], z["lSk"])[0],
                          rho_within=np.corrcoef(z["lT"] - z["mT"], z["lSk"] - z["mS"])[0, 1]))
    return pd.DataFrame(filas)


# =============================================================================
# Intensidad y alineamiento (07_intensidad_alineamiento.do), a 7 o 14 sectores
# =============================================================================
def vab_nivel(D, nivel="g7"):
    v = D["vab14"].copy()
    v["sector"] = v["s14"].map(S14_A_G7) if nivel == "g7" else v["s14"]
    return v.groupby(["year", "sector"], as_index=False)["vab"].sum()


def matriz_sector(D, P=PARAM, nivel="g7", periodo=None, tipo_por="ppal"):
    """T08 / T18 a 7 grandes sectores o 14 actividades del INEI."""
    a1, a2 = periodo or (P["anio_ini"], P["anio_fin"])
    a = agrega_nivel(articulos(D, P, periodo=None), nivel, D)
    a = a[a["year"].between(a1, a2)].groupby("sector").size().rename("art")
    p = agrega_nivel(pat_ciiu(D, P, periodo=None), nivel, D)
    p = p[p["year"].between(a1, a2)].groupby("sector")["peso"].sum().rename("pat")
    v = vab_nivel(D, nivel)
    v = v[v["year"].between(a1, a2)].groupby("sector")["vab"].sum()
    x = pd.concat([v, a, p], axis=1).fillna(0)
    x = x[x.index.notna()]
    for c in ("art", "pat", "vab"):
        x[f"sh_{c}"] = 100 * x[c] / x[c].sum()
    x["iec"] = x["sh_art"] / x["sh_vab"]
    x["iet"] = x["sh_pat"] / x["sh_vab"]
    x["iacep"] = np.sqrt(x["iec"] * x["iet"])
    x["int_c"] = x["art"] / (x["vab"] / 1000)
    x["int_t"] = x["pat"] / (x["vab"] / 1000)
    x["dS"] = x["sh_art"] - x["sh_vab"]
    x["dT"] = x["sh_pat"] - x["sh_vab"]
    wmed = x["sh_vab"].median()
    x["tipologia"] = np.select(
        [(x.iec >= 1) & (x.iet >= 1), (x.iec >= 1) & (x.iet < 1), (x.iec < 1) & (x.iet >= 1)],
        ["Alineamiento alto en ciencia y tecnología", "Ciencia sin correspondencia tecnológica",
         "Tecnología sin base científica"], "Brecha científica y tecnológica")
    x.loc[(x.iec < 1) & (x.iet < 1) & (x.sh_vab >= wmed), "tipologia"] += " (sector de alto peso)"
    x = x.reset_index().rename(columns={"index": "sector"})
    x["nombre"] = [etiqueta(nivel, k, D) for k in x["sector"]]
    if nivel == "s14":
        x["g7"] = x["sector"].map(S14_A_G7).map(G7)
    return x


def rca_sector_campo(D, P=PARAM, nivel="s14", dim="S"):
    """RCA y capacidad combinada sector (g7/s14/división) × área ASJC o campo WIPO."""
    b = base_metodoA(D, P)
    b = agrega_nivel(b[(b["per"] == 0) & (b["dim"] == dim)], nivel, D)
    b = b[b["sector"].notna()].groupby(["sector", "campo"], as_index=False)["y"].sum()
    c = capacidades(b, unidad="sector", min_cel=P["min_cel"], rca_u=P["rca_u"], mult=P["mult"])
    c["sector_nom"] = [etiqueta(nivel, k, D) for k in c["sector"]]
    k = c["campo"].str[1:].astype(int)
    c["campo_nom"] = k.map(ASJC) if dim == "S" else k.map(wipo35.nombre)
    return c


# =============================================================================
# Potencial y tipología (08_tipologia_potencial.do)
# =============================================================================
def potencial(D, P=PARAM, sec=None, cx=None, ic=None):
    sec = sectores(D, P)[0] if sec is None else sec
    cx = complejidad_sectores(D, P) if cx is None else cx
    ic = icr(D, P) if ic is None else ic
    t = sec.merge(cx[["sector", "zS", "zT", "cx_base"]].rename(columns={"sector": "ciiu2"}), on="ciiu2", how="left") \
           .merge(ic[["ciiu2", "icr"]], on="ciiu2", how="left")
    t = t[(t["volS"] >= P["min_uni"]) | (t["volT"] >= P["min_uni"])].copy()
    d0, d1 = P["div_pat"]
    t["bienes"] = t["ciiu2"].astype(int).between(d0, d1)
    for d in "ST":
        t[f"ic{d}"] = t[f"icap{d}"].fillna(0)
        t[f"lim{d}"] = (t[f"vol{d}"] > 0) & (t[f"vol{d}"] < P["min_uni"])
    t["pc_cx"] = pctrank(t["cx_base"])
    t["crec"] = t[["crecS", "crecT"]].mean(axis=1)
    t["pc_crec"] = pctrank(t["crec"])
    t["ipi"] = t[["icS", "icT", "pc_cx", "pc_crec"]].mean(axis=1)
    t["rk_ipi"] = t["ipi"].rank(ascending=False, method="first")
    qS, qT = t["crecS"].quantile(.75), t["crecT"].quantile(.75)
    tipo = pd.Series(np.nan, index=t.index)
    reglas = [
        (t.icS >= 50) & (t.icT >= 50) & (t.cx_base >= 0),
        (t.icS >= 50) & t.bienes & ((t.icr < 1) | (t.icT < 50)),
        (t.icS >= 50) & ~t.bienes,
        (t.icT >= 50) & (t.icS < 50),
        (t.crecS >= qS) | (t.crecT >= qT),
    ]
    for k, r in enumerate(reglas, start=1):
        tipo = tipo.where(tipo.notna() | ~r.fillna(False), k)
    t["tipo"] = tipo.fillna(6).astype(int)
    t["tipologia"] = t["tipo"].map(TIPOS)
    return t.sort_values("rk_ipi", ignore_index=True)


TIPOS = {1: "Alto potencial", 2: "Ciencia sin correspondencia tecnológica", 3: "Ciencia de servicios",
         4: "Tecnología sin base científica propia", 5: "Potencial emergente", 6: "Baja actividad"}


# =============================================================================
# Universo y conciliación (03_conciliacion.do)
# =============================================================================
def conciliacion_articulos(D, P=PARAM):
    a = D["art"]
    pp = a["year"].between(P["anio_ini"], P["anio_fin"])
    es = a["year"] == P["anio_esp"]
    d99 = a["ciiu2"] == "99"
    sa = a["asjc2"].isna()
    inst = a["inst_id"].notna()
    filas = [("Registros descargados de Scopus con afiliación peruana (Producto 3)", None, None, 102731),
             ("Universo de artículos del Producto 3", pp, es, None),
             ("(-) División CIIU 99, organizaciones extraterritoriales", pp & d99, es & d99, None),
             ("Universo sectorial (sin división 99)", pp & ~d99, es & ~d99, None),
             ("(-) Revista sin área ASJC", pp & ~d99 & sa, es & ~d99 & sa, None),
             ("Universo división × área ASJC (cap. 4, 6 y 7)", pp & ~d99 & ~sa, es & ~d99 & ~sa, None),
             ("  de ellos, con institución peruana (AF-ID)", pp & ~d99 & ~sa & inst, es & ~d99 & ~sa & inst, None)]
    out = []
    for txt, c1, c2, tot in filas:
        if tot is not None:
            out.append((txt, np.nan, np.nan, tot))
        else:
            out.append((txt, int(c1.sum()), int(c2.sum()), int(c1.sum() + c2.sum())))
    return pd.DataFrame(out, columns=["Paso", f"{P['anio_ini']}-{P['anio_fin']}", str(P["anio_esp"]), "Total"])


def conciliacion_patentes(D, P=PARAM):
    p = D["pat"]
    pp = p["year"].between(P["anio_ini"], P["anio_fin"])
    es = p["year"] == P["anio_esp"]
    sc = p["sin_ciiu"] == 1
    filas = [("Universo de solicitudes del Producto 4", True),
             ("  Patentes de invención", p["modalidad"] == 1),
             ("  Modelos de utilidad", p["modalidad"] == 2),
             ("(-) Sin CIIU asignada (IPC no válido)", sc),
             ("Universo sectorial: solicitudes con división CIIU", ~sc),
             ("  Marca: baja confianza en la concordancia", ~sc & (p["baja_confianza"] == 1)),
             ("  Marca: posible duplicado", ~sc & (p["posible_duplicado"] == 1)),
             ("  Concluidas", ~sc & (p["concluido"] == 1)),
             ("  Otorgadas", ~sc & (p["otorgado"] == 1))]
    out = []
    for txt, c in filas:
        c = pd.Series(c, index=p.index) if isinstance(c, bool) else c
        out.append((txt, int((c & pp).sum()), int((c & es).sum()), int(c.sum())))
    return pd.DataFrame(out, columns=["Paso", f"{P['anio_ini']}-{P['anio_fin']}", str(P["anio_esp"]), "Total"])


def serie_anual(D, nivel=None):
    a = D["art"]
    p = D["pat"]
    if nivel is None:
        x = pd.DataFrame({"Artículos": a.groupby("year").size(),
                          "Solicitudes": p.groupby("year").size(),
                          "Patentes de invención": p[p.modalidad == 1].groupby("year").size(),
                          "Modelos de utilidad": p[p.modalidad == 2].groupby("year").size()}).fillna(0)
        return x.astype(int).reset_index().rename(columns={"index": "Año", "year": "Año"})
    return None
