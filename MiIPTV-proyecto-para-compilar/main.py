"""Punto de entrada de Mi IPTV."""
import os
import sys
import traceback

from PyQt6.QtWidgets import QApplication, QMessageBox


def error_global(tipo, valor, traza):
    """Cualquier error no previsto se muestra en un aviso y la app sigue abierta."""
    detalle = "".join(traceback.format_exception(tipo, valor, traza))
    QMessageBox.warning(None, "Se produjo un error", detalle[-1500:])


def main():
    app = QApplication(sys.argv)
    sys.excepthook = error_global
    try:
        from app.ventana import Ventana  # aquí se carga VLC
    except (ImportError, OSError) as e:
        QMessageBox.critical(None, "No se puede abrir",
                             "Instala VLC de 64 bits desde videolan.org y vuelve a abrir.\n\n" + str(e))
        return
    ventana = Ventana()
    ventana.show()
    ventana.iniciar()
    codigo = app.exec()
    os._exit(codigo)  # cierra también las descargas que sigan en marcha


if __name__ == "__main__":
    main()
