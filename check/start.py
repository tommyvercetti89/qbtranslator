import os, sys, tempfile, time, json, cProfile, pstats
src, prof = sys.argv[1], len(sys.argv) > 2
sys.path.insert(0, src); d = tempfile.mkdtemp(); os.environ["QB_DATA_DIR"] = d; os.environ["QB_DISABLE_AUTOSTART"] = "1"
json.dump({"ui_language": "tr", "update_check": "off", "autostart": False}, open(os.path.join(d, "config.json"), "w"))
t = time.perf_counter()
from qbtranslator import application
t1 = time.perf_counter(); app = application.create_application(["x"]); t2 = time.perf_counter()
from qbtranslator.ui.main_window import MainWindow
p = cProfile.Profile()
if prof: p.enable()
w = MainWindow()
p.disable(); t3 = time.perf_counter(); w.show(); app.processEvents(); t4 = time.perf_counter()
print(src[-14:], "import", round((t1 - t) * 1000), "app", round((t2 - t1) * 1000), "window", round((t3 - t2) * 1000), "show", round((t4 - t3) * 1000), "total", round((t4 - t) * 1000), flush=True)
if prof: pstats.Stats(p).sort_stats("tottime").print_stats(9)
import ctypes
from ctypes import wintypes
class C(ctypes.Structure): _fields_ = [("cb", wintypes.DWORD), ("f", wintypes.DWORD)] + [(n, ctypes.c_size_t) for n in "a b c d e g h i priv".split()]
c = C(); c.cb = ctypes.sizeof(c); k = ctypes.WinDLL("kernel32"); k.GetCurrentProcess.restype = wintypes.HANDLE
ctypes.WinDLL("psapi").GetProcessMemoryInfo(wintypes.HANDLE(k.GetCurrentProcess()), ctypes.byref(c), c.cb); print("   private MB", round(c.priv / 1e6, 1), "working set MB", round(c.b / 1e6, 1))
(getattr(w, "quit_app", None) or w._quit_app)()
