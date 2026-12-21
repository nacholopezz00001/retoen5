"""Publica en Instagram el siguiente carrusel pendiente (uno por ejecución).

Usa la API oficial de Instagram (inicio de sesión con Instagram). Gratis.
Pensado para ejecutarse cada día desde GitHub Actions (.github/workflows/publicar.yml).

Variables de entorno:
  IG_TOKEN           token de acceso de larga duración de Instagram
  GITHUB_REPOSITORY  usuario/repositorio (lo pone GitHub Actions solo)

Uso:
  python publicar.py             publica el siguiente post pendiente
  python publicar.py --simular   enseña lo que haría, sin llamar a Instagram
"""
import datetime as dt
import json
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).parent
CFG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
# Token de "inicio de sesión con Instagram" (empieza por IG) -> graph.instagram.com
# Token de usuario del sistema de Meta (empieza por EAA, no caduca) -> graph.facebook.com
# el token se limpia de espacios, saltos de línea y comillas que se cuelan al pegarlo en GitHub
if os.environ.get("IG_TOKEN"):
    os.environ["IG_TOKEN"] = os.environ["IG_TOKEN"].strip().strip('"').strip("'").strip()
TOKEN_IG = os.environ.get("IG_TOKEN", "").startswith("IG")


def _token_va_por_instagram():
    """Las apps nuevas de Meta («inicio de sesión unificado») dan tokens EAA... que funcionan
    contra graph.instagram.com. Se prueba con una llamada de solo lectura."""
    tok = os.environ.get("IG_TOKEN", "")
    if not tok.startswith("EAA"):
        return False
    url = f"https://graph.instagram.com/{CFG['version_api']}/me?" + urllib.parse.urlencode(
        {"fields": "user_id,username", "access_token": tok})
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return bool(json.loads(r.read()).get("user_id"))
    except Exception:
        return False


if _token_va_por_instagram():
    TOKEN_IG = True
API = f"https://graph.{'instagram' if TOKEN_IG else 'facebook'}.com/{CFG['version_api']}"
REGISTRO = BASE / "publicados.txt"


def llamar(metodo, ruta, **params):
    params["access_token"] = os.environ["IG_TOKEN"]
    datos = urllib.parse.urlencode(params).encode()
    url = f"{API}/{ruta}" if not ruta.startswith("http") else ruta
    if metodo == "GET":
        req = urllib.request.Request(f"{url}?{datos.decode()}")
    else:
        req = urllib.request.Request(url, data=datos, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        error = e.read().decode(errors="replace").replace(os.environ["IG_TOKEN"], "***")
        sys.exit(f"Error de Instagram ({e.code}) en {ruta}: {error}")


def esperar_listo(contenedor, intentos=30):
    for _ in range(intentos):
        estado = llamar("GET", contenedor, fields="status_code").get("status_code")
        if estado == "FINISHED":
            return
        if estado in ("ERROR", "EXPIRED"):
            sys.exit(f"Instagram rechazó el contenedor {contenedor}: {estado}")
        time.sleep(5)
    sys.exit(f"El contenedor {contenedor} no estuvo listo a tiempo")


def buscar_cuenta():
    """Devuelve el id de la cuenta de Instagram a la que se publica."""
    if os.environ.get("IG_USER_ID"):
        cuenta = os.environ["IG_USER_ID"].strip()
    elif TOKEN_IG:
        cuenta = llamar("GET", "me", fields="user_id")["user_id"]
    else:
        # tokens del «inicio de sesión unificado»: el propio token ES la cuenta de Instagram
        try:
            yo = llamar("GET", "me", fields="id,username,name")
            print(f"El token responde como: {yo}")
            if yo.get("username"):
                cuenta = yo["id"]
                print(f"Cuenta: @{yo['username']} ({cuenta})")
                return cuenta
        except SystemExit as e:
            print(f"Aviso: {e}")
        paginas = llamar("GET", "me/accounts", fields="instagram_business_account").get("data", [])
        ids = [p["instagram_business_account"]["id"] for p in paginas if "instagram_business_account" in p]
        if not ids:
            # sin permiso de páginas: el propio token dice a qué cuentas de Instagram da acceso
            try:
                info = llamar("GET", "debug_token", input_token=os.environ["IG_TOKEN"]).get("data", {})
            except SystemExit as e:
                print(f"Aviso: {e}")
                info = {}
            for alcance in info.get("granular_scopes", []):
                if alcance.get("scope") in ("instagram_content_publish", "instagram_basic"):
                    ids += [i for i in alcance.get("target_ids", []) if i not in ids]
            if ids:
                print(f"Cuentas de Instagram a las que da acceso el token: {', '.join(ids)}")
            for i in ids:  # si hay varias, la del usuario de config.json
                try:
                    if llamar("GET", i, fields="username").get("username") == CFG.get("usuario"):
                        ids = [i]
                        break
                except SystemExit:
                    pass
        if not ids:
            yo = llamar("GET", "me", fields="name").get("name")
            permisos = [p["permission"] for p in llamar("GET", "me/permissions").get("data", [])
                        if p.get("status") == "granted"]
            sys.exit(f"No encuentro la cuenta de Instagram. El token es de Facebook ({yo}), con permisos: "
                     f"{', '.join(permisos) or 'ninguno'}; y no hay ninguna página de Facebook con una "
                     "cuenta de Instagram vinculada.")
        cuenta = ids[0]
        for i in ids:  # el token puede ver varias cuentas: la de config.json, nunca la primera a ciegas
            if llamar("GET", i, fields="username").get("username") == CFG.get("usuario"):
                cuenta = i
                break
    nombre = llamar("GET", cuenta, fields="username").get("username")
    print(f"Cuenta: @{nombre} ({cuenta})")
    if CFG.get("usuario") and nombre != CFG["usuario"]:
        sys.exit(f"PARADO: iba a publicar en @{nombre}, pero esta cuenta es @{CFG['usuario']}.")
    return cuenta


def siguiente_post():
    hechos = set(REGISTRO.read_text(encoding="utf-8").split()) if REGISTRO.exists() else set()
    if not (BASE / "salida").exists():   # cuenta solo de reels
        return None
    for carpeta in sorted(p for p in (BASE / "salida").iterdir() if p.is_dir()):
        if carpeta.name >= CFG["primer_id_automatico"] and carpeta.name not in hechos:
            return carpeta
    return None


def musica_tendencia(cuenta):
    """Elige una canción en tendencia de la biblioteca de Instagram (API de audio oficial).
    Solo funciona con la API de Instagram con inicio de sesión de Facebook (token EAA...)."""
    if TOKEN_IG:
        print("Aviso: con un token IG... Instagram no deja añadir música por API; el reel sale sin canción.")
        return None
    try:
        lista = llamar("GET", "ig_audio", audio_type="music", user_id=cuenta).get("audio", [])
    except SystemExit as e:
        print(f"Aviso: no se pudo consultar la música en tendencia. {e}")
        return None
    lista = [a for a in lista if a.get("audio_id") and (a.get("duration_in_ms") or 0) >= 20000] or lista
    return random.choice(lista[:10]) if lista else None


def publicar_reel(simular):
    """Publica el siguiente reel pendiente. Devuelve True si había alguno."""
    registro = BASE / "publicados_reels.txt"
    hechos = set(registro.read_text(encoding="utf-8").split()) if registro.exists() else set()
    pendientes = [v for v in sorted((BASE / "reels").glob("*.mp4"))
                  if v.stem >= CFG["reels_primer_id"] and v.stem <= CFG.get("reels_ultimo_id", "99")
                  and v.stem not in hechos]
    if not pendientes:
        print("No quedan reels pendientes. Toca generar un lote nuevo.")
        return False
    video = pendientes[0]
    repo = os.environ.get("GITHUB_REPOSITORY", "USUARIO/REPOSITORIO")
    url = f"https://raw.githubusercontent.com/{repo}/{CFG['rama']}/reels/{video.name}"
    texto = video.with_suffix(".txt").read_text(encoding="utf-8")
    print(f"Reel {video.stem}: {url}")
    if simular:
        return True
    cuenta = buscar_cuenta()
    params = dict(media_type="REELS", video_url=url, caption=texto, share_to_feed="true")
    # en las cuentas con música propia (p. ej. retos) no se añade canción de tendencia: se pisarían
    cancion = musica_tendencia(cuenta) if CFG.get("musica_tendencia", True) else None
    if cancion:
        # la voz manda; la canción, bajita de fondo
        params["audio_configuration"] = json.dumps(
            {"audio_id": cancion["audio_id"], "audio_volume": 22, "video_volume": 100})
        print(f"Música: {cancion.get('title')} - {cancion.get('display_artist')}")
    if video.with_name(f"{video.stem}_portada.jpg").exists():  # portada propia (se ve en el perfil)
        params["cover_url"] = url.replace(video.name, f"{video.stem}_portada.jpg")
    # si Instagram rechaza algo opcional (música o portada), se reintenta sin ello
    while True:
        try:
            cont = llamar("POST", f"{cuenta}/media", **params)["id"]
            break
        except SystemExit as e:
            opcional = next((k for k in ("audio_configuration", "cover_url") if k in params), None)
            if not opcional:
                raise
            print(f"Aviso: Instagram no aceptó {opcional} ({e}). Se reintenta sin ello.")
            params.pop(opcional)
    esperar_listo(cont, intentos=72)  # los vídeos tardan más en procesarse
    pub = llamar("POST", f"{cuenta}/media_publish", creation_id=cont)
    print(f"Reel publicado. Id: {pub['id']}")
    with registro.open("a", encoding="utf-8") as f:
        f.write(video.stem + "\n")
    primer_comentario(pub["id"], video.stem)
    return True


def primer_comentario(media_id, ident):
    """Deja el primer comentario: los comentarios atraen comentarios. Si falla (falta el permiso
    instagram_manage_comments), solo avisa: el reel ya está publicado."""
    frases = CFG.get("primer_comentario") or []
    if not frases:
        return
    texto = frases[sum(map(ord, ident)) % len(frases)]
    try:
        llamar("POST", f"{media_id}/comments", message=texto)
        print(f"Comentario puesto: {texto}")
    except SystemExit as e:
        print(f"::warning::No se pudo comentar ({e}). Falta el permiso instagram_manage_comments en el token.")


def publicar_carrusel(simular):
    """Publica el siguiente carrusel pendiente. Devuelve True si había alguno."""
    carpeta = siguiente_post()
    if carpeta is None:
        print("No quedan carruseles pendientes. Toca generar un lote nuevo.")
        return False
    repo = os.environ.get("GITHUB_REPOSITORY", "USUARIO/REPOSITORIO")
    raiz = f"https://raw.githubusercontent.com/{repo}/{CFG['rama']}/salida/{carpeta.name}"
    imagenes = sorted(carpeta.glob("*.jpg"))[:10]  # Instagram admite hasta 10 por carrusel
    texto = (carpeta / "texto.txt").read_text(encoding="utf-8")
    print(f"Carrusel {carpeta.name}: {len(imagenes)} imágenes")
    if simular:
        return True
    cuenta = buscar_cuenta()
    hijos = []
    for im in imagenes:
        r = llamar("POST", f"{cuenta}/media", image_url=f"{raiz}/{im.name}", is_carousel_item="true")
        hijos.append(r["id"])
    for h in hijos:
        esperar_listo(h)
    carrusel = llamar("POST", f"{cuenta}/media", media_type="CAROUSEL",
                      children=",".join(hijos), caption=texto)["id"]
    esperar_listo(carrusel)
    pub = llamar("POST", f"{cuenta}/media_publish", creation_id=carrusel)
    print(f"Carrusel publicado. Id: {pub['id']}")
    with REGISTRO.open("a", encoding="utf-8") as f:
        f.write(carpeta.name + "\n")
    return True


# ---------- Programación aleatoria ----------
# Se ejecuta cada 20 minutos. Solo publica cuando llega la hora guardada en estado.json;
# después elige al azar la siguiente: entre 5 y 7,5 horas más tarde, siempre de día.
ZONA = ZoneInfo("Europe/Madrid")
ESTADO = BASE / "estado.json"


def hora_siguiente(desde):
    p = CFG["programacion"]
    h0, m0 = map(int, p["dia_empieza"].split(":"))
    h1, m1 = map(int, p["dia_acaba"].split(":"))
    sig = desde + dt.timedelta(minutes=random.randint(p["hueco_min_horas"] * 60, int(p["hueco_max_horas"] * 60)))
    inicio = sig.replace(hour=h0, minute=m0, second=0, microsecond=0)
    fin = sig.replace(hour=h1, minute=m1, second=0, microsecond=0)
    if sig > fin:          # cae de noche: a primera hora del día siguiente
        sig = inicio + dt.timedelta(days=1, minutes=random.randint(0, 120))
    elif sig < inicio:     # de madrugada: a primera hora de ese día
        sig = inicio + dt.timedelta(minutes=random.randint(0, 120))
    return sig


def automatico(simular, ahora=None):
    ahora = ahora or dt.datetime.now(ZONA)
    estado = json.loads(ESTADO.read_text(encoding="utf-8")) if ESTADO.exists() else {}
    inicio = dt.datetime.fromisoformat(CFG["programacion"]["empezar"]).replace(tzinfo=ZONA)
    siguiente = dt.datetime.fromisoformat(estado["siguiente"]) if "siguiente" in estado else inicio
    espera = (siguiente - ahora).total_seconds()
    if 0 < espera <= 21 * 60 and not simular and "--sin-esperar" not in sys.argv:
        # toca antes de la próxima comprobación: esperar al minuto exacto (p. ej. 15:53)
        print(f"Esperando hasta las {siguiente:%H:%M}...")
        time.sleep(espera)
        ahora = siguiente
    elif ahora < siguiente:
        print(f"Aún no. Próxima publicación: {siguiente:%d/%m %H:%M}.")
        return estado
    patron = CFG["programacion"]["patron"]          # p. ej. "RRC": 2 reels por cada carrusel
    turno = estado.get("turno", 0)
    tipo = patron[turno % len(patron)]
    hecho = publicar_reel(simular) if tipo == "R" else publicar_carrusel(simular)
    if not hecho:  # si se acabó un tipo, publica del otro
        hecho = publicar_carrusel(simular) if tipo == "R" else publicar_reel(simular)
    if not hecho:
        print("No queda nada por publicar.")
        return estado
    estado = {"turno": turno + 1, "ultima": ahora.isoformat(timespec="minutes"),
              "siguiente": hora_siguiente(ahora).isoformat(timespec="minutes")}
    print(f"Próxima publicación: {estado['siguiente']}")
    if not simular:
        ESTADO.write_text(json.dumps(estado, indent=2), encoding="utf-8")
    return estado


def renovar_token():
    """Los tokens IG... caducan a los 60 días: se renuevan como mucho una vez al día.
    El workflow guarda el nuevo en el secret IG_TOKEN (necesita el secret GH_PAT).
    Los tokens EAA de usuario del sistema no caducan y no se tocan."""
    if not TOKEN_IG:
        return
    marca = BASE / "token_renovado.txt"
    hoy = dt.date.today().isoformat()
    if marca.exists() and marca.read_text(encoding="utf-8").strip() == hoy:
        return
    try:
        nuevo = llamar("GET", "https://graph.instagram.com/refresh_access_token",
                       grant_type="ig_refresh_token").get("access_token")
    except SystemExit as e:  # un fallo al renovar no debe romper la publicación
        print(f"Aviso: no se pudo renovar el token. {e}")
        return
    if nuevo:
        print(f"::add-mask::{nuevo}")
        (BASE / ".token_nuevo").write_text(nuevo, encoding="utf-8")
        marca.write_text(hoy, encoding="utf-8")
        print("Token renovado (caduca dentro de 60 días).")


def comprobar():
    """Prueba el token sin publicar nada: falla (en rojo) si falta o si no es de la cuenta correcta."""
    if not os.environ.get("IG_TOKEN"):
        sys.exit("Falta el secret IG_TOKEN en este repositorio.")
    tok = os.environ["IG_TOKEN"]
    # solo las 3 primeras letras (inofensivo): IGA = token de Instagram, EAA = de Facebook
    print(f"El token empieza por «{tok[:3]}» y tiene {len(tok)} caracteres; "
          f"se usa la API de {'Instagram' if TOKEN_IG else 'Facebook'}.")
    if not TOKEN_IG and not tok.startswith("EAA"):
        sys.exit("Eso no parece un token de acceso de Instagram (debería empezar por IG). "
                 "Vuelve a copiarlo de «Generar token» en Meta y pégalo otra vez en el secret IG_TOKEN.")
    cuenta = buscar_cuenta()
    nombre = llamar("GET", cuenta, fields="username").get("username")
    if CFG.get("usuario") and nombre != CFG["usuario"]:
        sys.exit(f"El token es de @{nombre}, no de @{CFG['usuario']}.")
    print(f"Token correcto: publica en @{nombre}.")


def main():
    simular = "--simular" in sys.argv
    if "--comprobar" in sys.argv:
        comprobar()
        return
    if "--reel" in sys.argv:
        publicar_reel(simular)
    elif "--carrusel" in sys.argv:
        publicar_carrusel(simular)
    else:
        automatico(simular)
    if not simular and os.environ.get("IG_TOKEN"):
        renovar_token()


if __name__ == "__main__":
    main()

