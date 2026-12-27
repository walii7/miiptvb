"""Ventana principal: inicio de sesión, pestañas, categorías, buscador y carátulas."""
import queue

import requests
from PyQt6.QtCore import QSize, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut
from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLineEdit,
                             QListWidget, QListWidgetItem, QMainWindow, QPushButton, QSplitter,
                             QLabel, QTabBar, QVBoxLayout, QWidget, QComboBox)

from .fuentes import CABECERAS, M3U, Xtream, guardar_config, leer_config
from .reproductor import Reproductor

SECCIONES = ["live", "vod", "series"]
MAXIMO = 1500  # filas visibles a la vez; con el buscador se llega al resto

ESTILO = """
QWidget { background:#111629; color:#eef0f8; font-family:'Segoe UI'; font-size:10pt; }
QMainWindow { background:#111629; }
QListWidget, QLineEdit, QComboBox { background:#1d2540; border:1px solid #2c365c; border-radius:6px; padding:4px; }
QListWidget::item { padding:9px 7px; border-radius:5px; }
QListWidget::item:selected { background:#6c4cf1; }
QListWidget::item:hover:!selected { background:#2c365c; }
QPushButton { background:#222b49; border:1px solid #303b61; border-radius:7px; padding:8px 13px; }
QPushButton:hover { background:#6c4cf1; }
QPushButton:checked { background:#5036c9; border-color:#806aff; }
QPushButton:focus { border-color:#ffc857; }
QTabBar::tab { padding:10px 22px; color:#9aa3c4; font-size:12pt; }
QTabBar::tab:selected { color:#ffffff; border-bottom:3px solid #ffc857; }
QSlider::groove:horizontal { height:5px; background:#2c365c; border-radius:2px; }
QSlider::sub-page:horizontal { background:#ffc857; }
QSlider::handle:horizontal { width:14px; margin:-5px 0; border-radius:7px; background:#ffffff; }
"""


class Tarea(QThread):
    """Ejecuta una función lenta sin congelar la ventana."""
    lista = pyqtSignal(object, str)

    def __init__(self, funcion):
        super().__init__()
        self.funcion = funcion

    def run(self):
        try:
            self.lista.emit(self.funcion(), "")
        except Exception as e:
            self.lista.emit(None, str(e) or type(e).__name__)


class Caratulas(QThread):
    """Hilo que descarga las imágenes de una en una."""
    imagen = pyqtSignal(str, bytes)

    def __init__(self):
        super().__init__()
        self.cola = queue.Queue()

    def run(self):
        while True:
            url = self.cola.get()
            try:
                r = requests.get(url, headers=CABECERAS, timeout=5)
                self.imagen.emit(url, r.content if r.ok else b"")
            except Exception:
                self.imagen.emit(url, b"")


class Acceso(QDialog):
    def __init__(self, cfg, padre):
        super().__init__(padre)
        self.setWindowTitle("Tu cuenta")
        self.setMinimumWidth(460)
        form = QFormLayout(self)
        self.tipo = QComboBox()
        self.tipo.addItems(["Xtream Codes", "Lista M3U"])
        self.tipo.setCurrentIndex(1 if cfg.get("tipo") == "m3u" else 0)
        form.addRow("Tipo de acceso", self.tipo)
        self.campos = {}
        for clave, texto in [("url", "URL del servidor"), ("usuario", "Usuario"),
                             ("clave", "Contraseña"), ("m3u", "URL o ruta M3U")]:
            self.campos[clave] = QLineEdit(cfg.get(clave, ""))
            form.addRow(texto, self.campos[clave])
        self.campos["clave"].setEchoMode(QLineEdit.EchoMode.Password)
        botones = QDialogButtonBox()
        botones.addButton("Guardar y entrar", QDialogButtonBox.ButtonRole.AcceptRole)
        botones.accepted.connect(self.accept)
        form.addRow(botones)
        self.tipo.currentIndexChanged.connect(self.ajustar)
        self.ajustar()

    def ajustar(self):
        es_m3u = self.tipo.currentIndex() == 1
        for clave, campo in self.campos.items():
            campo.setEnabled((clave == "m3u") == es_m3u)

    def datos(self):
        d = {k: v.text().strip() for k, v in self.campos.items()}
        d["tipo"] = "m3u" if self.tipo.currentIndex() == 1 else "xtream"
        return d


class Ventana(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Mi IPTV")
        self.resize(1360, 820)
        self.setMinimumSize(980, 620)
        self.setStyleSheet(ESTILO)
        self.fuente = None
        self.cache, self.tareas, self.iconos, self.pedidas = {}, set(), {}, set()
        self.visibles, self.serie, self.temp = [], None, None
        self.favoritos, self.modo_favoritos = {}, False

        self.pestanas = QTabBar()
        for t in ("Directo", "Películas", "Series"):
            self.pestanas.addTab(t)
        marca = QLabel("◈  MI IPTV")
        marca.setStyleSheet("font-size:16pt;font-weight:700;color:#ffc857;padding:0 12px")
        cuenta = QPushButton("⚙  Mi cuenta")
        cuenta.clicked.connect(lambda _=False: self.pedir_cuenta())
        self.estado_cuenta = QLabel("Tu entretenimiento, en un solo lugar")
        self.estado_cuenta.setStyleSheet("color:#9aa3c4;padding:0 10px")
        self.arriba = QWidget()
        h = QHBoxLayout(self.arriba)
        h.addWidget(marca)
        h.addWidget(self.pestanas)
        h.addStretch()
        h.addWidget(self.estado_cuenta)
        h.addWidget(cuenta)

        self.buscador = QLineEdit(placeholderText="Buscar...")
        self.buscador.setPlaceholderText("Buscar canales, películas o series…")
        self.buscador.setClearButtonEnabled(True)
        self.buscador.setMinimumHeight(38)
        self.b_favoritos = QPushButton("☆ Favoritos")
        self.b_favoritos.setCheckable(True)
        self.b_favoritos.toggled.connect(self.filtrar_favoritos)
        self.b_guardar_fav = QPushButton("♡ Guardar seleccionado")
        self.b_guardar_fav.clicked.connect(self.alternar_favorito)
        self.b_recargar = QPushButton("↻ Actualizar")
        self.b_recargar.clicked.connect(self.recargar)
        self.contador = QLabel("Elige una cuenta para empezar")
        self.contador.setStyleSheet("color:#9aa3c4;padding:4px")
        self.volver = QPushButton("Volver")
        self.categorias = QListWidget()
        self.lista = QListWidget()
        self.lista.setIconSize(QSize(46, 64))
        self.lista.setUniformItemSizes(True)
        listas = QSplitter()
        listas.addWidget(self.categorias)
        listas.addWidget(self.lista)
        listas.setSizes([160, 290])
        self.panel = QWidget()
        v = QVBoxLayout(self.panel)
        herramientas = QHBoxLayout()
        herramientas.addWidget(self.b_favoritos)
        herramientas.addWidget(self.b_guardar_fav)
        herramientas.addWidget(self.b_recargar)
        v.addWidget(self.buscador)
        v.addLayout(herramientas)
        v.addWidget(self.contador)
        v.addWidget(self.volver)
        v.addWidget(listas, 1)

        self.reproductor = Reproductor()
        division = QSplitter()
        division.addWidget(self.panel)
        division.addWidget(self.reproductor)
        division.setSizes([450, 830])
        division.setStretchFactor(1, 1)
        centro = QWidget()
        c = QVBoxLayout(centro)
        c.setContentsMargins(0, 0, 0, 0)
        c.addWidget(self.arriba)
        c.addWidget(division, 1)
        self.setCentralWidget(centro)

        self.pestanas.currentChanged.connect(lambda _: self.cargar())
        self.categorias.currentRowChanged.connect(lambda _: self.cambiar_categoria())
        self.buscador.textChanged.connect(lambda _: self.pintar())
        self.lista.itemClicked.connect(self.elegir)
        self.volver.clicked.connect(lambda _=False: self.atras())
        self.reproductor.pantalla_completa.connect(self.pantalla)
        QShortcut(QKeySequence("Esc"), self, activated=self.salir_pantalla)

        self.hilo_img = Caratulas()
        self.hilo_img.imagen.connect(self.poner_imagen)
        self.hilo_img.start()
        self.espera = QTimer(self, singleShot=True, interval=200)
        self.espera.timeout.connect(self.pedir_imagenes)
        self.lista.verticalScrollBar().valueChanged.connect(lambda _: self.espera.start())
        self.volver.hide()

    # ---------- Cuenta y carga ----------
    def iniciar(self):
        cfg = leer_config()
        if cfg:
            self.conectar(cfg)
        else:
            self.pedir_cuenta()

    def pedir_cuenta(self):
        dialogo = Acceso(leer_config(), self)
        if dialogo.exec():
            cfg = dialogo.datos()
            guardar_config(cfg)
            self.conectar(cfg)

    def conectar(self, cfg):
        necesarios = ["m3u"] if cfg.get("tipo") == "m3u" else ["url", "usuario", "clave"]
        if not all(cfg.get(k) for k in necesarios):
            return self.aviso("Faltan datos. Pulsa «Cambiar cuenta».")
        self.fuente = M3U(cfg) if cfg["tipo"] == "m3u" else Xtream(cfg)
        self.cache = {}
        self.cargar()

    def en_segundo_plano(self, funcion, al_terminar):
        tarea = Tarea(funcion)
        self.tareas.add(tarea)
        tarea.lista.connect(al_terminar)
        tarea.finished.connect(lambda: self.tareas.discard(tarea))
        tarea.start()

    def seccion(self):
        return SECCIONES[self.pestanas.currentIndex()]

    def aviso(self, texto):
        self.visibles = []
        self.lista.clear()
        fila = QListWidgetItem(texto)
        fila.setFlags(Qt.ItemFlag.NoItemFlags)
        self.lista.setWordWrap(True)
        self.lista.addItem(fila)

    def cargar(self):
        self.modo_favoritos = False
        self.b_favoritos.blockSignals(True)
        self.b_favoritos.setChecked(False)
        self.b_favoritos.setText("☆ Favoritos")
        self.b_favoritos.blockSignals(False)
        self.serie = self.temp = None
        self.volver.hide()
        self.categorias.blockSignals(True)
        self.categorias.clear()
        self.categorias.blockSignals(False)
        if not self.fuente:
            return
        seccion, fuente = self.seccion(), self.fuente
        if seccion in self.cache:
            return self.mostrar_categorias()
        self.aviso("Cargando...")

        def listo(resultado, error):
            if fuente is not self.fuente:
                return  # se cambió de cuenta mientras cargaba
            if not error:
                self.cache[seccion] = resultado
            if seccion != self.seccion():
                return
            if error:
                self.aviso(f"{error}\nCambia de pestaña para reintentar.")
            else:
                self.mostrar_categorias()

        self.en_segundo_plano(lambda: fuente.cargar(seccion), listo)

    def mostrar_categorias(self):
        self.categorias.blockSignals(True)
        self.categorias.clear()
        for ident, nombre in [(None, "Todas")] + self.cache[self.seccion()][0]:
            fila = QListWidgetItem(nombre)
            fila.setData(Qt.ItemDataRole.UserRole, ident)
            self.categorias.addItem(fila)
        self.categorias.setCurrentRow(0)
        self.categorias.blockSignals(False)
        self.pintar()

    def cambiar_categoria(self):
        self.serie = self.temp = None
        self.volver.hide()
        self.pintar()

    # ---------- Lista ----------
    def pintar(self):
        if self.seccion() not in self.cache:
            return
        if self.modo_favoritos:
            items = [i for i in self.favoritos.values() if i.get("seccion") == self.seccion()]
        elif self.serie is None:
            fila = self.categorias.currentItem()
            cat = fila.data(Qt.ItemDataRole.UserRole) if fila else None
            items = [i for i in self.cache[self.seccion()][1] if cat is None or i["cat"] == cat]
        elif self.temp is None:
            items = [{"nombre": f"Temporada {t}", "temp": t}
                     for t in sorted(self.serie, key=lambda x: int(x) if x.isdigit() else 0)]
        else:
            items = self.serie[self.temp]
        texto = self.buscador.text().casefold().strip()
        if texto:
            items = [i for i in items if texto in i["nombre"].casefold()]
        if not items:
            self.contador.setText("0 elementos")
            return self.aviso("No hay resultados. Prueba otra búsqueda o categoría.")
        self.visibles = items[:MAXIMO]
        self.lista.clear()
        for i in self.visibles:
            fila = QListWidgetItem(("★  " if self._es_favorito(i) else "") + i["nombre"])
            if i.get("logo") in self.iconos:
                fila.setIcon(self.iconos[i["logo"]])
            self.lista.addItem(fila)
        self.contador.setText(f"{len(self.visibles)} elementos" + (" · límite de vista" if len(items) > MAXIMO else ""))
        self.espera.start()

    def _clave_favorito(self, item):
        return (self.seccion(), item.get("url") or item.get("id") or item.get("nombre"))

    def _es_favorito(self, item):
        return self._clave_favorito(item) in self.favoritos

    def alternar_favorito(self):
        n = self.lista.currentRow()
        if not 0 <= n < len(self.visibles):
            return self.aviso("Selecciona un elemento de la lista primero.")
        item = self.visibles[n]
        clave = self._clave_favorito(item)
        if clave in self.favoritos:
            del self.favoritos[clave]
        else:
            self.favoritos[clave] = {**item, "seccion": self.seccion()}
        self.b_guardar_fav.setText("♡ Guardar seleccionado" if clave not in self.favoritos else "♥ Quitar favorito")
        self.pintar()

    def filtrar_favoritos(self, activo):
        self.modo_favoritos = activo
        self.b_favoritos.setText("★ Ver todo" if activo else "☆ Favoritos")
        self.pintar()

    def recargar(self):
        if not self.fuente:
            return self.aviso("Configura tu cuenta para cargar los contenidos.")
        self.cache.pop(self.seccion(), None)
        self.serie = self.temp = None
        self.cargar()

    def elegir(self, fila):
        n = self.lista.row(fila)
        if not 0 <= n < len(self.visibles):
            return
        item = self.visibles[n]
        if "temp" in item:
            self.temp = item["temp"]
        elif self.seccion() == "series" and self.serie is None:
            return self.abrir_serie(item)
        else:
            return self.reproductor.reproducir(item["url"], item["nombre"])
        self.buscador.clear()
        self.pintar()

    def abrir_serie(self, item):
        fuente, peticion = self.fuente, object()
        self.peticion = peticion
        self.aviso("Cargando temporadas...")
        self.volver.show()

        def listo(temporadas, error):
            if peticion is not self.peticion or fuente is not self.fuente or self.seccion() != "series":
                return
            if error or not temporadas:
                return self.aviso(error or "Esta serie no tiene episodios.")
            self.serie, self.temp = temporadas, None
            self.buscador.clear()
            self.pintar()

        self.en_segundo_plano(lambda: fuente.temporadas(item), listo)

    def atras(self):
        self.peticion = None
        if self.temp is not None:
            self.temp = None
        else:
            self.serie = None
            self.volver.hide()
        self.buscador.clear()
        self.pintar()

    # ---------- Carátulas (solo las que se ven) ----------
    def pedir_imagenes(self):
        alto = self.lista.viewport().height()
        primera = self.lista.indexAt(self.lista.viewport().rect().topLeft()).row()
        for n in range(max(primera, 0), len(self.visibles)):
            if self.lista.visualItemRect(self.lista.item(n)).top() > alto:
                break
            url = str(self.visibles[n].get("logo") or "")
            if url.startswith("http") and url not in self.pedidas:
                self.pedidas.add(url)
                self.hilo_img.cola.put(url)

    def poner_imagen(self, url, datos):
        imagen = QPixmap()
        if not imagen.loadFromData(datos):
            return
        self.iconos[url] = QIcon(imagen.scaled(92, 128, Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation))
        for n, item in enumerate(self.visibles):
            if item.get("logo") == url:
                self.lista.item(n).setIcon(self.iconos[url])

    # ---------- Pantalla completa ----------
    def pantalla(self):
        if self.isFullScreen():
            return self.salir_pantalla()
        self.maximizada = self.isMaximized()
        self.arriba.hide()
        self.panel.hide()
        self.showFullScreen()

    def salir_pantalla(self):
        if not self.isFullScreen():
            return
        self.arriba.show()
        self.panel.show()
        self.showMaximized() if self.maximizada else self.showNormal()
