"""Interfaz principal de MiIPTV: biblioteca, navegación y reproducción."""
import json
import os
import queue
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
from PyQt6.QtCore import QSize, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QKeySequence, QLinearGradient, QPainter, QPixmap, QShortcut
from PyQt6.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QDialog, QDialogButtonBox,
    QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPushButton, QSplitter,
    QVBoxLayout, QWidget,
)

from .fuentes import CABECERAS, M3U, Xtream, guardar_config, leer_config
from .reproductor import Reproductor

SECCIONES = ("live", "vod", "series")
TITULOS = {"live": "Directo", "vod": "Películas", "series": "Series"}
MAXIMO = 1500


def idioma_legible(valor):
    """Presenta los idiomas que la fuente declara, sin inventar datos."""
    if isinstance(valor, (list, tuple, set)):
        texto = ", ".join(str(x) for x in valor if x)
    else:
        texto = str(valor or "").strip()
    if not texto:
        return ""
    equivalencias = {
        "es": "Español", "spa": "Español", "en": "Inglés", "eng": "Inglés",
        "pt": "Portugués", "por": "Portugués", "fr": "Francés", "fra": "Francés",
        "de": "Alemán", "ger": "Alemán", "it": "Italiano", "ita": "Italiano",
        "ja": "Japonés", "jpn": "Japonés", "ko": "Coreano", "kor": "Coreano",
        "zh": "Chino", "zho": "Chino", "ru": "Ruso", "rus": "Ruso",
        "ar": "Árabe", "ara": "Árabe",
    }
    partes = texto.replace("/", ",").replace(";", ",").split(",")
    return ", ".join(equivalencias.get(p.strip().casefold(), p.strip()) for p in partes if p.strip())

ESTILO = """
* { font-family: 'Segoe UI'; }
QWidget { background: #080d17; color: #edf5ff; font-size: 10pt; }
QMainWindow { background: #080d17; }
QFrame#sidebar { background: #0c1320; border-right: 1px solid #1b2b3c; }
QFrame#brandMark { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #58f0e2, stop:1 #7194ff); border: 0; border-radius: 14px; }
QLabel#brandGlyph { background: transparent; color: #07131d; font-size: 18pt; font-weight: 900; }
QLabel#brandName { color: #f5f9ff; font-size: 16pt; font-weight: 800; letter-spacing: 1px; }
QLabel#muted { color: #899bb1; }
QLabel#eyebrow { color: #60e8df; font-size: 8pt; font-weight: 800; letter-spacing: 1.4px; }
QLabel#pageTitle { color: #f5f9ff; font-size: 25pt; font-weight: 800; }
QLabel#heroTitle { color: #f7fbff; font-size: 22pt; font-weight: 800; }
QFrame#hero { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #142b39, stop:0.54 #17243b, stop:1 #211d3c); border: 1px solid #2a5261; border-radius: 20px; }
QLabel#heroKicker { color: #62eee1; font-size: 8pt; font-weight: 800; letter-spacing: 1.5px; }
QFrame#surface { background: #0e1725; border: 1px solid #1c3043; border-radius: 17px; }
QFrame#playerSurface { background: #0b1420; border: 1px solid #1e3447; border-radius: 18px; }
QPushButton { background: #132234; color: #dce9f5; border: 1px solid #294258; border-radius: 11px; padding: 10px 15px; font-weight: 650; }
QPushButton:hover { background: #1b3045; border-color: #3a7082; color: #ffffff; }
QPushButton:pressed { background: #173c48; }
QPushButton:checked { background: #14353c; color: #75f3e7; border-color: #39a9aa; }
QPushButton#navButton { text-align: left; background: transparent; border: 1px solid transparent; border-radius: 11px; padding: 12px 14px; color: #94a8bc; }
QPushButton#navButton:hover { background: #142337; color: #eff8ff; }
QPushButton#navButton:checked { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #15333a, stop:1 #15253a); color: #78f3e7; border: 1px solid #285c62; }
QPushButton#primary { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #65eee0, stop:1 #81b8ff); color: #07151c; border: 0; border-radius: 12px; padding: 11px 18px; font-weight: 800; }
QPushButton#primary:hover { background: #9af9ef; }
QPushButton#quiet { background: #101d2b; border-color: #263d52; }
QLineEdit, QComboBox { background: #0c1623; color: #edf5ff; border: 1px solid #243b50; border-radius: 11px; padding: 10px 13px; selection-background-color: #276f78; }
QLineEdit:hover, QComboBox:hover { border-color: #3b6577; }
QLineEdit:focus, QComboBox:focus { border-color: #58e3da; }
QComboBox::drop-down { border: 0; width: 24px; }
QListWidget { background: transparent; border: 0; outline: 0; padding: 5px; }
QListWidget::item { background: #101c2a; border: 1px solid #1d3043; border-radius: 11px; padding: 11px; margin: 4px 1px; }
QListWidget::item:hover { background: #15283a; border-color: #31596e; }
QListWidget::item:selected { background: #14323b; border-color: #58ddd5; color: #f4ffff; }
QListWidget#libraryView::item { background: #101a28; border: 1px solid #203348; border-radius: 12px; padding: 8px; margin: 5px; }
QListWidget#libraryView::item:hover { background: #17273a; border-color: #3a7384; }
QListWidget#libraryView::item:selected { background: #15333a; border-color: #58ddd5; }
QSplitter::handle { background: #080d17; width: 7px; }
QMenu { background: #101b29; border: 1px solid #2a465d; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 9px 26px; border-radius: 6px; }
QMenu::item:selected { background: #173540; color: #7ff4e8; }
QSlider::groove:horizontal { height: 5px; background: #24394b; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #58dfd6; border-radius: 2px; }
QSlider::handle:horizontal { width: 15px; margin: -5px 0; border-radius: 7px; background: #f1ffff; }
QScrollBar:vertical { width: 9px; background: transparent; margin: 2px; }
QScrollBar::handle:vertical { background: #2a4d61; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


class Tarea(QThread):
    """Ejecuta una petición de lista sin congelar la interfaz."""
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
    """Descarga carátulas en segundo plano."""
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
        self.setWindowTitle("Conectar una fuente")
        self.setMinimumWidth(480)
        self.setStyleSheet(ESTILO)
        form = QFormLayout(self)
        form.setContentsMargins(24, 22, 24, 22)
        form.setSpacing(12)
        intro = QLabel("Añade tu acceso Xtream Codes o una lista M3U.")
        intro.setObjectName("muted")
        form.addRow(intro)
        self.tipo = QComboBox()
        self.tipo.addItems(["Xtream Codes", "Lista M3U"])
        self.tipo.setCurrentIndex(1 if cfg.get("tipo") == "m3u" else 0)
        form.addRow("Tipo de acceso", self.tipo)
        self.campos = {}
        for clave, texto in (("url", "URL del servidor"), ("usuario", "Usuario"),
                             ("clave", "Contraseña"), ("m3u", "URL o ruta M3U")):
            self.campos[clave] = QLineEdit(cfg.get(clave, ""))
            form.addRow(texto, self.campos[clave])
        self.campos["clave"].setEchoMode(QLineEdit.EchoMode.Password)
        botones = QDialogButtonBox()
        guardar = botones.addButton("Guardar y conectar", QDialogButtonBox.ButtonRole.AcceptRole)
        guardar.setObjectName("primary")
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        form.addRow(botones)
        self.tipo.currentIndexChanged.connect(self.ajustar)
        self.ajustar()

    def ajustar(self):
        es_m3u = self.tipo.currentIndex() == 1
        for clave, campo in self.campos.items():
            campo.setEnabled((clave == "m3u") == es_m3u)

    def datos(self):
        datos = {k: v.text().strip() for k, v in self.campos.items()}
        datos["tipo"] = "m3u" if self.tipo.currentIndex() == 1 else "xtream"
        return datos


class Ventana(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MiIPTV · Tu espacio de entretenimiento")
        self.resize(1440, 900)
        self.setMinimumSize(1080, 680)
        self.setStyleSheet(ESTILO)
        self.fuente = None
        self.cache, self.tareas, self.iconos, self.pedidas = {}, set(), {}, set()
        self.visibles, self.serie, self.temp = [], None, None
        self.favoritos, self.modo_favoritos = {}, False
        self.historial, self.modo_historial = [], False
        self.reproduciendo_item, self.ultimo_guardado = None, 0.0
        self.indice_seccion, self.orden = 0, "original"
        self.filtro_idioma_actual = "Todos los idiomas"
        self._cargar_estado_local()
        self.peticion = None
        self._crear_interfaz()
        self._conectar_eventos()

    def _crear_interfaz(self):
        raiz = QWidget()
        horizontal = QHBoxLayout(raiz)
        horizontal.setContentsMargins(0, 0, 0, 0)
        horizontal.setSpacing(0)

        self.sidebar = QFrame(objectName="sidebar")
        self.sidebar.setFixedWidth(224)
        side = QVBoxLayout(self.sidebar)
        side.setContentsMargins(18, 22, 18, 18)
        side.setSpacing(10)
        marca = QHBoxLayout()
        logo = QFrame(objectName="brandMark")
        logo.setFixedSize(42, 42)
        logo_box = QVBoxLayout(logo)
        logo_box.setContentsMargins(0, 0, 0, 0)
        glyph = QLabel("M", objectName="brandGlyph", alignment=Qt.AlignmentFlag.AlignCenter)
        logo_box.addWidget(glyph)
        name = QLabel("MiIPTV", objectName="brandName")
        marca.addWidget(logo)
        marca.addSpacing(8)
        marca.addWidget(name)
        marca.addStretch()
        side.addLayout(marca)
        side.addSpacing(22)
        side.addWidget(QLabel("TU BIBLIOTECA", objectName="eyebrow"))

        self.grupo_nav = QButtonGroup(self)
        self.grupo_nav.setExclusive(True)
        self.botones_nav = []
        for indice, (texto, simbolo) in enumerate((("Directo", "◉"), ("Películas", "▣"), ("Series", "▤"))):
            boton = QPushButton(f"{simbolo}   {texto}", objectName="navButton")
            boton.setCheckable(True)
            self.grupo_nav.addButton(boton, indice)
            self.botones_nav.append(boton)
            side.addWidget(boton)
        self.botones_nav[0].setChecked(True)
        side.addSpacing(12)
        side.addWidget(QLabel("TU COLECCIÓN", objectName="eyebrow"))
        self.b_continuar = QPushButton("◷   Continuar viendo", objectName="navButton")
        self.b_continuar.setCheckable(True)
        side.addWidget(self.b_continuar)
        self.b_favoritos = QPushButton("☆   Favoritos", objectName="navButton")
        self.b_favoritos.setCheckable(True)
        side.addWidget(self.b_favoritos)
        side.addStretch(1)

        cuenta_panel = QFrame(objectName="surface")
        cuenta_box = QVBoxLayout(cuenta_panel)
        cuenta_box.setContentsMargins(12, 12, 12, 12)
        cuenta_box.setSpacing(8)
        cuenta_titulo = QLabel("FUENTE ACTIVA", objectName="eyebrow")
        self.estado_cuenta = QLabel("Sin conexión", objectName="muted")
        self.estado_cuenta.setWordWrap(True)
        self.b_cuenta = QPushButton("⚙  Mi cuenta", objectName="quiet")
        cuenta_box.addWidget(cuenta_titulo)
        cuenta_box.addWidget(self.estado_cuenta)
        cuenta_box.addWidget(self.b_cuenta)
        side.addWidget(cuenta_panel)
        horizontal.addWidget(self.sidebar)

        self.contenido = QWidget()
        main = QVBoxLayout(self.contenido)
        main.setContentsMargins(26, 22, 26, 22)
        main.setSpacing(18)

        encabezado = QHBoxLayout()
        titulo_stack = QVBoxLayout()
        self.titulo_pagina = QLabel("Directo", objectName="pageTitle")
        self.subtitulo_pagina = QLabel("Explora tus canales y vuelve a lo que estabas viendo.", objectName="muted")
        titulo_stack.addWidget(self.titulo_pagina)
        titulo_stack.addWidget(self.subtitulo_pagina)
        encabezado.addLayout(titulo_stack)
        encabezado.addStretch()
        self.buscador = QLineEdit(placeholderText="Buscar en tu biblioteca…")
        self.buscador.setClearButtonEnabled(True)
        self.buscador.setMinimumWidth(180)
        self.buscador.setMaximumWidth(340)
        self.filtro_idioma = QComboBox()
        self.filtro_idioma.setMinimumWidth(130)
        self.filtro_idioma.setMaximumWidth(180)
        self.filtro_idioma.addItem("Todos los idiomas")
        self.b_volver = QPushButton("← Volver", objectName="quiet")
        self.b_volver.setVisible(False)
        self.b_recargar = QPushButton("↻  Actualizar", objectName="quiet")
        encabezado.addWidget(self.buscador)
        encabezado.addWidget(self.filtro_idioma)
        encabezado.addWidget(self.b_volver)
        encabezado.addWidget(self.b_recargar)
        main.addLayout(encabezado)

        self.hero = QFrame(objectName="hero")
        hero_layout = QHBoxLayout(self.hero)
        hero_layout.setContentsMargins(22, 18, 22, 18)
        hero_text = QVBoxLayout()
        hero_text.setSpacing(5)
        hero_text.addWidget(QLabel("TU PRÓXIMA HISTORIA EMPIEZA AQUÍ", objectName="heroKicker"))
        self.hero_titulo = QLabel("Todo tu entretenimiento, en un solo lugar.", objectName="heroTitle")
        self.hero_titulo.setWordWrap(True)
        hero_text.addWidget(self.hero_titulo)
        self.hero_sub = QLabel("Conecta una fuente para cargar canales, películas y series.", objectName="muted")
        hero_text.addWidget(self.hero_sub)
        hero_layout.addLayout(hero_text, 1)
        self.b_conectar = QPushButton("＋  Añadir fuente", objectName="primary")
        hero_layout.addWidget(self.b_conectar, 0, Qt.AlignmentFlag.AlignVCenter)
        main.addWidget(self.hero)

        cuerpo = QSplitter(Qt.Orientation.Horizontal)
        cuerpo.setChildrenCollapsible(False)

        biblioteca = QFrame(objectName="surface")
        biblioteca_box = QVBoxLayout(biblioteca)
        biblioteca_box.setContentsMargins(15, 14, 15, 14)
        biblioteca_box.setSpacing(9)
        lista_head = QHBoxLayout()
        self.contador = QLabel("Esperando una fuente", objectName="muted")
        lista_head.addWidget(self.contador)
        lista_head.addStretch()
        self.b_orden = QPushButton("Orden: original", objectName="quiet")
        lista_head.addWidget(self.b_orden)
        biblioteca_box.addLayout(lista_head)

        self.categorias = QListWidget()
        self.categorias.setObjectName("categories")
        self.categorias.setMaximumHeight(76)
        self.categorias.setFlow(QListWidget.Flow.LeftToRight)
        self.categorias.setWrapping(False)
        self.categorias.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.categorias.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.lista = QListWidget()
        self.lista.setObjectName("libraryView")
        self.lista.setIconSize(QSize(48, 64))
        self.lista.setUniformItemSizes(True)
        self.lista.setWordWrap(True)
        self.lista.setSpacing(5)
        self.lista.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        biblioteca_box.addWidget(self.categorias)
        self.lista_ayuda = QLabel("Doble clic para reproducir · clic derecho para más opciones", objectName="muted")
        biblioteca_box.addWidget(self.lista_ayuda)
        biblioteca_box.addWidget(self.lista, 1)
        cuerpo.addWidget(biblioteca)

        player_card = QFrame(objectName="playerSurface")
        player_box = QVBoxLayout(player_card)
        player_box.setContentsMargins(13, 13, 13, 13)
        player_box.setSpacing(10)
        player_head = QHBoxLayout()
        now = QVBoxLayout()
        now.addWidget(QLabel("REPRODUCTOR", objectName="eyebrow"))
        self.titulo_reproductor = QLabel("Aún no hay nada reproduciéndose")
        self.titulo_reproductor.setWordWrap(True)
        now.addWidget(self.titulo_reproductor)
        player_head.addLayout(now, 1)
        player_box.addLayout(player_head)
        self.reproductor = Reproductor()
        player_box.addWidget(self.reproductor, 1)
        player_tip = QLabel("Doble clic en el vídeo para pantalla completa · Esc para volver", objectName="muted")
        player_tip.setWordWrap(True)
        player_box.addWidget(player_tip)
        cuerpo.addWidget(player_card)
        cuerpo.setSizes([515, 625])
        cuerpo.setStretchFactor(1, 1)
        main.addWidget(cuerpo, 1)

        self.setCentralWidget(raiz)
        self.hilo_img = Caratulas()
        self.hilo_img.imagen.connect(self.poner_imagen)
        self.hilo_img.start()
        self.espera = QTimer(self, singleShot=True, interval=220)
        self.espera.timeout.connect(self.pedir_imagenes)
        self.lista.verticalScrollBar().valueChanged.connect(lambda _: self.espera.start())
        self.lista_ayuda.setText("Doble clic para reproducir · clic derecho para favoritos y detalles")
        # Keep the navigation rail at its fixed width and give the rest of
        # the window to the actual library/player view.
        horizontal.addWidget(self.contenido, 1)

    def _conectar_eventos(self):
        self.grupo_nav.idClicked.connect(self.cambiar_seccion)
        self.b_favoritos.toggled.connect(self.filtrar_favoritos)
        self.b_continuar.toggled.connect(self.filtrar_historial)
        self.b_cuenta.clicked.connect(self.pedir_cuenta)
        self.b_conectar.clicked.connect(self.pedir_cuenta)
        self.b_recargar.clicked.connect(self.recargar)
        self.b_volver.clicked.connect(self.volver_nivel)
        self.buscador.textChanged.connect(lambda _: self.pintar())
        self.filtro_idioma.currentTextChanged.connect(self._cambiar_filtro_idioma)
        self.categorias.currentRowChanged.connect(lambda _: self.cambiar_categoria())
        self.lista.itemDoubleClicked.connect(self.elegir)
        self.lista.customContextMenuRequested.connect(self.menu_elemento)
        self.b_orden.clicked.connect(self.menu_orden)
        self.reproductor.pantalla_completa.connect(self.pantalla)
        self.reproductor.estado_player = self._actualizar_estado_player
        self.reproductor.progreso_player = self._actualizar_progreso
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.buscador.setFocus)
        QShortcut(QKeySequence("F5"), self, activated=self.recargar)
        QShortcut(QKeySequence("Esc"), self, activated=self.salir_pantalla)

    def _ruta_estado_local(self):
        return Path(os.getenv("APPDATA") or Path.home()) / "MiIPTV" / "biblioteca.json"

    def _cargar_estado_local(self):
        try:
            datos = json.loads(self._ruta_estado_local().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            datos = {}
        if not isinstance(datos, dict):
            datos = {}
        self.historial = [x for x in datos.get("historial", []) if isinstance(x, dict)][:100]
        for item in datos.get("favoritos", []):
            if isinstance(item, dict):
                self.favoritos[self._clave_favorito(item)] = item

    def _item_persistente(self, item):
        copia = dict(item)
        if isinstance(self.fuente, Xtream):
            # Xtream stream URLs contain account credentials. Rebuild them
            # from the saved ID and the active account when the user plays.
            copia.pop("url", None)
        return copia

    def _guardar_estado_local(self):
        ruta = self._ruta_estado_local()
        try:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            datos = {"favoritos": list(self.favoritos.values()), "historial": self.historial[:100]}
            temporal = ruta.with_suffix(".tmp")
            temporal.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
            temporal.replace(ruta)
            self.ultimo_guardado = time.monotonic()
        except OSError:
            self.contador.setText("No se pudo guardar tu biblioteca local")

    def iniciar(self):
        cfg = leer_config()
        if cfg:
            self.conectar(cfg)
        else:
            self.actualizar_estado_fuente({})
            self.pedir_cuenta()

    def pedir_cuenta(self):
        dialogo = Acceso(leer_config(), self)
        if dialogo.exec():
            cfg = dialogo.datos()
            guardar_config(cfg)
            self.conectar(cfg)

    def actualizar_estado_fuente(self, cfg):
        if not cfg:
            self.estado_cuenta.setText("Sin conexión")
            self.hero_sub.setText("Conecta una fuente para cargar canales, películas y series.")
            return
        if cfg.get("tipo") == "m3u":
            origen = cfg.get("m3u", "")
            etiqueta = "Lista M3U"
            if origen.startswith(("http://", "https://")):
                etiqueta += " · " + (urlparse(origen).hostname or "URL")
            else:
                etiqueta += " · archivo local"
        else:
            etiqueta = "Xtream Codes · " + (urlparse(cfg.get("url", "")).hostname or "servidor")
        self.estado_cuenta.setText(etiqueta)
        self.hero_sub.setText(f"Fuente lista: {etiqueta}. Tus credenciales se guardan en este equipo.")

    def conectar(self, cfg):
        necesarios = ["m3u"] if cfg.get("tipo") == "m3u" else ["url", "usuario", "clave"]
        if not all(cfg.get(k) for k in necesarios):
            return self.aviso("Faltan datos. Pulsa «Mi cuenta» para corregirlos.")
        self.actualizar_estado_fuente(cfg)
        self.fuente = M3U(cfg) if cfg["tipo"] == "m3u" else Xtream(cfg)
        self.cache = {}
        self.cargar()

    def seccion(self):
        return SECCIONES[self.indice_seccion]

    def cambiar_seccion(self, indice):
        if indice not in range(len(SECCIONES)):
            return
        self.indice_seccion = indice
        self.modo_favoritos = False
        self.b_favoritos.blockSignals(True)
        self.b_favoritos.setChecked(False)
        self.b_favoritos.blockSignals(False)
        self.b_continuar.blockSignals(True)
        self.b_continuar.setChecked(False)
        self.b_continuar.blockSignals(False)
        self.modo_historial = False
        self.titulo_pagina.setText(TITULOS[self.seccion()])
        descripciones = {
            "live": "Explora tus canales y vuelve a lo que estabas viendo.",
            "vod": "Encuentra una película y prepárate para verla.",
            "series": "Continúa una serie o descubre tu próximo maratón.",
        }
        self.subtitulo_pagina.setText(descripciones[self.seccion()])
        self.cargar()

    def en_segundo_plano(self, funcion, al_terminar):
        tarea = Tarea(funcion)
        self.tareas.add(tarea)
        tarea.lista.connect(al_terminar)
        tarea.finished.connect(lambda: self.tareas.discard(tarea))
        tarea.start()

    def aviso(self, texto):
        self.visibles = []
        self.lista.clear()
        fila = QListWidgetItem(texto)
        fila.setFlags(Qt.ItemFlag.NoItemFlags)
        self.lista.addItem(fila)

    def cargar(self):
        self.serie = self.temp = None
        self.peticion = None
        self.categorias.blockSignals(True)
        self.categorias.clear()
        self.categorias.blockSignals(False)
        if not self.fuente:
            self.contador.setText("Conecta una fuente para empezar")
            return self.aviso("Tu biblioteca aparecerá aquí cuando conectes Xtream Codes o M3U.")
        seccion, fuente = self.seccion(), self.fuente
        if seccion in self.cache:
            return self.mostrar_categorias()
        self.contador.setText("Cargando tu biblioteca…")
        self.aviso("Estamos preparando el contenido. Puedes seguir usando la aplicación.")

        def listo(resultado, error):
            if fuente is not self.fuente or seccion != self.seccion():
                return
            if error:
                self.contador.setText("No se pudo cargar el contenido")
                return self.aviso(f"{error}\n\nPulsa Actualizar para volver a intentarlo.")
            self.cache[seccion] = resultado
            self.mostrar_categorias()

        self.en_segundo_plano(lambda: fuente.cargar(seccion), listo)

    def mostrar_categorias(self):
        self.categorias.blockSignals(True)
        self.categorias.clear()
        fila = QListWidgetItem("Todo")
        fila.setData(Qt.ItemDataRole.UserRole, None)
        self.categorias.addItem(fila)
        for ident, nombre in self.cache[self.seccion()][0]:
            fila = QListWidgetItem(nombre)
            fila.setData(Qt.ItemDataRole.UserRole, ident)
            self.categorias.addItem(fila)
        self.categorias.setCurrentRow(0)
        self.categorias.blockSignals(False)
        self._actualizar_idiomas(self.cache[self.seccion()][1])
        self.pintar()

    def cambiar_categoria(self):
        self.serie = self.temp = None
        self.pintar()

    def volver_nivel(self):
        if self.temp is not None:
            self.temp = None
            self.pintar()
        elif self.serie is not None:
            self.serie = None
            self.temp = None
            self.titulo_pagina.setText(TITULOS["series"])
            self.subtitulo_pagina.setText(self._descripcion_seccion())
            self.pintar()

    def elementos_actuales(self):
        if self.modo_historial:
            items = list(self.historial)
        elif self.modo_favoritos:
            items = list(self.favoritos.values())
        elif self.serie is None:
            fila = self.categorias.currentItem()
            categoria = fila.data(Qt.ItemDataRole.UserRole) if fila else None
            if self.seccion() not in self.cache:
                return []
            items = [i for i in self.cache[self.seccion()][1]
                     if categoria is None or i.get("cat") == categoria]
        elif self.temp is None:
            items = [{"nombre": f"Temporada {t}", "temp": t}
                     for t in sorted(self.serie, key=lambda x: int(x) if x.isdigit() else 0)]
        else:
            items = self.serie.get(self.temp, [])
        texto = self.buscador.text().casefold().strip()
        if texto:
            items = [i for i in items if texto in str(i.get("nombre", "")).casefold()]
        idioma = self.filtro_idioma.currentText() if hasattr(self, "filtro_idioma") else "Todos los idiomas"
        if idioma != "Todos los idiomas":
            items = [i for i in items if idioma_legible(i.get("idioma")) == idioma]
        if self.orden == "az":
            items = sorted(items, key=lambda i: i.get("nombre", "").casefold())
        elif self.orden == "anio":
            items = sorted(items, key=lambda i: str(i.get("anio") or "0000")[:4], reverse=True)
        elif self.orden == "rating":
            def rating(item):
                try:
                    return float(str(item.get("rating") or 0).replace(",", "."))
                except ValueError:
                    return 0
            items = sorted(items, key=rating, reverse=True)
        elif self.orden == "idioma":
            items = sorted(items, key=lambda i: idioma_legible(i.get("idioma")).casefold())
        return items

    def _actualizar_idiomas(self, items):
        previo = self.filtro_idioma.currentText()
        idiomas = sorted({idioma_legible(i.get("idioma")) for i in items if idioma_legible(i.get("idioma"))})
        self.filtro_idioma.blockSignals(True)
        self.filtro_idioma.clear()
        self.filtro_idioma.addItem("Todos los idiomas")
        self.filtro_idioma.addItems(idiomas)
        self.filtro_idioma.setCurrentText(previo if previo in idiomas else "Todos los idiomas")
        self.filtro_idioma.blockSignals(False)

    def _cambiar_filtro_idioma(self, idioma):
        self.filtro_idioma_actual = idioma
        self.pintar()

    def pintar(self):
        self.b_volver.setVisible(self.serie is not None)
        if self.seccion() not in self.cache and not self.modo_favoritos and not self.modo_historial:
            return
        items = self.elementos_actuales()
        carteles = (self.seccion() == "vod" or (self.seccion() == "series" and self.serie is None)
                    or ((self.modo_historial or self.modo_favoritos)
                        and any(i.get("seccion") in ("vod", "series") for i in items)))
        if carteles:
            self.lista.setViewMode(QListWidget.ViewMode.IconMode)
            self.lista.setFlow(QListWidget.Flow.LeftToRight)
            self.lista.setWrapping(True)
            self.lista.setGridSize(QSize(174, 250))
            self.lista.setIconSize(QSize(132, 184))
        else:
            self.lista.setViewMode(QListWidget.ViewMode.ListMode)
            self.lista.setFlow(QListWidget.Flow.TopToBottom)
            self.lista.setWrapping(False)
            self.lista.setGridSize(QSize())
            self.lista.setIconSize(QSize(48, 64))
        if not items:
            self.visibles = []
            self.lista.clear()
            if self.modo_historial and not self.historial:
                mensaje = "Tus reproducciones aparecerán aquí. Abre algo de tu biblioteca para empezar."
            elif self.modo_favoritos and not self.favoritos:
                mensaje = "Aún no tienes favoritos. Usa el clic derecho sobre un título para guardarlo."
            else:
                mensaje = "No hay resultados. Prueba otra búsqueda, idioma o categoría."
            self.lista.addItem(QListWidgetItem(mensaje))
            self.contador.setText("0 elementos")
            return
        self.visibles = items[:MAXIMO]
        self.lista.clear()
        for item in self.visibles:
            prefijo = "★  " if self._es_favorito(item) else ""
            meta = []
            idioma = idioma_legible(item.get("idioma"))
            if idioma:
                meta.append(idioma)
            if item.get("anio"):
                meta.append(str(item["anio"])[:4])
            if item.get("rating"):
                meta.append(f"★ {item['rating']}")
            if self.modo_favoritos and item.get("seccion"):
                meta.append(TITULOS.get(item["seccion"], ""))
            if self.modo_historial and item.get("_duracion"):
                avance = int(100 * int(item.get("_progreso") or 0) / max(1, int(item["_duracion"])))
                meta.append(f"Continuar · {avance}%")
            titulo = prefijo + item.get("nombre", "Sin nombre")
            if carteles and meta:
                titulo += "\n" + " · ".join(meta)
            elif meta:
                titulo += "  ·  " + " · ".join(meta)
            fila = QListWidgetItem(titulo)
            fila.setData(Qt.ItemDataRole.UserRole, item)
            fila.setTextAlignment(Qt.AlignmentFlag.AlignHCenter if carteles else Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            fila.setToolTip("Doble clic para abrir · clic derecho para opciones")
            if item.get("logo") in self.iconos:
                fila.setIcon(self.iconos[item["logo"]])
            else:
                fila.setIcon(self.icono_respaldo(item, carteles))
            self.lista.addItem(fila)
        extra = " · límite de vista" if len(items) > MAXIMO else ""
        self.contador.setText(f"{len(self.visibles)} elementos{extra}")
        self.espera.start()

    def texto_detalles(self, item):
        lineas = []
        idioma = idioma_legible(item.get("idioma"))
        if idioma:
            lineas.append(f"Audio: {idioma}")
        if item.get("anio"):
            lineas.append(f"Año: {item['anio']}")
        if item.get("rating"):
            lineas.append(f"Valoración: {item['rating']}")
        if item.get("genero"):
            lineas.append(f"Género: {item['genero']}")
        if item.get("sinopsis"):
            lineas.append(str(item["sinopsis"]))
        return "\n".join(lineas) if lineas else "La fuente no proporcionó más información."

    def icono_respaldo(self, item, carteles):
        nombre = str(item.get("nombre") or "MiIPTV")
        clave = ("fallback", carteles, nombre)
        if clave in self.iconos:
            return self.iconos[clave]
        ancho, alto = (132, 184) if carteles else (52, 64)
        imagen = QPixmap(ancho, alto)
        tono = sum(ord(c) for c in nombre) % 70
        gradiente = QLinearGradient(0, 0, ancho, alto)
        gradiente.setColorAt(0, QColor(18 + tono // 3, 50 + tono // 2, 72 + tono))
        gradiente.setColorAt(1, QColor(35, 29 + tono // 2, 67 + tono // 2))
        imagen.fill(Qt.GlobalColor.transparent)
        pintor = QPainter(imagen)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
        pintor.setBrush(gradiente)
        pintor.setPen(QColor("#385b72"))
        pintor.drawRoundedRect(1, 1, ancho - 2, alto - 2, 12, 12)
        iniciales = "".join(p[0] for p in nombre.split()[:2] if p)[:2].upper() or "M"
        pintor.setPen(QColor("#9bf4eb"))
        pintor.setFont(QFont("Segoe UI", 28 if carteles else 16, QFont.Weight.Bold))
        pintor.drawText(imagen.rect(), Qt.AlignmentFlag.AlignCenter, iniciales)
        pintor.end()
        self.iconos[clave] = QIcon(imagen)
        return self.iconos[clave]

    def _clave_favorito(self, item):
        seccion = item.get("seccion") or self.seccion()
        return (seccion, item.get("id") or item.get("url") or item.get("nombre"))

    def _es_favorito(self, item):
        return self._clave_favorito(item) in self.favoritos

    def alternar_favorito(self, item=None):
        if item is None:
            fila = self.lista.currentItem()
            item = fila.data(Qt.ItemDataRole.UserRole) if fila else None
        if not item or "temp" in item:
            return
        clave = self._clave_favorito(item)
        if clave in self.favoritos:
            del self.favoritos[clave]
        else:
            self.favoritos[clave] = self._item_persistente({**item, "seccion": item.get("seccion") or self.seccion()})
        self._guardar_estado_local()
        self.pintar()

    def filtrar_favoritos(self, activo):
        self.modo_favoritos = activo
        self.modo_historial = False
        self.serie = self.temp = None
        self.b_continuar.blockSignals(True)
        self.b_continuar.setChecked(False)
        self.b_continuar.blockSignals(False)
        self.titulo_pagina.setText("Favoritos" if activo else TITULOS[self.seccion()])
        self.subtitulo_pagina.setText("Tus selecciones guardadas en este equipo, de todas las secciones." if activo else self._descripcion_seccion())
        self._actualizar_idiomas(list(self.favoritos.values()) if activo else self.cache.get(self.seccion(), ([], []))[1])
        self.pintar()

    def filtrar_historial(self, activo):
        self.modo_historial = activo
        self.modo_favoritos = False
        self.serie = self.temp = None
        self.b_favoritos.blockSignals(True)
        self.b_favoritos.setChecked(False)
        self.b_favoritos.blockSignals(False)
        self.titulo_pagina.setText("Continuar viendo" if activo else TITULOS[self.seccion()])
        self.subtitulo_pagina.setText("Tus reproducciones recientes, guardadas en este equipo." if activo else self._descripcion_seccion())
        self._actualizar_idiomas(self.historial if activo else self.cache.get(self.seccion(), ([], []))[1])
        self.pintar()

    def _descripcion_seccion(self):
        return {"live": "Explora tus canales y vuelve a lo que estabas viendo.",
                "vod": "Encuentra una película y prepárate para verla.",
                "series": "Continúa una serie o descubre tu próximo maratón."}[self.seccion()]

    def recargar(self):
        if not self.fuente:
            return self.pedir_cuenta()
        self.cache.pop(self.seccion(), None)
        self.serie = self.temp = None
        self.cargar()

    def menu_orden(self):
        menu = QMenu(self)
        original = menu.addAction("Orden original de la lista")
        alfabetico = menu.addAction("Nombre · A a Z")
        reciente = menu.addAction("Año más reciente")
        puntuacion = menu.addAction("Mejor valoración")
        idioma = menu.addAction("Idioma")
        elegido = menu.exec(self.b_orden.mapToGlobal(self.b_orden.rect().bottomLeft()))
        if elegido == original:
            self.orden = "original"
            self.b_orden.setText("Orden: original")
        elif elegido == alfabetico:
            self.orden = "az"
            self.b_orden.setText("Orden: A–Z")
        elif elegido == reciente:
            self.orden = "anio"
            self.b_orden.setText("Orden: año")
        elif elegido == puntuacion:
            self.orden = "rating"
            self.b_orden.setText("Orden: valoración")
        elif elegido == idioma:
            self.orden = "idioma"
            self.b_orden.setText("Orden: idioma")
        else:
            return
        self.pintar()

    def menu_elemento(self, posicion):
        fila = self.lista.itemAt(posicion)
        if not fila:
            return
        item = fila.data(Qt.ItemDataRole.UserRole)
        if not item:
            return
        menu = QMenu(self)
        abrir = menu.addAction("Abrir / reproducir")
        fav = menu.addAction("Quitar de favoritos" if self._es_favorito(item) else "Añadir a favoritos")
        detalles = menu.addAction("Ver detalles")
        quitar_historial = menu.addAction("Quitar de continuar viendo") if self.modo_historial else None
        elegido = menu.exec(self.lista.viewport().mapToGlobal(posicion))
        if elegido == abrir:
            self.elegir(fila)
        elif elegido == fav:
            self.alternar_favorito(item)
        elif elegido == detalles:
            self.mostrar_detalles(item)
        elif elegido == quitar_historial:
            clave = self._clave_historial(item)
            self.historial = [x for x in self.historial if self._clave_historial(x) != clave]
            self._guardar_estado_local()
            self.pintar()

    def mostrar_detalles(self, item):
        tipo = "Temporada" if "temp" in item else TITULOS.get(item.get("seccion") or self.seccion(), TITULOS[self.seccion()])
        categoria = item.get("cat") or "Sin categoría"
        QMessageBox.information(self, "Detalles", f"{item.get('nombre', 'Sin nombre')}\n\nApartado: {tipo}\nCategoría: {categoria}\n\n{self.texto_detalles(item)}")

    def elegir(self, fila):
        item = fila.data(Qt.ItemDataRole.UserRole)
        if not item:
            return
        if "temp" in item:
            self.temp = item["temp"]
            self.pintar()
        elif (item.get("seccion") or self.seccion()) == "series" and self.serie is None and not self.modo_historial:
            if self.modo_favoritos:
                self.modo_favoritos = False
                self.b_favoritos.blockSignals(True)
                self.b_favoritos.setChecked(False)
                self.b_favoritos.blockSignals(False)
                self.indice_seccion = SECCIONES.index("series")
                self.botones_nav[self.indice_seccion].setChecked(True)
                self.cache.setdefault("series", ([], []))
                self._actualizar_idiomas([])
            self.abrir_serie(item)
        else:
            self._reproducir_item(item)

    def _resolver_url(self, item):
        if item.get("url"):
            return item["url"]
        if isinstance(self.fuente, Xtream) and item.get("id"):
            seccion = item.get("seccion") or self.seccion()
            tipo = {"live": "live", "vod": "movie", "series": "series"}.get(seccion)
            if tipo:
                extension = "ts" if seccion == "live" else item.get("extension") or "mp4"
                return self.fuente._enlace(tipo, item["id"], extension)
        return ""

    def _clave_historial(self, item):
        return (item.get("seccion"), item.get("id") or item.get("url") or item.get("nombre"))

    def _reproducir_item(self, item):
        url = self._resolver_url(item)
        if not url:
            return self.aviso("No se pudo reconstruir el enlace. Comprueba la fuente activa y vuelve a cargar la lista.")
        if self.reproduciendo_item:
            self._actualizar_progreso(self.reproductor.mp.get_time(), self.reproductor.mp.get_length())
        datos = self._item_persistente({**item, "seccion": item.get("seccion") or self.seccion()})
        clave = self._clave_historial(datos)
        previo = next((x for x in self.historial if self._clave_historial(x) == clave), {})
        datos["_progreso"] = int(previo.get("_progreso") or item.get("_progreso") or 0)
        datos["_duracion"] = int(previo.get("_duracion") or item.get("_duracion") or 0)
        self.historial = [x for x in self.historial if self._clave_historial(x) != clave]
        self.historial.insert(0, datos)
        self.historial = self.historial[:100]
        self.reproduciendo_item = datos
        self._guardar_estado_local()
        self.titulo_reproductor.setText(datos.get("nombre", "Reproduciendo"))
        self.reproductor.reproducir(url, datos.get("nombre", "MiIPTV"), datos["_progreso"])

    def _actualizar_progreso(self, posicion, duracion):
        item = self.reproduciendo_item
        if not item:
            return
        item["_progreso"], item["_duracion"] = max(0, int(posicion)), max(0, int(duracion))
        clave = self._clave_historial(item)
        for n, guardado in enumerate(self.historial):
            if self._clave_historial(guardado) == clave:
                self.historial[n] = dict(item)
                break
        if duracion > 0 and posicion / duracion >= 0.96:
            self.historial = [x for x in self.historial if self._clave_historial(x) != clave]
            self.reproduciendo_item = None
            self._guardar_estado_local()
        elif time.monotonic() - self.ultimo_guardado >= 12:
            self._guardar_estado_local()

    def abrir_serie(self, item):
        fuente, token = self.fuente, object()
        self.peticion = token
        self.contador.setText(f"Abriendo {item.get('nombre', 'serie')}…")

        def listo(temporadas, error):
            if token is not self.peticion or fuente is not self.fuente or self.seccion() != "series":
                return
            if error or not temporadas:
                self.contador.setText("No se encontraron temporadas")
                return self.aviso(error or "Esta serie no tiene episodios disponibles.")
            self.serie, self.temp = temporadas, None
            self.titulo_pagina.setText(item.get("nombre", "Serie"))
            self.subtitulo_pagina.setText("Elige una temporada y después un episodio.")
            self.pintar()

        self.en_segundo_plano(lambda: fuente.temporadas(item), listo)

    def pedir_imagenes(self):
        alto = self.lista.viewport().height()
        primera = self.lista.indexAt(self.lista.viewport().rect().topLeft()).row()
        for n in range(max(primera, 0), len(self.visibles)):
            if self.lista.visualItemRect(self.lista.item(n)).top() > alto:
                break
            url = str(self.visibles[n].get("logo") or "")
            if url.startswith(("http://", "https://")) and url not in self.pedidas:
                self.pedidas.add(url)
                self.hilo_img.cola.put(url)

    def poner_imagen(self, url, datos):
        imagen = QPixmap()
        if not imagen.loadFromData(datos):
            return
        carteles = self.seccion() == "vod" or (self.seccion() == "series" and self.serie is None)
        tam = QSize(264, 368) if carteles else QSize(72, 90)
        self.iconos[url] = QIcon(imagen.scaled(tam, Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation))
        for n, item in enumerate(self.visibles):
            if item.get("logo") == url and self.lista.item(n):
                self.lista.item(n).setIcon(self.iconos[url])

    def _actualizar_estado_player(self, texto):
        if texto:
            self.titulo_reproductor.setText(texto)

    def closeEvent(self, evento):
        if self.reproduciendo_item:
            self._actualizar_progreso(self.reproductor.mp.get_time(), self.reproductor.mp.get_length())
            self._guardar_estado_local()
        super().closeEvent(evento)

    def pantalla(self):
        if self.isFullScreen():
            return self.salir_pantalla()
        self.maximizada = self.isMaximized()
        self.sidebar.hide()
        self.showFullScreen()

    def salir_pantalla(self):
        if not self.isFullScreen():
            return
        self.sidebar.show()
        self.showMaximized() if self.maximizada else self.showNormal()
