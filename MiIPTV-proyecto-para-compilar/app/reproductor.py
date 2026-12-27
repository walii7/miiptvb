"""Vídeo de VLC incrustado dentro de la ventana, con sus controles."""
import os
import sys
import time

# Prioriza VLC junto al ejecutable para que el ZIP sea realmente portátil.
_BASE = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else __file__)
_CANDIDATOS_VLC = (
    os.path.join(_BASE, "VLC"),
    os.path.join(os.getenv("ProgramFiles", r"C:\Program Files"), "VideoLAN", "VLC"),
)
for _VLC in _CANDIDATOS_VLC:
    if os.path.isfile(os.path.join(_VLC, "libvlc.dll")):
        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(_VLC)
        os.environ.setdefault("PYTHON_VLC_LIB_PATH", os.path.join(_VLC, "libvlc.dll"))
        os.environ.setdefault("PYTHON_VLC_MODULE_PATH", _VLC)
        break

import vlc
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget


class Pantalla(QFrame):
    doble_clic = pyqtSignal()

    def mouseDoubleClickEvent(self, evento):
        self.doble_clic.emit()


def reloj(ms):
    s = max(0, ms) // 1000
    return f"{s // 3600}:{s % 3600 // 60:02}:{s % 60:02}"


class Reproductor(QWidget):
    pantalla_completa = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.vlc = vlc.Instance("--no-video-title-show", "--network-caching=1500", "--http-reconnect")
        if self.vlc is None:
            raise OSError("VLC no pudo iniciarse. Reinstala VLC de 64 bits.")
        self.mp = self.vlc.media_player_new()
        self.activo, self.sono, self.inicio = False, False, 0
        self.estado_player = None
        self.progreso_player = None
        self.inicio_pendiente = 0

        self.video = Pantalla()
        self.video.setStyleSheet("background:#000")
        self.video.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.video.doble_clic.connect(self.pantalla_completa)

        self.estado = QLabel("Elige algo de la lista para empezar.")
        self.estado.setWordWrap(True)
        self.barra = QSlider(Qt.Orientation.Horizontal)
        self.barra.setRange(0, 1000)
        self.barra.setEnabled(False)
        self.barra.sliderReleased.connect(lambda: self.mp.set_position(self.barra.value() / 1000))
        self.tiempo = QLabel("En espera")

        fila = QHBoxLayout()
        self.b_play = self._boton("Reproducir", self.alternar, fila)
        self._boton("Parar", self.parar, fila)
        self.b_mute = self._boton("Silenciar", self.silenciar, fila)
        self.volumen = QSlider(Qt.Orientation.Horizontal)
        self.volumen.setRange(0, 100)
        self.volumen.setValue(80)
        self.volumen.setMaximumWidth(140)
        self.volumen.valueChanged.connect(self.mp.audio_set_volume)
        fila.addWidget(self.volumen)
        fila.addStretch()
        fila.addWidget(self.tiempo)
        self._boton("Pantalla completa", self.pantalla_completa.emit, fila)
        self.silencio = False

        caja = QVBoxLayout(self)
        caja.addWidget(self.video, 1)
        for w in (self.estado, self.barra):
            caja.addWidget(w)
        caja.addLayout(fila)

        self.reloj = QTimer(self)
        self.reloj.timeout.connect(self.actualizar)
        self.reloj.start(500)

    def _boton(self, texto, accion, fila):
        b = QPushButton(texto)
        b.clicked.connect(lambda _=False: accion())
        fila.addWidget(b)
        return b

    def reproducir(self, url, nombre, inicio_ms=0):
        self.mp.stop()
        self.inicio_pendiente = max(0, int(inicio_ms or 0))
        media = self.vlc.media_new(url)
        media.add_option(":http-user-agent=VLC/3.0.20 LibVLC/3.0.20")
        self.mp.set_media(media)
        if sys.platform == "win32":
            self.mp.set_hwnd(int(self.video.winId()))  # dibuja el vídeo en nuestro recuadro
        self.mp.video_set_mouse_input(False)
        self.mp.video_set_key_input(False)
        self.nombre = nombre
        self._arrancar()

    def _arrancar(self):
        self.activo, self.sono, self.inicio = True, False, time.time()
        self.estado.setText(f"Conectando: {self.nombre}")
        if self.estado_player:
            self.estado_player(self.nombre)
        if self.mp.play() == -1:
            self._fallo()

    def alternar(self):
        if self.mp.get_media() is None:
            return
        if self.mp.is_playing():
            self.mp.pause()
            self.guardar_progreso()
        elif self.mp.get_state() == vlc.State.Paused:
            self.mp.play()
        else:
            self.mp.stop()
            self._arrancar()

    def parar(self):
        self.guardar_progreso()
        self.activo = False
        self.mp.stop()
        self.barra.setValue(0)
        self.estado.setText("Reproducción detenida.")

    def guardar_progreso(self):
        if self.progreso_player and self.mp.get_media() is not None:
            total = self.mp.get_length()
            if total > 0:
                self.progreso_player(self.mp.get_time(), total)

    def silenciar(self):
        self.silencio = not self.silencio
        self.mp.audio_set_mute(self.silencio)
        self.b_mute.setText("Activar sonido" if self.silencio else "Silenciar")

    def _fallo(self):
        self.parar()
        self.estado.setText(f"No se puede reproducir «{self.nombre}». El canal puede estar "
                            "caído o tu cuenta no permitirlo. Prueba con otro.")

    def actualizar(self):
        """Revisa cada medio segundo el estado de VLC (también detecta errores)."""
        estado = self.mp.get_state()
        self.b_play.setText("Pausa" if estado == vlc.State.Playing else "Reproducir")
        if not self.activo:
            return
        if estado == vlc.State.Playing:
            if not self.sono:
                self.sono = True
                self.estado.setText(self.nombre)
            if self.inicio_pendiente:
                self.mp.set_time(self.inicio_pendiente)
                self.inicio_pendiente = 0
            self.mp.audio_set_volume(self.volumen.value())
            self.mp.audio_set_mute(self.silencio)
        elif estado == vlc.State.Error or (estado == vlc.State.Ended and not self.sono):
            return self._fallo()
        elif not self.sono and time.time() - self.inicio > 30:
            return self._fallo()
        elif estado == vlc.State.Ended:
            self.activo = False
            self.estado.setText(f"Ha terminado: {self.nombre}")
        total = self.mp.get_length()
        se_puede = total > 0 and bool(self.mp.is_seekable())
        self.barra.setEnabled(se_puede)
        if se_puede and not self.barra.isSliderDown():
            self.barra.setValue(int(self.mp.get_position() * 1000))
        if self.progreso_player and estado == vlc.State.Playing and total > 0:
            self.progreso_player(self.mp.get_time(), total)
        self.tiempo.setText(f"{reloj(self.mp.get_time())} / {reloj(total)}" if se_puede else "En directo")
