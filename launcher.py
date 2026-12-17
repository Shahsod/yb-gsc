"""
ShahZodik Launcher - универсальный инструмент для работы с Яндекс.Вебмастер, Google Search Console и Bing Webmaster
Интерфейс: тёмный дашборд, вкладки сервисов по центру, подвкладки (основная / вспомогательная / данные),
темы (тёмная/светлая/системная), адаптивные карточки, управление скриптами: Пауза / Продолжить / Стоп.
Логика самих скриптов, браузеров и редактора данных не изменена.
"""

import customtkinter as ctk
import subprocess
import threading
import os
import sys
import json
import re
import socket
import signal
import ctypes
from tkinter import messagebox, filedialog
from datetime import datetime

# =============================================================================
# КОНСТАНТЫ И НАСТРОЙКИ (без изменений)
# =============================================================================

VERSION = "0.5.0"

ARRAYS_FOLDER = "Массивы"
SCRIPTS_FOLDER = "Скрипты"
ARRAY_FILES = ["data.js", "arr.js"]

CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
# Флаги, чтобы Chrome не замораживал вкладки в фоне и при сворачивании (иначе скрипты зависают)
BROWSER_FLAGS = " --disable-background-timer-throttling --disable-renderer-backgrounding --disable-backgrounding-occluded-windows"

from app_config import YANDEX_PORT, GOOGLE_PORT   # порты браузеров для скриптов

YANDEX_BROWSER_CMD = f'"{CHROME_PATH}" --remote-debugging-port={YANDEX_PORT} --user-data-dir="C:\\chrome-debug-yandex" --disable-features=OutOfBlinkCors{BROWSER_FLAGS}'
GOOGLE_BROWSER_CMD = f'"{CHROME_PATH}" --remote-debugging-port={GOOGLE_PORT} --user-data-dir="C:\\chrome-debug-google" --disable-features=OutOfBlinkCors{BROWSER_FLAGS}'

SCRIPT_CONFIGS = {
    "yandex_verify.js": {"display_name": "Подтверждение прав (Яндекс)", "color": "#FAEBD7", "order": 1, "type": "yandex"},
    "addRegions.js": {"display_name": "Добавление Региона (Яндекс)", "color": "#FAEBD7", "order": 2, "type": "yandex"},
    "metrika_bind.js": {"display_name": "Привязать поддомены к Метрике (Яндекс)", "color": "#FAEBD7", "order": 3, "type": "yandex"},
    "addMetrics.js": {"display_name": "Включить Обход по Счетчикам (Яндекс)", "color": "#FAEBD7", "order": 4, "type": "yandex"},
    "sitemap.py": {"display_name": "Добавить Sitemap (Яндекс)", "color": "#FAEBD7", "order": 5, "type": "yandex"},
    "gsc_add_sites.js": {"display_name": "Добавить поддомены в Google Search Console", "color": "#CD5C5C", "order": 6, "type": "google"},
    "gsc_verify.js": {"display_name": "Подтвердить права в Google Search Console", "color": "#CD5C5C", "order": 7, "type": "google"},
    "gsc_add_sitemap.js": {"display_name": "Добавить Sitemap в Google Search Console", "color": "#CD5C5C", "order": 8, "type": "google"},
    "bing_add_sites_api.js": {"display_name": "Добавить в Bing Webmaster", "color": "#0078D4", "order": 9, "type": "bing"},
    "bing_sitemap.js": {"display_name": "Bing Webmaster: Добавить Sitemap", "color": "#0078D4", "order": 10, "type": "bing"},
    "reindex.js": {"display_name": "Переобход Страниц (Яндекс)", "color": "#FAEBD7", "order": 11, "type": "yandex"},
    "recrawl.js": {"display_name": "Перезапрос Sitemap (Яндекс)", "color": "#FAEBD7", "order": 12, "type": "yandex"},
    "Regi.js": {"display_name": "Проверка Региона (Яндекс)", "color": "#FAEBD7", "order": 13, "type": "yandex"},
    "metriks.js": {"display_name": "Проверка Обход счетчиков (Яндекс)", "color": "#FAEBD7", "order": 14, "type": "yandex"},
    "recomen.js": {"display_name": "Проверка Рекомендации (Яндекс)", "color": "#FAEBD7", "order": 15, "type": "yandex"},
    "errors.js": {"display_name": "Проверка Ошибки (Яндекс)", "color": "#FAEBD7", "order": 16, "type": "yandex"},
    "yandex_sites_to_delete.js": {"display_name": "Удалить поддомены из Яндекс", "color": "#FAEBD7", "order": 17, "type": "yandex"},
    "gsc_delete_sites.js": {"display_name": "Удалить поддомены из Google Search Console", "color": "#CD5C5C", "order": 18, "type": "google"},
    "gsc_delete_unverified.js": {"display_name": "Удалить НЕПОДТВЕРЖДЕННЫЕ поддомены из Google Search Console", "color": "#CD5C5C", "order": 19, "type": "google"},
}

# =============================================================================
# ДИЗАЙН: палитра (светлая, тёмная) — тема переключается автоматически
# =============================================================================

from ui_theme import (BG, SURFACE, SURFACE_2, BORDER, TEXT, MUTED, OK, WARN, ERR, ON_ACCENT, MONO,
                      SERVICES, ACCENTS, HOVER_BG, font, darken, accent_text)
from data_panels import DataStore, PANELS

MIN_CARD_W = 330     # минимальная ширина карточки (без учёта масштаба экрана)

# Основная работа (остальные скрипты сервиса — вспомогательные, нужны по необходимости)
MAIN_SCRIPTS = {
    # Яндекс
    "yandex_verify.js", "addRegions.js", "metrika_bind.js", "addMetrics.js", "sitemap.py",
    # Google
    "gsc_add_sites.js", "gsc_verify.js", "gsc_add_sitemap.js",
}
SPLIT_SERVICES = ("yandex", "google")     # сервисы с делением «основная / вспомогательная»

# Подвкладки внутри каждого сервиса
SUBTABS = {
    "yandex": [("main", "Основная работа"), ("aux", "Вспомогательная работа"), ("data", "Данные")],
    "google": [("main", "Основная работа"), ("aux", "Вспомогательная работа"), ("data", "Данные")],
    "bing": [("main", "Скрипты"), ("data", "Данные")],
    "other": [],
}

THEME_LABELS = {"dark": "Тёмная", "light": "Светлая", "system": "Системная"}
THEME_BY_LABEL = {v: k for k, v in THEME_LABELS.items()}


def clean_title(name):
    """Убирает из названия приписку сервиса в скобках: «... (Яндекс)» — вкладки и так разделены по сервисам"""
    return re.sub(r"\s*\((?:Яндекс|Google|Bing)\)\s*$", "", name).strip()


# =============================================================================
# НАСТРОЙКИ ПРИЛОЖЕНИЯ (тема и флаг приветствия) — хранятся в профиле пользователя,
# а не в папке программы: не мешают файлам и переживают переустановку/обновление
# =============================================================================

def settings_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, "ShahZodikLauncher")
    try:
        os.makedirs(folder, exist_ok=True)
    except Exception:
        return "settings.json"
    return os.path.join(folder, "settings.json")


def load_settings():
    try:
        with open(settings_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_settings(data):
    try:
        with open(settings_path(), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# =============================================================================
# УПРАВЛЕНИЕ ПРОЦЕССАМИ: пауза / продолжение / остановка
# =============================================================================

IS_WIN = sys.platform == "win32"
CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200

if IS_WIN:
    POPEN_FLAGS = {"creationflags": CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP}
else:
    POPEN_FLAGS = {"start_new_session": True}


def resource_path(name):
    """Путь к файлу ресурса: рядом с программой или внутри собранного .exe"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(base, name)
    return path if os.path.exists(path) else name


def set_app_id():
    """Своя группа на панели задач Windows (иначе подставляется иконка Python)"""
    if IS_WIN:
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ShahZodik.Launcher")
        except Exception:
            pass


def apply_icon(window):
    path = resource_path("icon.ico")
    if not os.path.exists(path):
        return

    def _set():
        try:
            window.iconbitmap(path)
        except Exception:
            pass
    _set()
    try:
        window.after(300, _set)
    except Exception:
        pass


def keep_awake(on):
    """Пока работают скрипты — не даём Windows уйти в сон"""
    if not IS_WIN:
        return
    try:
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0))
    except Exception:
        pass


def set_process_suspended(pid, suspend):
    """Замораживает / размораживает процесс. Состояние скрипта сохраняется полностью."""
    try:
        if IS_WIN:
            k32 = ctypes.windll.kernel32
            ntdll = ctypes.windll.ntdll
            k32.OpenProcess.restype = ctypes.c_void_p
            k32.CloseHandle.argtypes = [ctypes.c_void_p]
            ntdll.NtSuspendProcess.argtypes = [ctypes.c_void_p]
            ntdll.NtResumeProcess.argtypes = [ctypes.c_void_p]
            handle = k32.OpenProcess(0x0800, False, pid)   # PROCESS_SUSPEND_RESUME
            if not handle:
                return False
            try:
                (ntdll.NtSuspendProcess if suspend else ntdll.NtResumeProcess)(handle)
            finally:
                k32.CloseHandle(handle)
        else:
            os.killpg(os.getpgid(pid), signal.SIGSTOP if suspend else signal.SIGCONT)
        return True
    except Exception:
        return False


def kill_process_tree(pid):
    """Останавливает процесс вместе со всеми дочерними"""
    try:
        if IS_WIN:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                           capture_output=True, creationflags=CREATE_NO_WINDOW)
        else:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
    except Exception:
        pass


def port_is_open(port):
    try:
        with socket.create_connection(("localhost", port), timeout=1):
            return True
    except Exception:
        return False


class ScriptRun:
    """Один запуск JS-скрипта: хранит процесс и умеет ставить на паузу, продолжать и останавливать."""

    def __init__(self, script, window, app):
        self.script = script
        self.window = window
        self.app = app
        self.process = None
        self.state = "starting"          # starting | running | paused | finished
        self.stop_requested = False
        self.stop_reason = None
        self.browser_port = {"yandex": YANDEX_PORT, "google": GOOGLE_PORT}.get(script.get("type"))

    def is_active(self):
        return self.state in ("starting", "running", "paused")

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    # ---- управление ----

    def pause(self):
        if self.state != "running" or not self.process:
            return
        if set_process_suspended(self.process.pid, True):
            self.state = "paused"
            self.window.append_text(
                f"\n--- ПАУЗА ({datetime.now().strftime('%H:%M:%S')}) --- скрипт заморожен на текущем месте.\n"
                f"    (очень долгая пауза может оборвать запросы к сайтам по таймауту)\n")
            self.window.set_state("● на паузе", WARN)
            self.window.set_controls("paused")
            self.app.refresh_run_status()

    def resume(self):
        if self.state != "paused" or not self.process:
            return
        if set_process_suspended(self.process.pid, False):
            self.state = "running"
            self.window.append_text(f"--- ПРОДОЛЖЕНИЕ ({datetime.now().strftime('%H:%M:%S')}) ---\n\n")
            self.window.set_state("● выполняется", WARN)
            self.window.set_controls("running")
            self.app.refresh_run_status()

    def stop(self, reason=None):
        if not self.is_active():
            return
        self.stop_reason = reason
        self.stop_requested = True
        if self.process and self.process.poll() is None:
            kill_process_tree(self.process.pid)

    # ---- выполнение ----

    def _watch_browser(self):
        """Если браузер, к которому подключён скрипт, закрыли — останавливаем скрипт"""
        misses = 0
        while self.is_active() and self.process and self.process.poll() is None:
            threading.Event().wait(3)
            if self.state != "running":
                misses = 0
                continue
            if port_is_open(self.browser_port):
                misses = 0
            else:
                misses += 1
                if misses >= 2:
                    self.window.append_text("\nБраузер закрыт — скрипт остановлен автоматически.\n")
                    self.stop("браузер закрыт")
                    return

    def _run(self):
        w = self.window
        script = self.script
        try:
            w.append_text(f"ЗАПУСК СКРИПТА: {script.get('title', script['display_name'])}\n")
            if self.app.dev_mode:
                w.append_text(f"Файл: {script['file']}\n")
                w.append_text(f"Расположение: {script['full_path']}\n")
                w.append_text(f"Описание: {script['description']}\n")
            w.append_text(f"Время: {datetime.now().strftime('%H:%M:%S')}\n")
            w.append_text("=" * 70 + "\n\n")

            # Проверка наличия Node.js
            try:
                subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=2, **POPEN_FLAGS)
            except Exception:
                w.append_text("Node.js не найден!\n")
                w.append_text("Скачайте с https://nodejs.org/\n")
                w.set_state("● ошибка", ERR)
                return

            if self.stop_requested:
                w.append_text("Запуск отменён.\n")
                w.set_state("● остановлен", WARN)
                return

            browser_was_up = bool(self.browser_port) and port_is_open(self.browser_port)

            # Запуск скрипта (напрямую через node — так у нас есть управление процессом)
            self.process = subprocess.Popen(
                ["node", script["full_path"]],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                **POPEN_FLAGS
            )
            self.state = "running"
            w.set_state("● выполняется", WARN)
            w.set_controls("running")
            self.app.refresh_run_status()

            if browser_was_up:
                threading.Thread(target=self._watch_browser, daemon=True).start()

            # Ошибки читаем параллельно, чтобы не было зависаний
            err_lines = []

            def _read_err():
                try:
                    for line in iter(self.process.stderr.readline, ""):
                        err_lines.append(line)
                except Exception:
                    pass

            err_thread = threading.Thread(target=_read_err, daemon=True)
            err_thread.start()

            # Чтение вывода построчно
            for line in iter(self.process.stdout.readline, ""):
                if line:
                    w.append_text(line)

            self.process.wait()
            err_thread.join(timeout=2)

            stderr_output = "".join(err_lines)
            if stderr_output:
                w.append_text("\n" + "!" * 70 + "\n")
                w.append_text("ОШИБКИ:\n")
                w.append_text(stderr_output)

            w.append_text("\n" + "=" * 70 + "\n")
            if self.stop_requested:
                reason = f" ({self.stop_reason})" if self.stop_reason else ""
                w.append_text(f"СКРИПТ ОСТАНОВЛЕН{reason}\n")
                w.set_state("● остановлен", WARN)
            else:
                w.append_text("СКРИПТ ВЫПОЛНЕН\n")
                code = self.process.returncode
                if code:
                    w.append_text(f"Код завершения: {code}\n")
                    w.set_state(f"● завершён с ошибкой ({code})", ERR)
                else:
                    w.set_state("● выполнено", OK)

        except Exception as e:
            w.append_text(f"ОШИБКА: {str(e)}\n")
            w.set_state("● ошибка", ERR)
        finally:
            self.state = "finished"
            w.set_controls("done")
            self.app.on_run_finished(self)


# =============================================================================
# КЛАСС: Окно вывода скрипта
# =============================================================================

class OutputWindow(ctk.CTkToplevel):
    """Окно вывода выполняемого скрипта: пауза, стоп, копирование, сохранение, очистка."""

    def __init__(self, parent, script_name, script_type="other"):
        super().__init__(parent)
        self.run = None
        accent = ACCENTS.get(script_type, ACCENTS["other"])

        self.title(script_name)
        self.geometry("880x560")
        self.minsize(600, 380)
        self.configure(fg_color=BG)
        self.protocol("WM_DELETE_WINDOW", self.close_window)
        apply_icon(self)

        # Окно самостоятельное (своя кнопка на панели задач) и регистрируется в главном окне:
        # так оно сворачивается и возвращается вместе с программой и не пропадает
        self.parent_app = parent
        try:
            parent.output_windows.append(self)
        except Exception:
            pass
        self.bind("<Destroy>", self._on_destroyed, add="+")

        # Шапка: название слева, статус и управление справа
        header = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=0, height=56)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkFrame(header, width=5, height=1, fg_color=accent, corner_radius=0).pack(side="left", fill="y")

        controls = ctk.CTkFrame(header, fg_color="transparent")
        controls.pack(side="right", padx=12)

        self.stop_btn = ctk.CTkButton(
            controls, text="■  Стоп", width=96, height=32, font=font(12, "bold"),
            fg_color=("#DC2626", "#EF4444"), hover_color=("#B91C1C", "#DC2626"),
            text_color="white", corner_radius=8, command=self.on_stop, state="disabled")
        self.stop_btn.pack(side="right", padx=(8, 0))

        self.pause_btn = ctk.CTkButton(
            controls, text="⏸  Пауза", width=130, height=32, font=font(12, "bold"),
            fg_color=accent, hover_color=darken(accent, 0.15),
            text_color=ON_ACCENT, corner_radius=8, command=self.on_pause_toggle, state="disabled")
        self.pause_btn.pack(side="right")

        self.state_label = ctk.CTkLabel(header, text="● запуск", font=font(12), text_color=WARN)
        self.state_label.pack(side="right", padx=8)

        ctk.CTkLabel(header, text=script_name, font=font(14, "bold"), text_color=TEXT,
                     anchor="w").pack(side="left", padx=14, fill="x", expand=True)

        # Панель инструментов
        panel = ctk.CTkFrame(self, fg_color="transparent")
        panel.pack(fill="x", padx=14, pady=(10, 6))
        for text, command in [("Копировать всё", self.copy_all), ("Сохранить", self.save_output),
                              ("Очистить", self.clear_output), ("Закрыть", self.close_window)]:
            ctk.CTkButton(panel, text=text, command=command, height=30, width=108, font=font(12),
                          fg_color=SURFACE_2, hover_color=BORDER, text_color=TEXT,
                          border_width=1, border_color=BORDER, corner_radius=8).pack(side="left", padx=(0, 8))

        # Поле вывода
        self.output_text = ctk.CTkTextbox(
            self, font=font(12, family=MONO), fg_color=SURFACE, text_color=TEXT,
            border_width=1, border_color=BORDER, corner_radius=10, wrap="word")
        self.output_text.pack(fill="both", expand=True, padx=14, pady=(0, 6))
        self._inner = self.output_text._textbox
        self._inner.bind("<Control-a>", self.select_all)
        self._inner.bind("<Button-3>", self.show_context_menu)

        self.copy_label = ctk.CTkLabel(self, text="Копирование: Ctrl+C или правая кнопка мыши",
                                       font=font(11), text_color=MUTED)
        self.copy_label.pack(pady=(0, 8))

        self.after(100, self.lift)

    def _on_destroyed(self, event):
        if event.widget is self:
            try:
                self.parent_app.output_windows.remove(self)
            except Exception:
                pass

    # ---- управление скриптом ----

    def on_pause_toggle(self):
        if not self.run:
            return
        if self.run.state == "running":
            self.run.pause()
        elif self.run.state == "paused":
            self.run.resume()

    def on_stop(self):
        if self.run and self.run.is_active():
            self.run.stop("остановлен пользователем")

    def set_controls(self, state):
        """state: running | paused | done (потокобезопасно)"""
        def _do():
            try:
                if state == "running":
                    self.pause_btn.configure(state="normal", text="⏸  Пауза")
                    self.stop_btn.configure(state="normal")
                elif state == "paused":
                    self.pause_btn.configure(state="normal", text="▶  Продолжить")
                    self.stop_btn.configure(state="normal")
                else:
                    self.pause_btn.configure(state="disabled", text="⏸  Пауза")
                    self.stop_btn.configure(state="disabled")
            except Exception:
                pass
        try:
            self.after(0, _do)
        except Exception:
            pass

    def close_window(self):
        """Закрытие окна: если скрипт ещё работает — останавливаем его (с подтверждением)"""
        if self.run and self.run.is_active():
            if not messagebox.askyesno(
                    "Скрипт выполняется",
                    "Скрипт ещё выполняется.\n\nОстановить его и закрыть окно?", parent=self):
                return
            self.run.stop("окно закрыто")
        self.destroy()

    # ---- работа с текстом ----

    def select_all(self, event=None):
        self._inner.tag_add("sel", "1.0", "end")
        return "break"

    def show_context_menu(self, event):
        import tkinter as tk
        try:
            menu = tk.Menu(self, tearoff=0)
            has_sel = bool(self._inner.tag_ranges("sel"))
            menu.add_command(label="Копировать", state="normal" if has_sel else "disabled",
                             command=lambda: self._inner.event_generate("<<Copy>>"))
            menu.add_command(label="Выделить всё", command=self.select_all)
            menu.tk_popup(event.x_root, event.y_root)
        except Exception:
            pass

    def append_text(self, text):
        """Потокобезопасное добавление текста"""
        def _do():
            try:
                self.output_text.insert("end", text)
                self.output_text.see("end")
            except Exception:
                pass
        try:
            self.after(0, _do)
        except Exception:
            pass

    def set_state(self, text, color):
        try:
            self.after(0, lambda: self.state_label.configure(text=text, text_color=color))
        except Exception:
            pass

    def clear_output(self):
        self.output_text.delete("1.0", "end")

    def copy_all(self):
        try:
            self.clipboard_clear()
            self.clipboard_append(self.output_text.get("1.0", "end"))
            self.copy_label.configure(text="Скопировано", text_color=OK)
            self.after(2000, lambda: self.copy_label.configure(
                text="Копирование: Ctrl+C или правая кнопка мыши", text_color=MUTED))
        except Exception:
            pass

    def save_output(self):
        try:
            filepath = filedialog.asksaveasfilename(
                defaultextension=".txt",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")])
            if filepath:
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(self.output_text.get("1.0", "end"))
                messagebox.showinfo("Сохранено", f"Файл сохранен:\n{filepath}")
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось сохранить: {e}")


# =============================================================================
# КЛАСС: Главное окно приложения
# =============================================================================

class ScriptLauncher(ctk.CTk):
    """Главное окно: вкладки сервисов по центру, подвкладки, карточки скриптов, данные, темы."""

    _darken_color = staticmethod(darken)

    def __init__(self):
        set_app_id()
        super().__init__()
        apply_icon(self)

        self.title("ShahZodik Launcher")

        # ---- Состояние (до любых привязок событий) ----
        self.settings = load_settings()
        self.scripts_data = []
        self.card_widgets = []
        self.tab_buttons = {}
        self.sub_buttons = {}
        self.data_panels = {}
        self.data_store = None
        self.current_tab = "yandex"
        self.current_sub = "main"
        self.columns = 0
        self.runs = []
        self.output_windows = []
        self._resize_job = None
        self._compact = False
        self.dev_mode = False

        theme = self.settings.get("theme", "dark")
        if theme not in THEME_LABELS:
            theme = "dark"
        self.theme = theme
        ctk.set_appearance_mode(theme)
        ctk.set_default_color_theme("blue")
        self.configure(fg_color=BG)

        self._setup_geometry()

        # ---- Обработчики событий ----
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.bind("<Unmap>", self.on_minimize)
        self.bind("<Map>", self.on_restore)
        self.bind("<Configure>", self._on_window_resize)

        self._build_ui()
        self.full_refresh_all()

        self._update_time()
        if not self.settings.get("welcome_shown"):
            self.after(800, self._show_welcome)

    # -------------------------------------------------------------------------
    # Геометрия и адаптивность
    # -------------------------------------------------------------------------

    def _scale(self):
        try:
            return float(self._get_window_scaling())
        except Exception:
            return 1.0

    def _logical_width(self):
        """Ширина окна в логических пикселях (с учётом масштаба Windows)"""
        return max(1, self.winfo_width()) / self._scale()

    def _setup_geometry(self):
        scale = self._scale()
        sw = self.winfo_screenwidth() / scale
        sh = self.winfo_screenheight() / scale
        width = int(max(min(1100, sw * 0.8), 760))
        height = int(max(min(780, sh * 0.85), 560))
        x, y = int((sw - width) // 2), int((sh - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.minsize(760, 560)

    def _on_window_resize(self, event):
        if event.widget != self:
            return
        if self._resize_job:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(120, self._on_resize_done)

    def _on_resize_done(self):
        self._resize_job = None
        self._apply_header_mode()
        if self.current_sub != "data" and self._calc_columns() != self.columns and self.scripts_data:
            self._render_page()

    def _calc_columns(self):
        avail = self._logical_width() - 60
        return max(1, min(4, int(avail // (MIN_CARD_W + 12))))

    def _apply_header_mode(self):
        """На узком окне прячем второстепенное в шапке"""
        compact = self._logical_width() < 900
        if compact == self._compact:
            return
        self._compact = compact
        if compact:
            self.subtitle_label.pack_forget()
            self.version_badge.pack_forget()
        else:
            self.subtitle_label.pack(side="left", padx=(6, 0))
            self.version_badge.pack(side="left", padx=(12, 0))

    # -------------------------------------------------------------------------
    # Построение интерфейса
    # -------------------------------------------------------------------------

    def _build_ui(self):
        self._create_header()
        self._create_tabs()
        self._create_status_bar()   # раньше тела, чтобы держаться внизу
        self._create_body()

    def _create_header(self):
        header = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=0, height=64)
        header.pack(fill="x")
        header.pack_propagate(False)

        left = ctk.CTkFrame(header, fg_color="transparent")
        left.pack(side="left", padx=20)
        ctk.CTkLabel(left, text="ShahZodik", font=font(20, "bold"), text_color=TEXT).pack(side="left")
        self.subtitle_label = ctk.CTkLabel(left, text="Launcher", font=font(20), text_color=MUTED)
        self.subtitle_label.pack(side="left", padx=(6, 0))
        self.version_badge = ctk.CTkLabel(left, text=f"v{VERSION}", font=font(11), text_color=MUTED,
                                          fg_color=SURFACE_2, corner_radius=6, padx=8, pady=2)
        self.version_badge.pack(side="left", padx=(12, 0))

        right = ctk.CTkFrame(header, fg_color="transparent")
        right.pack(side="right", padx=16)

        self.theme_switch = ctk.CTkSegmentedButton(
            right, values=list(THEME_BY_LABEL.keys()), command=self.change_theme, font=font(12),
            height=30, fg_color=SURFACE_2, unselected_color=SURFACE_2,
            selected_color=("#C9CED8", "#323847"), selected_hover_color=("#C9CED8", "#323847"),
            unselected_hover_color=BORDER, text_color=TEXT)
        self.theme_switch.set(THEME_LABELS[self.theme])
        self.theme_switch.pack(side="left", padx=(0, 12))

        self.refresh_btn = ctk.CTkButton(
            right, text="↻  Обновить", width=110, height=34, font=font(13, "bold"),
            fg_color=SURFACE_2, hover_color=BORDER, text_color=TEXT,
            border_width=1, border_color=BORDER, corner_radius=8, command=self.full_refresh_all)
        self.refresh_btn.pack(side="left")

        ctk.CTkFrame(self, height=1, fg_color=BORDER, corner_radius=0).pack(fill="x")

    def _create_tabs(self):
        # Главные вкладки — всегда по центру
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(14, 0))
        self.tabs_inner = ctk.CTkFrame(bar, fg_color="transparent")
        self.tabs_inner.pack()
        for key, title, accent in SERVICES:
            self.tab_buttons[key] = ctk.CTkButton(
                self.tabs_inner, text=title, height=38, width=130, corner_radius=8, font=font(14, "bold"),
                fg_color="transparent", hover_color=SURFACE_2, text_color=MUTED,
                command=lambda k=key: self.select_tab(k))
            self._hover_text(self.tab_buttons[key], accent, lambda k=key: k != self.current_tab)
        self._layout_tab_buttons()

        # Подвкладки сервиса (тоже по центру)
        self.subbar = ctk.CTkFrame(self, fg_color="transparent")
        self.subbar.pack(fill="x", pady=(10, 0))
        self.subbar_inner = ctk.CTkFrame(self.subbar, fg_color="transparent")
        self.subbar_inner.pack()

    @staticmethod
    def _hover_text(btn, accent, is_inactive):
        """У неактивной вкладки при наведении шрифт становится цветом сервиса"""
        text_hover = accent_text(accent)
        btn.bind("<Enter>", lambda e, b=btn: b.configure(text_color=text_hover) if is_inactive() else None, add="+")
        btn.bind("<Leave>", lambda e, b=btn: b.configure(text_color=MUTED) if is_inactive() else None, add="+")

    def _layout_tab_buttons(self):
        for btn in self.tab_buttons.values():
            btn.pack_forget()
        for key, _, _ in SERVICES:
            if key == "other" and not any(s["type"] == "other" for s in self.scripts_data):
                continue
            self.tab_buttons[key].pack(side="left", padx=4)

    def _create_body(self):
        self.body_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.body_frame.pack(fill="both", expand=True, padx=14, pady=(10, 8))

        self.toolbar = ctk.CTkFrame(self.body_frame, fg_color=SURFACE, corner_radius=10,
                                    border_width=1, border_color=BORDER)

        self.content = ctk.CTkFrame(self.body_frame, fg_color="transparent")
        self.content.pack(fill="both", expand=True)

        self.cards_frame = ctk.CTkScrollableFrame(self.content, fg_color="transparent", corner_radius=0)

    def _create_status_bar(self):
        bar = ctk.CTkFrame(self, height=34, corner_radius=0, fg_color=SURFACE)
        bar.pack(fill="x", side="bottom")
        bar.pack_propagate(False)
        ctk.CTkFrame(self, height=1, fg_color=BORDER, corner_radius=0).pack(fill="x", side="bottom")

        self.status_label = ctk.CTkLabel(bar, text="● Система готова", font=font(12), text_color=OK)
        self.status_label.pack(side="left", padx=18)
        self.status_label.bind("<Button-1>", self.show_script_windows)

        # Маленькая кнопка в правом нижнем углу: техническая информация для разработчиков
        self.dev_btn = ctk.CTkButton(
            bar, text="Разработчикам", width=104, height=22, font=font(11),
            fg_color="transparent", hover_color=SURFACE_2, text_color=MUTED,
            border_width=1, border_color=BORDER, corner_radius=6, command=self.toggle_dev)
        self.dev_btn.pack(side="right", padx=(0, 14))

        self.time_label = ctk.CTkLabel(bar, text=datetime.now().strftime("%H:%M:%S"),
                                       font=font(11), text_color=MUTED)
        self.time_label.pack(side="right", padx=14)

        # Статистика скриптов показывается только в режиме разработчика
        self.stats_label = ctk.CTkLabel(bar, text="", font=font(11), text_color=MUTED)

    def set_status(self, text, color=None):
        self.status_label.configure(text=f"● {text}", text_color=color or OK)

    # -------------------------------------------------------------------------
    # Вкладки, подвкладки, страница
    # -------------------------------------------------------------------------

    def select_tab(self, key):
        if key != self.current_tab:
            self.current_tab = key
            subs = SUBTABS.get(key, [])
            self.current_sub = subs[0][0] if subs else "main"
        self._render_page()

    def select_sub(self, key):
        self.current_sub = key
        self._render_page()

    def _tab_count(self, key):
        return sum(1 for s in self.scripts_data if s["type"] == key)

    def _sub_count(self, sub_key):
        return sum(1 for s in self.scripts_data
                   if s["type"] == self.current_tab and s["group"] == sub_key)

    def _update_tab_styles(self):
        for key, title, accent in SERVICES:
            btn = self.tab_buttons[key]
            active = key == self.current_tab
            btn.configure(
                text=f"{title}   {self._tab_count(key)}" if self.dev_mode else title,
                fg_color=SURFACE if active else "transparent",
                text_color=TEXT if active else MUTED,
                border_width=3 if active else 0,
                border_color=accent)

    def _render_subtabs(self):
        for w in self.subbar_inner.winfo_children():
            w.destroy()
        self.sub_buttons.clear()

        subs = SUBTABS.get(self.current_tab, [])
        self.subbar.pack_forget()
        if not subs:
            return
        self.subbar.pack(fill="x", pady=(10, 0), before=self.body_frame)

        accent = ACCENTS[self.current_tab]
        for key, label in subs:
            active = key == self.current_sub
            text = label
            if self.dev_mode and key != "data":
                text = f"{label}   {self._sub_count(key)}"
            btn = ctk.CTkButton(
                self.subbar_inner, text=text, height=32, width=0, corner_radius=16, font=font(12, "bold"),
                fg_color=accent if active else "transparent",
                hover_color=accent if active else SURFACE_2,
                text_color=ON_ACCENT if active else MUTED,
                border_width=0 if active else 1, border_color=BORDER,
                command=lambda k=key: self.select_sub(k))
            btn.pack(side="left", padx=4, ipadx=10)
            self.sub_buttons[key] = btn
            self._hover_text(btn, accent, lambda k=key: k != self.current_sub)

    def _render_page(self):
        self._update_tab_styles()
        self._render_subtabs()

        # Скрываем всё, затем показываем нужное
        self.toolbar.pack_forget()
        self.cards_frame.pack_forget()
        for panel in self.data_panels.values():
            panel.pack_forget()

        if self.current_sub == "data" and self.current_tab in PANELS:
            self._show_data_panel()
            return

        self.toolbar.pack(fill="x", padx=6, pady=(0, 6), before=self.content)
        self._render_toolbar()
        self.cards_frame.pack(fill="both", expand=True)
        self._render_cards()

    def _show_data_panel(self):
        key = self.current_tab
        if key not in self.data_panels:
            try:
                if self.data_store is None:
                    self.data_store = DataStore(SCRIPTS_FOLDER)
                self.data_panels[key] = PANELS[key](self.content, self.data_store, ACCENTS[key])
            except Exception as e:
                messagebox.showerror("Ошибка", f"Не удалось открыть данные:\n{e}")
                subs = SUBTABS.get(key, [])
                self.current_sub = subs[0][0] if subs else "main"
                self._render_page()
                return
        self.data_panels[key].pack(fill="both", expand=True)

    def _render_toolbar(self):
        for w in self.toolbar.winfo_children():
            w.destroy()
        key = self.current_tab
        accent = ACCENTS[key]

        ctk.CTkFrame(self.toolbar, width=5, height=1, fg_color=accent, corner_radius=2).pack(
            side="left", fill="y", padx=(10, 0), pady=10)

        if key == "yandex":
            title, hint = "Яндекс.Вебмастер", f"Откройте браузер, авторизуйтесь и не закрывайте окно (порт {YANDEX_PORT})"
            action = ("Открыть браузер", self.open_yandex_browser)
        elif key == "google":
            title, hint = "Google Search Console", f"Откройте браузер, авторизуйтесь и не закрывайте окно (порт {GOOGLE_PORT})"
            action = ("Открыть браузер", self.open_google_browser)
        elif key == "bing":
            title, hint = "Bing Webmaster", "Работает через API-ключ — задаётся на вкладке «Данные»"
            action = None
        else:
            title, hint = "Другие скрипты", "Скрипты, не привязанные к конкретному сервису"
            action = None

        if action:
            browser_btn = ctk.CTkButton(
                self.toolbar, text=action[0], width=150, height=32, font=font(12, "bold"),
                fg_color="transparent", hover_color=HOVER_BG, text_color=TEXT,
                border_width=2, border_color=accent, corner_radius=8, command=action[1])
            browser_btn.pack(side="right", padx=14)
            self._accent_hover(browser_btn, accent, rest_border=accent)

        info = ctk.CTkFrame(self.toolbar, fg_color="transparent")
        info.pack(side="left", padx=12, pady=10, fill="x", expand=True)
        ctk.CTkLabel(info, text=title, font=font(14, "bold"), text_color=TEXT, anchor="w").pack(anchor="w")
        hint_label = ctk.CTkLabel(info, text=hint, font=font(11), text_color=MUTED,
                                  anchor="w", justify="left")
        hint_label.pack(anchor="w", fill="x")
        info.bind("<Configure>", lambda e, lbl=hint_label: lbl.configure(
            wraplength=max(120, int(e.width / self._scale()) - 8)))

    # -------------------------------------------------------------------------
    # Карточки скриптов
    # -------------------------------------------------------------------------

    @staticmethod
    def _accent_hover(btn, accent, rest_border=BORDER):
        """При наведении текст и контур кнопки становятся цветом сервиса (читается в обеих темах)"""
        text_hover = accent_text(accent)

        def on_enter(e, b=btn):
            b.configure(text_color=text_hover, border_color=accent)

        def on_leave(e, b=btn):
            b.configure(text_color=TEXT, border_color=rest_border)
        btn.bind("<Enter>", on_enter, add="+")
        btn.bind("<Leave>", on_leave, add="+")

    def _render_cards(self):
        for w in self.card_widgets:
            w.destroy()
        self.card_widgets.clear()

        self.columns = self._calc_columns()

        # Полный сброс сетки (иначе остаются «пустые» колонки от прошлой раскладки)
        for c in range(6):
            if c < self.columns:
                self.cards_frame.grid_columnconfigure(c, weight=1, uniform="cards")
            else:
                self.cards_frame.grid_columnconfigure(c, weight=0, uniform="", minsize=0)

        scripts = [s for s in self.scripts_data
                   if s["type"] == self.current_tab and s["group"] == self.current_sub]

        if not scripts:
            if not self.scripts_data:
                text = f"Скрипты не найдены в папке '{SCRIPTS_FOLDER}/'\n\nДобавьте .js или .py файлы"
            else:
                text = "В этом разделе пока нет скриптов"
            lbl = ctk.CTkLabel(self.cards_frame, font=font(13), text_color=MUTED, text=text)
            lbl.grid(row=0, column=0, columnspan=self.columns, pady=60)
            self.card_widgets.append(lbl)
            return

        for i, script in enumerate(scripts):
            self._create_card(script, i)

    def _create_card(self, script, index):
        accent = ACCENTS.get(script["type"], ACCENTS["other"])
        card = ctk.CTkFrame(self.cards_frame, corner_radius=10, fg_color=SURFACE,
                            border_width=1, border_color=BORDER)
        card.grid(row=index // self.columns, column=index % self.columns, sticky="nsew", padx=6, pady=6)
        self.card_widgets.append(card)

        ctk.CTkFrame(card, width=3, height=1, fg_color=accent, corner_radius=2).pack(
            side="left", fill="y", padx=(10, 0), pady=12)

        content = ctk.CTkFrame(card, fg_color="transparent")
        content.pack(side="left", fill="both", expand=True, padx=12, pady=12)
        content.grid_columnconfigure(0, weight=1)

        wrap_labels = []

        # Название слева, кнопка запуска справа (подсвечивается цветом сервиса)
        title = ctk.CTkLabel(content, text=script["title"], font=font(13, "bold"),
                             text_color=TEXT, anchor="w", justify="left")
        title.grid(row=0, column=0, sticky="w")
        wrap_labels.append((title, 110))

        btn = ctk.CTkButton(
            content, text="▶  Запуск", width=92, height=30, font=font(12, "bold"),
            fg_color=SURFACE_2, hover_color=HOVER_BG, text_color=TEXT,
            border_width=2, border_color=BORDER, corner_radius=8,
            command=lambda s=script: self.run_script(s))
        btn.grid(row=0, column=1, sticky="e", padx=(12, 0))
        self._accent_hover(btn, accent)

        # Имя файла — только в режиме разработчика
        if self.dev_mode:
            kind = "PY" if script["extension"] == ".py" else "JS"
            meta = ctk.CTkFrame(content, fg_color="transparent")
            meta.grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
            ctk.CTkLabel(meta, text=kind, font=font(10, "bold"), text_color=MUTED, fg_color=SURFACE_2,
                         corner_radius=4, padx=6, pady=1).pack(side="left", anchor="n")
            file_label = ctk.CTkLabel(meta, text=script["file"], font=font(11), text_color=MUTED,
                                      anchor="w", justify="left")
            file_label.pack(side="left", padx=(8, 0))
            wrap_labels.append((file_label, 70))

        # Перенос текста подстраивается под фактическую ширину карточки
        state = {"w": 0}

        def on_card_configure(event, labels=wrap_labels, st=state):
            logical = int(event.width / self._scale())
            if abs(logical - st["w"]) < 6:
                return
            st["w"] = logical
            for lbl, extra in labels:
                try:
                    lbl.configure(wraplength=max(100, logical - 56 - extra))
                except Exception:
                    pass

        card.bind("<Configure>", on_card_configure)

    # -------------------------------------------------------------------------
    # Обработчики событий
    # -------------------------------------------------------------------------

    def open_yandex_browser(self):
        """Запускает браузер для Яндекс.Вебмастера"""
        try:
            subprocess.Popen(YANDEX_BROWSER_CMD, shell=True)
            self.set_status(f"Браузер для Яндекс запущен (порт {YANDEX_PORT})")
            messagebox.showinfo("Браузер", "Браузер для Яндекс запущен!\n\nАвторизуйтесь и не закрывайте окно.")
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось запустить браузер:\n{e}")

    def open_google_browser(self):
        """Запускает браузер для Google Search Console"""
        try:
            subprocess.Popen(GOOGLE_BROWSER_CMD, shell=True)
            self.set_status(f"Браузер для Google запущен (порт {GOOGLE_PORT})")
            messagebox.showinfo("Браузер", "Браузер для Google запущен!\n\nАвторизуйтесь и не закрывайте окно.")
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось запустить браузер:\n{e}")

    def change_theme(self, label):
        """Переключает тему: тёмная / светлая / системная (выбор сохраняется)"""
        self.theme = THEME_BY_LABEL.get(label, "dark")
        ctk.set_appearance_mode(self.theme)
        self.settings["theme"] = self.theme
        save_settings(self.settings)

    def toggle_dev(self):
        """Режим разработчика: имена файлов, счётчики во вкладках, статистика"""
        self.dev_mode = not self.dev_mode
        if self.dev_mode:
            self.dev_btn.configure(text_color=TEXT, border_color=("#2563EB", "#3B82F6"))
            self.stats_label.pack(side="right", padx=14)
        else:
            self.dev_btn.configure(text_color=MUTED, border_color=BORDER)
            self.stats_label.pack_forget()
        self._render_page()

    def on_minimize(self, event):
        """Программа свёрнута — окна скриптов сворачиваются вместе с ней (скрипты продолжают работать)"""
        if event.widget == self:
            try:
                if self.state() != "iconic":
                    return
            except Exception:
                return
            if hasattr(self, "status_label"):
                self.set_status("Программа свернута, скрипты работают в фоне", WARN)
            for w in list(self.output_windows):
                try:
                    w.iconify()
                except Exception:
                    pass

    def on_restore(self, event):
        """Программа развёрнута — возвращаем окна скриптов"""
        if event.widget == self:
            self.show_script_windows()
            if hasattr(self, "status_label"):
                self.refresh_run_status()

    def show_script_windows(self, event=None):
        """Поднимает все окна скриптов (если были свёрнуты или оказались позади)"""
        for w in list(self.output_windows):
            try:
                w.deiconify()
                w.lift()
            except Exception:
                pass

    def active_runs(self):
        return [r for r in self.runs if r.is_active()]

    def on_closing(self):
        active = self.active_runs()
        if active:
            text = f"Сейчас выполняется скриптов: {len(active)}.\n\nОстановить их и выйти?"
        else:
            text = "Вы уверены?"
        if messagebox.askokcancel("Выход", text):
            for run in active:
                run.stop("программа закрыта")
            keep_awake(False)
            self.quit()
            self.destroy()

    def refresh_run_status(self):
        """Обновляет статус внизу по количеству работающих скриптов (потокобезопасно)"""
        def _do():
            active = self.active_runs()
            keep_awake(bool(active))
            try:
                self.status_label._label.configure(cursor="hand2" if active else "")
            except Exception:
                pass
            if not active:
                self.set_status("Готово")
                return
            paused = sum(1 for r in active if r.state == "paused")
            text = f"Выполняется скриптов: {len(active)}"
            if paused:
                text += f" (на паузе: {paused})"
            self.set_status(text + "  ·  нажмите, чтобы показать окна", WARN)
        try:
            self.after(0, _do)
        except Exception:
            pass

    def on_run_finished(self, run):
        try:
            self.after(0, lambda: self.runs.remove(run) if run in self.runs else None)
        except Exception:
            pass
        self.refresh_run_status()

    def _show_welcome(self):
        """Приветствие показывается один раз при первом запуске"""
        self.settings["welcome_shown"] = True
        save_settings(self.settings)
        messagebox.showinfo("ShahZodik Launcher", f"""ShahZodik Launcher v{VERSION}

ПОРЯДОК РАБОТЫ:
1. Откройте вкладку сервиса → «Данные» → заполните и сохраните
2. Нажмите «Обновить»
3. Вернитесь к скриптам сервиса → «Открыть браузер» → авторизуйтесь
4. Запускайте скрипты

ОСОБЕННОСТИ:
• Каждый скрипт запускается в отдельном окне
• В окне скрипта есть «Пауза» / «Продолжить» и «Стоп»
• У Яндекса и Google скрипты разделены на «Основная работа» и «Вспомогательная работа»
• Тему (тёмная / светлая / системная) можно сменить вверху справа""")

    # -------------------------------------------------------------------------
    # Работа со скриптами (логика без изменений)
    # -------------------------------------------------------------------------

    def find_files(self, folder_name):
        """Ищет все .js и .py файлы в указанной папке"""
        files = []
        if os.path.exists(folder_name) and os.path.isdir(folder_name):
            for item in os.listdir(folder_name):
                if item.endswith((".js", ".py")):
                    files.append(os.path.join(folder_name, item))
        return files

    def full_refresh_all(self):
        """Обновляет список скриптов и отображает их в интерфейсе"""
        try:
            self.set_status("Обновление...", WARN)
            self.refresh_btn.configure(state="disabled", text="↻  Обновление...")
            self.update()

            all_files = self.find_files(SCRIPTS_FOLDER)

            for item in os.listdir("."):
                if item.endswith((".js", ".py")) and os.path.isfile(item):
                    all_files.append(os.path.abspath(item))

            self.scripts_data = []

            for file_path in sorted(all_files):
                file_name = os.path.basename(file_path)
                file_ext = os.path.splitext(file_name)[1].lower()

                if file_name.startswith("_"):
                    continue

                file_dir = os.path.dirname(file_path)
                file_size = os.path.getsize(file_path) if os.path.exists(file_path) else 0
                mod_time = os.path.getmtime(file_path) if os.path.exists(file_path) else 0

                if ARRAYS_FOLDER in file_dir or file_name in ARRAY_FILES:
                    continue

                if file_name in SCRIPT_CONFIGS:
                    conf = SCRIPT_CONFIGS[file_name]
                    display_name = conf["display_name"]
                    color = conf["color"]
                    order = conf["order"]
                    script_type = conf.get("type", "other")
                else:
                    display_name = os.path.splitext(file_name)[0].replace("_", " ").replace("-", " ").title()
                    color = ACCENTS["other"]
                    order = 999
                    script_type = "other"

                # Яндекс и Google делятся на «основную» и «вспомогательную» работу
                if script_type in SPLIT_SERVICES:
                    group = "main" if file_name in MAIN_SCRIPTS else "aux"
                else:
                    group = "main"

                self.scripts_data.append({
                    "file": file_name,
                    "full_path": file_path,
                    "display_name": display_name,
                    "title": clean_title(display_name),
                    "description": self._get_file_description(file_path),
                    "color": color,
                    "size": file_size,
                    "modified": mod_time,
                    "extension": file_ext,
                    "order": order,
                    "type": script_type,
                    "group": group,
                })

            self.scripts_data.sort(key=lambda x: x["order"])

            # Вкладка «Другие» появляется только если есть такие скрипты
            self._layout_tab_buttons()
            if self.current_tab == "other" and self._tab_count("other") == 0:
                self.current_tab = "yandex"
                self.current_sub = "main"
            self._render_page()
            self._apply_header_mode()

            js_count = sum(1 for s in self.scripts_data if s["extension"] == ".js")
            py_count = sum(1 for s in self.scripts_data if s["extension"] == ".py")
            total_size = sum(s["size"] for s in self.scripts_data) / 1024
            self.stats_label.configure(
                text=f"Скрипты: {len(self.scripts_data)} ({js_count} JS, {py_count} Python)  ·  {total_size:.1f} KB"
                     f"  ·  обновлено {datetime.now().strftime('%H:%M:%S')}")

            self.set_status("Готово")
            self.refresh_btn.configure(state="normal", text="↻  Обновить")

        except Exception as e:
            self.set_status("Ошибка", ERR)
            self.refresh_btn.configure(state="normal", text="↻  Обновить")
            messagebox.showerror("Ошибка", f"Не удалось обновить:\n{str(e)}")

    def _get_file_description(self, filename):
        """Извлекает описание из первых строк файла (комментарии)"""
        try:
            with open(filename, "r", encoding="utf-8") as f:
                for _ in range(4):
                    line = f.readline().strip()
                    if line.startswith("//") or line.startswith("#"):
                        return line[2:].strip() if line.startswith("//") else line[1:].strip()
                    elif line.startswith("/*"):
                        desc = line[2:].strip()
                        if desc.endswith("*/"):
                            desc = desc[:-2].strip()
                        return desc
        except Exception:
            pass
        return "Скрипт"

    def _update_time(self):
        self.time_label.configure(text=datetime.now().strftime("%H:%M:%S"))
        self.after(1000, self._update_time)

    # -------------------------------------------------------------------------
    # Запуск скриптов
    # -------------------------------------------------------------------------

    def run_script(self, script):
        """Запускает выбранный скрипт (Python или JavaScript)"""
        self.set_status(f"Запускаю {script['title']}...", WARN)

        if script["extension"] == ".py":
            # Python — запуск в отдельном окне CMD (управляется самим окном CMD)
            if sys.platform == "win32":
                cmd = f'start cmd /k python "{script["full_path"]}"'
                subprocess.Popen(cmd, shell=True)
                self.set_status(f"{script['title']} запущен в новом окне CMD")
            else:
                subprocess.Popen(["xterm", "-e", f'python3 "{script["full_path"]}"'])
        else:
            # JavaScript — запуск через Node.js с выводом и управлением в окне
            output_window = OutputWindow(self, script["title"], script.get("type", "other"))
            run = ScriptRun(script, output_window, self)
            output_window.run = run
            self.runs.append(run)
            run.start()


# =============================================================================
# ТОЧКА ВХОДА
# =============================================================================

if __name__ == "__main__":
    app = ScriptLauncher()
    app.mainloop()