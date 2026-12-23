"""
prep_data.py — Construye la carpeta data/ de la app a partir de los insumos del OS5.

Uso:  python prep_data.py [carpeta_insumos]      (por defecto ./insumos)

Insumos (mismos archivos que lee main_OS5.do):
  base_articulos_P3.dta                 Producto 3 (44 129 artículos, con sector INEI)
  patentes.dta                          Producto 4 (6 453 solicitudes)
  fraccional.dta                        Producto 4 (solicitud × clase CIIU, pesos)
  7_pbi_act_econ_n14_kte_1994-2025.xlsx INEI, PBI por 14 actividades, precios de 2007
  ipc4_to_isic_rev4_4.txt               concordancia ALP (Lybbert y Zolas)
  ISIC_Rev4_Spanish.txt                 nombres CIIU Rev.4
  etiqueta_ciiu_inei.xlsx               CIIU 2 dígitos -> sector INEI 14 y 54

Salidas (parquet, sin títulos largos de más): art, pat, pat_ciiu, pat_ipc, vab14,
vab_tot, puente, ciiu, inei.
"""
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

import wipo35
from catalogos import CIIU_CORTO, INEI14_CORTO, g7_de_ciiu2, s14_de_s7_label  # noqa: F401

AQUI = Path(__file__).resolve().parent


def norm_nombre(s):
    """Nombre de solicitante normalizado (mayúsculas, sin tildes ni puntuación)."""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c)).upper()
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    s = re.sub(r"\b(S A C|S A|SAC|SA|SRL|S R L|EIRL|E I R L)\b", " ", s)
    return " ".join(s.split())


def leer_vab14(ruta):
    """VAB del INEI a 14 actividades (millones de soles de 2007) + impuestos y PBI."""
    x = pd.read_excel(ruta, sheet_name="MillonesSoles", header=None)
    fila = next(i for i in range(15) if str(x.iloc[i, 0]).strip().startswith("Actividad"))
    cab = x.iloc[fila].tolist()
    x = x.iloc[fila + 1:].copy()
    x.columns = ["act"] + cab[1:]
    x["act"] = x["act"].astype(str).str.strip()
    anios = [c for c in x.columns[1:] if str(c)[:4].isdigit()]
    largo = x.melt(id_vars="act", value_vars=anios, var_name="col", value_name="v")
    largo["year"] = largo["col"].astype(str).str[:4].astype(int)
    largo["estado"] = np.where(largo["col"].astype(str).str.contains("E/"), "E",
                               np.where(largo["col"].astype(str).str.contains("P/"), "P", "D"))
    largo["v"] = pd.to_numeric(largo["v"], errors="coerce")
    return largo.dropna(subset=["v"])


def main(ins=None):
    ins = Path(ins) if ins else AQUI / "insumos"
    out = AQUI / "data"
    out.mkdir(exist_ok=True)

    # --- Sector INEI (tabla puente) -------------------------------------------
    t = pd.read_excel(ins / "etiqueta_ciiu_inei.xlsx", dtype=str)
    t.columns = [c.strip().upper() for c in t.columns]
    t = t.apply(lambda s: s.str.strip())

    # --- Artículos -------------------------------------------------------------
    a = pd.read_stata(ins / "base_articulos_P3.dta")
    assert len(a) == 44129, len(a)
    art = pd.DataFrame({
        "aid": a["rid_unico"].astype("int64"),
        "year": a["year"].astype(int),
        "title": a["title"],
        "ciiu2": a["ciiu2"].str.strip(),
        "ciiu2_abs": a["ciiu2_abs"].str.strip(),
        "ciiu2_tyab": a["ciiu2_tyab"].str.strip(),
        "score": a["score"].astype(float),
        "inst_id": a["afid_peru"].replace("", np.nan),
        "inst_nom": a["nombre_inst_peru"].replace("", np.nan),
        # Área ASJC = primera subárea de la revista (igual que 'area' de base_articulos.dta)
        "asjc2": np.floor(a["subarea_cod_1"] / 100).astype("Int64"),
        "area_txt": a["area"],
        "n_subareas": a["n_subareas"].astype(int),
        "s14": a["sector_inei14"].astype("Int64"),
        "s14_label": a["sector_inei14_label"],
        "s54": a["sector_inei54"].astype("Int64"),
        "s54_label": a["sector_inei54_label"],
    })
    for k in range(1, 17):
        c = f"subarea_cod_{k}"
        if c in a:
            art[c] = a[c].astype("Int64")
    art["div99"] = (art["ciiu2"] == "99").astype(int)
    art.to_parquet(out / "art.parquet", index=False)

    # --- Patentes --------------------------------------------------------------
    p = pd.read_stata(ins / "patentes.dta")
    assert len(p) == 6453, len(p)
    sol1 = p["solicitantes"].fillna("").str.split(";").str[0].str.strip()
    tipo = p["detalle_personeria"].fillna("").str.strip().str.upper()
    pat = pd.DataFrame({
        "pid": p["rid_unico"].astype("int64"),
        "expediente": p["expediente"],
        "year": p["ryear"].astype(int),
        "denominacion": p["denominacion"],
        "solicitantes": p["solicitantes"],
        "titular": sol1.map(norm_nombre),
        "tipo_sol": np.select([tipo == "UNIVERSIDAD", tipo == "NATURAL", tipo == "EMPRESA",
                               tipo.str.startswith("CENTRO DE INVESTIGACI")],
                              ["Universidad", "Persona natural", "Empresa", "Centro de investigación"],
                              "Otros"),
        "departamento": p["departamento"],
        "modalidad": p["modalidad"].astype(int),        # 1 invención, 2 modelo de utilidad
        "conclusion": p["conclusion"].fillna(""),
        "otorgado": p["otorgado"].astype(int),
        "concluido": p["concluido"].astype(int),
        "anios_otorg": p["anios_otorg"],
        "ipc4_lista": p["ipc4_lista"],
        "ciiu2": p["ciiu2"].str.strip(),
        "sin_ciiu": (p["metodo_match"] == "sin_asignar").astype(int),
        "baja_confianza": p["baja_confianza"].fillna(0).astype(int),
        "posible_duplicado": p["posible_duplicado"].fillna(0).astype(int),
    })
    pat.to_parquet(out / "pat.parquet", index=False)

    # Solicitud × campo WIPO (todos los IPC, peso v = 1/n)
    ipc = (pat[["pid", "ipc4_lista"]].assign(ipc4=lambda d: d["ipc4_lista"].str.split(";"))
           .explode("ipc4"))
    ipc["ipc4"] = ipc["ipc4"].str.strip().str.upper()
    ipc = ipc[ipc["ipc4"] != ""].drop_duplicates(["pid", "ipc4"])
    ipc["wipo35"] = ipc["ipc4"].map(wipo35.campo)
    ipc["v"] = 1 / ipc.groupby("pid")["ipc4"].transform("size")
    sin = sorted(ipc.loc[ipc["wipo35"] == 99, "ipc4"].unique())
    if sin:
        print("  IPC sin campo WIPO:", ", ".join(sin))
    ipc.groupby(["pid", "wipo35"], as_index=False)["v"].sum().to_parquet(out / "pat_ipc.parquet", index=False)

    # Solicitud × división CIIU (fraccional)
    f = pd.read_stata(ins / "fraccional.dta", columns=["rid_unico", "ciiu2", "w", "w_alp"])
    f["ciiu2"] = f["ciiu2"].str.strip()
    pc = f.rename(columns={"rid_unico": "pid"}).groupby(["pid", "ciiu2"], as_index=False)[["w", "w_alp"]].sum()
    assert np.allclose(pc.groupby("pid")["w"].sum(), 1, atol=1e-4)
    pc.to_parquet(out / "pat_ciiu.parquet", index=False)

    # --- VAB del INEI a 14 actividades -----------------------------------------
    v = leer_vab14(ins / "7_pbi_act_econ_n14_kte_1994-2025.xlsx")
    lab = t.drop_duplicates("SECTOR_INEI_14").set_index("SECTOR_INEI_14")
    etiquetas14 = dict(art.dropna(subset=["s14"]).drop_duplicates("s14")[["s14_label", "s14"]].values)
    v["s14"] = v["act"].map(etiquetas14)
    vab14 = v.dropna(subset=["s14"]).drop_duplicates(["year", "s14"])
    assert vab14["s14"].nunique() == 14, vab14["act"].unique()
    vab14 = vab14[["year", "estado", "s14", "act", "v"]].rename(columns={"v": "vab", "act": "s14_label"})
    vab14["s14"] = vab14["s14"].astype(int)
    vab14.to_parquet(out / "vab14.parquet", index=False)
    tot = v[v["act"].isin(["Producto Bruto Interno", "Derechos de Importación",
                           "Impuestos a los productos", "Valor Agregado"])]
    tot.pivot_table(index="year", columns="act", values="v").reset_index().to_parquet(
        out / "vab_tot.parquet", index=False)

    # --- Puente CIIU -> WIPO (ALP), como 03b_base_metodoA.do ----------------------
    pu = pd.read_csv(ins / "ipc4_to_isic_rev4_4.txt", dtype={"ipc4": str, "isic_rev4_4": str})
    pu["ciiu2"] = pu["isic_rev4_4"].str[:2]
    pu["wipo35"] = pu["ipc4"].str.upper().map(wipo35.campo)
    pu = pu[pu["wipo35"] != 99]
    n4 = pu.drop_duplicates(["ciiu2", "isic_rev4_4"]).groupby("ciiu2").size()
    pu["pp"] = pu["probability_weight"] / pu["ciiu2"].map(n4)
    pu = pu.groupby(["ciiu2", "wipo35"], as_index=False)["pp"].sum()
    pu["p"] = pu["pp"] / pu.groupby("ciiu2")["pp"].transform("sum")
    pu[["ciiu2", "wipo35", "p"]].to_parquet(out / "puente.parquet", index=False)

    # --- Catálogo de divisiones -----------------------------------------------------
    nm = pd.read_csv(ins / "ISIC_Rev4_Spanish.txt", dtype=str, encoding="utf-8")
    nm = nm[nm["Code"].str.fullmatch(r"\d\d")].rename(columns={"Code": "ciiu2", "Title": "ciiu_oficial"})
    inei = (art.dropna(subset=["s14"]).drop_duplicates("ciiu2")[["ciiu2", "s14", "s14_label", "s54", "s54_label"]])
    cat = nm.merge(inei, on="ciiu2", how="left")
    cat["ciiu_nom"] = cat["ciiu2"].map(CIIU_CORTO).fillna(cat["ciiu_oficial"])
    cat["g7"] = cat["ciiu2"].map(g7_de_ciiu2)
    # divisiones sin artículos: sector INEI desde el Excel
    t14 = t.set_index("CIIU2_R4")["SECTOR_INEI_14"]
    falta = cat["s14"].isna() & cat["ciiu2"].isin(t14.index)
    cat.loc[falta, "s14_label"] = cat.loc[falta, "ciiu2"].map(t14)
    cat.loc[falta, "s14"] = cat.loc[falta, "s14_label"].map(etiquetas14)
    cat.to_parquet(out / "ciiu.parquet", index=False)
    print(f"Listo: {len(art):,} artículos, {len(pat):,} solicitudes, {len(cat)} divisiones -> {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
