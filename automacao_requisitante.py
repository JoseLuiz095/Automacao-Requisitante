"""Automatiza o cadastro de Requisitante no Sistema Auditor via PyAutoGUI."""

from __future__ import annotations

import csv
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
from tkinter import filedialog, messagebox, ttk

APP_VERSION = "1.0.7"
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
        self.geometry("960x880")
        self.minsize(760, 640)
        self.resizable(True, True)
        self.configure(bg="#eef2f7")
        self.start_branch_var = tk.StringVar()
        self.end_branch_var = tk.StringVar()
        self.code_var = tk.StringVar()
        self.section_var = tk.StringVar()
        self.check_var = tk.BooleanVar(value=True)
        self.preview_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Preencha os dados e revise o intervalo antes de iniciar.")
        self.progress_var = tk.DoubleVar(value=0)
        self.progress_summary_var = tk.StringVar(value="Nenhuma filial processada.")
        self.current_branch_var = tk.StringVar(value="O andamento do lote aparecerá aqui.")
        self._form_widgets = []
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
        style.configure("Header.TFrame", background="#17365d")
        style.configure("TLabel", background="#eef2f7", foreground="#233044", font=("Segoe UI", 10))
        style.configure("Card.TLabel", background="#ffffff", foreground="#233044", font=("Segoe UI", 10))
        style.configure("HeaderTitle.TLabel", background="#17365d", foreground="#ffffff", font=("Segoe UI", 21, "bold"))
        style.configure("HeaderSubtitle.TLabel", background="#17365d", foreground="#dce8f5", font=("Segoe UI", 10))
        style.configure("Version.TLabel", background="#274b73", foreground="#ffffff", font=("Segoe UI", 9, "bold"), padding=(9, 5))
        style.configure("Title.TLabel", background="#eef2f7", foreground="#14345b", font=("Segoe UI", 21, "bold"))
        style.configure("Subtitle.TLabel", background="#eef2f7", foreground="#53657b", font=("Segoe UI", 10))
        style.configure("Section.TLabel", background="#ffffff", foreground="#17365d", font=("Segoe UI", 12, "bold"))
        style.configure("Hint.TLabel", background="#ffffff", foreground="#64748b", font=("Segoe UI", 9))
        style.configure("TButton", font=("Segoe UI", 10), padding=(12, 8))
        style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"), padding=(14, 9))
        style.configure("TEntry", padding=7)
        style.configure("TCombobox", padding=7)
        style.configure("Horizontal.TProgressbar", troughcolor="#dbe4ef", background="#2474b5", thickness=12)

        shell = ttk.Frame(self)
        shell.pack(fill="both", expand=True)
        canvas = tk.Canvas(shell, bg="#eef2f7", highlightthickness=0)
        scrollbar = ttk.Scrollbar(shell, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        outer = ttk.Frame(canvas, padding=(22, 18))
        content_id = canvas.create_window((0, 0), window=outer, anchor="nw")
        outer.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(content_id, width=event.width))

        def scroll_form(event):
            hovered = self.winfo_containing(event.x_root, event.y_root)
            if hovered is not None and str(hovered).startswith(str(canvas)):
                canvas.yview_scroll(int(-event.delta / 120), "units")

        canvas.bind_all("<MouseWheel>", scroll_form)

        header = ttk.Frame(outer, style="Header.TFrame", padding=(18, 14))
        header.pack(fill="x", pady=(0, 12))
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="Cadastro de requisitante", style="HeaderTitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(header, text=f"Auditor • automação assistida • versão {APP_VERSION}", style="HeaderSubtitle.TLabel").grid(row=1, column=0, sticky="w", pady=(3, 0))
        ttk.Label(header, text=f"v{APP_VERSION}", style="Version.TLabel").grid(row=0, column=1, rowspan=2, sticky="e", padx=(12, 0))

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
        self.code_entry = ttk.Entry(data_card, textvariable=self.code_var)
        self.code_entry.grid(row=2, column=0, sticky="ew", pady=(4, 10), padx=(0, 14))
        self.section_entry = ttk.Entry(data_card, textvariable=self.section_var)
        self.section_entry.grid(row=2, column=1, sticky="ew", pady=(4, 10), padx=(14, 0))
        self.check_button = ttk.Checkbutton(
            data_card,
            text="Marcar ‘Somente requisitar para este requisitante quando seu usuário estiver logado’",
            variable=self.check_var,
        )
        self.check_button.grid(row=3, column=0, columnspan=2, sticky="w")
        self._form_widgets = [self.start_combo, self.end_combo, self.code_entry, self.section_entry, self.check_button]
        data_card.columnconfigure(0, weight=1)
        data_card.columnconfigure(1, weight=1)

        preview_card = ttk.Frame(outer, style="Card.TFrame", padding=17)
        preview_card.pack(fill="x", pady=(0, 12))
        ttk.Label(preview_card, text="3. Prévia antes da automação", style="Section.TLabel").pack(anchor="w", pady=(0, 7))
        ttk.Label(preview_card, textvariable=self.preview_var, style="Card.TLabel", justify="left", wraplength=840).pack(anchor="w")
        ttk.Label(preview_card, text="Padrões do vídeo: situação Ativo; almoxarifados, origem, destino e operações em branco.", style="Hint.TLabel", wraplength=840).pack(anchor="w", pady=(8, 0))

        flow = ttk.Frame(outer, style="Card.TFrame", padding=15)
        flow.pack(fill="x")
        ttk.Label(flow, text="Como o bot vai executar", style="Section.TLabel").pack(anchor="w", pady=(0, 5))
        ttk.Label(flow, text=(
            "Sistemas → Produtos → Diversos → seleciona cada filial → aba Requisitante → preenche e salva os dados.\n"
            "O lote salva e segue automaticamente. Duplicidades são registradas e ignoradas; alertas desconhecidos interrompem o fluxo para revisão."
        ), style="Card.TLabel", wraplength=840).pack(anchor="w")

        progress_card = ttk.Frame(outer, style="Card.TFrame", padding=15)
        progress_card.pack(fill="x", pady=(12, 0))
        ttk.Label(progress_card, text="Acompanhamento do lote", style="Section.TLabel").pack(anchor="w", pady=(0, 6))
        ttk.Label(progress_card, textvariable=self.progress_summary_var, style="Card.TLabel").pack(anchor="w")
        self.progress_bar = ttk.Progressbar(progress_card, orient="horizontal", mode="determinate", maximum=1, variable=self.progress_var)
        self.progress_bar.pack(fill="x", pady=(8, 5))
        ttk.Label(progress_card, textvariable=self.current_branch_var, style="Hint.TLabel", wraplength=840).pack(anchor="w")

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(14, 8))
        self.start_button = ttk.Button(buttons, text="Iniciar automação", style="Primary.TButton", command=self.start)
        self.start_button.pack(side="left")
        self.clear_button = ttk.Button(buttons, text="Limpar", command=self.clear)
        self.clear_button.pack(side="left", padx=8)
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
        self.progress_var.set(0)
        self.progress_bar.configure(maximum=1)
        self.progress_summary_var.set("Nenhuma filial processada.")
        self.current_branch_var.set("O andamento do lote aparecerá aqui.")

    def _set_form_enabled(self, enabled):
        for widget in self._form_widgets:
            if isinstance(widget, ttk.Combobox):
                widget.configure(state="readonly" if enabled else "disabled")
            else:
                widget.configure(state="normal" if enabled else "disabled")
        self.start_button.configure(state="normal" if enabled else "disabled")
        self.clear_button.configure(state="normal" if enabled else "disabled")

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
        summary = (
            f"Intervalo: {branches[0]['label']} até {branches[-1]['label']} ({len(branches)} filial(is))\n"
            f"Requisitante: {code}\nSeção: {section or '(em branco)'}\n"
            f"Situação: Ativo\nCheckbox: {'marcado' if self.check_var.get() else 'desmarcado'}\n\n"
            "O bot salvará cada filial e seguirá automaticamente; duplicidades serão ignoradas.\n"
            "Antes de iniciar, deixe o Auditor na tela principal e não use mouse/teclado durante o lote.\n\n"
            "Confirme somente o início do lote:"
        )
        if not messagebox.askokcancel("Revisar e iniciar", summary, parent=self):
            return
        self.progress_bar.configure(maximum=len(branches))
        self.progress_var.set(0)
        self.progress_summary_var.set(f"0 de {len(branches)} filiais processadas.")
        self.current_branch_var.set("Preparando o Auditor…")
        self._set_form_enabled(False)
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
        deadline = time.monotonic() + 6
        state, match, active_score, inactive_score = self._checkmark_state(pyautogui)
        while state != "active" and time.monotonic() < deadline:
            time.sleep(0.25)
            state, match, active_score, inactive_score = self._checkmark_state(pyautogui)
        if state != "active" or not match:
            raise RuntimeError(
                f"Não consegui confirmar que o V está habilitado na filial {branch['label']} "
                f"(estado={state}; vermelho={active_score}; cinza={inactive_score})."
            )
        x, y, width, height, _ = match
        pyautogui.click(x + width // 2, y + height // 2)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            duplicate = self._find_duplicate_dialog(timeout=0.15)
            if duplicate:
                return "duplicate", duplicate
            state, _, _, _ = self._checkmark_state(pyautogui)
            if state == "inactive":
                return "posted", None
            if state == "uncertain":
                time.sleep(0.25)
                continue
            time.sleep(0.25)

        state, _, active_score, inactive_score = self._checkmark_state(pyautogui)
        if state == "active":
            # O Auditor ainda mantém a linha pendente. O fechamento será feito
            # com confirmação automática de Sim, em vez de interromper o lote.
            return "pending", None
        raise RuntimeError(
            f"Não consegui identificar o estado da gravação na filial {branch['label']} "
            f"(estado={state}; vermelho={active_score}; cinza={inactive_score})."
        )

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
        while time.monotonic() < deadline:
            state, _, _, _ = cls._checkmark_state(pyautogui)
            if state == "inactive":
                stable += 1
                if stable >= 3:
                    return True
            else:
                stable = 0
            time.sleep(0.4)
        return False

    @classmethod
    def _checkmark_state(cls, pyautogui):
        """Classifica o V comparando os ícones vermelho e cinza na mesma barra."""
        region = (0, 970, 260, 55)
        active = cls._template_match(pyautogui, "check_ativo.png", region, threshold=0.68, color=True)
        inactive = cls._template_match(pyautogui, "check_inativo.png", region, threshold=0.68, color=True)
        active_score = active[4] if active else None
        inactive_score = inactive[4] if inactive else None
        margin = 0.04

        if active and (not inactive or active[4] >= inactive[4] + margin):
            return "active", active, active_score, inactive_score
        if inactive and (not active or inactive[4] >= active[4] + margin):
            return "inactive", inactive, active_score, inactive_score
        return "uncertain", None, active_score, inactive_score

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

    def _close_and_save_branch(self, pyautogui, branch, row_posted=True):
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
            if row_posted:
                # O V já postou a linha; esta confirmação se refere ao fechamento da tabela.
                if not self._click_dialog_button(dialog, "Não p/ todos", pyautogui):
                    raise RuntimeError("Localizei a confirmação do Auditor, mas não consegui clicar em Não p/ todos.")
            else:
                # Se o V continuou ativo, a linha ainda não foi postada. Salva
                # automaticamente na confirmação geral antes de seguir.
                saved = self._click_dialog_button(dialog, "Sim p/ todos", pyautogui)
                if not saved:
                    saved = self._click_dialog_button(dialog, "Sim", pyautogui)
                if not saved:
                    raise RuntimeError("A linha ficou pendente, mas não consegui confirmar Sim no Auditor.")
            if not self._wait_dialog_closed("Confirmação", timeout=30):
                raise RuntimeError(f"O Auditor não encerrou a confirmação de gravação da filial {branch['label']}.")
            time.sleep(1.0)
            return "confirmed" if row_posted else "saved"

        raise RuntimeError(f"A janela Confirmação não corresponde ao salvamento esperado: {self._dialog_text(dialog)[:300]}")

    def _publish_progress(self, completed, total, branch_label, outcome):
        self.progress_summary_var.set(f"{completed} de {total} filiais processadas.")
        self.progress_var.set(completed)
        self.current_branch_var.set(f"{branch_label} — {outcome}")
        self.title(f"{APP_NAME} — {completed}/{total}")

    def _queue_progress(self, completed, total, branch_label, outcome):
        self.after(0, lambda: self._publish_progress(completed, total, branch_label, outcome))

    def _run_sequence(self, branches, code, section, checked):
        saved_count = 0
        duplicate_count = 0
        completed = 0
        current_branch = None
        current_index = 0
        started_at = time.monotonic()
        try:
            import pyautogui
            pyautogui.FAILSAFE = True
            screen = pyautogui.size()
            if tuple(screen) != REFERENCE_SIZE:
                raise RuntimeError(f"Resolução detectada: {screen.width}x{screen.height}. O fluxo foi mapeado para 1920x1080.")
            time.sleep(5)
            for current_index, branch in enumerate(branches, start=1):
                current_branch = branch
                self._queue_progress(completed, len(branches), branch["label"], "em andamento")
                self._open_branch(pyautogui, branch)
                duplicate = self._fill_requisitante(pyautogui, code, section, checked)
                if duplicate:
                    self._discard_duplicate(pyautogui, duplicate)
                    self._add_history(branch, code, section, "requisitante já cadastrado; filial ignorada")
                    duplicate_count += 1
                    completed += 1
                    self._queue_progress(completed, len(branches), branch["label"], "duplicidade ignorada")
                    continue

                row_state, duplicate = self._confirm_requisitante_row(pyautogui, branch)
                if duplicate:
                    self._discard_duplicate(pyautogui, duplicate)
                    self._add_history(branch, code, section, "requisitante já cadastrado ao confirmar; filial ignorada")
                    duplicate_count += 1
                    completed += 1
                    self._queue_progress(completed, len(branches), branch["label"], "duplicidade ignorada")
                    continue

                result = self._close_and_save_branch(pyautogui, branch, row_posted=(row_state == "posted"))
                if result == "duplicate":
                    self._add_history(branch, code, section, "requisitante já cadastrado; filial ignorada")
                    duplicate_count += 1
                    completed += 1
                    self._queue_progress(completed, len(branches), branch["label"], "duplicidade ignorada")
                    continue

                saved_count += 1
                if row_state == "posted":
                    history_status = "linha confirmada pelo V; sequência continuada"
                    progress_status = "gravada pelo V"
                else:
                    history_status = "linha pendente salva automaticamente na confirmação do Auditor"
                    progress_status = "gravada automaticamente pelo Auditor"
                self._add_history(branch, code, section, history_status)
                completed += 1
                self._queue_progress(completed, len(branches), branch["label"], progress_status)

            summary = {
                "saved": saved_count,
                "duplicates": duplicate_count,
                "total": len(branches),
                "duration": time.monotonic() - started_at,
            }
            self.after(0, lambda value=summary: self._finished(value))
        except Exception as exc:
            branch_label = current_branch["label"] if current_branch else "preparação do lote"
            error = f"Filial {current_index}/{len(branches)} — {branch_label}: {exc}"
            snapshot = {"completed": completed, "total": len(branches), "branch": branch_label}
            self.after(0, lambda message=error, state=snapshot: self._failed(message, state))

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
        self._set_form_enabled(True)
        self.title(APP_NAME)
        self.status_var.set(text + ". Confira o Auditor antes de reiniciar.")

    def _finished(self, summary):
        self.deiconify()
        self.lift()
        self._set_form_enabled(True)
        self.title(APP_NAME)
        self.status_var.set("Lote concluído. Confira o resumo e o histórico.")
        duration = int(summary["duration"])
        elapsed = f"{duration // 60} min {duration % 60} s" if duration >= 60 else f"{duration} s"
        messagebox.showinfo(
            "Lote concluído",
            f"Filiais processadas: {summary['total']}\n"
            f"Cadastros gravados: {summary['saved']}\n"
            f"Duplicidades ignoradas: {summary['duplicates']}\n"
            f"Tempo decorrido: {elapsed}",
            parent=self,
        )

    def _failed(self, error, progress=None):
        self.deiconify()
        self.lift()
        self._set_form_enabled(True)
        self.title(APP_NAME)
        if progress:
            self.progress_summary_var.set(f"{progress['completed']} de {progress['total']} filiais processadas antes da interrupção.")
            self.current_branch_var.set(f"Interrompido na filial: {progress['branch']}")
        self.status_var.set("Fluxo interrompido. Verifique o Auditor antes de continuar.")
        messagebox.showerror(
            "Fluxo interrompido",
            f"{error}\n\nConfira a tela do Auditor antes de reiniciar. A filial indicada pode estar parcialmente preenchida.",
            parent=self,
        )

    @staticmethod
    def _read_history():
        try:
            history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            return [item for item in history if isinstance(item, dict)] if isinstance(history, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def show_history(self):
        win = tk.Toplevel(self)
        win.title("Histórico de cadastros")
        win.geometry("1120x520")
        win.minsize(760, 360)
        records = self._read_history()
        duplicate_count = sum(
            any(marker in str(item.get("status", "")).casefold() for marker in ("duplic", "já cadastrado", "ja cadastrado", "filial ignorada"))
            for item in records
        )
        ttk.Label(
            win,
            text=f"{len(records)} registro(s) • {len(records) - duplicate_count} gravado(s) • {duplicate_count} duplicidade(s) ignorada(s)",
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w", padx=14, pady=(14, 8))
        grid = ttk.Frame(win)
        grid.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        columns = ("data", "filial", "requisitante", "secao", "status")
        tree = ttk.Treeview(grid, columns=columns, show="headings", height=16)
        for col, title, width in (("data", "Data/hora", 185), ("filial", "Filial", 205), ("requisitante", "Requisitante", 130), ("secao", "Seção", 100), ("status", "Resultado", 460)):
            tree.heading(col, text=title)
            tree.column(col, width=width, anchor="w", stretch=(col == "status"))
        vertical = ttk.Scrollbar(grid, orient="vertical", command=tree.yview)
        horizontal = ttk.Scrollbar(grid, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        grid.rowconfigure(0, weight=1)
        grid.columnconfigure(0, weight=1)
        for item in reversed(records):
            tree.insert("", "end", values=(item.get("data_hora"), item.get("filial"), item.get("requisitante"), item.get("secao"), item.get("status")))

        actions = ttk.Frame(win)
        actions.pack(fill="x", padx=14, pady=(0, 14))

        def export_history():
            if not records:
                messagebox.showinfo("Histórico vazio", "Ainda não há registros para exportar.", parent=win)
                return
            destination = filedialog.asksaveasfilename(
                parent=win,
                title="Exportar histórico",
                defaultextension=".csv",
                initialfile=f"historico_requisitantes_{datetime.now():%Y%m%d_%H%M%S}.csv",
                filetypes=(("Planilha CSV", "*.csv"),),
            )
            if not destination:
                return
            try:
                with open(destination, "w", newline="", encoding="utf-8-sig") as output:
                    writer = csv.DictWriter(output, fieldnames=("data_hora", "filial", "requisitante", "secao", "status"), delimiter=";", extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(records)
            except OSError as exc:
                messagebox.showerror("Falha ao exportar", f"Não foi possível criar o CSV:\n{exc}", parent=win)
                return
            messagebox.showinfo("Exportação concluída", f"Histórico exportado para:\n{destination}", parent=win)

        ttk.Button(actions, text="Exportar CSV", command=export_history).pack(side="left")
        ttk.Button(actions, text="Fechar", command=win.destroy).pack(side="right")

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
            threading.Thread(
                target=self._download_and_install_update,
                args=(asset["browser_download_url"], asset.get("size")),
                daemon=True,
            ).start()

    def _download_and_install_update(self, download_url, expected_size=None):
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
            actual_size = downloaded.stat().st_size
            if actual_size < 1024 * 1024:
                raise RuntimeError(f"O executável baixado está incompleto ({actual_size:,} bytes).")
            if expected_size and actual_size != int(expected_size):
                raise RuntimeError(
                    f"O tamanho baixado ({actual_size:,} bytes) difere do arquivo publicado "
                    f"({int(expected_size):,} bytes). Tente novamente com a rede estável."
                )
            script = Path(tempfile.gettempdir()) / "atualizar_automacao_requisitante.ps1"
            script.write_text(
                "param([int]$TargetProcessId, [string]$AppPath, [string]$NewPath)\n"
                "$ErrorActionPreference = 'Stop'\n"
                "try {\n"
                "  $appName = [System.IO.Path]::GetFileNameWithoutExtension($AppPath)\n"
                "  $deadline = (Get-Date).AddSeconds(90)\n"
                "  do {\n"
                "    $runningApps = @(Get-Process -Name $appName -ErrorAction SilentlyContinue)\n"
                "    $targetRunning = Get-Process -Id $TargetProcessId -ErrorAction SilentlyContinue\n"
                "    if ($runningApps.Count -eq 0 -and -not $targetRunning) { break }\n"
                "    if ((Get-Date) -gt $deadline) {\n"
                "      $runningIds = ($runningApps | ForEach-Object { $_.Id }) -join ', '\n"
                "      if (-not $runningIds) { $runningIds = [string]$TargetProcessId }\n"
                "      throw \"Ainda ha uma instancia do aplicativo em execucao (PID(s): $runningIds). Feche todas as janelas e tente novamente.\"\n"
                "    }\n"
                "    Start-Sleep -Milliseconds 500\n"
                "  } while ($true)\n"
                "  Start-Sleep -Milliseconds 1200\n"
                "  $lastError = $null\n"
                "  for ($attempt = 1; $attempt -le 20; $attempt++) {\n"
                "    try {\n"
                "      Copy-Item -LiteralPath $NewPath -Destination $AppPath -Force\n"
                "      if ((Get-Item -LiteralPath $NewPath).Length -ne (Get-Item -LiteralPath $AppPath).Length) { throw 'A verificacao do executavel substituido falhou.' }\n"
                "      $lastError = $null\n"
                "      break\n"
                "    } catch { $lastError = $_.Exception.Message; Start-Sleep -Seconds 1 }\n"
                "  }\n"
                "  if ($lastError) { throw \"Nao foi possivel substituir o executavel. Feche todas as janelas do aplicativo e tente novamente. Detalhe: $lastError\" }\n"
                "  Start-Process -FilePath $AppPath\n"
                "  Remove-Item -LiteralPath $NewPath -Force -ErrorAction SilentlyContinue\n"
                "  Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue\n"
                "} catch { Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show($_.Exception.Message, 'Falha ao atualizar'); exit 1 }\n",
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
