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

APP_VERSION = "1.0.8"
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


class BranchIssue(RuntimeError):
    def __init__(self, message, duplicate=False, dialog=None):
        super().__init__(message)
        self.duplicate = duplicate
        self.dialog = dialog


class UnsafeAuditorState(RuntimeError):
    pass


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
        ttk.Label(header, text=f"Auditor • automação em lote • versão {APP_VERSION}", style="HeaderSubtitle.TLabel").grid(row=1, column=0, sticky="w", pady=(3, 0))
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
            "O lote salva e segue automaticamente. Se houver uma validação, fecha a tentativa com Não e avança. O histórico identifica filiais gravadas, já cadastradas e com pendências."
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
            "O bot salvará cada filial e seguirá automaticamente; alertas serão tratados e registrados no histórico.\n"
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
    def _normalize(text):
        return " ".join("".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c)).replace("&", "").split())

    def _bind_auditor(self):
        if sys.platform != "win32":
            raise UnsafeAuditorState("A automação do Auditor requer Windows.")
        api = ctypes.WinDLL("user32", use_last_error=True)
        self._user32 = api
        self._enum_callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        for name, args, result in (
            ("EnumWindows", [self._enum_callback, wintypes.LPARAM], wintypes.BOOL),
            ("EnumChildWindows", [wintypes.HWND, self._enum_callback, wintypes.LPARAM], wintypes.BOOL),
            ("GetWindowTextW", [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
            ("GetClassNameW", [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
            ("IsWindow", [wintypes.HWND], wintypes.BOOL),
            ("IsWindowVisible", [wintypes.HWND], wintypes.BOOL),
            ("IsWindowEnabled", [wintypes.HWND], wintypes.BOOL),
            ("GetWindowThreadProcessId", [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
            ("GetForegroundWindow", [], wintypes.HWND),
            ("GetAncestor", [wintypes.HWND, wintypes.UINT], wintypes.HWND),
            ("GetParent", [wintypes.HWND], wintypes.HWND),
            ("GetWindow", [wintypes.HWND, wintypes.UINT], wintypes.HWND),
            ("IsChild", [wintypes.HWND, wintypes.HWND], wintypes.BOOL),
            ("WindowFromPoint", [wintypes.POINT], wintypes.HWND),
            ("SetForegroundWindow", [wintypes.HWND], wintypes.BOOL),
            ("PostMessageW", [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM], wintypes.BOOL),
            ("SendMessageTimeoutW", [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)], wintypes.LPARAM),
        ):
            function = getattr(api, name)
            function.argtypes, function.restype = args, result
        roots = [hwnd for hwnd in self._enum_windows() if self._normalize(self._window_title(hwnd)) == "sistema auditor"]
        if len(roots) != 1:
            raise UnsafeAuditorState("Deixe exatamente uma janela principal do Sistema Auditor aberta.")
        self._auditor_hwnd = roots[0]
        self._auditor_pid = self._window_pid(roots[0])
        if self._window_pid(api.GetForegroundWindow()) != self._auditor_pid:
            api.SetForegroundWindow(self._auditor_hwnd)
            time.sleep(0.4)
        self._require_auditor()
        if self._auditor_dialogs():
            raise UnsafeAuditorState("Já existe uma mensagem aberta no Auditor. Feche-a antes de iniciar o lote.")

    def _enum_windows(self, parent=None):
        windows = []
        def collect(hwnd, _):
            if self._user32.IsWindowVisible(hwnd):
                windows.append(hwnd)
            return True
        callback = self._enum_callback(collect)
        if parent is None:
            self._user32.EnumWindows(callback, 0)
        else:
            self._user32.EnumChildWindows(parent, callback, 0)
        return windows

    def _window_pid(self, hwnd):
        pid = wintypes.DWORD()
        if hwnd:
            self._user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value

    def _window_title(self, hwnd):
        buffer = ctypes.create_unicode_buffer(1024)
        self._user32.GetWindowTextW(hwnd, buffer, len(buffer))
        return buffer.value.strip()

    def _window_class(self, hwnd):
        buffer = ctypes.create_unicode_buffer(128)
        self._user32.GetClassNameW(hwnd, buffer, len(buffer))
        return buffer.value

    def _require_auditor(self):
        if not self._user32.IsWindow(self._auditor_hwnd) or self._window_pid(self._auditor_hwnd) != self._auditor_pid:
            raise UnsafeAuditorState("O Sistema Auditor foi fechado ou reiniciado durante o lote.")
        if self._window_pid(self._user32.GetForegroundWindow()) != self._auditor_pid:
            raise UnsafeAuditorState("O Auditor perdeu o foco. A automação foi interrompida para evitar cliques em outro aplicativo.")

    def _is_diversos(self, hwnd):
        return self._normalize(self._window_title(hwnd)).startswith("diversos (estoque)")

    def _diversos_forms(self):
        windows = self._enum_windows(self._auditor_hwnd) + self._enum_windows()
        return {h for h in windows if self._window_pid(h) == self._auditor_pid and self._is_diversos(h)}

    def _refresh_branch_form(self):
        visible_forms = self._diversos_forms()
        if not self._branch_baseline.issubset(visible_forms):
            raise UnsafeAuditorState("Uma janela Diversos anterior ao lote deixou de estar disponível.")
        forms = visible_forms - self._branch_baseline
        if len(forms) > 1 or (self._branch_form and forms and self._branch_form not in forms):
            raise UnsafeAuditorState("Mais de um formulário novo foi identificado; não é seguro continuar.")
        if forms:
            self._branch_form = next(iter(forms))
        return bool(forms)

    def _form_active(self):
        if not self._refresh_branch_form():
            raise BranchIssue("O formulário da filial não está mais aberto.")
        hwnd = self._branch_form
        parent = self._user32.GetParent(hwnd)
        if parent and self._window_class(parent).casefold() == "mdiclient":
            active = ctypes.c_size_t()
            # WM_MDIGETACTIVE: identifica a janela filha realmente ativa, sem clicar nas demais.
            if not self._user32.SendMessageTimeoutW(parent, 0x0229, 0, 0, 2, 1200, ctypes.byref(active)):
                raise UnsafeAuditorState("O formulário do Auditor não respondeu à consulta da janela ativa.")
            if active.value != hwnd:
                raise UnsafeAuditorState("Outra janela do Auditor ficou ativa durante o cadastro.")
        elif not self._point_in_window(hwnd, *self._form_title_point()):
            raise UnsafeAuditorState("O formulário da filial está encoberto por outra janela.")
        return hwnd

    def _form_title_point(self):
        x, y, w, h = self._window_rect(self._branch_form)
        return x + min(150, w // 2), y + 15

    def _point_in_window(self, hwnd, x, y):
        hit = self._user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
        return bool(hit and (hit == hwnd or self._user32.IsChild(hwnd, hit)))

    def _auditor_dialogs(self):
        dialogs = []
        foreground = self._user32.GetForegroundWindow()
        foreground_root = self._user32.GetAncestor(foreground, 2) if foreground else None
        for hwnd in self._enum_windows():
            if hwnd == self._auditor_hwnd or self._window_pid(hwnd) != self._auditor_pid or self._is_diversos(hwnd):
                continue
            title = self._window_title(hwnd)
            kind = self._window_class(hwnd)
            if kind.casefold() in ("#32768", "combolbox", "tooltips_class32"):
                continue
            normalized = self._normalize(title)
            owner = self._user32.GetWindow(hwnd, 4)  # GW_OWNER
            if not (kind.casefold() == "#32770" or "dialog" in kind.casefold() or "message" in kind.casefold()
                    or hwnd == foreground_root or (owner and title)
                    or any(word in normalized for word in ("verificacao", "confirmacao", "informacao", "aviso", "atencao", "erro", "alerta", "configuracao de abertura"))):
                continue
            children = [(child, self._window_title(child), self._window_class(child)) for child in self._enum_windows(hwnd)]
            dialogs.append((hwnd, title, kind, [(h, t, c) for h, t, c in children if t]))
        dialogs.sort(key=lambda dialog: dialog[0] != foreground_root)
        return dialogs

    def _dialog_text(self, dialog):
        return " | ".join([dialog[1]] + [caption for _, caption, _ in dialog[3]])[:400]

    def _is_config_dialog(self, dialog):
        return "configuracao de abertura" in self._normalize(dialog[1])

    def _is_save_confirmation(self, dialog, pyautogui=None):
        if "confirmacao" not in self._normalize(dialog[1]):
            return False
        captions = {self._normalize(caption) for _, caption, _ in dialog[3]}
        # O texto central pode ser desenhado e não estar disponível pela API Win32.
        text = self._normalize(self._dialog_text(dialog))
        if "tabela de" in text and "tabela de requisitante" not in text:
            return False
        if ("sim" in captions and "nao" in captions and ("cancela" in captions or "cancelar" in captions)
                and any(value.startswith("sim p/") for value in captions)
                and any(value.startswith("nao p/") for value in captions)):
            return True
        if pyautogui is not None:
            return bool(self._template_match(pyautogui, "msg_salvar_requisitante.png", self._window_rect(dialog[0]), threshold=0.86))
        return False

    def _is_duplicate(self, pyautogui, dialog):
        text = self._normalize(self._dialog_text(dialog))
        if any(phrase in text for phrase in ("ja esta cadastrado", "ja cadastrado", "ja tem outro registro",
                "ja existe outro registro", "ja possui outro registro", "ja existe um registro", "registro ja existe")):
            return True
        # A mensagem do vídeo contém somente título/OK na API; o texto visível é um segundo sinal.
        if "verificacao de dados" in self._normalize(dialog[1]):
            try:
                return bool(self._template_match(pyautogui, "msg_duplicidade.png", self._window_rect(dialog[0]), threshold=0.83))
            except (OSError, ValueError):
                return False
        return False

    def _dialog_issue(self, pyautogui, dialog):
        duplicate = self._is_duplicate(pyautogui, dialog)
        description = "Requisitante já cadastrado" if duplicate else self._dialog_text(dialog)
        return BranchIssue(description, duplicate=duplicate, dialog=dialog)

    def _guard(self, pyautogui, seconds=0, allowed=None, form=False):
        deadline = time.monotonic() + seconds
        while True:
            self._require_auditor()
            for dialog in self._auditor_dialogs():
                if dialog[0] != allowed:
                    raise self._dialog_issue(pyautogui, dialog)
            if form:
                self._form_active()
            if time.monotonic() >= deadline:
                return
            time.sleep(0.18)

    @staticmethod
    def _window_rect(hwnd):
        rect = wintypes.RECT()
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        get_rect = user32.GetWindowRect
        get_rect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        get_rect.restype = wintypes.BOOL
        if not get_rect(hwnd, ctypes.byref(rect)):
            raise UnsafeAuditorState("Não foi possível localizar a janela do Auditor.")
        return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top

    @staticmethod
    def _template_match(pyautogui, template_name, region, threshold=0.76, color=False):
        import cv2
        import numpy as np
        template = cv2.imread(str(ASSET_DIR / template_name), cv2.IMREAD_COLOR if color else cv2.IMREAD_GRAYSCALE)
        if template is None or region[2] <= 0 or region[3] <= 0:
            return None
        screen = np.asarray(pyautogui.screenshot(region=region))
        screen = cv2.cvtColor(screen, cv2.COLOR_RGB2BGR if color else cv2.COLOR_RGB2GRAY)
        if screen.shape[0] < template.shape[0] or screen.shape[1] < template.shape[1]:
            return None
        result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
        _, score, _, location = cv2.minMaxLoc(result)
        if score < threshold:
            return None
        return region[0] + location[0], region[1] + location[1], template.shape[1], template.shape[0], score

    def _locate_template(self, pyautogui, template_name, region, timeout=4, allowed=None, form=False):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self._guard(pyautogui, allowed=allowed, form=form)
            match = self._template_match(pyautogui, template_name, region)
            if match:
                return match
            time.sleep(0.2)
        raise BranchIssue(f"Não localizei {template_name} na etapa {self._stage}.")

    def _click_checked(self, pyautogui, x, y, *, allowed=None, form=False, target=None, settle=CLICK_SETTLE):
        self._guard(pyautogui, allowed=allowed, form=form)
        hit = self._user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
        if self._window_pid(hit) != self._auditor_pid or (target and not self._point_in_window(target, x, y)):
            raise UnsafeAuditorState("O ponto de clique não pertence à janela esperada do Auditor.")
        pyautogui.click(x, y)
        if settle:
            self._guard(pyautogui, seconds=settle, allowed=allowed, form=form)

    def _click_template(self, pyautogui, name, region, timeout=5, *, allowed=None, form=False, target=None, settle=CLICK_SETTLE):
        x, y, w, h, _ = self._locate_template(pyautogui, name, region, timeout, allowed=allowed, form=form)
        self._click_checked(pyautogui, x + w // 2, y + h // 2, allowed=allowed, form=form, target=target, settle=settle)

    def _wait_expected_dialog(self, pyautogui, predicate, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self._require_auditor()
            dialogs = self._auditor_dialogs()
            if dialogs:
                if predicate(dialogs[0]):
                    return dialogs[0]
                raise self._dialog_issue(pyautogui, dialogs[0])
            time.sleep(0.2)
        return None

    def _click_dialog_button(self, dialog, label, pyautogui):
        self._require_auditor()
        current = self._auditor_dialogs()
        if not current or current[0][0] != dialog[0]:
            return False
        dialog = current[0]
        target = self._normalize(label)
        for hwnd, caption, _ in dialog[3]:
            if self._normalize(caption) == target and self._user32.IsWindowEnabled(hwnd):
                left, top, width, height = self._window_rect(hwnd)
                x, y = left + width // 2, top + height // 2
                if self._point_in_window(dialog[0], x, y):
                    pyautogui.click(x, y)
                    time.sleep(0.25)
                    return True
        # Alguns controles do Auditor são desenhados; reconhece botões por imagem somente em um diálogo identificado.
        template = None
        if target == "ok" and self._is_config_dialog(dialog):
            template = "btn_config_ok.png"
        elif target in ("sim", "nao") and self._is_save_confirmation(dialog, pyautogui):
            template = "btn_sim.png" if target == "sim" else "btn_nao.png"
        if template:
            match = self._template_match(pyautogui, template, self._window_rect(dialog[0]), threshold=0.88)
            if match:
                x, y, w, h, _ = match
                if self._point_in_window(dialog[0], x + w // 2, y + h // 2):
                    pyautogui.click(x + w // 2, y + h // 2)
                    time.sleep(0.25)
                    return True
        return False

    def _wait_dialog_gone(self, pyautogui, dialog, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self._require_auditor()
            if not self._user32.IsWindowVisible(dialog[0]):
                return True
            dialogs = self._auditor_dialogs()
            if dialogs and dialogs[0][0] != dialog[0]:
                return True  # outro aviso assumiu a frente; será tratado pelo fluxo
            time.sleep(0.2)
        return False

    def _open_branch(self, pyautogui, branch):
        self._stage = "abertura da filial"
        self._guard(pyautogui)
        self._click_template(pyautogui, "menu_sistemas.png", (0, 0, 180, 50))
        self._click_template(pyautogui, "menu_produtos.png", (0, 35, 220, 280))
        self._click_template(pyautogui, "menu_diversos.png", (150, 370, 330, 150), settle=0)
        dialog = self._wait_expected_dialog(pyautogui, self._is_config_dialog, 25)
        if not dialog:
            raise UnsafeAuditorState("A seleção de filial não apareceu; a abertura pode ainda estar em andamento.")
        hwnd = dialog[0]
        select_label = self._locate_template(pyautogui, "config_seleciona.png", self._window_rect(hwnd), timeout=5, allowed=hwnd)
        self._click_checked(pyautogui, select_label[0] + 200, select_label[1] + 9, allowed=hwnd, target=hwnd)
        pyautogui.hotkey("ctrl", "a")
        self._guard(pyautogui, allowed=hwnd)
        pyautogui.write(branch["code"], interval=0.15)
        self._guard(pyautogui, allowed=hwnd)
        pyautogui.press("enter")
        self._guard(pyautogui, seconds=0.5, allowed=hwnd)
        if self._user32.IsWindowVisible(hwnd) and not self._click_dialog_button(dialog, "OK", pyautogui):
            raise BranchIssue("Não localizei o OK da seleção de filial.")
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            self._guard(pyautogui, allowed=hwnd)
            if not self._user32.IsWindowVisible(hwnd) and self._refresh_branch_form():
                self._guard(pyautogui, seconds=1.2, form=True)
                return
            time.sleep(0.25)
        raise UnsafeAuditorState("Não consegui identificar uma nova janela Diversos exclusivamente para a filial selecionada.")

    def _fill_requisitante(self, pyautogui, code, section, checked):
        self._stage = "abertura da aba Requisitante"
        hwnd = self._form_active()
        x, y, w, h = self._window_rect(hwnd)
        self._click_template(pyautogui, "tab_requisitante.png", (x, y, w, min(h, 180)), form=True, target=hwnd, settle=0)
        # Informação de pesquisa vazia permite iniciar a inclusão. Outras mensagens pulam a filial.
        self._dismiss_empty_search(pyautogui)
        self._stage = "inclusão do requisitante"
        self._click_template(pyautogui, "btn_incluir.png", (0, 900, 500, 150), form=True)
        # O rótulo pode estar em outra posição porque as janelas do Auditor são em cascata.
        label = self._locate_template(pyautogui, "label_requisitante.png", (x, y, w, min(h, 650)), timeout=6, form=True)
        lx, ly = label[0], label[1]
        self._stage = "preenchimento do código"
        self._click_checked(pyautogui, lx + 135, ly + 10, form=True, target=hwnd)
        pyautogui.hotkey("ctrl", "a")
        self._guard(pyautogui, form=True)
        pyautogui.write(code, interval=0.06)
        self._guard(pyautogui, seconds=0.8, form=True)
        self._stage = "validação do código e seção"
        if section:
            self._click_checked(pyautogui, lx + 140, ly + 34, form=True, target=hwnd)
            pyautogui.write(section, interval=0.06)
            self._guard(pyautogui, seconds=0.5, form=True)
        self._click_checked(pyautogui, lx + 132, ly + 55, form=True, target=hwnd)
        pyautogui.write("Ativo", interval=0.12)
        self._guard(pyautogui, form=True)
        pyautogui.press("enter")
        self._guard(pyautogui, seconds=1.0, form=True)
        if not checked:
            self._click_checked(pyautogui, lx + 10, ly + 79, form=True, target=hwnd)

    def _dismiss_empty_search(self, pyautogui):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            self._require_auditor()
            dialogs = self._auditor_dialogs()
            if dialogs:
                dialog = dialogs[0]
                text = self._normalize(self._dialog_text(dialog))
                captions = {self._normalize(caption) for _, caption, _ in dialog[3]}
                known_empty = any(phrase in text for phrase in ("nenhum registro", "sem registros", "nao encontrou registro", "nenhum dado"))
                # Compatibilidade com a mensagem Informação de pesquisa vazia, que é desenhada pelo Auditor.
                title_only = captions == {"ok"}
                if self._normalize(dialog[1]) == "informacao" and (known_empty or title_only):
                    if self._click_dialog_button(dialog, "OK", pyautogui) and self._wait_dialog_gone(pyautogui, dialog):
                        self._guard(pyautogui, seconds=0.5, form=True)
                        return
                raise self._dialog_issue(pyautogui, dialog)
            time.sleep(0.2)

    def _checkmark_state(self, pyautogui):
        region = (0, 970, 260, 55)
        active = self._template_match(pyautogui, "check_ativo.png", region, threshold=0.68, color=True)
        inactive = self._template_match(pyautogui, "check_inativo.png", region, threshold=0.68, color=True)
        if active and (not inactive or active[4] >= inactive[4] + 0.04):
            return "active", active
        if inactive and (not active or inactive[4] >= active[4] + 0.04):
            return "inactive", inactive
        return "uncertain", None

    def _confirm_requisitante_row(self, pyautogui):
        self._stage = "confirmação da inclusão (V)"
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            self._guard(pyautogui, form=True)
            state, match = self._checkmark_state(pyautogui)
            if state == "active":
                break
            time.sleep(0.2)
        else:
            raise BranchIssue("O V de inclusão não ficou habilitado.")
        x, y, w, h, _ = match
        self._click_checked(pyautogui, x + w // 2, y + h // 2, form=True, settle=0)
        self._commit_attempted = True
        deadline = time.monotonic() + 10
        stable = 0
        while time.monotonic() < deadline:
            self._guard(pyautogui, form=True)
            state, _ = self._checkmark_state(pyautogui)
            stable = stable + 1 if state == "inactive" else 0
            if stable >= 3:
                return "posted"
            time.sleep(0.3)
        if state == "active":
            return "pending"
        raise BranchIssue("O estado do V não pôde ser identificado após o clique.")

    def _request_close_form(self):
        self._require_auditor()
        if not self._refresh_branch_form():
            return
        # WM_CLOSE é enviado ao HWND do formulário aberto pelo lote, nunca à posição fixa do X.
        if not self._user32.PostMessageW(self._branch_form, 0x0010, 0, 0):
            raise UnsafeAuditorState("Não foi possível solicitar o fechamento da janela da filial.")

    def _close_and_save_branch(self, pyautogui, row_state):
        self._stage = "fechamento e gravação da filial"
        self._guard(pyautogui, form=True)
        self._request_close_form()
        deadline = time.monotonic() + 30
        closed_since = None
        replied = set()
        saved_by_dialog = False
        while time.monotonic() < deadline:
            self._require_auditor()
            dialogs = self._auditor_dialogs()
            if dialogs:
                closed_since = None
                dialog = dialogs[0]
                if not self._is_save_confirmation(dialog, pyautogui):
                    raise self._dialog_issue(pyautogui, dialog)
                if dialog[0] in replied:
                    time.sleep(0.2)
                    continue
                # Linha já confirmada pelo V: não gravar de novo. Pendente válida: salvar apenas esta tabela.
                label = "Não" if row_state == "posted" or saved_by_dialog else "Sim"
                # Não autoriza salvamento de outra aba caso o texto seja legível.
                readable = self._normalize(self._dialog_text(dialog))
                if "tabela de" in readable and "tabela de requisitante" not in readable:
                    raise BranchIssue("A confirmação se refere a outra tabela; salvamento recusado.", dialog=dialog)
                if not self._click_dialog_button(dialog, label, pyautogui):
                    raise BranchIssue(f"Não consegui responder {label} à confirmação de gravação.")
                replied.add(dialog[0])
                if label == "Sim":
                    self._commit_attempted = True
                    saved_by_dialog = True
            elif not self._refresh_branch_form():
                replied.clear()
                closed_since = closed_since or time.monotonic()
                if time.monotonic() - closed_since >= 1.5:
                    # Ausência da confirmação é normal quando V já confirmou a inclusão.
                    if row_state == "posted" or saved_by_dialog:
                        return "gravado", "Linha confirmada pelo V" if row_state == "posted" else "Salvamento confirmado pelo Auditor"
                    return "indeterminado", "Formulário fechado sem confirmar a gravação da linha pendente"
            else:
                replied.clear()
                closed_since = None
            time.sleep(0.2)
        raise BranchIssue("O formulário não encerrou após o salvamento.")

    def _capture_alert(self, pyautogui, dialog):
        try:
            directory = DATA_DIR / "diagnosticos"
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / f"aviso_{datetime.now():%Y%m%d_%H%M%S_%f}.png"
            pyautogui.screenshot(region=self._window_rect(dialog[0])).save(path)
            return str(path)
        except (OSError, ValueError, UnsafeAuditorState):
            return ""

    def _recover_branch(self, pyautogui, issue):
        """Fecha somente o formulário desta tentativa. Nenhum Sim é usado na recuperação."""
        deadline = time.monotonic() + 40
        closed_since = None
        next_close = 0
        actions = 0
        close_attempts = 0
        cancel_attempted = False
        last_dialog_action = {}
        duplicate = issue.duplicate
        details = [str(issue)]
        captured = set()
        screenshot = ""
        while time.monotonic() < deadline:
            self._require_auditor()
            pyautogui.failSafeCheck()
            any_form = self._refresh_branch_form()
            dialogs = self._auditor_dialogs()
            if dialogs:
                closed_since = None
                dialog = dialogs[0]
                hwnd = dialog[0]
                now = time.monotonic()
                if now - last_dialog_action.get(hwnd, -100) < 1.0:
                    time.sleep(0.2)
                    continue
                if actions >= 12:
                    break
                duplicate = duplicate or self._is_duplicate(pyautogui, dialog)
                description = self._dialog_text(dialog)
                is_save = self._is_save_confirmation(dialog, pyautogui)
                if not is_save and description not in details:
                    details.append(description)
                if not is_save and not duplicate and hwnd not in captured:
                    captured.add(hwnd)
                    screenshot = self._capture_alert(pyautogui, dialog) or screenshot
                # Prioriza Não (apenas a tabela atual), Cancelar ou Fechar. OK reconhece avisos de um único botão.
                captions = {self._normalize(caption) for _, caption, _ in dialog[3]}
                candidates = ("Não", "No", "Cancela", "Cancelar", "Cancel", "Fechar", "Close")
                if "ok" in captions and not (captions & {"sim", "yes", "nao", "no", "cancelar", "cancela", "cancel", "retry", "repetir"}):
                    candidates += ("OK",)
                clicked = any(self._click_dialog_button(dialog, label, pyautogui) for label in candidates)
                if not clicked:
                    # Sem um botão seguro reconhecido, solicita o fechamento pelo título da própria janela.
                    if not self._user32.PostMessageW(hwnd, 0x0010, 0, 0):
                        break
                last_dialog_action[hwnd] = now
                actions += 1
                next_close = now + 0.8
            elif any_form:
                closed_since = None
                if time.monotonic() >= next_close:
                    if actions >= 12:
                        break
                    # Se o fechamento voltar a validar uma inclusão pendente, tenta o X vermelho
                    # da barra ao lado do V (cancelar inclusão), uma única vez e só na janela atual.
                    if close_attempts >= 1 and not cancel_attempted:
                        cancel_attempted = True
                        self._form_active()
                        state, check = self._checkmark_state(pyautogui)
                        cancel = self._template_match(pyautogui, "btn_cancelar_inclusao.png", (0, 970, 260, 55), threshold=0.88, color=True)
                        if state == "active" and check and cancel and 12 <= cancel[0] - check[0] <= 45:
                            x, y, w, h, _ = cancel
                            self._click_checked(pyautogui, x + w // 2, y + h // 2, form=True, settle=0)
                            actions += 1
                            next_close = time.monotonic() + 1.5
                            continue
                    self._request_close_form()
                    close_attempts += 1
                    actions += 1
                    next_close = time.monotonic() + 2
            else:
                closed_since = closed_since or time.monotonic()
                if time.monotonic() - closed_since >= 2:
                    category = "duplicado" if duplicate else "indeterminado" if self._commit_attempted else "ignorado"
                    detail = "; ".join(details)[:500]
                    if screenshot:
                        detail += f" | Imagem: {screenshot}"
                    return category, detail
            time.sleep(0.2)
        raise UnsafeAuditorState("Não consegui fechar com segurança a tentativa desta filial: " + "; ".join(details)[:400])

    def _publish_progress(self, completed, total, branch_label, outcome):
        self.progress_summary_var.set(f"{completed} de {total} filiais processadas.")
        self.progress_var.set(completed)
        self.current_branch_var.set(f"{branch_label} — {outcome}")
        self.title(f"{APP_NAME} — {completed}/{total}")

    def _queue_progress(self, completed, total, branch_label, outcome):
        self.after(0, lambda: self._publish_progress(completed, total, branch_label, outcome))

    def _run_sequence(self, branches, code, section, checked):
        counts = {"gravado": 0, "duplicado": 0, "ignorado": 0, "indeterminado": 0}
        completed = 0
        current_branch = None
        current_index = 0
        started_at = time.monotonic()
        try:
            import pyautogui
            pyautogui.FAILSAFE = True
            screen = pyautogui.size()
            if tuple(screen) != REFERENCE_SIZE:
                raise UnsafeAuditorState(f"Resolução detectada: {screen.width}x{screen.height}. O fluxo foi mapeado para 1920x1080.")
            time.sleep(5)
            self._bind_auditor()
            if self._checkmark_state(pyautogui)[0] == "active":
                raise UnsafeAuditorState("O Auditor já tem uma inclusão/alteração em andamento. Finalize-a antes de iniciar.")
            for current_index, branch in enumerate(branches, start=1):
                current_branch = branch
                self._branch_baseline = self._diversos_forms()
                self._branch_form = None
                self._commit_attempted = False
                self._stage = "início da filial"
                self._queue_progress(completed, len(branches), branch["label"], "em andamento")
                try:
                    # Um novo formulário é identificado do início ao fechamento de cada tentativa.
                    self._open_branch(pyautogui, branch)
                    self._fill_requisitante(pyautogui, code, section, checked)
                    row_state = self._confirm_requisitante_row(pyautogui)
                    category, detail = self._close_and_save_branch(pyautogui, row_state)
                except BranchIssue as issue:
                    if self._stage == "abertura da filial" and not issue.dialog and not self._auditor_dialogs() and not self._refresh_branch_form():
                        raise UnsafeAuditorState(f"Não consegui concluir a abertura: {issue}") from issue
                    stage = self._stage
                    self._queue_progress(completed, len(branches), branch["label"], "encerrando tentativa e avançando")
                    category, detail = self._recover_branch(pyautogui, issue)
                    detail = f"{stage}: {detail}"
                labels = {
                    "gravado": "Gravado",
                    "duplicado": "Já cadastrado; filial ignorada",
                    "ignorado": "Filial ignorada por alerta ou falha",
                    "indeterminado": "Gravação não confirmada; verificar depois",
                }
                self._add_history(branch, code, section, f"{labels[category]} — {detail}", category)
                counts[category] += 1
                completed += 1
                self._queue_progress(completed, len(branches), branch["label"], labels[category])

            summary = {"counts": counts, "total": len(branches), "duration": time.monotonic() - started_at}
            self.after(0, lambda value=summary: self._finished(value))
        except Exception as exc:
            branch_label = current_branch["label"] if current_branch else "preparação do lote"
            error = f"Filial {current_index}/{len(branches)} — {branch_label}: {exc}"
            if current_branch is not None and completed < current_index:
                try:
                    self._add_history(current_branch, code, section, f"Interrompido — {getattr(self, '_stage', '')}: {exc}", "interrompido")
                except OSError:
                    pass
            snapshot = {"completed": completed, "total": len(branches), "branch": branch_label}
            self.after(0, lambda message=error, state=snapshot: self._failed(message, state))

    def _add_history(self, branch, code, section, status, category):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        history = self._read_history()
        history.append({
            "data_hora": datetime.now().astimezone().isoformat(timespec="seconds"),
            "filial": branch["label"], "requisitante": code, "secao": section,
            "resultado": category, "status": status,
        })
        temporary = HISTORY_FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(HISTORY_FILE)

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
            f"Cadastros gravados: {summary['counts']['gravado']}\n"
            f"Já cadastrados: {summary['counts']['duplicado']}\n"
            f"Ignorados por alerta/falha: {summary['counts']['ignorado']}\n"
            f"Gravações não confirmadas: {summary['counts']['indeterminado']}\n"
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
        counts = {"gravado": 0, "duplicado": 0, "ignorado": 0, "indeterminado": 0, "interrompido": 0}
        for item in records:
            result = item.get("resultado")
            if result not in counts:
                status = self._normalize(str(item.get("status", "")))
                result = "duplicado" if any(word in status for word in ("duplic", "ja cadastrado")) else "gravado" if any(word in status for word in ("gravada", "gravado", "linha confirmada", "linha pendente salva")) else "indeterminado"
            counts[result] += 1
        ttk.Label(
            win,
            text=(f"{len(records)} registros • {counts['gravado']} gravados • {counts['duplicado']} já cadastrados • "
                  f"{counts['ignorado']} ignorados • {counts['indeterminado'] + counts['interrompido']} para conferir"),
            font=("Segoe UI", 10, "bold"), wraplength=1040,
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
                    writer = csv.DictWriter(output, fieldnames=("data_hora", "filial", "requisitante", "secao", "resultado", "status"), delimiter=";", extrasaction="ignore")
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
