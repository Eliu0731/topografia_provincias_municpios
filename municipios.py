"""Municipios de una provincia (límites oficiales del IGN, municipios.gpkg, EPSG:32619) y el de mayor área.

    import municipios as mu
    mu.lista("Azua")            # [(nombre, km², geometría), ...] del más grande al más pequeño
    mu.mayor("Azua")            # (nombre, km², geometría) del municipio de mayor área

El área se mide en la proyección del archivo (UTM 19N, en metros), no en grados, y se calcula con la geometría (no con el campo KM2).
"""
import os
import relieve as rl

AQUI = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(AQUI, "municipios.gpkg")


def _codigo(provincia):
    """Código PROV de la provincia (provincias.gpkg, IGN)."""
    from pyogrio import raw
    _, _, _, campos = raw.read(rl.LIMITES, read_geometry=False, columns=["PROV", rl.CAMPO])
    for cod, nom in zip(campos[0], campos[1]):
        if rl._norm(nom) == rl._norm(provincia): return str(cod)
    raise SystemExit(f"«{provincia}» no está en {os.path.basename(rl.LIMITES)}")


def lista(provincia):
    """Municipios de la provincia: [(nombre bonito, km², geometría shapely en EPSG:32619)], del de mayor área al de menor."""
    import shapely
    from shapely.ops import unary_union
    from pyogrio import raw
    cod = _codigo(provincia)
    meta, _, geom, campos = raw.read(ARCHIVO, force_2d=True)
    f = list(meta["fields"]); cp, cn = campos[f.index("PROV")], campos[f.index("TOPO2" if "TOPO2" in f else "TOPONIMIA")]
    grupos = {}
    for g, p, n in zip(geom, cp, cn):
        if g is not None and str(p) == cod: grupos.setdefault(str(n), []).append(shapely.make_valid(shapely.from_wkb(g)))
    out = []
    for n, gs in grupos.items():
        u = unary_union(gs); out.append(((rl.bonito(n) if n.isupper() else n).replace(" De ", " de ").replace(" Del ", " del "), u.area / 1e6, u))
    out.sort(key=lambda t: -t[1])
    return out


def mayor(provincia):
    """(nombre, km², geometría) del municipio de mayor área de la provincia."""
    l = lista(provincia)
    if not l: raise SystemExit(f"No hay municipios de «{provincia}» en {os.path.basename(ARCHIVO)}")
    return l[0]


def buscar(provincia, nombre=None):
    """El municipio `nombre` de la provincia (sin importar tildes ni mayúsculas); sin nombre, el de mayor área."""
    l = lista(provincia)
    if not nombre: return l[0]
    for t in l:
        if rl._norm(t[0]) == rl._norm(nombre): return t
    raise SystemExit(f"«{nombre}» no es un municipio de {rl.bonito(provincia)}. Son: {', '.join(t[0] for t in l)}")


_PROVS = None


def provincias_geoms():
    """[(nombre bonito, geometría)] de las 32 provincias (provincias.gpkg, IGN), para el recuadro del país."""
    global _PROVS
    if _PROVS is None:
        import shapely
        from shapely.ops import unary_union
        from pyogrio import raw
        meta, _, geom, campos = raw.read(rl.LIMITES, force_2d=True)
        col = campos[list(meta["fields"]).index(rl.CAMPO)]
        g = {}
        for gg, n in zip(geom, col):
            if gg is not None: g.setdefault(str(n), []).append(shapely.make_valid(shapely.from_wkb(gg)))
        _PROVS = [(rl.bonito(n), unary_union(v)) for n, v in g.items()]
    return _PROVS
