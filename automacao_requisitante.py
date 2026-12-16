"""Automatiza o cadastro de Requisitante no Sistema Auditor via PyAutoGUI."""

from __future__ import annotations

import json
import re
import threading
import time
import ctypes
import sys
import os
import subprocess
import tempfile
import urllib.request
import webbrowser
import unicodedata
from ctypes import wintypes
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

APP_VERSION = "1.0.2"
APP_NAME = f"Automação de Requisitante — Auditor v{APP_VERSION}"
GITHUB_REPO = "JoseLuiz095/Automacao-Requisitante"
GITHUB_RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
GITHUB_RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases/latest"
UPDATE_CHECK_INTERVAL_MS = 10 * 60 * 1000
APP_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ASSET_DIR = APP_ROOT / "assets"
DATA_DIR = Path.home() / "AppData" / "Local" / "AutomacaoRequisitanteAuditor"
HISTORY_FILE = DATA_DIR / "historico.json"
REFERENCE_SIZE = (1920, 1080)
CLICK_SETTLE = 0.45
BRANCH_LOAD_SETTLE = 4.0

# Ordem transcrita do print enviado. O intervalo selecionado é inclusivo.
BRANCHES = [
    ("01 01", "LINHARES PARTICIPACOES"),
    ("01 02", "EUNAPOLIS"),
    ("02 03", "PORTO SEGURO CENTRO"),
    ("02 04", "RIO BANANAL"),
    ("02 05", "SOORETAMA"),
    ("02 06", "COLATINA"),
    ("02 07", "SANTA TERESA"),
    ("02 08", "JAGUARE"),
    ("02 09", "SAO MATEUS"),
    ("02 10", "SANTA MARIA"),
    ("02 11", "JOAO NEIVA"),
    ("02 12", "LINHARES CENTRO"),
    ("02 13", "ARACRUZ"),
    ("02 14", "PORTO SEGURO BAIANAO"),
    ("02 15", "CD LINHARES"),
    ("02 16", "TEIXEIRA DE FREITAS"),
    ("02 17", "LINHARES 02"),
    ("02 19", "E-COMMERCE BA"),
    ("02 20", "E-COMMERCE ES"),
    ("02 21", "NOVA VENECIA"),
    ("02 22", "BAIXO GUANDU"),
    ("02 23", "IBATIBA"),
    ("02 25", "CD TEIXEIRA - BA"),
    ("02 26", "ITAMARAJU"),
    ("02 27", "CD EUNAPOLIS - BA"),
    ("02 28", "CD NOVA BETANIA"),
    ("02 29", "CD POLO MOVELEIRO"),
    ("03 01", "LINHARES LOGISTICA ES"),
    ("03 02", "LINHARES LOGISTICA BA"),
    ("03 03", "LINHARES LOGISTICA MOVELEIRA"),
    ("09 01", "CONTISA"),
    ("12 01", "W ATACADO"),
    ("13 01", "LEAU MOVEIS"),
    ("14 01", "VEDA MOVEIS - ES"),
    ("14 02", "VEDA MOVEIS - BA"),
    ("14 03", "VEDA MOVEIS - TO"),
    ("15 01", "SENA"),
    ("16 01", "CM EUNAPOLIS"),
    ("16 02", "CM LINHARES"),
    ("17 01", "LN MONTAGEM E SRV"),
    ("18 01", "MM MONTAGEM E SERVICO"),
]
BRANCH_LABELS = [f"{code} - {name}" for code, name in BRANCHES]
BRANCH_CODES = [code for code, _ in BRANCHES]


class RequisitanteApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        self.geometry("860x835")
        self.minsize(800, 780)
        self.configure(bg="#eef2f7")
        self.start_branch_var = tk.StringVar()
        self.end_branch_var = tk.StringVar()
        self.code_var = tk.StringVar()
        self.section_var = tk.StringVar()
        self.check_var = tk.BooleanVar(value=True)
        self.preview_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Preencha os dados e revise o intervalo antes de iniciar.")
        self._build()
        for var in (self.start_branch_var, self.end_branch_var, self.code_var, self.section_var, self.check_var):
            var.trace_add("write", self._update_preview)
        self._update_preview()
        self._latest_release = None
        self._update_check_running = False
        self.after(2500, self._check_for_updates)

    def _build(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background="#eef2f7")
        style.configure("Card.TFrame", background="#ffffff")
        style.configure("TLabel", background="#eef2f7", foreground="#233044", font=("Segoe UI", 10))
        style.configure("Card.TLabel", background="#ffffff", foreground="#233044", font=("Segoe UI", 10))
        style.configure("Title.TLabel", background="#eef2f7", foreground="#14345b", font=("Segoe UI", 21, "bold"))
        style.configure("Subtitle.TLabel", background="#eef2f7", foreground="#53657b", font=("Segoe UI", 10))
        style.configure("Section.TLabel", background="#ffffff", foreground="#17365d", font=("Segoe UI", 12, "bold"))
        style.configure("Hint.TLabel", background="#ffffff", foreground="#64748b", font=("Segoe UI", 9))
        style.configure("TButton", font=("Segoe UI", 10), padding=(12, 8))
        style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"), padding=(14, 9))
        style.configure("TEntry", padding=7)
        style.configure("TCombobox", padding=7)

        outer = ttk.Frame(self, padding=(26, 22))
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Cadastro de requisitante", style="Title.TLabel").pack(anchor="w")
        ttk.Label(outer, text=f"Auditor • automação assistida por PyAutoGUI • versão {APP_VERSION}", style="Subtitle.TLabel").pack(anchor="w", pady=(3, 16))

        branch_card = ttk.Frame(outer, style="Card.TFrame", padding=17)
        branch_card.pack(fill="x", pady=(0, 12))
        ttk.Label(branch_card, text="1. Selecione o intervalo de filiais", style="Section.TLabel").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        ttk.Label(branch_card, text="Filial inicial", style="Card.TLabel").grid(row=1, column=0, sticky="w")
        ttk.Label(branch_card, text="Filial final (incluída)", style="Card.TLabel").grid(row=1, column=2, sticky="w")
        self.start_combo = ttk.Combobox(branch_card, textvariable=self.start_branch_var, values=BRANCH_LABELS, state="readonly")
        self.start_combo.grid(row=2, column=0, sticky="ew", padx=(0, 10), pady=(4, 8))
        ttk.Label(branch_card, text="até", style="Card.TLabel").grid(row=2, column=1, padx=4)
        self.end_combo = ttk.Combobox(branch_card, textvariable=self.end_branch_var, values=BRANCH_LABELS, state="readonly")
        self.end_combo.grid(row=2, column=2, sticky="ew", padx=(10, 0), pady=(4, 8))
        ttk.Label(branch_card, text="A ordem segue exatamente a lista de filiais enviada. Para uma filial só, selecione-a nos dois campos.", style="Hint.TLabel").grid(row=3, column=0, columnspan=3, sticky="w")
        branch_card.columnconfigure(0, weight=1)
        branch_card.columnconfigure(2, weight=1)

        data_card = ttk.Frame(outer, style="Card.TFrame", padding=17)
        data_card.pack(fill="x", pady=(0, 12))
        ttk.Label(data_card, text="2. Preencha os dados do requisitante", style="Section.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        ttk.Label(data_card, text="Código do requisitante *", style="Card.TLabel").grid(row=1, column=0, sticky="w")
        ttk.Label(data_card, text="Código da seção (opcional)", style="Card.TLabel").grid(row=1, column=1, sticky="w", padx=(14, 0))
        ttk.Entry(data_card, textvariable=self.code_var).grid(row=2, column=0, sticky="ew", pady=(4, 10), padx=(0, 14))
        ttk.Entry(data_card, textvariable=self.section_var).grid(row=2, column=1, sticky="ew", pady=(4, 10), padx=(14, 0))
        ttk.Checkbutton(data_card, text="Marcar ‘Somente requisitar para este requisitante quando seu usuário estiver logado’", variable=self.check_var).grid(row=3, column=0, columnspan=2, sticky="w")
        data_card.columnconfigure(0, weight=1)
        data_card.columnconfigure(1, weight=1)

        preview_card = ttk.Frame(outer, style="Card.TFrame", padding=17)
        preview_card.pack(fill="x", pady=(0, 12))
        ttk.Label(preview_card, text="3. Prévia antes da automação", style="Section.TLabel").pack(anchor="w", pady=(0, 7))
        ttk.Label(preview_card, textvariable=self.preview_var, style="Card.TLabel", justify="left", wraplength=770).pack(anchor="w")
        ttk.Label(preview_card, text="Padrões do vídeo: situação Ativo; almoxarifados, origem, destino e operações em branco.", style="Hint.TLabel", wraplength=770).pack(anchor="w", pady=(8, 0))

        flow = ttk.Frame(outer, style="Card.TFrame", padding=15)
        flow.pack(fill="x")
        ttk.Label(flow, text="Como o bot vai executar", style="Section.TLabel").pack(anchor="w", pady=(0, 5))
        ttk.Label(flow, text=(
            "Sistemas → Produtos → Diversos → seleciona cada filial → aba Requisitante → preenche os dados.\n"
            "Você revisa cada filial. O bot trata a confirmação do Auditor; códigos já cadastrados são ignorados e o fluxo continua."
        ), style="Card.TLabel", wraplength=770).pack(anchor="w")

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(14, 8))
        self.start_button = ttk.Button(buttons, text="Iniciar automação", style="Primary.TButton", command=self.start)
        self.start_button.pack(side="left")
        ttk.Button(buttons, text="Limpar", command=self.clear).pack(side="left", padx=8)
        ttk.Button(buttons, text="Histórico", command=self.show_history).pack(side="right")
        ttk.Label(outer, textvariable=self.status_var, style="Subtitle.TLabel", wraplength=800).pack(anchor="w")
        update_row = ttk.Frame(outer)
        update_row.pack(fill="x", pady=(5, 0))
        self.update_status_var = tk.StringVar(value="Atualizações: aguardando consulta ao GitHub.")
        ttk.Label(update_row, textvariable=self.update_status_var, style="Subtitle.TLabel", wraplength=650).pack(side="left", anchor="w")
        self.update_button = ttk.Button(update_row, text="Ver atualização", command=self._open_update, state="disabled")
        self.update_button.pack(side="right")

    def _selected_range(self):
        start_label = self.start_branch_var.get()
        end_label = self.end_branch_var.get()
        if start_label not in BRANCH_LABELS or end_label not in BRANCH_LABELS:
            return []
        start = BRANCH_LABELS.index(start_label)
        end = BRANCH_LABELS.index(end_label)
        if end < start:
            return []
        return [{"code": BRANCH_CODES[i], "label": BRANCH_LABELS[i]} for i in range(start, end + 1)]

    def _update_preview(self, *_):
        branches = self._selected_range()
        if not branches:
            range_text = "Selecione uma faixa válida de filiais (a filial final deve estar depois ou igual à inicial)."
        else:
            names = [branch["label"] for branch in branches]
            shown = names if len(names) <= 5 else names[:3] + ["…"] + names[-1:]
            range_text = f"{len(branches)} filial(is): " + " → ".join(shown)
        code = self.code_var.get().strip() or "(não informado)"
        section = self.section_var.get().strip() or "(em branco)"
        check = "marcado" if self.check_var.get() else "desmarcado"
        self.preview_var.set(f"{range_text}\nRequisitante: {code}   •   Seção: {section}   •   Checkbox: {check}")

    def clear(self):
        self.start_branch_var.set("")
        self.end_branch_var.set("")
        self.code_var.set("")
        self.section_var.set("")
        self.check_var.set(True)
        self.status_var.set("Preencha os dados e revise o intervalo antes de iniciar.")

    def start(self):
        branches = self._selected_range()
        code = self.code_var.get().strip()
        section = self.section_var.get().strip()
        if not branches or not code:
            messagebox.showwarning("Dados incompletos", "Selecione filial inicial e final em uma ordem válida e informe o código do requisitante.", parent=self)
            return
        if not code.isascii() or not code.isalnum() or (section and (not section.isascii() or not section.isalnum())):
            messagebox.showwarning("Formato não suportado", "Use letras sem acento e números nos campos que o bot digita.", parent=self)
            return
        branch_names = "\n".join(f"• {item['label']}" for item in branches)
        summary = (f"Filiais ({len(branches)}):\n{branch_names}\n\nCódigo do requisitante: {code}\n"
                   f"Seção: {section or '(em branco)'}\nSituação: Ativo\nCheckbox: {'marcado' if self.check_var.get() else 'desmarcado'}\n\n"
                   "O mesmo cadastro será repetido em cada filial. O Auditor ficará aguardando sua revisão e confirmação em cada etapa. Iniciar?")
        if not messagebox.askokcancel("Confirme os dados", summary, parent=self):
            return
        if not messagebox.askokcancel("Prepare o Auditor", "Deixe o Auditor na tela principal, sem menus abertos.\n\nDurante a execução, não use o mouse nem o teclado até o bot pausar para revisão.", parent=self):
            return
        self.start_button.configure(state="disabled")
        self.status_var.set("Aguardando 5 segundos para iniciar...")
        self.iconify()
        threading.Thread(target=self._run_sequence, args=(branches, code, section, self.check_var.get()), daemon=True).start()

    @staticmethod
    def _click(pyautogui, x, y):
        pyautogui.click(x, y)
        time.sleep(CLICK_SETTLE)

    def _dismiss_empty_search(self, pyautogui):
        dialog = self._wait_dialog("Informação", timeout=1.5)
        if dialog is None:
            return False
        # Nesta janela o texto é desenhado pelo Auditor e pode não aparecer
        # na enumeração dos controles filhos; o título e o botão OK são legíveis.
        if not any(caption.replace("&", "").strip().casefold() == "ok" for _, caption, _ in dialog[3]):
            raise RuntimeError("O Auditor abriu uma janela Informação sem um botão OK reconhecível.")
        if not self._click_dialog_button(dialog, "OK", pyautogui):
            raise RuntimeError("O Auditor informou que a pesquisa não encontrou registros, mas não localizei o OK.")
        if not self._wait_dialog_closed("Informação", timeout=10):
            raise RuntimeError("A mensagem de pesquisa sem registros não fechou após o OK.")
        time.sleep(0.5)
        return True

    def _open_branch(self, pyautogui, branch):
        if not self._click_template(pyautogui, "menu_sistemas.png", region=(0, 0, 180, 50), timeout=5):
            raise RuntimeError("Não localizei visualmente o menu Sistemas do Auditor.")
        if not self._click_template(pyautogui, "menu_produtos.png", region=(0, 35, 220, 280), timeout=4):
            raise RuntimeError("Não localizei visualmente Produtos no menu Sistemas.")
        if not self._click_template(pyautogui, "menu_diversos.png", region=(150, 370, 330, 150), timeout=4):
            raise RuntimeError("Não localizei visualmente Diversos no submenu Produtos.")
        if not self._wait_dialog("Configuração de abertura", timeout=25):
            raise RuntimeError("O diálogo de seleção da filial não apareceu após abrir Produtos → Diversos.")
        dialog = self._wait_dialog("Configuração de abertura", timeout=1)
        dialog_region = self._window_rect(dialog[0])
        select_label = self._locate_template(pyautogui, "config_seleciona.png", region=dialog_region, timeout=5)
        if not select_label:
            raise RuntimeError("Não localizei visualmente o campo de seleção da filial.")
        pyautogui.click(select_label[0] + 200, select_label[1] + 9)
        time.sleep(CLICK_SETTLE)
        pyautogui.hotkey("ctrl", "a")
        pyautogui.write(branch["code"], interval=0.15)
        pyautogui.press("enter")
        time.sleep(0.5)
        if not self._click_dialog_button(dialog, "OK", pyautogui):
            raise RuntimeError("Não localizei o botão OK da configuração de abertura da filial.")
        if not self._wait_dialog_closed("Configuração de abertura", timeout=15):
            raise RuntimeError(f"A tela de abertura da filial {branch['label']} não terminou de carregar.")
        time.sleep(BRANCH_LOAD_SETTLE)

    def _fill_requisitante(self, pyautogui, code, section, checked):
        if not self._click_template(pyautogui, "tab_requisitante.png", region=(0, 35, 1800, 160), timeout=5):
            raise RuntimeError("Não localizei visualmente a aba Requisitante na tela do Auditor.")
        self._dismiss_empty_search(pyautogui)
        if not self._click_template(pyautogui, "btn_incluir.png", region=(0, 900, 500, 150), timeout=5):
            raise RuntimeError("Não localizei visualmente o botão + para incluir o requisitante.")
        label = self._locate_template(pyautogui, "label_requisitante.png", region=(0, 35, 1700, 650), timeout=6)
        if not label:
            raise RuntimeError("Não localizei visualmente o campo Requisitante no formulário do Auditor.")
        label_x, label_y = label[0], label[1]
        pyautogui.click(label_x + 135, label_y + 10)  # código, relativo ao rótulo localizado
        time.sleep(CLICK_SETTLE)
        pyautogui.hotkey("ctrl", "a")
        pyautogui.write(code, interval=0.06)
        duplicate = self._find_duplicate_dialog(timeout=1.5)
        if duplicate:
            return duplicate
        time.sleep(0.8)  # aguarda a validação e o carregamento do nome
        if section:
            pyautogui.click(label_x + 140, label_y + 34)
            time.sleep(CLICK_SETTLE)
            pyautogui.write(section, interval=0.06)
        pyautogui.click(label_x + 132, label_y + 55)  # situação
        time.sleep(CLICK_SETTLE)
        pyautogui.write("Ativo", interval=0.12)
        pyautogui.press("enter")
        if not checked:
            pyautogui.click(label_x + 10, label_y + 79)
            time.sleep(CLICK_SETTLE)
        return self._find_duplicate_dialog(timeout=1.0)

    def _confirm_requisitante_row(self, pyautogui, branch):
        # O V vermelho da barra do Auditor confirma a linha recém-incluída.
        region = (0, 970, 260, 55)
        # Os ícones ativo e inativo têm o mesmo formato; a cor é o que diferencia
        # o V vermelho habilitado do V cinza desabilitado.
        match = self._locate_template(
            pyautogui, "check_ativo.png", region=region, timeout=6,
            threshold=0.76, color=True,
        )
        if not match:
            raise RuntimeError(f"Não localizei o V ativo para gravar o requisitante na filial {branch['label']}.")
        x, y, width, height, _ = match
        pyautogui.click(x + width // 2, y + height // 2)
        deadline = time.monotonic() + 8
        inactive_polls = 0
        while time.monotonic() < deadline:
            active_again = self._template_match(
                pyautogui, "check_ativo.png", region, threshold=0.76, color=True
            )
            if active_again is None:
                inactive_polls += 1
                if inactive_polls >= 3:
                    return
            else:
                inactive_polls = 0
            time.sleep(0.35)
        raise RuntimeError(f"Cliquei no V, mas ele continuou ativo na filial {branch['label']}. Não vou fechar o formulário para evitar perder a linha.")

    @staticmethod
    def _visible_windows():
        """Enumera janelas Win32 sem pywinauto/pywin32 (evita falha de win32ui)."""
        if __import__("sys").platform != "win32":
            raise RuntimeError("A detecção de janelas do Auditor só funciona no Windows.")
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        enum_windows = user32.EnumWindows
        enum_callback = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        enum_windows.argtypes = [enum_callback, wintypes.LPARAM]
        enum_windows.restype = wintypes.BOOL
        get_text = user32.GetWindowTextW
        get_text.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        get_text.restype = ctypes.c_int
        get_class = user32.GetClassNameW
        get_class.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        get_class.restype = ctypes.c_int
        is_visible = user32.IsWindowVisible
        is_visible.argtypes = [wintypes.HWND]
        is_visible.restype = wintypes.BOOL
        enum_children = user32.EnumChildWindows
        enum_children.argtypes = [wintypes.HWND, enum_callback, wintypes.LPARAM]
        enum_children.restype = wintypes.BOOL
        results = []

        def read_text(hwnd):
            buf = ctypes.create_unicode_buffer(512)
            get_text(hwnd, buf, len(buf))
            return buf.value.strip()

        def read_class(hwnd):
            buf = ctypes.create_unicode_buffer(128)
            get_class(hwnd, buf, len(buf))
            return buf.value.strip()

        def top_callback(hwnd, _):
            if not is_visible(hwnd):
                return True
            title, class_name = read_text(hwnd), read_class(hwnd)
            children = []
            def child_callback(child, __):
                caption = read_text(child)
                if caption:
                    children.append((child, caption, read_class(child)))
                return True
            enum_children(hwnd, enum_callback(child_callback), 0)
            results.append((hwnd, title, class_name, children))
            return True

        enum_windows(enum_callback(top_callback), 0)
        return results

    @staticmethod
    def _dialog_text(dialog):
        return " ".join([dialog[1]] + [caption for _, caption, _ in dialog[3]]).strip()

    @staticmethod
    def _window_rect(hwnd):
        rect = wintypes.RECT()
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        get_rect = user32.GetWindowRect
        get_rect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        get_rect.restype = wintypes.BOOL
        if not get_rect(hwnd, ctypes.byref(rect)):
            raise OSError(ctypes.get_last_error(), "Não foi possível obter a posição da janela do Auditor.")
        return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top

    @staticmethod
    def _template_match(pyautogui, template_name, region, threshold=0.76, color=False):
        import cv2
        import numpy as np
        template_path = ASSET_DIR / template_name
        template = cv2.imread(str(template_path), cv2.IMREAD_COLOR if color else cv2.IMREAD_GRAYSCALE)
        if template is None:
            return None
        shot = pyautogui.screenshot(region=region)
        screen = np.asarray(shot)
        if color:
            screen = cv2.cvtColor(screen, cv2.COLOR_RGB2BGR)
        else:
            screen = cv2.cvtColor(screen, cv2.COLOR_RGB2GRAY)
        if screen.shape[0] < template.shape[0] or screen.shape[1] < template.shape[1]:
            return None
        result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
        _, score, _, location = cv2.minMaxLoc(result)
        if score < threshold:
            return None
        left, top, _, _ = region
        return (left + location[0], top + location[1], template.shape[1], template.shape[0], score)

    @classmethod
    def _locate_template(cls, pyautogui, template_name, region, timeout=4, threshold=0.76, color=False):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            match = cls._template_match(pyautogui, template_name, region, threshold, color=color)
            if match:
                return match
            time.sleep(0.25)
        return None

    @classmethod
    def _click_template(cls, pyautogui, template_name, region, timeout=4, threshold=0.76):
        match = cls._locate_template(pyautogui, template_name, region, timeout, threshold)
        if not match:
            return False
        x, y, width, height, _ = match
        pyautogui.click(x + width // 2, y + height // 2)
        time.sleep(CLICK_SETTLE)
        return True

    @staticmethod
    def _is_save_confirmation(dialog):
        # O Auditor desenha a pergunta na janela; o EnumChildWindows só lê os botões.
        captions = {caption.replace("&", "").strip().casefold() for _, caption, _ in dialog[3]}
        return (
            "sim" in captions and "não" in captions and "cancela" in captions
            and any(value.startswith("sim p/") for value in captions)
            and any(value.startswith("não p/") for value in captions)
        )

    @staticmethod
    def _wait_dialog(title_part=None, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                for hwnd, title_text, class_name, children in RequisitanteApp._visible_windows():
                    title = title_text.casefold()
                    lowered_class = class_name.casefold()
                    if title_part is not None and title_part.casefold() in title:
                        return (hwnd, title_text, class_name, children)
                    if title_part is None and title and (lowered_class == "#32770" or "dialog" in lowered_class or "message" in lowered_class):
                        return (hwnd, title_text, class_name, children)
            except Exception:
                pass
            time.sleep(0.2)
        return None

    @staticmethod
    def _wait_dialog_closed(title_part, timeout=10):
        deadline = time.monotonic() + timeout
        absent_polls = 0
        while time.monotonic() < deadline:
            if RequisitanteApp._wait_dialog(title_part, timeout=0.2) is None:
                absent_polls += 1
                if absent_polls >= 3:
                    return True
            else:
                absent_polls = 0
            time.sleep(0.2)
        return False

    @staticmethod
    def _click_dialog_button(dialog, label, pyautogui):
        target = label.casefold()
        for hwnd, caption, class_name in dialog[3]:
            if caption.replace("&", "").strip().casefold() == target:
                left, top, width, height = RequisitanteApp._window_rect(hwnd)
                pyautogui.click(left + width // 2, top + height // 2)
                time.sleep(CLICK_SETTLE)
                return True
        templates = {"sim": "btn_sim.png", "não": "btn_nao.png", "ok": "btn_config_ok.png"}
        image_name = templates.get(target)
        if image_name:
            try:
                region = RequisitanteApp._window_rect(dialog[0])
                return RequisitanteApp._click_template(pyautogui, image_name, region, timeout=2)
            except Exception:
                return False
        return False

    @classmethod
    def _wait_checkmark_inactive(cls, pyautogui, timeout=25):
        deadline = time.monotonic() + timeout
        stable = 0
        region = (0, 970, 260, 55)
        while time.monotonic() < deadline:
            inactive = cls._template_match(pyautogui, "check_inativo.png", region, threshold=0.76, color=True)
            active = cls._template_match(pyautogui, "check_ativo.png", region, threshold=0.76, color=True)
            if inactive and not active:
                stable += 1
                if stable >= 3:
                    return True
            else:
                stable = 0
            time.sleep(0.4)
        return False

    def _find_duplicate_dialog(self, timeout=0.5):
        validation = self._wait_dialog("Verificação de dados", timeout=min(timeout, 0.2))
        if validation is not None:
            if self._is_duplicate_requisitante_message(self._dialog_text(validation)):
                return validation
            raise RuntimeError(f"O Auditor exibiu uma validação não reconhecida: {self._dialog_text(validation)[:300]}")
        return self._wait_duplicate_message_dialog(timeout=max(0, timeout - 0.2))

    @staticmethod
    def _is_duplicate_requisitante_message(text):
        normalized = unicodedata.normalize("NFKD", text.casefold())
        normalized = "".join(char for char in normalized if not unicodedata.combining(char))
        normalized = " ".join(normalized.split())
        duplicate_phrases = (
            "ja esta cadastrado",
            "ja cadastrado",
            "ja tem outro registro",
            "ja existe outro registro",
            "ja possui outro registro",
            "ja existe um registro",
            "registro ja existe",
            "registro ja cadastrado",
        )
        return any(phrase in normalized for phrase in duplicate_phrases)

    @classmethod
    def _wait_duplicate_message_dialog(cls, timeout=0.5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for dialog in cls._visible_windows():
                if cls._is_duplicate_requisitante_message(cls._dialog_text(dialog)):
                    return dialog
            time.sleep(0.2)
        return None

    def _discard_duplicate(self, pyautogui, dialog):
        dialog_title = dialog[1] or "Verificação de dados"
        if not self._click_dialog_button(dialog, "OK", pyautogui):
            raise RuntimeError("O Auditor informou que o requisitante já existe, mas o botão OK não foi localizado.")
        if not self._wait_dialog_closed(dialog_title, timeout=10):
            raise RuntimeError("A mensagem de duplicidade não fechou após o OK.")
        # Fecha a tentativa duplicada e descarta qualquer alteração pendente nessa filial.
        self._click(pyautogui, 1610, 62)
        save_dialog = self._wait_dialog("Confirmação", timeout=12)
        if save_dialog:
            if self._is_save_confirmation(save_dialog):
                if not self._click_dialog_button(save_dialog, "Não", pyautogui):
                    raise RuntimeError("Não foi possível descartar a inclusão duplicada no Auditor.")
                if not self._wait_dialog_closed("Confirmação", timeout=20):
                    raise RuntimeError("O Auditor não terminou de descartar a inclusão duplicada.")
                time.sleep(1.0)
            else:
                raise RuntimeError(f"O Auditor exibiu uma confirmação inesperada: {self._dialog_text(save_dialog)[:300]}")

    def _close_and_save_branch(self, pyautogui, branch):
        # Fechar o formulário dispara a validação do código e, se válido, o diálogo para salvar.
        self._click(pyautogui, 1610, 62)
        duplicate = self._wait_dialog("Verificação de dados", timeout=0.2)
        if duplicate is None:
            duplicate = self._wait_duplicate_message_dialog(timeout=1.3)
        if duplicate is not None:
            if self._is_duplicate_requisitante_message(self._dialog_text(duplicate)):
                self._discard_duplicate(pyautogui, duplicate)
                return "duplicate"
            raise RuntimeError(f"O Auditor exibiu uma validação não reconhecida: {self._dialog_text(duplicate)[:300]}")

        dialog = self._wait_dialog("Confirmação", timeout=15)
        if dialog is None:
            raise RuntimeError(f"O Auditor não apresentou a confirmação de gravação da filial {branch['label']}.")
        if self._is_save_confirmation(dialog):
            # O V já gravou a linha. Esta pergunta é sobre as alterações gerais da tabela.
            if not self._click_dialog_button(dialog, "Não p/ todos", pyautogui):
                raise RuntimeError("Localizei a confirmação do Auditor, mas não consegui clicar em Não p/ todos.")
            if not self._wait_dialog_closed("Confirmação", timeout=30):
                raise RuntimeError(f"O Auditor não encerrou a confirmação de gravação da filial {branch['label']}.")
            # O Auditor redesenha a barra de ferramentas de forma variável; a
            # imagem do V não é um critério confiável para interromper o lote.
            time.sleep(1.0)
            return "confirmed"

        raise RuntimeError(f"A janela Confirmação não corresponde ao salvamento esperado: {self._dialog_text(dialog)[:300]}")

    def _run_sequence(self, branches, code, section, checked):
        try:
            import pyautogui
            pyautogui.FAILSAFE = True
            screen = pyautogui.size()
            if tuple(screen) != REFERENCE_SIZE:
                raise RuntimeError(f"Resolução detectada: {screen.width}x{screen.height}. O fluxo foi mapeado para 1920x1080.")
            time.sleep(5)
            for branch in branches:
                self._open_branch(pyautogui, branch)
                duplicate = self._fill_requisitante(pyautogui, code, section, checked)
                if duplicate:
                    self._discard_duplicate(pyautogui, duplicate)
                    self._add_history(branch, code, section, "requisitante já cadastrado; filial ignorada")
                    continue
                review = {"approved": False}
                review_event = threading.Event()
                self.after(0, lambda b=branch, d=review, e=review_event: self._review_branch(b, code, section, checked, d, e))
                review_event.wait()
                if not review["approved"]:
                    self.after(0, lambda b=branch: self._stopped(f"Revisão cancelada na filial {b['label']}"))
                    return
                self._confirm_requisitante_row(pyautogui, branch)
                result = self._close_and_save_branch(pyautogui, branch)
                if result == "duplicate":
                    self._add_history(branch, code, section, "requisitante já cadastrado; filial ignorada")
                    continue
                self._add_history(branch, code, section, "linha confirmada pelo V; selecionado Não p/ todos; sequência continuada")
            self.after(0, self._finished)
        except Exception as exc:
            error = str(exc)
            self.after(0, lambda error=error: self._failed(error))

    def _review_branch(self, branch, code, section, checked, decision, event):
        self.deiconify()
        self.lift()
        self.status_var.set(f"Revise o cadastro na filial {branch['label']}.")
        details = (f"Filial: {branch['label']}\nCódigo: {code}\nSeção: {section or '(em branco)'}\n"
                   "Situação: Ativo\nAlmoxarifados/origem/destino/operações: em branco\n"
                   f"Checkbox: {'marcado' if checked else 'desmarcado'}\n\n"
                   "Confira o formulário do Auditor (Alt+Tab se necessário). Ao aprovar, o bot clica no V para gravar a linha, fecha o formulário e escolhe Não p/ todos no diálogo seguinte.")
        decision["approved"] = messagebox.askyesno("Revisar antes de gravar", details, parent=self)
        if decision["approved"]:
            self.iconify()
        event.set()

    def _add_history(self, branch, code, section, status):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        history = self._read_history()
        history.append({
            "data_hora": datetime.now().astimezone().isoformat(timespec="seconds"),
            "filial": branch["label"], "requisitante": code, "secao": section,
            "status": status,
        })
        HISTORY_FILE.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")

    def _stopped(self, text):
        self.deiconify()
        self.lift()
        self.start_button.configure(state="normal")
        self.status_var.set(text + ". Confira o Auditor antes de reiniciar.")

    def _finished(self):
        self.deiconify()
        self.lift()
        self.start_button.configure(state="normal")
        self.status_var.set("Processamento das filiais selecionadas concluído.")
        messagebox.showinfo("Finalizado", "O bot percorreu o intervalo e você confirmou a gravação em cada filial. Confira no Auditor.", parent=self)

    def _failed(self, error):
        self.deiconify()
        self.lift()
        self.start_button.configure(state="normal")
        self.status_var.set("Fluxo interrompido. Verifique o Auditor antes de continuar.")
        messagebox.showerror("Fluxo interrompido", f"{error}\n\nConfira a tela do Auditor. A filial atual pode ter ficado parcialmente preenchida.", parent=self)

    @staticmethod
    def _read_history():
        try:
            return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []

    def show_history(self):
        win = tk.Toplevel(self)
        win.title("Histórico de cadastros")
        win.geometry("720x380")
        tree = ttk.Treeview(win, columns=("data", "filial", "requisitante", "secao", "status"), show="headings")
        for col, title, width in (("data", "Data/hora", 150), ("filial", "Filial", 190), ("requisitante", "Requisitante", 115), ("secao", "Seção", 80), ("status", "Resultado", 180)):
            tree.heading(col, text=title)
            tree.column(col, width=width, anchor="w")
        tree.pack(fill="both", expand=True, padx=12, pady=12)
        for item in reversed(self._read_history()):
            tree.insert("", "end", values=(item.get("data_hora"), item.get("filial"), item.get("requisitante"), item.get("secao"), item.get("status")))

    @staticmethod
    def _version_key(value):
        parts = tuple(int(part) for part in re.findall(r"\d+", str(value)))
        return parts or (0,)

    def _check_for_updates(self):
        if self._update_check_running:
            self.after(UPDATE_CHECK_INTERVAL_MS, self._check_for_updates)
            return
        self._update_check_running = True
        self.update_status_var.set("Atualizações: verificando no GitHub…")
        threading.Thread(target=self._fetch_latest_release, daemon=True).start()

    def _fetch_latest_release(self):
        try:
            request = urllib.request.Request(
                GITHUB_RELEASE_API,
                headers={"Accept": "application/vnd.github+json", "User-Agent": "Automacao-Requisitante"},
            )
            with urllib.request.urlopen(request, timeout=8) as response:
                release = json.loads(response.read().decode("utf-8"))
            tag = str(release.get("tag_name", "")).lstrip("vV")
            if not tag:
                raise ValueError("A versão da publicação não foi informada pelo GitHub.")
            asset = next((item for item in release.get("assets", []) if item.get("name") == "AutomacaoRequisitanteAuditor.exe"), None)
            result = {"version": tag, "url": release.get("html_url") or GITHUB_RELEASES_URL, "asset": asset}
            current = self._version_key(APP_VERSION)
            latest = self._version_key(tag)
            width = max(len(current), len(latest))
            current += (0,) * (width - len(current))
            latest += (0,) * (width - len(latest))
            has_update = latest > current
            self.after(0, lambda r=result, available=has_update: self._show_update_status(r, available))
        except Exception:
            self.after(0, self._show_update_unavailable)

    def _show_update_status(self, release, available):
        self._update_check_running = False
        self._latest_release = release
        if available:
            self.update_status_var.set(f"Atualização v{release['version']} disponível no GitHub.")
            self.update_button.configure(text="Atualizar aplicativo", state="normal")
        else:
            self.update_status_var.set(f"Aplicativo atualizado (v{APP_VERSION}).")
            self.update_button.configure(text="Verificar atualização", state="normal")
        self.after(UPDATE_CHECK_INTERVAL_MS, self._check_for_updates)

    def _show_update_unavailable(self):
        self._update_check_running = False
        self.update_status_var.set("Não foi possível consultar o GitHub agora; nova tentativa em 10 minutos.")
        self.update_button.configure(text="Verificar atualização", state="normal")
        self.after(UPDATE_CHECK_INTERVAL_MS, self._check_for_updates)

    def _open_update(self):
        release = self._latest_release
        if not release:
            self._check_for_updates()
            return
        if self._version_key(release["version"]) <= self._version_key(APP_VERSION):
            self._check_for_updates()
            return
        if not getattr(sys, "frozen", False):
            webbrowser.open(release["url"])
            messagebox.showinfo("Atualização disponível", "Abra a publicação do GitHub para baixar o executável e instale-o sobre a versão atual.", parent=self)
            return
        asset = release.get("asset")
        if not asset or not asset.get("browser_download_url"):
            webbrowser.open(release["url"])
            messagebox.showinfo("Atualização disponível", "A publicação ainda não contém o executável. Abra a página do GitHub para acompanhar a versão.", parent=self)
            return
        if messagebox.askyesno("Atualizar aplicativo", f"Baixar e instalar a versão {release['version']} agora? O aplicativo será fechado e reaberto ao terminar.", parent=self):
            self.update_button.configure(state="disabled")
            self.update_status_var.set("Baixando a atualização…")
            threading.Thread(target=self._download_and_install_update, args=(asset["browser_download_url"],), daemon=True).start()

    def _download_and_install_update(self, download_url):
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            downloaded = DATA_DIR / "AutomacaoRequisitanteAuditor_nova.exe"
            request = urllib.request.Request(download_url, headers={"User-Agent": "Automacao-Requisitante"})
            with urllib.request.urlopen(request, timeout=60) as response, downloaded.open("wb") as output:
                while True:
                    block = response.read(1024 * 1024)
                    if not block:
                        break
                    output.write(block)
            if downloaded.stat().st_size < 1024 * 1024:
                raise RuntimeError("O arquivo baixado parece incompleto.")
            script = Path(tempfile.gettempdir()) / "atualizar_automacao_requisitante.ps1"
            script.write_text(
                "param([int]$TargetProcessId, [string]$AppPath, [string]$NewPath)\n"
                "while (Get-Process -Id $TargetProcessId -ErrorAction SilentlyContinue) { Start-Sleep -Milliseconds 500 }\n"
                "try { Copy-Item -LiteralPath $NewPath -Destination $AppPath -Force; Start-Process -FilePath $AppPath; Remove-Item -LiteralPath $NewPath -Force; Remove-Item -LiteralPath $PSCommandPath -Force }\n"
                "catch { Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show($_.Exception.Message, 'Falha ao atualizar'); exit 1 }\n",
                encoding="utf-8",
            )
            subprocess.Popen([
                "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                str(os.getpid()), sys.executable, str(downloaded),
            ], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.after(0, self.destroy)
        except Exception as exc:
            self.after(0, lambda error=str(exc): self._update_download_failed(error))

    def _update_download_failed(self, error):
        self.update_button.configure(state="normal")
        self.update_status_var.set("A atualização falhou. O aplicativo atual continua disponível.")
        messagebox.showerror("Falha na atualização", f"Não foi possível instalar a atualização:\n{error}", parent=self)


if __name__ == "__main__":
    RequisitanteApp().mainloop()
