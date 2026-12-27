"""Configuración local y lectura de listas (Xtream Codes y M3U)."""
import json
import os
import re
import threading
from pathlib import Path
from urllib.parse import quote

import requests

CARPETA = Path(os.getenv("APPDATA") or Path.home()) / "MiIPTV"
ARCHIVO = CARPETA / "config.json"
CABECERAS = {"User-Agent": "VLC/3.0.20 LibVLC/3.0.20"}


def leer_config():
    try:
        return json.loads(ARCHIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def guardar_config(cfg):
    CARPETA.mkdir(parents=True, exist_ok=True)
    ARCHIVO.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def descargar(url, **kw):
    """Descarga con mensajes claros que no muestran la contraseña."""
    try:
        r = requests.get(url, headers=CABECERAS, timeout=(10, 90), **kw)
        r.raise_for_status()
        return r
    except requests.HTTPError as e:
        raise RuntimeError(f"El servidor respondió con el error {e.response.status_code}.")
    except requests.RequestException:
        raise RuntimeError("No se pudo conectar. Revisa la dirección y tu internet.")


class Xtream:
    ACCIONES = {
        "live": ("get_live_categories", "get_live_streams"),
        "vod": ("get_vod_categories", "get_vod_streams"),
        "series": ("get_series_categories", "get_series"),
    }

    def __init__(self, cfg):
        self.base = cfg["url"].strip().rstrip("/")
        if "://" not in self.base:
            self.base = "http://" + self.base
        self.usuario, self.clave = cfg["usuario"].strip(), cfg["clave"].strip()

    def _api(self, accion, **extra):
        params = {"username": self.usuario, "password": self.clave, "action": accion, **extra}
        try:
            datos = descargar(self.base + "/player_api.php", params=params).json()
        except ValueError:
            raise RuntimeError("Respuesta no válida. Comprueba la URL del servidor.")
        if isinstance(datos, dict) and str(datos.get("user_info", {}).get("auth")) == "0":
            raise RuntimeError("Usuario o contraseña incorrectos.")
        return datos

    def _enlace(self, tipo, ident, ext):
        u, c = quote(self.usuario, safe=""), quote(self.clave, safe="")
        return f"{self.base}/{tipo}/{u}/{c}/{ident}.{ext}"

    def cargar(self, seccion):
        accion_cat, accion_lista = self.ACCIONES[seccion]
        cats = self._api(accion_cat)
        lista = self._api(accion_lista)
        if not isinstance(cats, list) or not isinstance(lista, list):
            raise RuntimeError("El servidor no devolvió la lista. Revisa tus datos.")
        categorias = [(str(c.get("category_id")), str(c.get("category_name"))) for c in cats]
        items = []
        for x in lista:
            item = {"nombre": str(x.get("name") or "Sin nombre"),
                    "cat": str(x.get("category_id")),
                    "logo": x.get("stream_icon") or x.get("cover") or "",
                    "id": x.get("series_id") if seccion == "series" else x.get("stream_id"),
                    "extension": x.get("container_extension") or "",
                    "idioma": x.get("languages") or x.get("language") or x.get("audio") or "",
                    "anio": x.get("year") or x.get("releaseDate") or "",
                    "rating": x.get("rating") or x.get("rating_5based") or "",
                    "genero": x.get("genre") or "",
                    "sinopsis": x.get("plot") or ""}
            if seccion == "live":
                item["url"] = self._enlace("live", item["id"], "ts")
            elif seccion == "vod":
                item["url"] = self._enlace("movie", item["id"], x.get("container_extension") or "mp4")
            items.append(item)
        return categorias, items

    def temporadas(self, serie):
        datos = self._api("get_series_info", series_id=serie["id"])
        eps = datos.get("episodes") or {}
        if isinstance(eps, list):
            eps = {str(i + 1): t for i, t in enumerate(eps)}
        return {str(temp): [{"nombre": str(e.get("title") or f"Episodio {e.get('episode_num')}"),
                             "id": e.get("id"),
                             "url": self._enlace("series", e.get("id"), e.get("container_extension") or "mp4"),
                             "extension": e.get("container_extension") or "mp4",
                             "idioma": e.get("language") or e.get("audio") or serie.get("idioma") or "",
                             "anio": e.get("releaseDate") or serie.get("anio") or "",
                             "rating": e.get("rating") or serie.get("rating") or "",
                             "genero": serie.get("genero") or "",
                             "sinopsis": e.get("plot") or ""}
                            for e in lista]
                for temp, lista in eps.items()}


class M3U:
    def __init__(self, cfg):
        self.origen = cfg["m3u"].strip().strip('"')
        self.datos = None
        self.cerrojo = threading.Lock()

    def _leer(self):
        if os.path.isfile(self.origen):
            texto = Path(self.origen).read_text(encoding="utf-8", errors="replace")
        else:
            texto = descargar(self.origen).content.decode("utf-8", errors="replace")
        datos = {"live": [], "vod": [], "series": {}}
        info = None
        for linea in map(str.strip, texto.splitlines()):
            if linea.startswith("#EXTINF"):
                attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', linea))
                resto = re.sub(r'[\w-]+="[^"]*"', "", linea)
                info = {"nombre": resto.partition(",")[2].strip() or "Sin nombre",
                        "cat": attrs.get("group-title") or "Sin categoría",
                        "logo": attrs.get("tvg-logo", ""),
                        "idioma": attrs.get("tvg-language") or attrs.get("language") or attrs.get("audio") or "",
                        "anio": attrs.get("year") or "",
                        "rating": attrs.get("rating") or "",
                        "genero": attrs.get("genre") or ""}
            elif linea and not linea.startswith("#") and info:
                self._clasificar(datos, info, linea)
                info = None
        datos["series"] = list(datos["series"].values())
        if not any(datos.values()):
            raise RuntimeError("La lista está vacía o no es un archivo M3U.")
        return datos

    @staticmethod
    def _clasificar(datos, info, url):
        info["url"] = url
        ruta = url.lower().split("?")[0]
        ep = re.match(r"(.*?)[\s._-]*[Ss](\d{1,2})\s*[Ee](\d{1,4})", info["nombre"])
        es_video = ruta.endswith((".mp4", ".mkv", ".avi", ".mov"))
        if ep and (es_video or "/series/" in ruta):
            titulo = ep.group(1).strip() or info["cat"]
            serie = datos["series"].setdefault(
                (info["cat"], titulo), {**info, "nombre": titulo, "temps": {}})
            serie["temps"].setdefault(str(int(ep.group(2))), []).append(info)
        elif es_video or "/movie/" in ruta:
            datos["vod"].append(info)
        else:
            datos["live"].append(info)

    def cargar(self, seccion):
        with self.cerrojo:
            if self.datos is None:
                self.datos = self._leer()
        items = self.datos[seccion]
        return [(c, c) for c in sorted({i["cat"] for i in items})], items

    def temporadas(self, serie):
        return serie["temps"]
