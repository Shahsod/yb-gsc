"""
Панели «Данные» для вкладок Яндекс / Google / Bing.

Читают и пишут те же файлы, что и прежний редактор данных:
  • Скрипты/arr.js        — списки и настройки
  • Массивы/.env          — ключи и токены
Каждая панель сохраняет ТОЛЬКО свою часть — остальные данные остаются как есть.
"""

import json
import os
import re
import socket
import sys
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

import yandex_autofill as ya
from app_config import YANDEX_CLIENT_ID, YANDEX_PORT
from city_data import CityMatcher, slug_from_host, load_extra_lines
from ui_theme import (BG, SURFACE, SURFACE_2, BORDER, TEXT, MUTED, OK, WARN, ERR, ON_ACCENT, HOVER_BG,
                      font, darken, accent_text, MONO)

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

# ---- подсказки к полям (значок «?») ----
H_METRIC = ("Номер счётчика Яндекс.Метрики. Его видно в адресе страницы счётчика: "
            "metrika.yandex.ru/dashboard?id=ЧИСЛО. Или нажмите «Подогнать данные» — номер найдётся сам.")
H_CONTACT = ("Последняя часть адреса страницы «Контакты» на сайте.\n"
             "Для https://site.ru/kontakty/ впишите: kontakty")
H_LINKS = "Поддомены, по одному в строке, без https://. Например:\nryazan.site.ru\ntver.site.ru"
H_CITY = ("Город для каждого поддомена — строго в том же порядке и в том же количестве. Например:\nРязань\nТверь\n"
          "Строка «??» означает, что город не определён — впишите его вручную.")
H_DELETE_YANDEX = ("Одна строка — один сайт.\n"
                   "• Полный адрес (murmansk.site.ru) — удалится только этот сайт.\n"
                   "• Только главный домен (site.ru) — удалятся ВСЕ сайты, в адресе которых есть эта строка, "
                   "то есть все поддомены (массовое удаление). Поиск идёт по части адреса: site.ru заденет и mysite.ru.\n"
                   "Внимательно проверяйте список перед запуском!")
H_OAUTH = "Токен доступа к Яндекс.Вебмастеру и Метрике. Проще всего получить кнопкой «Подогнать данные» вверху страницы."
H_USERID = "Номер вашего пользователя в Яндексе. Подставляется при «Подогнать данные» или кнопкой рядом."
H_SITEMAP = "Путь к файлу sitemap на ваших сайтах, например: /sitemap.xml"
H_G_LINKS = "Поддомены или подпапки, по одному в строке — в том виде, как они должны быть добавлены в Google."
H_G_DELETE = ("Одна строка — один сайт, в том виде, как он добавлен в Search Console (с http:// или https://). "
              "Например: https://sub.site.ru/")
H_CLIENT_ID = "Google Cloud Console → APIs & Services → Credentials → OAuth 2.0 Client IDs → ваш клиент → «Client ID»."
H_CLIENT_SECRET = "Там же, в вашем OAuth-клиенте: «Client secret». Никому его не показывайте."
H_ACCESS = ("Временный токен, действует 1 час. Получить: Google OAuth 2.0 Playground → выбрать Search Console API → "
            "Authorize APIs → Exchange authorization code for tokens → скопировать Access token.")
H_REDIRECT = ("Адрес возврата после входа в Google. Должен точно совпадать с указанным в вашем OAuth-клиенте. "
              "Обычно: http://localhost:3000/")
H_AUTH = ("Одноразовый код. Сначала запустите скрипт подтверждения прав — он выдаст ссылку; откройте её, разрешите "
          "доступ и вставьте полученный код сюда, затем запустите скрипт ещё раз.")
H_BING = ("Bing Webmaster Tools → шестерёнка «Settings» → «API access» → создайте или скопируйте API-ключ "
          "и вставьте сюда.")


def port_is_open(port):
    try:
        with socket.create_connection(("localhost", port), timeout=1):
            return True
    except Exception:
        return False


ENV_KEYS = ["CLIENT_ID", "CLIENT_SECRET", "ACCESS_TOKEN", "REDIRECT_URI", "AUTH_CODE", "BING_API_KEY"]


# =============================================================================
# Поля с контекстным меню (копировать / вставить / вырезать)
# =============================================================================

class ContextMenuEntry(ctk.CTkEntry):
    """Поле ввода с контекстным меню"""

    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        self.bind("<Button-3>", self.show_context_menu)

    def show_context_menu(self, event):
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="Копировать", command=self.copy_text)
        menu.add_command(label="Вставить", command=self.paste_text)
        menu.add_separator()
        menu.add_command(label="Вырезать", command=self.cut_text)
        menu.tk_popup(event.x_root, event.y_root)

    def copy_text(self):
        try:
            self.clipboard_clear()
            self.clipboard_append(self.selection_get())
        except Exception:
            pass

    def paste_text(self):
        try:
            self.insert("insert", self.clipboard_get())
        except Exception:
            pass

    def cut_text(self):
        try:
            self.copy_text()
            self.delete(0, "end")
        except Exception:
            pass


class ContextMenuTextbox(ctk.CTkTextbox):
    """Многострочное поле с контекстным меню"""

    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        self.bind("<Button-3>", self.show_context_menu)

    def show_context_menu(self, event):
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="Копировать", command=self.copy_text)
        menu.add_command(label="Вставить", command=self.paste_text)
        menu.add_separator()
        menu.add_command(label="Вырезать", command=self.cut_text)
        menu.add_command(label="Выделить всё", command=self.select_all)
        menu.tk_popup(event.x_root, event.y_root)

    def copy_text(self):
        try:
            selected = self.get("sel.first", "sel.last")
            self.clipboard_clear()
            self.clipboard_append(selected)
        except Exception:
            pass

    def paste_text(self):
        try:
            self.insert("insert", self.clipboard_get())
            getattr(self, "refresh_count", lambda: None)()
        except Exception:
            pass

    def cut_text(self):
        try:
            self.copy_text()
            self.delete("sel.first", "sel.last")
            getattr(self, "refresh_count", lambda: None)()
        except Exception:
            pass

    def select_all(self):
        self.tag_add("sel", "1.0", "end")
        return "break"


# =============================================================================
# Хранилище данных: чтение и запись arr.js и .env (логика прежнего редактора)
# =============================================================================

def parse_array(array_content):
    """Парсит строку массива из JS-файла"""
    items = []
    for line in array_content.split("\n"):
        line = line.strip()
        if line and not line.startswith("//"):
            line = line.strip("\"' ,")
            if line:
                items.append(line)
    return items


def format_array(items):
    """Форматирует массив для записи в JS-файл"""
    if not items:
        return "    // Добавьте данные"
    return "    " + ',\n    '.join(f'"{item}"' for item in items)


def _array_raw(text, name):
    m = re.search(r"const %s = \[([\s\S]*?)\];" % name, text)
    return m.group(1) if m else None


class DataStore:
    """Данные программы. Каждый save_* меняет только свою часть файлов."""

    def __init__(self, scripts_folder):
        self.scripts_folder = scripts_folder
        self.arr_path = os.path.join(scripts_folder, "arr.js")
        self.env_path = os.path.join(os.path.dirname(scripts_folder), "Массивы", ".env")
        self.load()

    # ---- чтение ----

    def load(self):
        # Яндекс
        self.links = []
        self.city = []
        self.metricCounterId = ""
        self.contactPath = "contacts"
        self.yandex_oauth_token = ""
        self.yandex_user_id = ""
        self.yandex_sitemap_name = "/sitemap.xml"
        self.yandex_sites_to_delete = []
        # Google
        self.gsc_subdomains = []
        self.gsc_sites_to_delete = []
        self.gsc_sitemap_path = "/sitemap.xml"
        # Bing (свой список; если пуст — скрипты берут список Google)
        self.bing_subdomains = []
        self.bing_sitemap_path = ""
        # .env
        self.client_id = ""
        self.client_secret = ""
        self.access_token = ""
        self.redirect_uri = "http://localhost:3000/"
        self.auth_code = ""
        self.bing_api_key = ""

        if os.path.exists(self.arr_path):
            try:
                with open(self.arr_path, "r", encoding="utf-8") as f:
                    content = f.read()

                def arr(name):
                    raw = _array_raw(content, name)
                    return parse_array(raw) if raw is not None else []

                self.links = arr("links")
                self.city = arr("city")
                self.yandex_sites_to_delete = arr("yandex_sites_to_delete")
                self.gsc_subdomains = arr("gsc_subdomains")
                self.gsc_sites_to_delete = arr("gsc_sites_to_delete")
                self.bing_subdomains = arr("bing_subdomains")

                m = re.search(r"const metricCounterId = '([^']+)';", content)
                if m:
                    self.metricCounterId = m.group(1)
                m = re.search(r"const contactPath = \"([^\"]+)\";", content)
                if m:
                    self.contactPath = m.group(1)
                m = re.search(
                    r"const yandexSettings = \{\s*oauth_token:\s*'([^']*)',\s*user_id:\s*'([^']*)',\s*sitemap_name:\s*'([^']*)'",
                    content)
                if m:
                    self.yandex_oauth_token, self.yandex_user_id, self.yandex_sitemap_name = m.groups()
                m = re.search(r"const gsc_sitemap_path = '([^']+)';", content)
                if m:
                    self.gsc_sitemap_path = m.group(1)
                m = re.search(r"const bing_sitemap_path = '([^']*)';", content)
                if m:
                    self.bing_sitemap_path = m.group(1)
            except Exception as e:
                print(f"Ошибка загрузки arr.js: {e}")

        if os.path.exists(self.env_path):
            try:
                with open(self.env_path, "r", encoding="utf-8") as f:
                    content = f.read()

                def env(key, default):
                    m = re.search(r"^%s=(.*)$" % key, content, re.MULTILINE)
                    return m.group(1).strip() if m else default

                self.client_id = env("CLIENT_ID", "")
                self.client_secret = env("CLIENT_SECRET", "")
                self.access_token = env("ACCESS_TOKEN", "")
                self.redirect_uri = env("REDIRECT_URI", "http://localhost:3000/")
                self.auth_code = env("AUTH_CODE", "")
                self.bing_api_key = env("BING_API_KEY", "")
            except Exception as e:
                print(f"Ошибка загрузки .env: {e}")

    # ---- запись arr.js ----

    def _write_arr(self, changes):
        """changes: {имя: новое значение}. Всё, чего нет в changes, берётся из текущего файла как есть."""
        original = ""
        if os.path.exists(self.arr_path):
            with open(self.arr_path, "r", encoding="utf-8") as f:
                original = f.read()

        def array_stmt(name):
            if name in changes:
                return f"const {name} = [\n{format_array(changes[name])}\n];"
            raw = _array_raw(original, name)
            return f"const {name} = [{raw}];" if raw is not None else f"const {name} = [];"

        def scalar(name, pattern, default):
            if name in changes:
                return changes[name]
            m = re.search(pattern, original)
            return m.group(1) if m else default

        contact_path = scalar("contactPath", r"const contactPath = \"([^\"]+)\";", "contacts")
        metric_id = scalar("metricCounterId", r"const metricCounterId = '([^']+)';", "")
        gsc_sitemap = scalar("gsc_sitemap_path", r"const gsc_sitemap_path = '([^']+)';", "/sitemap.xml")
        bing_sitemap = scalar("bing_sitemap_path", r"const bing_sitemap_path = '([^']*)';", "")

        if "yandexSettings" in changes:
            ys = changes["yandexSettings"]
            yandex_stmt = (
                "const yandexSettings = {\n"
                f"    oauth_token: '{ys['oauth_token']}',\n"
                f"    user_id: '{ys['user_id']}',\n"
                f"    sitemap_name: '{ys['sitemap_name']}'\n"
                "};")
        else:
            m = re.search(r"const yandexSettings = \{([\s\S]*?)\};", original)
            yandex_stmt = (f"const yandexSettings = {{{m.group(1)}}};" if m else
                           "const yandexSettings = { oauth_token: '', user_id: '', sitemap_name: '' };")

        content = f'''//   ВСЁ ЧТО НУЖНО НАХОДИТСЯ ЗДЕСЬ - ЧИТАЙТЕ И ИЩИТЕ, ТО ЧТО ВАМ НУЖНО
const contactPath = "{contact_path}";
{array_stmt("links")}
{array_stmt("city")}
const metricCounterId = '{metric_id}';
{yandex_stmt}
{array_stmt("yandex_sites_to_delete")}
{array_stmt("gsc_subdomains")}
const gsc_sitemap_path = '{gsc_sitemap}';
{array_stmt("gsc_sites_to_delete")}
{array_stmt("bing_subdomains")}
const bing_sitemap_path = '{bing_sitemap}';
{array_stmt("turboPages")}
module.exports = {{ 
    links, 
    city, 
    contactPath,
    turboPages,
    yandexSettings,
    yandex_sites_to_delete,
    gsc_subdomains,
    gsc_sitemap_path,
    gsc_sites_to_delete,
    bing_subdomains,
    bing_sitemap_path,
    metricCounterId,
}};
'''
        # Страховка: предыдущая версия файла сохраняется рядом (arr.js.bak)
        if original:
            try:
                shutil.copyfile(self.arr_path, self.arr_path + ".bak")
            except Exception:
                pass
        with open(self.arr_path, "w", encoding="utf-8") as f:
            f.write(content)

    # ---- запись .env ----

    def _write_env(self, changes):
        """Обновляет только указанные ключи, остальное в .env не трогает"""
        env_dir = os.path.dirname(self.env_path)
        if env_dir and not os.path.exists(env_dir):
            os.makedirs(env_dir)

        if os.path.exists(self.env_path):
            with open(self.env_path, "r", encoding="utf-8") as f:
                lines = f.read().splitlines()
            out, seen = [], set()
            for line in lines:
                m = re.match(r"^([A-Z_]+)=(.*)$", line)
                if m and m.group(1) in changes:
                    out.append(f"{m.group(1)}={changes[m.group(1)]}")
                    seen.add(m.group(1))
                else:
                    out.append(line)
            for key in ENV_KEYS:
                if key in changes and key not in seen:
                    out.append(f"{key}={changes[key]}")
            content = "\n".join(out) + "\n"
        else:
            current = {
                "CLIENT_ID": self.client_id, "CLIENT_SECRET": self.client_secret,
                "ACCESS_TOKEN": self.access_token, "REDIRECT_URI": self.redirect_uri,
                "AUTH_CODE": self.auth_code, "BING_API_KEY": self.bing_api_key,
            }
            current.update(changes)
            content = "".join(f"{key}={current[key]}\n" for key in ENV_KEYS)

        with open(self.env_path, "w", encoding="utf-8") as f:
            f.write(content)

    # ---- публичные операции сохранения ----

    def save_yandex(self, v):
        self._write_arr({
            "links": v["links"], "city": v["city"],
            "yandex_sites_to_delete": v["yandex_sites_to_delete"],
            "metricCounterId": v["metricCounterId"], "contactPath": v["contactPath"],
            "yandexSettings": {"oauth_token": v["oauth_token"], "user_id": v["user_id"],
                               "sitemap_name": v["sitemap_name"]},
        })
        self.load()

    def save_google(self, arr_values, env_values):
        self._write_arr({
            "gsc_subdomains": arr_values["gsc_subdomains"],
            "gsc_sites_to_delete": arr_values["gsc_sites_to_delete"],
            "gsc_sitemap_path": arr_values["gsc_sitemap_path"],
        })
        self._write_env(env_values)
        self.load()

    def save_bing(self, arr_values, env_values):
        self._write_arr({
            "bing_subdomains": arr_values["bing_subdomains"],
            "bing_sitemap_path": arr_values["bing_sitemap_path"],
        })
        self._write_env(env_values)
        self.load()


# =============================================================================
# Панели
# =============================================================================

def lines_of(textbox):
    text = textbox.get("0.0", "end").strip()
    return [line.strip() for line in text.split("\n") if line.strip()]


def build_fill_lists(hosts, existing_links, existing_city, mode, fill_cities, matcher):
    """Что записать в поля «Поддомены» и «Города» после «Подогнать данные»"""
    existing = set(existing_links)
    new_hosts = [h for h in hosts if mode == "replace" or h not in existing]
    cities, fuzzy, unknown = [], [], []
    if fill_cities:
        for h in new_hosts:
            city, level = matcher.match(slug_from_host(h))
            if city:
                cities.append(city)
                if level == "check":
                    fuzzy.append((h, city))
            else:
                cities.append("??")
                unknown.append(h)
    note = None
    if mode == "replace":
        links = new_hosts
        city_lines = cities if fill_cities else None
    else:
        links = existing_links + new_hosts
        if not fill_cities:
            city_lines = None
        elif len(existing_links) == len(existing_city):
            city_lines = existing_city + cities
        else:
            city_lines = None
            note = "Города не добавлены: в текущих данных количество поддоменов и городов не совпадает."
    return {"links": links, "cities": city_lines, "added": len(new_hosts),
            "fuzzy": fuzzy, "unknown": unknown, "note": note}


class DataPanel(ctk.CTkFrame):
    """Базовая панель: прокручиваемая область с секциями + нижняя панель «Сохранить»"""

    SAVE_TEXT = "Сохранить"

    def __init__(self, master, store, accent):
        super().__init__(master, fg_color="transparent")
        self.store = store
        self.accent = accent
        self._status_job = None

        footer = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=10,
                              border_width=1, border_color=BORDER, height=54)
        footer.pack(side="bottom", fill="x", padx=6, pady=(6, 0))
        footer.pack_propagate(False)

        self.save_btn = ctk.CTkButton(
            footer, text=self.SAVE_TEXT, width=170, height=34, font=font(13, "bold"),
            fg_color=accent, hover_color=darken(accent, 0.15), text_color=ON_ACCENT,
            corner_radius=8, command=self.save)
        self.save_btn.pack(side="right", padx=14)
        self.status = ctk.CTkLabel(footer, text="", font=font(12), text_color=OK, anchor="w")
        self.status.pack(side="left", padx=16, fill="x", expand=True)

        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        self.scroll.pack(fill="both", expand=True)

        self.build()

    # ---- конструктор интерфейса ----

    def section(self, title, hint=None):
        card = ctk.CTkFrame(self.scroll, fg_color=SURFACE, corner_radius=10,
                            border_width=1, border_color=BORDER)
        card.pack(fill="x", padx=6, pady=6)
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(14, 6))
        ctk.CTkFrame(head, width=3, height=16, fg_color=self.accent, corner_radius=2).pack(side="left")
        ctk.CTkLabel(head, text=title, font=font(14, "bold"), text_color=TEXT).pack(side="left", padx=(8, 0))
        if hint:
            ctk.CTkLabel(card, text=hint, font=font(11), text_color=MUTED, anchor="w",
                         justify="left", wraplength=700).pack(fill="x", padx=16, pady=(0, 4))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=(0, 14))
        return inner

    def _help_button(self, head, container, text):
        """Значок «?»: по клику раскрывает подсказку под заголовком поля"""
        state = {"label": None}

        def toggle():
            if state["label"] is None:
                state["label"] = ctk.CTkLabel(container, text=text, font=font(11), text_color=TEXT, anchor="w",
                                              justify="left", wraplength=680, fg_color=SURFACE_2,
                                              corner_radius=8, padx=12, pady=8)
            if state["label"].winfo_manager():
                state["label"].pack_forget()
            else:
                state["label"].pack(fill="x", pady=(4, 0), after=head)

        ctk.CTkButton(head, text="?", width=22, height=22, corner_radius=11, font=font(11, "bold"),
                      fg_color=SURFACE_2, hover_color=BORDER, text_color=MUTED,
                      border_width=1, border_color=BORDER, command=toggle).pack(side="left", padx=(8, 0))

    def field(self, parent, label, value="", secret=False, hint=None, help_text=None):
        head = ctk.CTkFrame(parent, fg_color="transparent")
        head.pack(fill="x", pady=(8, 0))
        ctk.CTkLabel(head, text=label, font=font(12, "bold"), text_color=TEXT, anchor="w").pack(side="left")
        if help_text:
            self._help_button(head, parent, help_text)
        if hint:
            ctk.CTkLabel(parent, text=hint, font=font(11), text_color=MUTED, anchor="w",
                         justify="left", wraplength=700).pack(fill="x")
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=(4, 0))
        entry = ContextMenuEntry(row, height=34, font=font(12), fg_color=SURFACE_2,
                                 border_width=1, border_color=BORDER, text_color=TEXT,
                                 show="•" if secret else "")
        entry.insert(0, value)
        entry.pack(side="left", fill="x", expand=True)
        if secret:
            def toggle(e=entry):
                hidden = bool(e.cget("show"))
                e.configure(show="" if hidden else "•")
                btn.configure(text="Скрыть" if hidden else "Показать")
            btn = ctk.CTkButton(row, text="Показать", width=84, height=34, font=font(11),
                                fg_color=SURFACE_2, hover_color=BORDER, text_color=MUTED,
                                border_width=1, border_color=BORDER, corner_radius=8, command=toggle)
            btn.pack(side="left", padx=(8, 0))
        return entry

    def textarea(self, parent, label, items, height=150, hint=None, help_text=None):
        head = ctk.CTkFrame(parent, fg_color="transparent")
        head.pack(fill="x", pady=(8, 0))
        ctk.CTkLabel(head, text=label, font=font(12, "bold"), text_color=TEXT, anchor="w").pack(side="left")
        if help_text:
            self._help_button(head, parent, help_text)
        counter = ctk.CTkLabel(head, text="", font=font(11), text_color=MUTED)
        counter.pack(side="right")
        if hint:
            ctk.CTkLabel(parent, text=hint, font=font(11), text_color=MUTED, anchor="w",
                         justify="left", wraplength=700).pack(fill="x")
        box = ContextMenuTextbox(parent, height=height, font=font(12, family=MONO), fg_color=SURFACE_2,
                                 border_width=1, border_color=BORDER, text_color=TEXT, wrap="none")
        box.pack(fill="x", pady=(4, 0))
        box.insert("0.0", "\n".join(items) if items else "")

        def update_count(event=None):
            counter.configure(text=f"строк: {len(lines_of(box))}")
        box.bind("<KeyRelease>", update_count, add="+")
        box.refresh_count = update_count
        update_count()
        return box

    def notes(self, parent, text):
        ctk.CTkLabel(parent, text=text, font=font(11), text_color=MUTED, anchor="w",
                     justify="left", wraplength=700).pack(fill="x", pady=(10, 0))

    # ---- статус ----

    def set_saved(self, text):
        self.status.configure(text=f"✓  {text}", text_color=OK)
        if self._status_job:
            self.after_cancel(self._status_job)
        self._status_job = self.after(6000, lambda: self.status.configure(text=""))

    def set_error(self, text):
        messagebox.showerror("Ошибка", text)

    # ---- переопределяются ----

    def build(self):
        raise NotImplementedError

    def save(self):
        raise NotImplementedError


class YandexDataPanel(DataPanel):
    SAVE_TEXT = "Сохранить данные Яндекса"

    def build(self):
        s = self.store
        self._fill_busy = False
        self._build_autofill_card()

        box = self.section("Основные настройки")
        self.metric_entry = self.field(box, "ID счётчика Метрики", s.metricCounterId, help_text=H_METRIC)
        self.contact_entry = self.field(box, "Слово из страницы контактов (например: kontakty)",
                                        s.contactPath, help_text=H_CONTACT)

        box = self.section("Поддомены", "Одна строка = один поддомен")
        self.links_text = self.textarea(box, "Список поддоменов", s.links, height=170, help_text=H_LINKS)

        box = self.section("Города", "Одна строка = один город, в том же порядке, что и поддомены")
        self.city_text = self.textarea(box, "Города к поддоменам", s.city, height=170, help_text=H_CITY)
        self.counts_label = ctk.CTkLabel(box, text="", font=font(11), anchor="w", justify="left")
        self.counts_label.pack(fill="x", pady=(6, 0))
        self._tick_counts()

        box = self.section("Сайты для удаления из Яндекса", "Одна строка = один сайт")
        self.delete_text = self.textarea(box, "Список сайтов для удаления", s.yandex_sites_to_delete,
                                         height=110, help_text=H_DELETE_YANDEX)

        box = self.section("Yandex API")
        self.oauth_entry = self.field(box, "OAuth Token", s.yandex_oauth_token, secret=True, help_text=H_OAUTH)

        head = ctk.CTkFrame(box, fg_color="transparent")
        head.pack(fill="x", pady=(10, 0))
        ctk.CTkLabel(head, text="User ID", font=font(12, "bold"), text_color=TEXT, anchor="w").pack(side="left")
        self._help_button(head, box, H_USERID)
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", pady=(4, 0))
        self.user_id_entry = ContextMenuEntry(row, height=34, font=font(12), fg_color=SURFACE_2,
                                              border_width=1, border_color=BORDER, text_color=TEXT)
        self.user_id_entry.insert(0, s.yandex_user_id)
        self.user_id_entry.pack(side="left", fill="x", expand=True)
        self.uid_btn = ctk.CTkButton(row, text="Получить user_id", width=150, height=34, font=font(12, "bold"),
                                     fg_color=SURFACE_2, hover_color=HOVER_BG, text_color=TEXT,
                                     border_width=2, border_color=BORDER, corner_radius=8,
                                     command=self.get_user_id)
        self.uid_btn.pack(side="left", padx=(8, 0))
        hover_text = accent_text(self.accent)
        self.uid_btn.bind("<Enter>", lambda e: self.uid_btn.configure(text_color=hover_text, border_color=self.accent), add="+")
        self.uid_btn.bind("<Leave>", lambda e: self.uid_btn.configure(text_color=TEXT, border_color=BORDER), add="+")

        self.sitemap_entry = self.field(box, "Путь к sitemap (например: /sitemap.xml)",
                                        s.yandex_sitemap_name, help_text=H_SITEMAP)

    # ---- проверка совпадения поддоменов и городов ----

    def _update_counts(self):
        links, cities = lines_of(self.links_text), lines_of(self.city_text)
        unknown = sum(1 for c in cities if c == "??")
        text = f"Поддоменов: {len(links)}  ·  Городов: {len(cities)}"
        good = True
        if len(links) != len(cities):
            text += "  ·  количество не совпадает!"
            good = False
        if unknown:
            text += f"  ·  не определено: {unknown} (строки «??» — впишите город)"
            good = False
        self.counts_label.configure(text=text, text_color=OK if good else ERR)

    def _tick_counts(self):
        try:
            if not self.winfo_exists():
                return
            self._update_counts()
            self.after(1200, self._tick_counts)
        except Exception:
            pass

    def save(self):
        links, cities = lines_of(self.links_text), lines_of(self.city_text)
        problems = []
        if len(links) != len(cities):
            problems.append(f"Поддоменов {len(links)}, а городов {len(cities)} — города съедут относительно поддоменов.")
        unknown = sum(1 for c in cities if c == "??")
        if unknown:
            problems.append(f"У {unknown} поддоменов город не определён (строки «??»).")
        if problems and not messagebox.askyesno("Проверьте данные", "\n".join(problems) + "\n\nВсё равно сохранить?"):
            return
        try:
            self.store.save_yandex({
                "links": links,
                "city": cities,
                "yandex_sites_to_delete": lines_of(self.delete_text),
                "metricCounterId": self.metric_entry.get().strip(),
                "contactPath": self.contact_entry.get().strip(),
                "oauth_token": self.oauth_entry.get().strip(),
                "user_id": self.user_id_entry.get().strip(),
                "sitemap_name": self.sitemap_entry.get().strip(),
            })
            self.set_saved("Данные Яндекса сохранены. Google и Bing не затронуты.")
        except Exception as e:
            self.set_error(f"Не удалось сохранить Яндекс: {e}")

    # ---- «Подогнать данные» ----

    def _build_autofill_card(self):
        box = self.section("Подогнать данные")
        ctk.CTkLabel(
            box, font=font(12), text_color=MUTED, anchor="w", justify="left", wraplength=700,
            text="Войдите в свой аккаунт Яндекса в браузере для скриптов и нажмите кнопку: программа сама найдёт "
                 "токен, User ID, счётчик Метрики, путь к sitemap, слово из страницы контактов, поддомены и города. "
                 "Перед записью вы увидите всё найденное и сможете поправить.").pack(fill="x")
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", pady=(10, 0))
        self.fill_btn = ctk.CTkButton(
            row, text="Подогнать данные из Яндекса", width=240, height=36, font=font(13, "bold"),
            fg_color="transparent", hover_color=HOVER_BG, text_color=TEXT,
            border_width=2, border_color=self.accent, corner_radius=8, command=self.start_autofill)
        self.fill_btn.pack(side="left")
        hover_text = accent_text(self.accent)
        self.fill_btn.bind("<Enter>", lambda e: self.fill_btn.configure(text_color=hover_text), add="+")
        self.fill_btn.bind("<Leave>", lambda e: self.fill_btn.configure(text_color=TEXT), add="+")
        self.fill_status = ctk.CTkLabel(row, text="", font=font(12), text_color=MUTED, anchor="w", justify="left",
                                        wraplength=420)
        self.fill_status.pack(side="left", padx=14, fill="x", expand=True)

    def _progress(self, text, color=MUTED):
        try:
            self.after(0, lambda: self.fill_status.configure(text=text, text_color=color))
        except Exception:
            pass

    def start_autofill(self):
        if self._fill_busy:
            return
        self._fill_busy = True
        self.fill_btn.configure(state="disabled", text="Работаю…")
        token = self.oauth_entry.get().strip()
        threading.Thread(target=self._autofill_worker, args=(token,), daemon=True).start()

    def _autofill_worker(self, token):
        try:
            from_field = bool(token)
            if not token:
                token = self._token_from_browser()
            try:
                result = ya.collect(token, self._progress)
            except ya.InvalidToken:
                if not from_field:
                    raise
                self._progress("Токен из поля не принят — получаю новый через браузер…", WARN)
                token = self._token_from_browser()
                result = ya.collect(token, self._progress)
            self.after(0, lambda r=result: YandexFillDialog(self, r))
            self._progress("Данные найдены — проверьте и примените.", OK)
        except ya.AutofillError as e:
            self._progress(str(e), ERR)
        except Exception as e:
            self._progress(f"Не удалось подогнать данные: {e}", ERR)
        finally:
            self._fill_busy = False
            try:
                self.after(0, lambda: self.fill_btn.configure(state="normal", text="Подогнать данные из Яндекса"))
            except Exception:
                pass

    def _token_from_browser(self):
        """Получает токен через браузер для скриптов: пользователь входит в свой аккаунт и нажимает «Разрешить»"""
        if not YANDEX_CLIENT_ID:
            raise ya.AutofillError(
                "В программе не указан client_id приложения Яндекс (файл app_config.py). "
                "Вставьте токен вручную в поле «OAuth Token» и нажмите кнопку ещё раз.")
        if not port_is_open(YANDEX_PORT):
            raise ya.AutofillError(
                "Сначала откройте браузер для Яндекса (вкладка «Основная работа» → «Открыть браузер») "
                "и войдите в свой аккаунт.")
        script = os.path.join(self.store.scripts_folder, "_yandex_get_token.js")
        if not os.path.exists(script):
            raise ya.AutofillError("Не найден файл _yandex_get_token.js в папке Скрипты.")
        self._progress("В браузере откроется окно Яндекса — нажмите «Разрешить»…", WARN)
        try:
            proc = subprocess.run(["node", script, YANDEX_CLIENT_ID], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=330, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            raise ya.AutofillError("Время ожидания разрешения истекло. Попробуйте ещё раз.")
        except FileNotFoundError:
            raise ya.AutofillError("Не найден Node.js. Установите его с https://nodejs.org/")
        data = None
        for line in reversed((proc.stdout or "").strip().splitlines()):
            if line.strip().startswith("{"):
                try:
                    data = json.loads(line)
                except Exception:
                    data = None
                break
        if not data:
            raise ya.AutofillError("Не удалось получить токен из браузера.")
        if data.get("token"):
            return data["token"]
        raise ya.AutofillError(data.get("error") or "Не удалось получить токен.")

    @staticmethod
    def _set_entry(entry, value):
        entry.delete(0, "end")
        entry.insert(0, value)

    @staticmethod
    def _set_text(box, items):
        box.delete("0.0", "end")
        box.insert("0.0", "\n".join(items))
        box.refresh_count()

    def apply_autofill(self, v):
        """Подставляет найденное в поля (в файл не пишет — это делает кнопка «Сохранить»)"""
        self._set_entry(self.oauth_entry, v["token"])
        self._set_entry(self.user_id_entry, v["user_id"])
        if v.get("counter_id"):
            self._set_entry(self.metric_entry, v["counter_id"])
        if v.get("sitemap_path"):
            self._set_entry(self.sitemap_entry, v["sitemap_path"])
        if v.get("contact_word"):
            self._set_entry(self.contact_entry, v["contact_word"])

        report = ["Токен и User ID подставлены."]
        if v.get("hosts"):
            extra = os.path.join(os.path.dirname(self.store.arr_path), "cities_extra.txt")
            matcher = CityMatcher(load_extra_lines(extra))
            res = build_fill_lists(v["hosts"], lines_of(self.links_text), lines_of(self.city_text),
                                   v["mode"], v["fill_cities"], matcher)
            self._set_text(self.links_text, res["links"])
            report.append(f"Поддоменов добавлено: {res['added']}.")
            if res["cities"] is not None:
                self._set_text(self.city_text, res["cities"])
                found = res["added"] - len(res["unknown"])
                report.append(f"Города определены: {found} из {res['added']}.")
                if res["fuzzy"]:
                    examples = ", ".join(f"{h.split('.')[0]} → {c}" for h, c in res["fuzzy"][:10])
                    more = f" и ещё {len(res['fuzzy']) - 10}" if len(res["fuzzy"]) > 10 else ""
                    report.append(f"Не совсем точные совпадения, проверьте: {examples}{more}.")
                if res["unknown"]:
                    report.append(f"Не определено: {len(res['unknown'])} — в строках стоит «??», впишите города вручную "
                                  f"(или добавьте их в cities_extra.txt).")
            if res["note"]:
                report.append(res["note"])
        self._update_counts()
        report.append("\nПроверьте поля и нажмите «Сохранить».")
        messagebox.showinfo("Данные подставлены", "\n".join(report))

    # ---- получение user_id через userid.js ----

    def get_user_id(self):
        script = os.path.join(self.store.scripts_folder, "userid.js")
        if not os.path.exists(script):
            messagebox.showerror("Ошибка", f"Файл userid.js не найден в папке Скрипты\nИскали: {script}")
            return
        token = self.oauth_entry.get().strip()
        if not token:
            messagebox.showerror("Ошибка", "Сначала введите OAuth Token в поле выше")
            return

        self.uid_btn.configure(state="disabled", text="Запрос...")

        def work():
            try:
                result = subprocess.run(["node", script, token], capture_output=True, text=True,
                                        timeout=30, creationflags=NO_WINDOW)
                output = result.stdout.strip()
                if output.isdigit():
                    self.after(0, lambda: self._user_id_ok(output))
                else:
                    err = result.stderr.strip() if result.stderr else output
                    self.after(0, lambda: self.copy_dialog("Ошибка", f"Не удалось получить user_id\n\n{err}"))
            except subprocess.TimeoutExpired:
                self.after(0, lambda: self.copy_dialog("Ошибка", "Скрипт userid.js не ответил в течение 30 секунд"))
            except Exception as e:
                self.after(0, lambda: self.copy_dialog("Ошибка", f"Ошибка: {e}"))
            finally:
                self.after(0, lambda: self.uid_btn.configure(state="normal", text="Получить user_id"))

        threading.Thread(target=work, daemon=True).start()

    def _user_id_ok(self, value):
        self.user_id_entry.delete(0, "end")
        self.user_id_entry.insert(0, value)
        self.copy_dialog("User ID получен", value)

    def copy_dialog(self, title, text):
        """Окно с текстом, который можно скопировать"""
        dialog = ctk.CTkToplevel(self)
        dialog.title(title)
        dialog.geometry("420x230")
        dialog.configure(fg_color=SURFACE)
        dialog.transient(self.winfo_toplevel())
        ctk.CTkLabel(dialog, text=text, font=font(20, "bold"), text_color=TEXT,
                     wraplength=380, justify="center").pack(pady=(30, 10), padx=20)
        buttons = ctk.CTkFrame(dialog, fg_color="transparent")
        buttons.pack(pady=20)

        def copy():
            dialog.clipboard_clear()
            dialog.clipboard_append(text)
            copy_btn.configure(text="Скопировано")
            dialog.after(1500, lambda: copy_btn.configure(text="Копировать"))

        copy_btn = ctk.CTkButton(buttons, text="Копировать", width=130, height=34, font=font(12, "bold"),
                                 fg_color=self.accent, hover_color=darken(self.accent, 0.15),
                                 text_color=ON_ACCENT, corner_radius=8, command=copy)
        copy_btn.pack(side="left", padx=8)
        ctk.CTkButton(buttons, text="Закрыть", width=130, height=34, font=font(12),
                      fg_color=SURFACE_2, hover_color=BORDER, text_color=TEXT,
                      border_width=1, border_color=BORDER, corner_radius=8,
                      command=dialog.destroy).pack(side="left", padx=8)
        dialog.after(150, lambda: (dialog.lift(), dialog.focus_force()))


class GoogleDataPanel(DataPanel):
    SAVE_TEXT = "Сохранить данные Google"

    def build(self):
        s = self.store

        box = self.section("Sitemap")
        self.sitemap_entry = self.field(box, "Путь к sitemap (например: /sitemap.xml)", s.gsc_sitemap_path, help_text=H_SITEMAP)

        box = self.section("Поддомены для Google", "Одна строка = один поддомен")
        self.subdomains_text = self.textarea(box, "Список поддоменов", s.gsc_subdomains, height=170, help_text=H_G_LINKS)

        box = self.section("Сайты для удаления из Google",
                           "Одна строка = один сайт. Пример: https://sub.example.ru/")
        self.delete_text = self.textarea(box, "Список сайтов для удаления", s.gsc_sites_to_delete, height=110, help_text=H_G_DELETE)

        box = self.section("Google API")
        self.client_id_entry = self.field(box, "CLIENT_ID", s.client_id, help_text=H_CLIENT_ID)
        self.client_secret_entry = self.field(box, "CLIENT_SECRET", s.client_secret, secret=True, help_text=H_CLIENT_SECRET)
        self.access_token_entry = self.field(box, "ACCESS_TOKEN", s.access_token, secret=True, help_text=H_ACCESS)
        self.redirect_entry = self.field(box, "REDIRECT_URI", s.redirect_uri, help_text=H_REDIRECT)
        self.auth_code_entry = self.field(box, "AUTH_CODE (одноразовый)", s.auth_code, help_text=H_AUTH)
        self.notes(box,
                   "1. CLIENT_ID и CLIENT_SECRET берутся из Google Cloud Console\n"
                   "2. REDIRECT_URI обычно http://localhost:3000/ или http://localhost\n"
                   "3. ACCESS_TOKEN получается после авторизации через AUTH_CODE\n"
                   "4. AUTH_CODE очищается после использования")

    def save(self):
        try:
            auth_code = self.auth_code_entry.get().strip()
            self.store.save_google(
                {
                    "gsc_subdomains": lines_of(self.subdomains_text),
                    "gsc_sites_to_delete": lines_of(self.delete_text),
                    "gsc_sitemap_path": self.sitemap_entry.get().strip(),
                },
                {
                    "CLIENT_ID": self.client_id_entry.get().strip(),
                    "CLIENT_SECRET": self.client_secret_entry.get().strip(),
                    "ACCESS_TOKEN": self.access_token_entry.get().strip(),
                    "REDIRECT_URI": self.redirect_entry.get().strip(),
                    "AUTH_CODE": auth_code,
                })
            if auth_code:
                self.auth_code_entry.delete(0, "end")
                self.set_saved("Данные Google сохранены. AUTH_CODE использован и очищен.")
            else:
                self.set_saved("Данные Google сохранены. Яндекс и Bing не затронуты.")
        except Exception as e:
            self.set_error(f"Не удалось сохранить Google: {e}")


class BingDataPanel(DataPanel):
    SAVE_TEXT = "Сохранить данные Bing"

    def build(self):
        s = self.store

        box = self.section("Bing API")
        self.api_key_entry = self.field(
            box, "BING_API_KEY", s.bing_api_key, secret=True, help_text=H_BING)

        box = self.section("Sitemap для Bing")
        self.sitemap_entry = self.field(
            box, "Путь к sitemap (например: /sitemap.xml)", s.bing_sitemap_path,
            hint="Если оставить пустым — используется путь из раздела Google.")

        box = self.section("Поддомены для Bing", "Одна строка = один поддомен")
        self.subdomains_text = self.textarea(
            box, "Список поддоменов", s.bing_subdomains, height=170,
            hint="Если список пуст — скрипты Bing возьмут список поддоменов Google.")

    def save(self):
        try:
            self.store.save_bing(
                {
                    "bing_subdomains": lines_of(self.subdomains_text),
                    "bing_sitemap_path": self.sitemap_entry.get().strip(),
                },
                {"BING_API_KEY": self.api_key_entry.get().strip()})
            self.set_saved("Данные Bing сохранены. Яндекс и Google не затронуты.")
        except Exception as e:
            self.set_error(f"Не удалось сохранить Bing: {e}")


class YandexFillDialog(ctk.CTkToplevel):
    """Окно «Что подставить»: пользователь видит найденное, выбирает сайты и подтверждает"""

    def __init__(self, panel, result):
        super().__init__(panel)
        self.panel = panel
        self.result = result
        accent = panel.accent
        self.title("Подогнать данные — Яндекс")
        self.geometry("660x760")
        self.minsize(580, 520)
        self.configure(fg_color=BG)
        self.transient(panel.winfo_toplevel())

        footer = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=0, height=60)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)
        ctk.CTkButton(footer, text="Применить", width=150, height=36, font=font(13, "bold"),
                      fg_color=accent, hover_color=darken(accent, 0.15), text_color=ON_ACCENT,
                      corner_radius=8, command=self.apply).pack(side="right", padx=14)
        ctk.CTkButton(footer, text="Отмена", width=110, height=36, font=font(12),
                      fg_color=SURFACE_2, hover_color=BORDER, text_color=TEXT,
                      border_width=1, border_color=BORDER, corner_radius=8,
                      command=self.destroy).pack(side="right")

        body = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        body.pack(fill="both", expand=True)

        def card(title):
            frame = ctk.CTkFrame(body, fg_color=SURFACE, corner_radius=10, border_width=1, border_color=BORDER)
            frame.pack(fill="x", padx=10, pady=6)
            ctk.CTkLabel(frame, text=title, font=font(13, "bold"), text_color=TEXT, anchor="w").pack(
                fill="x", padx=14, pady=(12, 4))
            inner = ctk.CTkFrame(frame, fg_color="transparent")
            inner.pack(fill="x", padx=14, pady=(0, 12))
            return inner

        def note(parent, text, color=MUTED):
            ctk.CTkLabel(parent, text=text, font=font(11), text_color=color, anchor="w", justify="left",
                         wraplength=560).pack(fill="x", pady=(2, 0))

        # Аккаунт
        box = card("Аккаунт")
        note(box, f"User ID: {result['user_id']}", TEXT)
        note(box, "Токен получен и будет подставлен в поле «OAuth Token».")

        # Метрика
        box = card("Счётчик Метрики")
        counters = result.get("counters") or []
        self.counter_map = {"— не менять —": ""}
        for c in counters:
            self.counter_map[f"{c['id']} — {c['name'] or c['site'] or 'без названия'}"] = c["id"]
        values = list(self.counter_map)
        default = values[1] if len(counters) == 1 else values[0]
        self.counter_var = ctk.StringVar(value=default)
        if counters:
            ctk.CTkOptionMenu(box, values=values, variable=self.counter_var, width=480, height=32,
                              fg_color=SURFACE_2, button_color=BORDER, button_hover_color=accent,
                              text_color=TEXT, dropdown_text_color=TEXT).pack(anchor="w", pady=(2, 0))
            note(box, f"Найдено счётчиков: {len(counters)}")
        else:
            note(box, result.get("counters_note") or "Счётчики не найдены.", WARN)

        # Sitemap и контакты
        box = card("Sitemap и страница контактов")
        ctk.CTkLabel(box, text="Путь к sitemap", font=font(12, "bold"), text_color=TEXT, anchor="w").pack(fill="x")
        self.sitemap_entry = ContextMenuEntry(box, height=32, font=font(12), fg_color=SURFACE_2,
                                              border_width=1, border_color=BORDER, text_color=TEXT)
        self.sitemap_entry.insert(0, result.get("sitemap_path") or "")
        self.sitemap_entry.pack(fill="x", pady=(2, 0))
        note(box, "Найден у ваших сайтов." if result.get("sitemap_path") else "Не найден — поле останется прежним.",
             MUTED if result.get("sitemap_path") else WARN)
        ctk.CTkLabel(box, text="Слово из страницы контактов", font=font(12, "bold"), text_color=TEXT,
                     anchor="w").pack(fill="x", pady=(8, 0))
        self.contact_entry = ContextMenuEntry(box, height=32, font=font(12), fg_color=SURFACE_2,
                                              border_width=1, border_color=BORDER, text_color=TEXT)
        self.contact_entry.insert(0, result.get("contact_word") or "")
        self.contact_entry.pack(fill="x", pady=(2, 0))
        note(box, "Найдено по ссылке «Контакты» на сайте — проверьте." if result.get("contact_word")
             else "Не удалось определить — поле останется прежним.",
             MUTED if result.get("contact_word") else WARN)

        # Сайты
        hosts = result.get("hosts") or []
        box = card(f"Поддомены и города (сайтов в аккаунте: {len(hosts)})")
        self.groups = {}
        counts = {}
        for h in hosts:
            counts.setdefault(ya.base_domain(h["host"]), []).append(h)
        ordered = sorted(counts.items(), key=lambda kv: -len(kv[1]))
        if not ordered:
            note(box, "Сайты не найдены.", WARN)
        for i, (domain, items) in enumerate(ordered[:40]):
            verified = sum(1 for h in items if h.get("verified") is True)
            var = ctk.BooleanVar(value=(i == 0))
            self.groups[domain] = var
            ctk.CTkCheckBox(box, text=f"{domain} — {len(items)} сайтов (подтверждено {verified})", variable=var,
                            command=self.refresh_summary, fg_color=accent, hover_color=darken(accent, 0.15),
                            checkmark_color=ON_ACCENT, text_color=TEXT, font=font(12)).pack(anchor="w", pady=3)
        if len(ordered) > 40:
            note(box, f"Показаны 40 крупнейших групп из {len(ordered)}.")

        seg_kw = dict(font=font(12), height=30, fg_color=SURFACE_2, unselected_color=SURFACE_2,
                      selected_color=accent, selected_hover_color=accent, unselected_hover_color=BORDER,
                      text_color=TEXT)
        ctk.CTkLabel(box, text="Какие сайты брать", font=font(12, "bold"), text_color=TEXT, anchor="w").pack(
            fill="x", pady=(10, 2))
        self.filter_seg = ctk.CTkSegmentedButton(
            box, values=["Все", "Только подтверждённые", "Только неподтверждённые"],
            command=lambda _=None: self.refresh_summary(), **seg_kw)
        self.filter_seg.set("Все")
        self.filter_seg.pack(anchor="w")
        ctk.CTkLabel(box, text="Что сделать со списком", font=font(12, "bold"), text_color=TEXT, anchor="w").pack(
            fill="x", pady=(10, 2))
        self.mode_seg = ctk.CTkSegmentedButton(box, values=["Заменить список", "Добавить к списку"], **seg_kw)
        self.mode_seg.set("Заменить список")
        self.mode_seg.pack(anchor="w")

        self.skip_main_var = ctk.BooleanVar(value=True)
        self.cities_var = ctk.BooleanVar(value=True)
        for var, text in [(self.skip_main_var, "Не включать главные домены и www (только поддомены)"),
                          (self.cities_var, "Подобрать города по названиям поддоменов")]:
            ctk.CTkCheckBox(box, text=text, variable=var, command=self.refresh_summary, fg_color=accent,
                            hover_color=darken(accent, 0.15), checkmark_color=ON_ACCENT, text_color=TEXT,
                            font=font(12)).pack(anchor="w", pady=(8, 0))
        self.summary = ctk.CTkLabel(box, text="", font=font(12, "bold"), text_color=OK, anchor="w")
        self.summary.pack(fill="x", pady=(10, 0))
        self.refresh_summary()

        self.after(150, lambda: (self.lift(), self.focus_force()))

    def selected_hosts(self):
        chosen = {d for d, var in self.groups.items() if var.get()}
        mode = self.filter_seg.get()
        out = []
        for h in self.result.get("hosts") or []:
            if ya.base_domain(h["host"]) not in chosen:
                continue
            if mode == "Только подтверждённые" and h.get("verified") is not True:
                continue
            if mode == "Только неподтверждённые" and h.get("verified") is not False:
                continue
            if self.skip_main_var.get() and slug_from_host(h["host"]) is None:
                continue
            out.append(h["host"])
        return out

    def refresh_summary(self):
        self.summary.configure(text=f"Будет подставлено поддоменов: {len(self.selected_hosts())}")

    def apply(self):
        values = {
            "token": self.result["token"],
            "user_id": self.result["user_id"],
            "counter_id": self.counter_map.get(self.counter_var.get(), ""),
            "sitemap_path": self.sitemap_entry.get().strip(),
            "contact_word": self.contact_entry.get().strip(),
            "hosts": self.selected_hosts(),
            "mode": "replace" if self.mode_seg.get() == "Заменить список" else "append",
            "fill_cities": bool(self.cities_var.get()),
        }
        self.destroy()
        self.panel.apply_autofill(values)


PANELS = {"yandex": YandexDataPanel, "google": GoogleDataPanel, "bing": BingDataPanel}