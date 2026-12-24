import base64, io, json, os, pathlib, sys, tempfile, time, ctypes
root = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "src"), str(root / "check")]
data = pathlib.Path(tempfile.mkdtemp()); os.environ["QB_DATA_DIR"] = str(data); os.environ["QB_DISABLE_AUTOSTART"] = "1"
json.dump({"ui_language": "tr", "theme": "light", "update_check": "off", "ocr_enabled": True}, open(data / "config.json", "w"))
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRect, Qt
from PySide6.QtGui import QCursor, QFontInfo, QImage, QPainter, QFont, QColor
from qbtranslator import application, i18n
t = time.perf_counter(); app = application.create_application(["x"])
from qbtranslator.ui.main_window import MainWindow
from qbtranslator.ui.first_run import FirstRunDialog
from qbtranslator.core.translator import TranslationOutcome
from qbtranslator.core import win32util
t1 = time.perf_counter(); w = MainWindow(); t2 = time.perf_counter(); w.show(); app.processEvents(); t3 = time.perf_counter()
print("window ms", round((t2 - t1) * 1000), "show ms", round((t3 - t2) * 1000), "platform", app.platformName(), "font", QFontInfo(app.font()).family(), sys.getwindowsversion())
print("hotkey ok", w.settings.hotkey_ok, w.settings.ocr_hotkey_ok, "tray", w._tray_ready)
def pump(ms=500):
    end = time.time() + ms / 1000
    while time.time() < end: app.processEvents(); time.sleep(.01)
def send(name, area=None):
    pump(); shot = app.primaryScreen().grabWindow(0)
    if area is not None: shot = shot.copy(area.adjusted(-14, -40, 14, 18))
    raw = QByteArray(); b = QBuffer(raw); b.open(QIODevice.WriteOnly); shot.toImage().save(b, "JPG", 72)
    text = base64.b64encode(bytes(raw)).decode(); print(f"@@BEGIN {name}")
    for i in range(0, len(text), 4000): print("@@" + text[i:i + 4000])
    print(f"@@END {name}", flush=True)
for s, d in (("lateral movement", "yatay hareket"), ("handshake", "el sıkışma"), ("Please restart the service.", "Lütfen hizmeti yeniden başlatın.")): w.store.add_history(s, d, "en", "tr", "google")
w._refresh_history(); w.move(120, 60); w.activateWindow()
p = w.translate_page; p.input.setPlainText("Security is a process, not a product. Good defaults protect the people who never open the settings.")
p.show_outcome(p.input.toPlainText(), TranslationOutcome("Güvenlik bir ürün değil, süreçtir. İyi varsayılanlar, ayarları hiç açmayan kişileri korur.", "en", "tr", "google"), .21)
print("screen", app.primaryScreen().geometry(), app.primaryScreen().devicePixelRatio())
send("main_light", w.geometry())
w.start_translation = lambda r: None
QCursor.setPos(300, 250); c = w.popups; c.translate("lateral movement"); c.popup.show_result(TranslationOutcome("yatay hareket", "en", "tr", "google")); send("popup", c.popup.geometry())
c.popup.target_button.click(); send("picker", c.popup.geometry().adjusted(0, 0, 60, 260))
for x in app.topLevelWidgets():
    if x.objectName() == "Picker": x.close()
c.popup.close()
w._change_settings({"theme": "dark"}); w.show_page("settings"); w.settings_page.show_section("translation"); send("settings_dark", w.geometry())
w.show_page("history"); w.history_page.list.select(0); send("history_dark", w.geometry()); w.show_page("translate")
d = FirstRunDialog(w, w.config); d.show(); send("first_run", d.geometry()); d.close()
c.select_region(); pump(400); o = c.selector.overlays[0]
from PySide6.QtTest import QTest
QTest.mousePress(o, Qt.LeftButton, pos=o.rect().center()); QTest.mouseMove(o, o.rect().center() / 1.5); send("overlay"); c.selector.cancel()
# OCR suresi: ayni alan, eski ve yeni yol
import old_ocr
from qbtranslator.ui.screen_capture import recognize_image
from PySide6.QtWidgets import QLabel
l = QLabel("HELLO WORLD 2026"); l.setStyleSheet("background:white;color:black;font-size:44px;padding:30px"); l.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint); l.move(100, 100); l.show(); w.hide(); pump()
g = l.geometry()
def timed(f):
    a = time.perf_counter(); r = f(); return round(time.perf_counter() - a, 2), r
shot = lambda: app.primaryScreen().grabWindow(0).copy(g).toImage()
for i in range(3): print("text   old", timed(lambda: old_ocr.recognize_region(g.x(), g.y(), g.width(), g.height(), "en")), "new", timed(lambda: recognize_image(shot(), "en")))
l.setText(" "); l.setFixedSize(g.size()); pump()
for i in range(2): print("no text old", timed(lambda: old_ocr.recognize_region(g.x(), g.y(), g.width(), g.height(), "en")), "new", timed(lambda: recognize_image(shot(), "en")))
a = time.perf_counter(); w.quit_app(); print("quit ms", round((time.perf_counter() - a) * 1000))
