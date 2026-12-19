"""Informe de estadísticas de la cuenta: visitas, alcance, interacción y tiempo de visionado de cada publicación.

    python estadisticas.py        (en GitHub Actions: opción «estadisticas»)
Escribe estadisticas.md (tabla legible) y estadisticas.json (datos completos).
Lo que la API no da (por ejemplo, la curva de retención segundo a segundo) solo se ve en la app de Instagram.
"""
import datetime as dt
import json
import os
import urllib.error
import urllib.parse
import urllib.request

import publicar

METRICAS_REEL = ["views", "reach", "likes", "comments", "shares", "saved", "total_interactions",
                 "ig_reels_avg_watch_time", "ig_reels_video_view_total_time"]
METRICAS_POST = ["views", "reach", "likes", "comments", "shares", "saved", "total_interactions"]


def pedir(ruta, **params):
    """Como publicar.llamar, pero devuelve el error en vez de parar el programa."""
    params["access_token"] = os.environ["IG_TOKEN"]
    url = f"{publicar.API}/{ruta}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return json.loads(r.read()), None
    except urllib.error.HTTPError as e:
        texto = e.read().decode(errors="replace").replace(os.environ["IG_TOKEN"], "***")
        try:
            return None, json.loads(texto)["error"]["message"]
        except Exception:
            return None, texto[:200]


def metricas(media_id, nombres):
    datos, error = pedir(f"{media_id}/insights", metric=",".join(nombres))
    if datos is None:   # alguna métrica no existe para este tipo de publicación: se piden de una en una
        datos, errores = {"data": []}, []
        for n in nombres:
            d, e = pedir(f"{media_id}/insights", metric=n)
            if d:
                datos["data"] += d["data"]
            else:
                errores.append(f"{n}: {e}")
        if errores and not datos["data"]:
            return {}, errores[0]
    salida = {}
    for m in datos.get("data", []):
        valores = m.get("values") or [{}]
        salida[m["name"]] = m.get("total_value", {}).get("value", valores[0].get("value"))
    return salida, None


def diagnostico_token():
    """Qué tipo de token es y qué permisos tiene (sin mostrar el token: solo sus 3 primeras letras)."""
    tok = os.environ["IG_TOKEN"]
    tipo = "Instagram (inicio de sesión con Instagram)" if tok.startswith("IG") else "Facebook"
    texto = f"Token: tipo {tipo}, empieza por «{tok[:3]}»."
    if not tok.startswith("IG"):
        yo, _ = pedir("me", fields="name")
        permisos, _ = pedir("me/permissions")
        concedidos = [p["permission"] for p in (permisos or {}).get("data", []) if p.get("status") == "granted"]
        texto += f" Es de: {(yo or {}).get('name')}. Permisos: {', '.join(concedidos) or 'no se pueden leer'}."
    return texto


def main():
    cuenta = publicar.buscar_cuenta()
    perfil, error = pedir(cuenta, fields="username,followers_count,media_count")
    medias, error_m = pedir(f"{cuenta}/media", limit=50,
                            fields="id,caption,media_type,media_product_type,timestamp,permalink,"
                                   "like_count,comments_count")
    filas = []
    for m in (medias or {}).get("data", []):
        es_reel = m.get("media_product_type") == "REELS"
        datos, aviso = metricas(m["id"], METRICAS_REEL if es_reel else METRICAS_POST)
        filas.append({"fecha": m["timestamp"], "tipo": "reel" if es_reel else m.get("media_type", "").lower(),
                      "texto": (m.get("caption") or "").split("\n")[0][:60], "enlace": m.get("permalink"),
                      "me_gusta": m.get("like_count"), "comentarios": m.get("comments_count"),
                      **datos, "aviso": aviso})
    ahora = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    informe = {"generado": ahora, "perfil": perfil, "error_perfil": error, "error_medias": error_m,
               "publicaciones": filas}
    with open("estadisticas.json", "w", encoding="utf-8") as f:
        json.dump(informe, f, ensure_ascii=False, indent=1)

    lineas = [f"# Estadísticas — {ahora}", "", diagnostico_token(), ""]
    if perfil:
        lineas.append(f"@{perfil.get('username')}: {perfil.get('followers_count')} seguidores, "
                      f"{perfil.get('media_count')} publicaciones")
    for e in (error, error_m):
        if e:
            lineas.append(f"Aviso: {e}")
    lineas += ["", "| Fecha | Tipo | Publicación | Visitas | Alcance | Me gusta | Coment. | Compart. | Guard. "
               "| Visionado medio (s) |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in filas:
        media_s = r.get("ig_reels_avg_watch_time")
        lineas.append(f"| {r['fecha'][:16].replace('T', ' ')} | {r['tipo']} | {r['texto']} | {r.get('views', '')} "
                      f"| {r.get('reach', '')} | {r.get('me_gusta', '')} | {r.get('comentarios', '')} "
                      f"| {r.get('shares', '')} | {r.get('saved', '')} "
                      f"| {round(media_s / 1000, 1) if isinstance(media_s, (int, float)) else ''} |")
    avisos = {r["aviso"] for r in filas if r.get("aviso")}
    lineas += [""] + [f"Aviso de métricas: {a}" for a in avisos]
    with open("estadisticas.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")
    print("\n".join(lineas))


if __name__ == "__main__":
    main()
