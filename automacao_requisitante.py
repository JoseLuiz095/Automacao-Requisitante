"""Automatiza o cadastro e a inativação de Requisitantes no Sistema Auditor."""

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
import uuid
from ctypes import wintypes
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

APP_VERSION = "1.0.9"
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


OPERATION_LABELS = {"cadastrar": "Cadastro", "inativar": "Inativação"}
RESULT_LABELS = {
    "gravado": "Gravado", "duplicado": "Já cadastrado; filial ignorada",
    "ja_inativo": "Já inativo", "nao_encontrado": "Requisitante não encontrado",
    "ignorado": "Filial ignorada por alerta ou falha", "indeterminado": "Gravação não confirmada; verificar depois",
}
BATCH_FILE = DATA_DIR / "lote_atual.json"


def branch_by_code(code):
    return {"code": code, "label": BRANCH_LABELS[BRANCH_CODES.index(code)]}


def valid_input(value):
    return isinstance(value, str) and bool(value) and value.isascii() and value.isalnum()


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def new_batch(operation, branches, code, section, checked):
    return {"schema": 1, "id": uuid.uuid4().hex, "operation": operation, "branches": [b["code"] for b in branches],
            "code": code, "section": section, "checked": bool(checked), "results": [], "status": "pendente",
            "current": None, "reason": "", "created_at": now_iso(), "updated_at": now_iso()}


def validate_batch(batch):
    if not isinstance(batch, dict) or batch.get("schema") != 1:
        raise ValueError("Formato de lote não reconhecido.")
    if not isinstance(batch.get("id"), str) or not re.fullmatch(r"[a-f0-9]{32}", batch["id"]):
        raise ValueError("Identificador do lote inválido.")
    if batch.get("operation") not in OPERATION_LABELS or not valid_input(batch.get("code")):
        raise ValueError("Operação ou requisitante inválido.")
    section = batch.get("section")
    if not isinstance(section, str) or (section and not valid_input(section)) or type(batch.get("checked")) is not bool:
        raise ValueError("Dados do lote inválidos.")
    branches, results = batch.get("branches"), batch.get("results")
    if (not isinstance(branches, list) or not branches or any(not isinstance(c, str) or c not in BRANCH_CODES for c in branches)
            or len(set(branches)) != len(branches)):
        raise ValueError("Lista de filiais inválida.")
    if not isinstance(results, list) or len(results) > len(branches):
        raise ValueError("Progresso inválido.")
    for i, row in enumerate(results):
        if (not isinstance(row, dict) or row.get("branch") != branches[i] or row.get("category") not in RESULT_LABELS
                or not isinstance(row.get("detail"), str) or not isinstance(row.get("at"), str)):
            raise ValueError("O progresso não corresponde à ordem original das filiais.")
    if batch.get("status") not in ("pendente", "executando", "pausado", "interrompido", "concluido", "arquivado"):
        raise ValueError("Estado de lote inválido.")
    if batch.get("status") == "concluido" and len(results) != len(branches):
        raise ValueError("Lote concluído sem todos os resultados.")
    return batch


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temp.open("w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def save_batch(batch):
    validate_batch(batch)
    batch["updated_at"] = now_iso()
    atomic_json(BATCH_FILE, batch)


def load_batch():
    try:
        return validate_batch(json.loads(BATCH_FILE.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return None


def archive_batch(batch):
    archived = dict(batch, status="arquivado", updated_at=now_iso())
    atomic_json(DATA_DIR / "lotes_arquivados" / f"lote_{batch['id']}.json", archived)


class BranchIssue(RuntimeError):
    def __init__(self, message, duplicate=False, dialog=None, category=None):
        super().__init__(message)
        self.duplicate = duplicate
        self.dialog = dialog
        self.category = category


class UnsafeAuditorState(RuntimeError):
    pass


class RequisitanteApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        self.geometry("1080x830")
        self.minsize(770, 630)
        self.configure(bg="#edf2f7")
        self.operation_var = tk.StringVar(value="cadastrar")
        self.selection_var = tk.StringVar(value="intervalo")
        self.start_branch_var = tk.StringVar()
        self.end_branch_var = tk.StringVar()
        self.code_var = tk.StringVar()
        self.section_var = tk.StringVar()
        self.check_var = tk.BooleanVar(value=True)
        self.preview_var = tk.StringVar()
        self.selected_count_var = tk.StringVar(value="0 filiais")
        self.status_var = tk.StringVar(value="Pronto para configurar um novo lote.")
        self.progress_var = tk.DoubleVar(value=0)
        self.progress_summary_var = tk.StringVar(value="Nenhuma filial processada.")
        self.current_branch_var = tk.StringVar(value="O andamento será exibido aqui.")
        self.resume_var = tk.StringVar(value="Nenhum lote pendente.")
        self.custom_label_var = tk.StringVar(value="Nenhuma filial selecionada")
        self._custom_codes = []
        self._form_widgets = []
        self._busy = False
        self._update_installing = False
        self._pause_requested = threading.Event()
        self._latest_release = None
        self._update_check_running = False
        self._build()
        for var in (self.start_branch_var, self.end_branch_var, self.code_var, self.section_var, self.check_var):
            var.trace_add("write", self._update_preview)
        self.selection_var.trace_add("write", self._refresh_selection)
        self.operation_var.trace_add("write", self._refresh_operation)
        self._refresh_selection()
        self._refresh_operation()
        self._refresh_resume()
        self.after(2500, self._check_for_updates)

    def _build(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        bg, card, navy, ink, muted, blue = "#edf2f7", "#ffffff", "#102c49", "#172b43", "#5c7089", "#175cd3"
        style.configure("TFrame", background=bg)
        style.configure("Card.TFrame", background=card)
        style.configure("Header.TFrame", background=navy)
        style.configure("TLabel", background=bg, foreground=ink, font=("Segoe UI", 10))
        style.configure("Card.TLabel", background=card, foreground=ink, font=("Segoe UI", 10))
        style.configure("HeaderTitle.TLabel", background=navy, foreground="#ffffff", font=("Segoe UI", 23, "bold"))
        style.configure("HeaderSubtitle.TLabel", background=navy, foreground="#c4d6e9", font=("Segoe UI", 10))
        style.configure("Version.TLabel", background="#224866", foreground="#e9f3fc", font=("Segoe UI", 9, "bold"), padding=(10, 6))
        style.configure("Subtitle.TLabel", background=bg, foreground=muted, font=("Segoe UI", 9))
        style.configure("Section.TLabel", background=card, foreground=navy, font=("Segoe UI", 12, "bold"))
        style.configure("Hint.TLabel", background=card, foreground=muted, font=("Segoe UI", 9))
        style.configure("Count.TLabel", background="#e7f0ff", foreground="#164f9e", font=("Segoe UI", 10, "bold"), padding=(9, 5))
        style.configure("TButton", font=("Segoe UI", 10), padding=(12, 8), background="#f7f9fc", foreground=ink, bordercolor="#d3deea")
        style.map("TButton", background=[("active", "#e2ebf7"), ("disabled", "#eef2f7")], foreground=[("disabled", "#9baaba")])
        style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"), padding=(16, 11), background=blue, foreground="white", bordercolor=blue, lightcolor=blue, darkcolor=blue)
        style.map("Primary.TButton", background=[("disabled", "#b4c5da"), ("active", "#114cae")], foreground=[("disabled", "#ffffff"), ("!disabled", "#ffffff")])
        style.configure("Danger.TButton", font=("Segoe UI", 10, "bold"), padding=(16, 11), background="#b54708", foreground="white", bordercolor="#b54708")
        style.map("Danger.TButton", background=[("disabled", "#d8c2b2"), ("active", "#923a06")], foreground=[("!disabled", "white"), ("disabled", "white")])
        style.configure("Choice.TRadiobutton", background=card, foreground=ink, font=("Segoe UI", 10, "bold"), padding=(8, 5))
        style.map("Choice.TRadiobutton", background=[("active", "#eaf2ff"), ("selected", "#eaf2ff")], foreground=[("disabled", "#9baaba"), ("selected", blue)])
        style.configure("Card.TCheckbutton", background=card, foreground=ink, font=("Segoe UI", 9))
        style.map("Card.TCheckbutton", background=[("active", card)])
        style.configure("TEntry", padding=8, fieldbackground="#f8fafc")
        style.configure("TCombobox", padding=7)
        style.configure("Horizontal.TProgressbar", troughcolor="#e2eaf3", background=blue, thickness=10, bordercolor="#e2eaf3")
        style.configure("Treeview", font=("Segoe UI", 10), rowheight=28)
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))

        header = ttk.Frame(self, style="Header.TFrame", padding=(24, 16))
        header.pack(fill="x")
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="Requisitantes", style="HeaderTitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(header, text="Auditor  /  Gestão de cadastros por filial", style="HeaderSubtitle.TLabel").grid(row=1, column=0, sticky="w", pady=(3, 0))
        ttk.Label(header, text=f"v{APP_VERSION}", style="Version.TLabel").grid(row=0, column=1, rowspan=2, sticky="e")

        footer = ttk.Frame(self, padding=(20, 10))
        footer.pack(side="bottom", fill="x")
        actions = ttk.Frame(footer)
        actions.pack(fill="x")
        self.start_button = ttk.Button(actions, text="Iniciar cadastro", style="Primary.TButton", command=self.start)
        self.start_button.pack(side="left")
        self.clear_button = ttk.Button(actions, text="Limpar dados", command=self.clear)
        self.clear_button.pack(side="left", padx=(8, 0))
        self.history_button = ttk.Button(actions, text="Histórico", command=self.show_history)
        self.history_button.pack(side="right")
        self.update_button = ttk.Button(actions, text="Verificar atualização", command=self._open_update, state="disabled")
        self.update_button.pack(side="right", padx=(0, 8))
        ttk.Label(footer, textvariable=self.status_var, style="Subtitle.TLabel", wraplength=950).pack(anchor="w", pady=(7, 0))
        self.update_status_var = tk.StringVar(value="Consultando atualizações…")
        ttk.Label(footer, textvariable=self.update_status_var, style="Subtitle.TLabel", wraplength=950).pack(anchor="w", pady=(2, 0))

        shell = ttk.Frame(self)
        shell.pack(fill="both", expand=True)
        canvas = tk.Canvas(shell, bg=bg, highlightthickness=0)
        scrollbar = ttk.Scrollbar(shell, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        outer = ttk.Frame(canvas, padding=(20, 16))
        content_id = canvas.create_window((0, 0), window=outer, anchor="nw")
        outer.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(content_id, width=event.width))
        def scroll(event):
            hovered = self.winfo_containing(event.x_root, event.y_root)
            if hovered is not None and str(hovered).startswith(str(canvas)):
                canvas.yview_scroll(int(-event.delta / 120), "units")
        canvas.bind_all("<MouseWheel>", scroll)

        resume = ttk.Frame(outer, style="Card.TFrame", padding=(16, 11))
        resume.pack(fill="x", pady=(0, 10))
        resume.columnconfigure(0, weight=1)
        ttk.Label(resume, text="Continuar trabalho", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(resume, textvariable=self.resume_var, style="Hint.TLabel", wraplength=670).grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.resume_button = ttk.Button(resume, text="Retomar lote", command=self.resume_pending, state="disabled")
        self.resume_button.grid(row=0, column=1, rowspan=2, sticky="e", padx=(12, 0))

        operation = ttk.Frame(outer, style="Card.TFrame", padding=(16, 12))
        operation.pack(fill="x", pady=(0, 10))
        ttk.Label(operation, text="Operação", style="Section.TLabel").pack(anchor="w")
        op_row = ttk.Frame(operation, style="Card.TFrame")
        op_row.pack(fill="x", pady=(7, 5))
        self.op_create = ttk.Radiobutton(op_row, text="Cadastrar requisitante", value="cadastrar", variable=self.operation_var, style="Choice.TRadiobutton")
        self.op_create.pack(side="left", padx=(0, 12))
        self.op_inactivate = ttk.Radiobutton(op_row, text="Inativar requisitante", value="inativar", variable=self.operation_var, style="Choice.TRadiobutton")
        self.op_inactivate.pack(side="left")
        self.operation_hint = ttk.Label(operation, style="Hint.TLabel", wraplength=895)
        self.operation_hint.pack(anchor="w")

        branch = ttk.Frame(outer, style="Card.TFrame", padding=(16, 13))
        branch.pack(fill="x", pady=(0, 10))
        branch_header = ttk.Frame(branch, style="Card.TFrame")
        branch_header.pack(fill="x")
        ttk.Label(branch_header, text="Filiais", style="Section.TLabel").pack(side="left")
        ttk.Label(branch_header, textvariable=self.selected_count_var, style="Count.TLabel").pack(side="right")
        modes = ttk.Frame(branch, style="Card.TFrame")
        modes.pack(fill="x", pady=(6, 5))
        self.mode_buttons = []
        for text, value in (("Uma filial", "unica"), ("Intervalo", "intervalo"), ("Lista personalizada", "lista")):
            widget = ttk.Radiobutton(modes, text=text, value=value, variable=self.selection_var, style="Choice.TRadiobutton")
            widget.pack(side="left", padx=(0, 8))
            self.mode_buttons.append(widget)
        self.range_frame = ttk.Frame(branch, style="Card.TFrame")
        self.range_frame.pack(fill="x")
        self.range_frame.columnconfigure(0, weight=1)
        self.range_frame.columnconfigure(1, weight=1)
        self.start_label = ttk.Label(self.range_frame, text="Filial inicial", style="Card.TLabel")
        self.start_label.grid(row=0, column=0, sticky="w")
        self.end_label = ttk.Label(self.range_frame, text="Filial final (incluída)", style="Card.TLabel")
        self.end_label.grid(row=0, column=1, sticky="w", padx=(12, 0))
        self.start_combo = ttk.Combobox(self.range_frame, textvariable=self.start_branch_var, values=BRANCH_LABELS, state="readonly")
        self.start_combo.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.end_combo = ttk.Combobox(self.range_frame, textvariable=self.end_branch_var, values=BRANCH_LABELS, state="readonly")
        self.end_combo.grid(row=1, column=1, sticky="ew", padx=(12, 0), pady=(4, 0))
        self.custom_frame = ttk.Frame(branch, style="Card.TFrame")
        self.custom_frame.columnconfigure(0, weight=1)
        ttk.Label(self.custom_frame, textvariable=self.custom_label_var, style="Card.TLabel", wraplength=700).grid(row=0, column=0, sticky="w")
        self.custom_button = ttk.Button(self.custom_frame, text="Selecionar e ordenar", command=self.choose_branches)
        self.custom_button.grid(row=0, column=1, sticky="e", padx=(10, 0))

        data_card = ttk.Frame(outer, style="Card.TFrame", padding=(16, 13))
        data_card.pack(fill="x", pady=(0, 10))
        ttk.Label(data_card, text="Dados do requisitante", style="Section.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        ttk.Label(data_card, text="Código do requisitante *", style="Card.TLabel").grid(row=1, column=0, sticky="w")
        self.section_label = ttk.Label(data_card, text="Código da seção (opcional)", style="Card.TLabel")
        self.section_label.grid(row=1, column=1, sticky="w", padx=(14, 0))
        self.code_entry = ttk.Entry(data_card, textvariable=self.code_var)
        self.code_entry.grid(row=2, column=0, sticky="ew", pady=(4, 7))
        self.section_entry = ttk.Entry(data_card, textvariable=self.section_var)
        self.section_entry.grid(row=2, column=1, sticky="ew", pady=(4, 7), padx=(14, 0))
        self.check_button = ttk.Checkbutton(data_card, text="Somente requisitar quando o usuário estiver logado", variable=self.check_var, style="Card.TCheckbutton")
        self.check_button.grid(row=3, column=0, columnspan=2, sticky="w")
        self.inactive_hint = ttk.Label(data_card, text="A inativação altera somente a situação do registro encontrado.", style="Hint.TLabel", wraplength=875)
        self.inactive_hint.grid(row=3, column=0, columnspan=2, sticky="w")
        self.inactive_hint.grid_remove()
        data_card.columnconfigure(0, weight=1)
        data_card.columnconfigure(1, weight=1)

        progress = ttk.Frame(outer, style="Card.TFrame", padding=(16, 12))
        progress.pack(fill="x")
        ttk.Label(progress, text="Resumo e acompanhamento", style="Section.TLabel").pack(anchor="w")
        ttk.Label(progress, textvariable=self.preview_var, style="Card.TLabel", wraplength=890, justify="left").pack(anchor="w", pady=(6, 8))
        ttk.Separator(progress).pack(fill="x", pady=(0, 8))
        ttk.Label(progress, textvariable=self.progress_summary_var, style="Card.TLabel").pack(anchor="w")
        self.progress_bar = ttk.Progressbar(progress, orient="horizontal", mode="determinate", maximum=1, variable=self.progress_var)
        self.progress_bar.pack(fill="x", pady=7)
        ttk.Label(progress, textvariable=self.current_branch_var, style="Hint.TLabel", wraplength=890).pack(anchor="w")
        self._form_widgets = [self.op_create, self.op_inactivate, *self.mode_buttons, self.start_combo, self.end_combo, self.custom_button, self.code_entry, self.section_entry, self.check_button]

    def _selected_range(self):
        mode = self.selection_var.get()
        if mode == "lista":
            return [branch_by_code(code) for code in self._custom_codes if code in BRANCH_CODES]
        start_label = self.start_branch_var.get()
        if start_label not in BRANCH_LABELS:
            return []
        start = BRANCH_LABELS.index(start_label)
        if mode == "unica":
            return [branch_by_code(BRANCH_CODES[start])]
        end_label = self.end_branch_var.get()
        if end_label not in BRANCH_LABELS:
            return []
        end = BRANCH_LABELS.index(end_label)
        if end < start:
            return []
        return [branch_by_code(code) for code in BRANCH_CODES[start:end + 1]]

    def _refresh_selection(self, *_):
        mode = self.selection_var.get()
        if mode == "lista":
            self.range_frame.pack_forget()
            self.custom_frame.pack(fill="x")
        else:
            self.custom_frame.pack_forget()
            self.range_frame.pack(fill="x")
            self.start_label.configure(text="Filial" if mode == "unica" else "Filial inicial")
            if mode == "unica":
                self.end_label.grid_remove()
                self.end_combo.grid_remove()
                self.start_combo.grid_configure(columnspan=2)
            else:
                self.start_combo.grid_configure(columnspan=1)
                self.end_label.grid()
                self.end_combo.grid()
        self._update_preview()

    def _refresh_operation(self, *_):
        inactivate = self.operation_var.get() == "inativar"
        self.start_button.configure(text="Iniciar inativação" if inactivate else "Iniciar cadastro", style="Danger.TButton" if inactivate else "Primary.TButton")
        self.operation_hint.configure(text=("Pesquisa pelo código, confere o registro e altera a situação para Inativo." if inactivate else "Inclui um novo requisitante ativo em cada filial selecionada."))
        if inactivate:
            self.section_label.grid_remove()
            self.section_entry.grid_remove()
            self.code_entry.grid_configure(columnspan=2)
            self.check_button.grid_remove()
            self.inactive_hint.grid()
        else:
            self.code_entry.grid_configure(columnspan=1)
            self.section_label.grid()
            self.section_entry.grid()
            self.check_button.grid()
            self.inactive_hint.grid_remove()
        self._update_preview()

    def choose_branches(self):
        win = tk.Toplevel(self)
        win.title("Selecionar filiais e ordem")
        win.geometry("940x570")
        win.minsize(730, 450)
        win.transient(self)
        win.grab_set()
        chosen = list(self._custom_codes)
        available = list(BRANCH_CODES)
        ttk.Label(win, text="Escolha as filiais e organize a ordem de execução", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=18, pady=(16, 5))
        area = ttk.Frame(win, padding=(16, 6))
        area.pack(fill="both", expand=True)
        area.columnconfigure(0, weight=1)
        area.columnconfigure(2, weight=1)
        area.rowconfigure(1, weight=1)
        ttk.Label(area, text="Filiais disponíveis").grid(row=0, column=0, sticky="w")
        ttk.Label(area, text="Fila de execução (de cima para baixo)").grid(row=0, column=2, sticky="w")
        left_frame = ttk.Frame(area)
        left_frame.grid(row=1, column=0, sticky="nsew", pady=(5, 0))
        right_frame = ttk.Frame(area)
        right_frame.grid(row=1, column=2, sticky="nsew", pady=(5, 0))
        def list_widget(parent):
            widget = tk.Listbox(parent, selectmode="extended", exportselection=False, font=("Segoe UI", 10), bg="white", fg="#172b43", selectbackground="#175cd3", relief="flat", highlightthickness=1, highlightcolor="#175cd3")
            sc = ttk.Scrollbar(parent, orient="vertical", command=widget.yview)
            widget.configure(yscrollcommand=sc.set)
            sc.pack(side="right", fill="y")
            widget.pack(fill="both", expand=True)
            return widget
        left, right = list_widget(left_frame), list_widget(right_frame)
        def refresh(selection=()):
            available[:] = [c for c in BRANCH_CODES if c not in chosen]
            left.delete(0, "end")
            right.delete(0, "end")
            for c in available:
                left.insert("end", branch_by_code(c)["label"])
            for i, c in enumerate(chosen, 1):
                right.insert("end", f"{i:02}. {branch_by_code(c)['label']}")
            for index in selection:
                right.selection_set(index)
        def add(all_branches=False):
            codes = available[:] if all_branches else [available[i] for i in left.curselection()]
            chosen.extend(codes)
            refresh()
        def remove():
            for i in reversed(right.curselection()):
                del chosen[i]
            refresh()
        def move(delta):
            indices = list(right.curselection())
            if not indices or (delta < 0 and indices[0] == 0) or (delta > 0 and indices[-1] == len(chosen)-1):
                return
            for i in (indices if delta < 0 else reversed(indices)):
                chosen[i], chosen[i+delta] = chosen[i+delta], chosen[i]
            refresh([i+delta for i in indices])
        middle = ttk.Frame(area)
        middle.grid(row=1, column=1, padx=12)
        for text, action in (("Adicionar →", add), ("← Remover", remove), ("Todas →", lambda: add(True)), ("Limpar fila", lambda: (chosen.clear(), refresh())), ("Subir ↑", lambda: move(-1)), ("Descer ↓", lambda: move(1))):
            ttk.Button(middle, text=text, command=action).pack(fill="x", pady=3)
        left.bind("<Double-Button-1>", lambda _e: add())
        right.bind("<Double-Button-1>", lambda _e: remove())
        refresh()
        bottom = ttk.Frame(win, padding=(16, 12))
        bottom.pack(fill="x")
        def apply():
            self._custom_codes = chosen[:]
            self._update_preview()
            win.destroy()
        ttk.Button(bottom, text="Cancelar", command=win.destroy).pack(side="right")
        ttk.Button(bottom, text="Aplicar seleção", style="Primary.TButton", command=apply).pack(side="right", padx=8)

    def _update_preview(self, *_):
        branches = self._selected_range()
        self.selected_count_var.set(f"{len(branches)} {'filial' if len(branches) == 1 else 'filiais'}")
        if self._custom_codes:
            shown = [branch_by_code(c)["label"] for c in self._custom_codes[:3]]
            self.custom_label_var.set(f"{len(self._custom_codes)} na fila: " + " → ".join(shown) + (" → …" if len(self._custom_codes) > 3 else ""))
        else:
            self.custom_label_var.set("Nenhuma filial selecionada")
        if not branches:
            range_text = "Selecione as filiais onde a operação será executada."
        else:
            names = [branch["label"] for branch in branches]
            shown = names if len(names) <= 4 else names[:2] + ["…"] + names[-1:]
            range_text = " → ".join(shown)
        code = self.code_var.get().strip() or "não informado"
        if self.operation_var.get() == "inativar":
            detail = f"Inativação • Requisitante {code} • Situação desejada: Inativo"
        else:
            section = self.section_var.get().strip() or "em branco"
            detail = f"Cadastro • Requisitante {code} • Seção: {section} • Ativo"
        self.preview_var.set(f"{range_text}\n{detail}")

    def clear(self):
        self.start_branch_var.set("")
        self.end_branch_var.set("")
        self._custom_codes = []
        self.code_var.set("")
        self.section_var.set("")
        self.check_var.set(True)
        self._update_preview()
        self.status_var.set("Pronto para configurar um novo lote.")
        self.progress_var.set(0)
        self.progress_bar.configure(maximum=1)
        self.progress_summary_var.set("Nenhuma filial processada.")
        self.current_branch_var.set("O andamento será exibido aqui.")
        self._refresh_resume()

    def _set_form_enabled(self, enabled):
        self._busy = not enabled
        for widget in self._form_widgets:
            widget.configure(state=("readonly" if isinstance(widget, ttk.Combobox) else "normal") if enabled else "disabled")
        for widget in (self.start_button, self.clear_button, self.history_button):
            widget.configure(state="normal" if enabled else "disabled")
        if enabled:
            self.update_button.configure(state="normal" if not self._update_installing else "disabled")
            self._refresh_resume()
        else:
            self.resume_button.configure(state="disabled")
            self.update_button.configure(state="disabled")

    def _refresh_resume(self):
        try:
            pending = load_batch()
        except (OSError, ValueError, TypeError, KeyError) as exc:
            self.resume_var.set(f"Não foi possível ler o ponto de retomada: {exc}")
            self.resume_button.configure(state="disabled")
            return
        if pending and pending["status"] not in ("concluido", "arquivado"):
            completed = len(pending["results"])
            total = len(pending["branches"])
            label = branch_by_code(pending["branches"][completed])["label"] if completed < total else "Finalizar histórico"
            operation = OPERATION_LABELS[pending["operation"]]
            self.resume_var.set(f"{operation} • Requisitante {pending['code']} • {completed}/{total}\nPróxima etapa: {label}")
            self.resume_button.configure(state="disabled" if self._busy or self._update_installing else "normal")
            if not self._busy and not self.progress_var.get():
                self.progress_bar.configure(maximum=total)
                self.progress_var.set(completed)
                self.progress_summary_var.set(f"{completed} de {total} filiais processadas no lote salvo.")
                self.current_branch_var.set(f"Retomar: {label}")
        else:
            self.resume_var.set("Nenhum lote pendente. O andamento é salvo a cada filial.")
            self.resume_button.configure(state="disabled")

    def start(self):
        if self._busy or self._update_installing:
            return
        branches = self._selected_range()
        operation = self.operation_var.get()
        code = self.code_var.get().strip()
        section = self.section_var.get().strip() if operation == "cadastrar" else ""
        checked = self.check_var.get() if operation == "cadastrar" else False
        if not branches or not code:
            messagebox.showwarning("Dados incompletos", "Selecione pelo menos uma filial e informe o código do requisitante.", parent=self)
            return
        if not valid_input(code) or (section and not valid_input(section)):
            messagebox.showwarning("Formato não suportado", "Use letras sem acento e números nos campos que o bot digita.", parent=self)
            return
        try:
            pending = load_batch()
        except (OSError, ValueError, TypeError, KeyError):
            messagebox.showerror("Lote salvo inválido", f"O arquivo de retomada não pôde ser lido. Preserve-o para diagnóstico:\n{BATCH_FILE}", parent=self)
            return
        replacing = bool(pending and pending["status"] not in ("concluido", "arquivado"))
        extra = "\n\nExiste um lote pendente. Ao iniciar um novo, o anterior será arquivado." if replacing else ""
        summary = (f"Operação: {OPERATION_LABELS[operation]}\nRequisitante: {code}\n"
                   f"Filiais: {len(branches)}\nPrimeira: {branches[0]['label']}\nÚltima: {branches[-1]['label']}\n"
                   + (f"Seção: {section or '(em branco)'}\n" if operation == "cadastrar" else "Situação desejada: Inativo\n")
                   + "\nDeixe o Auditor sem mensagens nem edições pendentes. O lote segue automaticamente e salva o andamento.\nCtrl + Shift + F9: solicitar pausa após a filial atual." + extra)
        if not messagebox.askokcancel("Revisar e iniciar", summary, parent=self):
            return
        batch = new_batch(operation, branches, code, section, checked)
        try:
            if replacing:
                archive_batch(pending)
            save_batch(batch)
        except OSError as exc:
            messagebox.showerror("Não foi possível salvar o lote", str(exc), parent=self)
            return
        self._launch_batch(batch)

    def resume_pending(self):
        if self._busy or self._update_installing:
            return
        try:
            batch = load_batch()
        except (OSError, ValueError, TypeError, KeyError) as exc:
            messagebox.showerror("Falha na retomada", str(exc), parent=self)
            return
        if not batch or batch["status"] in ("concluido", "arquivado"):
            self._refresh_resume()
            return
        done = len(batch["results"])
        total = len(batch["branches"])
        next_branch = branch_by_code(batch["branches"][done])["label"] if done < total else "Finalizar o histórico"
        if not messagebox.askokcancel("Retomar lote", f"{OPERATION_LABELS[batch['operation']]} • Requisitante {batch['code']}\n{done} de {total} filiais processadas.\nPróxima: {next_branch}\n\nFeche mensagens e descarte ou finalize qualquer edição anterior no Auditor. A filial que estava em execução será pesquisada/processada novamente, sem repetir as anteriores.", parent=self):
            return
        self.operation_var.set(batch["operation"])
        self._custom_codes = batch["branches"][:]
        self.selection_var.set("lista")
        self.code_var.set(batch["code"])
        self.section_var.set(batch["section"])
        self.check_var.set(batch["checked"])
        self._update_preview()
        self._launch_batch(batch)

    def _launch_batch(self, batch):
        total = len(batch["branches"])
        completed = len(batch["results"])
        self._pause_requested.clear()
        self.progress_bar.configure(maximum=total)
        self.progress_var.set(completed)
        self.progress_summary_var.set(f"{completed} de {total} filiais processadas.")
        self.current_branch_var.set("Preparando o Auditor…")
        self._set_form_enabled(False)
        self.status_var.set("Execução iniciada. Ctrl + Shift + F9 solicita pausa ao fim da filial.")
        self.iconify()
        threading.Thread(target=self._run_sequence, args=(batch,), daemon=True).start()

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
                        return "empty" if known_empty else "unknown_info"
                raise self._dialog_issue(pyautogui, dialog)
            time.sleep(0.2)
        return None

    def _record_field(self, hwnd, x, y):
        """Identifica o controle real sob a posição esperada; não interpreta texto da tela por aproximação."""
        if not self._point_in_window(hwnd, x, y):
            raise BranchIssue("Campo de requisitante/situação não identificado no formulário.")
        # WindowFromPoint pode pular controles desabilitados (comuns no modo de consulta).
        candidates = []
        for child in self._enum_windows(hwnd):
            if not any(kind in self._window_class(child).casefold() for kind in ("edit", "combo")):
                continue
            left, top, width, height = self._window_rect(child)
            if left <= x < left + width and top <= y < top + height:
                candidates.append((width * height, child))
        if candidates:
            return min(candidates)[1]
        raise BranchIssue("O controle do campo não permite leitura confiável; nenhuma alteração será feita.")

    def _read_field(self, hwnd):
        buffer = ctypes.create_unicode_buffer(512)
        result = ctypes.c_size_t()
        ok = self._user32.SendMessageTimeoutW(hwnd, 0x000D, len(buffer), ctypes.addressof(buffer), 2, 1200, ctypes.byref(result))
        if not ok:
            raise BranchIssue("O Auditor não respondeu à leitura do campo.")
        return buffer.value.strip()

    def _requisitante_points(self, pyautogui):
        hwnd = self._form_active()
        x, y, w, h = self._window_rect(hwnd)
        label = self._locate_template(pyautogui, "label_requisitante.png", (x, y, w, min(h, 650)), timeout=5, form=True)
        return hwnd, (label[0] + 135, label[1] + 10), (label[0] + 132, label[1] + 55)

    def _record_code(self, pyautogui, points):
        self._guard(pyautogui, form=True)
        hwnd, code_point, _ = points
        if self._form_active() != hwnd:
            raise UnsafeAuditorState("O formulário mudou durante a pesquisa.")
        return self._read_field(self._record_field(hwnd, *code_point))

    def _record_status(self, pyautogui, points):
        self._guard(pyautogui, form=True)
        hwnd, _, status_point = points
        if self._form_active() != hwnd:
            raise UnsafeAuditorState("O formulário mudou durante a leitura da situação.")
        return self._normalize(self._read_field(self._record_field(hwnd, *status_point)))

    def _navigation_state(self, pyautogui, name):
        # Ícones da barra do Auditor, recortados da gravação real. Comparação em cores.
        region = (230, 970, 42, 55) if name == "primeiro" else (283, 970, 42, 55)
        enabled = self._template_match(pyautogui, f"btn_{name}_registro.png", region, threshold=0.80, color=True)
        disabled = self._template_match(pyautogui, f"btn_{name}_desabilitado.png", region, threshold=0.80, color=True)
        if enabled and (not disabled or enabled[4] >= disabled[4] + 0.04):
            return "enabled", enabled
        if disabled and (not enabled or disabled[4] >= enabled[4] + 0.04):
            return "disabled", disabled
        return "uncertain", None

    def _navigate_record(self, pyautogui, match):
        x, y, w, h, _ = match
        self._click_checked(pyautogui, x + w // 2, y + h // 2, form=True, target=self._auditor_hwnd, settle=0.3)

    def _find_requisitante(self, pyautogui, code, points):
        """Pesquisa por leitura exata do código, sem digitar em campos de cadastro."""
        current = self._record_code(pyautogui, points)
        if current == code:
            return
        first_state, first = self._navigation_state(pyautogui, "primeiro")
        if first_state == "enabled":
            self._navigate_record(pyautogui, first)
            self._guard(pyautogui, seconds=0.7, form=True)
        elif first_state != "disabled":
            raise BranchIssue("Não consegui identificar o início da lista de requisitantes.")
        seen = set()
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline and len(seen) < 2000:
            current = self._record_code(pyautogui, points)
            if current == code:
                return
            state, next_button = self._navigation_state(pyautogui, "proximo")
            if state == "disabled":
                raise BranchIssue("Código não encontrado entre os registros disponíveis.", category="nao_encontrado")
            if state != "enabled" or not current or current in seen:
                raise BranchIssue("Não foi possível confirmar a navegação ou leitura de todos os registros.")
            seen.add(current)
            self._navigate_record(pyautogui, next_button)
            change_deadline = time.monotonic() + 3
            while time.monotonic() < change_deadline:
                new_code = self._record_code(pyautogui, points)
                if new_code and new_code != current:
                    break
                time.sleep(0.15)
            else:
                if self._navigation_state(pyautogui, "proximo")[0] == "disabled":
                    # O registro atual já tinha sido lido; fim da lista.
                    raise BranchIssue("Código não encontrado entre os registros disponíveis.", category="nao_encontrado")
                raise BranchIssue("A navegação não mudou o código do registro.")
        raise BranchIssue("Limite de pesquisa atingido; não foi possível confirmar se o código existe.")

    def _inactivate_requisitante(self, pyautogui, code):
        self._stage = "abertura da aba Requisitante"
        hwnd = self._form_active()
        x, y, w, h = self._window_rect(hwnd)
        self._click_template(pyautogui, "tab_requisitante.png", (x, y, w, min(h, 180)), form=True, target=hwnd, settle=0)
        if self._dismiss_empty_search(pyautogui) == "empty":
            raise BranchIssue("A filial não tem registros para pesquisar.", category="nao_encontrado")
        self._stage = "pesquisa do requisitante"
        points = self._requisitante_points(pyautogui)
        if self._checkmark_state(pyautogui)[0] != "inactive":
            raise BranchIssue("A pesquisa não está em modo de consulta.")
        self._find_requisitante(pyautogui, code, points)
        status = self._record_status(pyautogui, points)
        if status == "inativo":
            raise BranchIssue("O requisitante já está inativo.", category="ja_inativo")
        if status != "ativo" or self._record_code(pyautogui, points) != code:
            raise BranchIssue("Não foi possível conferir o código e a situação ativa.")
        self._stage = "edição do requisitante (F4)"
        if not self._template_match(pyautogui, "btn_editar_registro.png", (92, 970, 40, 55), threshold=0.85, color=True):
            raise BranchIssue("O botão Edita registro (F4) não está habilitado.")
        self._guard(pyautogui, form=True)
        pyautogui.press("f4")
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            self._guard(pyautogui, form=True)
            if self._checkmark_state(pyautogui)[0] == "active":
                break
            time.sleep(0.2)
        else:
            raise BranchIssue("O F4 não habilitou a edição.")
        points = self._requisitante_points(pyautogui)
        if self._record_code(pyautogui, points) != code or self._record_status(pyautogui, points) != "ativo":
            raise BranchIssue("O código ou a situação mudaram após F4; edição descartada.")
        self._stage = "alteração da situação para Inativo"
        hwnd, _, status_point = points
        if not self._user32.IsWindowEnabled(self._record_field(hwnd, *status_point)):
            raise BranchIssue("O campo Situação não está habilitado.")
        self._click_checked(pyautogui, *status_point, form=True, target=hwnd)
        pyautogui.write("Inativo", interval=0.12)
        self._guard(pyautogui, form=True)
        pyautogui.press("enter")
        self._guard(pyautogui, seconds=0.8, form=True)
        if self._record_code(pyautogui, points) != code or self._record_status(pyautogui, points) != "inativo":
            raise BranchIssue("Não foi possível confirmar código e situação Inativo antes de salvar.")

    def _verify_inactive_after_save(self, pyautogui, code):
        self._stage = "verificação da situação após salvar"
        points = self._requisitante_points(pyautogui)
        if self._record_code(pyautogui, points) != code or self._record_status(pyautogui, points) != "inativo":
            raise BranchIssue("A situação Inativo não pôde ser confirmada após o salvamento.")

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
        self._stage = "confirmação do registro (V)"
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            self._guard(pyautogui, form=True)
            state, match = self._checkmark_state(pyautogui)
            if state == "active":
                break
            time.sleep(0.2)
        else:
            raise BranchIssue("O V de confirmação não ficou habilitado.")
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

    def _close_and_save_branch(self, pyautogui, row_state, *, inactivation=False):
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
                # Mantém o fluxo de cadastro original. Na inativação válida, confirma a gravação
                # da tabela caso o V tenha apenas efetivado a alteração no formulário.
                label = "Não" if saved_by_dialog or (row_state == "posted" and not inactivation) else "Sim"
                # Não autoriza salvamento de outra aba caso o texto seja legível.
                readable = self._normalize(self._dialog_text(dialog))
                if "tabela de" in readable and "tabela de requisitante" not in readable:
                    raise BranchIssue("A confirmação se refere a outra tabela; salvamento recusado.", dialog=dialog)
                if inactivation and label == "Sim" and "tabela de requisitante" not in readable:
                    if not self._template_match(pyautogui, "msg_salvar_requisitante.png", self._window_rect(dialog[0]), threshold=0.86):
                        raise BranchIssue("Não consegui confirmar que a solicitação de gravação pertence à tabela de Requisitante.", dialog=dialog)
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
                    category = "duplicado" if duplicate else "indeterminado" if self._commit_attempted else (issue.category or "ignorado")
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

    def _pause_hotkey_loop(self, stop_event):
        """Registra uma combinação global enquanto o lote roda; não envia teclas ao Auditor."""
        if sys.platform != "win32":
            return
        api = ctypes.WinDLL("user32", use_last_error=True)
        api.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        api.RegisterHotKey.restype = wintypes.BOOL
        api.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        api.UnregisterHotKey.restype = wintypes.BOOL
        api.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
        api.PeekMessageW.restype = wintypes.BOOL
        hotkey_id = 0x1749
        # Ctrl + Shift + F9, MOD_NOREPEAT. Se já estiver ocupada, o checkpoint continua funcionando.
        if not api.RegisterHotKey(None, hotkey_id, 0x4000 | 0x0002 | 0x0004, 0x78):
            return
        try:
            msg = wintypes.MSG()
            while not stop_event.wait(0.08):
                while api.PeekMessageW(ctypes.byref(msg), None, 0x0312, 0x0312, 1):
                    if msg.wParam == hotkey_id:
                        self._pause_requested.set()
        finally:
            api.UnregisterHotKey(None, hotkey_id)

    def _run_sequence(self, batch):
        branches = [branch_by_code(code) for code in batch["branches"]]
        operation, code, section, checked = batch["operation"], batch["code"], batch["section"], batch["checked"]
        completed = len(batch["results"])
        current_branch = None
        current_index = completed
        started_at = time.monotonic()
        stop_hotkey = threading.Event()
        hotkey = threading.Thread(target=self._pause_hotkey_loop, args=(stop_hotkey,), daemon=True)
        hotkey.start()
        try:
            batch.update(status="executando", reason="")
            save_batch(batch)
            self._sync_batch_history(batch)
            if completed < len(branches):
                import pyautogui
                pyautogui.FAILSAFE = True
                screen = pyautogui.size()
                if tuple(screen) != REFERENCE_SIZE:
                    raise UnsafeAuditorState(f"Resolução detectada: {screen.width}x{screen.height}. O fluxo foi mapeado para 1920x1080.")
                time.sleep(5)
                self._bind_auditor()
                if self._checkmark_state(pyautogui)[0] == "active":
                    raise UnsafeAuditorState("O Auditor já tem uma inclusão/alteração em andamento. Finalize-a antes de retomar.")
            for current_index in range(completed, len(branches)):
                if self._pause_requested.is_set():
                    batch.update(status="pausado", current=None, reason="Pausa solicitada pelo operador.")
                    save_batch(batch)
                    self.after(0, lambda: self._stopped("Lote pausado. O próximo passo está salvo."))
                    return
                branch = branches[current_index]
                current_branch = branch
                self._branch_baseline = self._diversos_forms()
                self._branch_form = None
                self._commit_attempted = False
                self._stage = "início da filial"
                batch.update(current=branch["code"], reason="")
                # Grava o ponto antes de qualquer clique. Uma queda nesta filial permite repetir só esta tentativa.
                save_batch(batch)
                self._queue_progress(completed, len(branches), branch["label"], "em andamento")
                try:
                    self._open_branch(pyautogui, branch)
                    if operation == "inativar":
                        self._inactivate_requisitante(pyautogui, code)
                    else:
                        self._fill_requisitante(pyautogui, code, section, checked)
                    row_state = self._confirm_requisitante_row(pyautogui)
                    if operation == "inativar" and row_state == "posted":
                        self._verify_inactive_after_save(pyautogui, code)
                    category, detail = self._close_and_save_branch(pyautogui, row_state, inactivation=operation == "inativar")
                    if operation == "inativar" and row_state == "pending" and category == "gravado":
                        # A janela foi fechada por Sim, mas não houve leitura posterior do status.
                        category, detail = "indeterminado", "Salvamento solicitado; situação final não conferida na tela."
                except BranchIssue as issue:
                    if self._stage == "abertura da filial" and not issue.dialog and not self._auditor_dialogs() and not self._refresh_branch_form():
                        raise UnsafeAuditorState(f"Não consegui concluir a abertura: {issue}") from issue
                    stage = self._stage
                    self._queue_progress(completed, len(branches), branch["label"], "encerrando tentativa e avançando")
                    category, detail = self._recover_branch(pyautogui, issue)
                    detail = f"{stage}: {detail}"
                # O checkpoint é a fonte do histórico. Só incrementa a fila depois do fechamento validado.
                result = {"branch": branch["code"], "category": category, "detail": detail, "at": now_iso()}
                batch["results"].append(result)
                batch.update(current=None, reason="")
                try:
                    save_batch(batch)
                except OSError:
                    batch["results"].pop()
                    batch["current"] = branch["code"]
                    raise
                completed = len(batch["results"])
                self._sync_batch_history(batch)
                label = "Inativado" if operation == "inativar" and category == "gravado" else RESULT_LABELS[category]
                self._queue_progress(completed, len(branches), branch["label"], label)
            batch.update(status="concluido", current=None, reason="")
            save_batch(batch)
            counts = {category: 0 for category in RESULT_LABELS}
            for result in batch["results"]:
                counts[result["category"]] += 1
            summary = {"counts": counts, "total": len(branches), "duration": time.monotonic() - started_at, "operation": operation}
            self.after(0, lambda value=summary: self._finished(value))
        except Exception as exc:
            next_index = len(batch["results"])
            branch_label = branches[next_index]["label"] if next_index < len(branches) else "finalização do histórico"
            error = f"{branch_label}: {exc}"
            batch.update(status="interrompido", reason=str(exc)[:1000], current=branches[next_index]["code"] if next_index < len(branches) else None)
            try:
                save_batch(batch)
            except (OSError, ValueError) as checkpoint_error:
                error += f"\nFalha ao gravar a retomada: {checkpoint_error}"
            if current_branch is not None and next_index <= current_index and current_branch["code"] == batch["current"]:
                try:
                    self._add_interruption_history(batch, current_branch, f"Interrompido — {getattr(self, '_stage', '')}: {exc}")
                except OSError:
                    pass
            snapshot = {"completed": next_index, "total": len(branches), "branch": branch_label}
            self.after(0, lambda message=error, state=snapshot: self._failed(message, state))
        finally:
            stop_hotkey.set()
            hotkey.join(timeout=0.5)

    @staticmethod
    def _history_row(batch, branch_code, category, detail, at):
        label = "Inativado" if batch["operation"] == "inativar" and category == "gravado" else RESULT_LABELS.get(category, "Interrompido")
        return {"data_hora": at, "filial": branch_by_code(branch_code)["label"], "filial_codigo": branch_code,
                "requisitante": batch["code"], "secao": batch["section"], "operacao": OPERATION_LABELS[batch["operation"]],
                "lote_id": batch["id"], "resultado": category, "status": f"{label} — {detail}"}

    def _sync_batch_history(self, batch):
        history = self._read_history()
        existing = {(row.get("lote_id"), row.get("filial_codigo")) for row in history if row.get("resultado") != "interrompido"}
        changed = False
        for result in batch["results"]:
            key = (batch["id"], result["branch"])
            if key not in existing:
                history.append(self._history_row(batch, result["branch"], result["category"], result["detail"], result["at"]))
                existing.add(key)
                changed = True
        if changed:
            atomic_json(HISTORY_FILE, history)

    def _add_interruption_history(self, batch, branch, detail):
        history = self._read_history()
        history.append(self._history_row(batch, branch["code"], "interrompido", detail, now_iso()))
        atomic_json(HISTORY_FILE, history)

    def _stopped(self, text):
        self.deiconify()
        self.lift()
        self._set_form_enabled(True)
        self.title(APP_NAME)
        self.status_var.set(text)
        self.current_branch_var.set("Execução pausada entre filiais. Selecione Retomar lote quando quiser continuar.")

    def _finished(self, summary):
        self.deiconify()
        self.lift()
        self._set_form_enabled(True)
        self.title(APP_NAME)
        self.status_var.set("Lote concluído. Confira o resumo e o histórico.")
        duration = int(summary["duration"])
        elapsed = f"{duration // 60} min {duration % 60} s" if duration >= 60 else f"{duration} s"
        counts = summary["counts"]
        inactivate = summary["operation"] == "inativar"
        success_label = "Requisitantes inativados" if inactivate else "Cadastros gravados"
        result_text = f"Já inativos: {counts['ja_inativo']}\nNão encontrados: {counts['nao_encontrado']}\n" if inactivate else f"Já cadastrados: {counts['duplicado']}\n"
        messagebox.showinfo("Lote concluído", f"Operação: {OPERATION_LABELS[summary['operation']]}\nFiliais processadas: {summary['total']}\n"
                            f"{success_label}: {counts['gravado']}\n" + result_text + f"Ignorados por alerta/falha: {counts['ignorado']}\n"
                            f"Gravações não confirmadas: {counts['indeterminado']}\nTempo desta execução: {elapsed}", parent=self)

    def _failed(self, error, progress=None):
        self.deiconify()
        self.lift()
        self._set_form_enabled(True)
        self.title(APP_NAME)
        if progress:
            self.progress_summary_var.set(f"{progress['completed']} de {progress['total']} filiais processadas antes da interrupção.")
            self.current_branch_var.set(f"Retomada na filial: {progress['branch']}")
        self.status_var.set("Fluxo interrompido. O ponto de retomada foi preservado, se o arquivo estiver acessível.")
        messagebox.showerror("Fluxo interrompido", f"{error}\n\nConfira a tela do Auditor, feche avisos e finalize ou descarte a edição pendente. Em seguida, clique em Retomar lote.", parent=self)

    @staticmethod
    def _read_history():
        try:
            history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            return [item for item in history if isinstance(item, dict)] if isinstance(history, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def show_history(self):
        win = tk.Toplevel(self)
        win.title("Histórico de operações")
        win.geometry("1120x520")
        win.minsize(760, 360)
        records = self._read_history()
        counts = {**{category: 0 for category in RESULT_LABELS}, "interrompido": 0}
        for item in records:
            result = item.get("resultado")
            if result not in counts:
                status = self._normalize(str(item.get("status", "")))
                result = "duplicado" if any(word in status for word in ("duplic", "ja cadastrado")) else "gravado" if any(word in status for word in ("gravada", "gravado", "linha confirmada", "linha pendente salva")) else "indeterminado"
            counts[result] += 1
        ttk.Label(
            win,
            text=(f"{len(records)} registros • {counts['gravado']} gravados • {counts['duplicado']} já cadastrados • "
                  f"{counts['ja_inativo']} já inativos • {counts['nao_encontrado']} não encontrados • {counts['ignorado']} ignorados • {counts['indeterminado'] + counts['interrompido']} para conferir"),
            font=("Segoe UI", 10, "bold"), wraplength=1040,
        ).pack(anchor="w", padx=14, pady=(14, 8))
        grid = ttk.Frame(win)
        grid.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        columns = ("data", "operacao", "filial", "requisitante", "secao", "status")
        tree = ttk.Treeview(grid, columns=columns, show="headings", height=16)
        for col, title, width in (("data", "Data/hora", 175), ("operacao", "Operação", 100), ("filial", "Filial", 205), ("requisitante", "Requisitante", 130), ("secao", "Seção", 100), ("status", "Resultado", 460)):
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
            tree.insert("", "end", values=(item.get("data_hora"), item.get("operacao", "Cadastro"), item.get("filial"), item.get("requisitante"), item.get("secao"), item.get("status")))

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
                    writer = csv.DictWriter(output, fieldnames=("data_hora", "operacao", "filial", "requisitante", "secao", "resultado", "status", "lote_id"), delimiter=";", extrasaction="ignore")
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
            self.update_button.configure(text="Atualizar aplicativo", state="disabled" if self._busy or self._update_installing else "normal")
        else:
            self.update_status_var.set(f"Aplicativo atualizado (v{APP_VERSION}).")
            self.update_button.configure(text="Verificar atualização", state="disabled" if self._busy or self._update_installing else "normal")
        self.after(UPDATE_CHECK_INTERVAL_MS, self._check_for_updates)

    def _show_update_unavailable(self):
        self._update_check_running = False
        self.update_status_var.set("Não foi possível consultar o GitHub agora; nova tentativa em 10 minutos.")
        self.update_button.configure(text="Verificar atualização", state="disabled" if self._busy or self._update_installing else "normal")
        self.after(UPDATE_CHECK_INTERVAL_MS, self._check_for_updates)

    def _open_update(self):
        if self._busy or self._update_installing:
            return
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
            self._update_installing = True
            self.update_button.configure(state="disabled")
            self.resume_button.configure(state="disabled")
            self.start_button.configure(state="disabled")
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
        self._update_installing = False
        self.start_button.configure(state="normal")
        self._refresh_resume()
        self.update_button.configure(state="normal")
        self.update_status_var.set("A atualização falhou. O aplicativo atual continua disponível.")
        messagebox.showerror("Falha na atualização", f"Não foi possível instalar a atualização:\n{error}", parent=self)


if __name__ == "__main__":
    RequisitanteApp().mainloop()
