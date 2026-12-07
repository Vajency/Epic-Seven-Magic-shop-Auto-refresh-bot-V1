"""itu's bot: a simple pixel cat GUI around nixieda's Epic Seven Secret Shop bot.

The bot itself (bot_loja_secreta.py, idiomas.py) is nixieda's code, unchanged, MIT license.
This file is only the window: it picks items and a skystone budget, then runs bot.executar().
"""
import ctypes
import json
import sys
import threading
import time
import traceback
import webbrowser
import tkinter as tk
from ctypes import wintypes

import bot_loja_secreta as bot
import idiomas
from idiomas import t
from textos_gui import LANGS, T

ARQUIVO_CONFIG = bot.PASTA / "config_cat.json"
NOME_TRAVA = "ItusBotWindow"
DISCORD_URL = "https://discord.gg/EpUtBnFBbg"
YOUTUBE_URL = "https://www.youtube.com/@baloneybalobal"
SEGUNDOS_POR_RENOVACAO = 4  # measured by the original author in the real game

BG, PANEL, FIELD = "#0a1328", "#111f3d", "#08101f"
ACCENT, ACCENT_HI = "#3b82f6", "#5b9bff"
TEXT, MUTED, GOLD = "#dbe7ff", "#7f93b8", "#ffd666"
OK, BAD = "#7ee2a8", "#ff8da1"
FONT, FONT_B = ("Segoe UI", 10), ("Segoe UI", 10, "bold")


def tempo(segundos):
    minutos = max(1, round(segundos / 60))
    return f"{minutos} min" if minutos < 60 else f"{minutos // 60} h {minutos % 60:02d} min"


def botao(pai, texto, comando, bg, hi, **extra):
    b = tk.Button(pai, text=texto, command=comando, bg=bg, fg="white", activebackground=hi, activeforeground="white",
                  relief="flat", bd=0, font=FONT_B, cursor="hand2", pady=9, **extra)
    b.bind("<Enter>", lambda e: b.config(bg=hi))
    b.bind("<Leave>", lambda e: b.config(bg=bg))
    return b


def link(pai, url, bg):
    l = tk.Label(pai, text=url, bg=bg, fg=ACCENT_HI, font=("Segoe UI", 9, "underline"), cursor="hand2")
    l.bind("<Button-1>", lambda e: webbrowser.open(url))
    return l


def retangulos_do_jogo():
    """(game window rect, usable monitor area), or (None, None). Same idea as the original interface."""
    user32 = ctypes.windll.user32
    hwnd = user32.FindWindowW(None, bot.TITULO_JANELA)
    if not hwnd or user32.IsIconic(hwnd):
        return None, None
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom), bot.areas_do_monitor(hwnd)[0]


def ao_lado(jogo, area, tamanho):
    jx1, jy1, jx2, _ = jogo
    ax1, ay1, ax2, ay2 = area
    w, h = tamanho
    y = max(min(jy1, ay2 - h), ay1)
    if jx1 - w - 12 >= ax1:
        return jx1 - w - 12, y
    if jx2 + 12 + w <= ax2:
        return jx2 + 12, y
    return None


def ja_aberto():
    """Two copies would fight over the mouse and spend double."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = wintypes.HANDLE
    trava = k32.CreateMutexW(None, False, NOME_TRAVA)
    return ctypes.get_last_error() in (183, 5), trava  # keep `trava` alive for the whole run


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("itu's bot")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.fechar)
        self.modelos, self.telas = bot.carregar_modelos()
        self.trabalho = self.bot_atual = self.janela_atual = self.resultado = None
        self.fechando = False
        self.gatos = []
        self.logo = None
        pasta = bot.PASTA_RECURSOS / "visual"
        try:
            self.logo = tk.PhotoImage(file=str(pasta / "icone.png"))
            self.iconphoto(True, self.logo)
            self.gatos = [tk.PhotoImage(file=str(pasta / n)).zoom(4) for n in ("cat_a.png", "cat_b.png")]  # nearest = crisp pixels
        except tk.TclError:
            pass
        cfg = self.ler_config()
        self.lg = cfg.get("lang") if cfg.get("lang") in T else "en"
        self.primeira = cfg.get("lang") not in T
        self.marcados = {i: tk.BooleanVar(value=i.chave in cfg.get("itens", [i.chave for i in bot.ITENS if i.padrao]))
                         for i in bot.ITENS}
        self.pedras = tk.StringVar(value=str(cfg.get("pedras", "300")))
        self.pedras.trace_add("write", lambda *_: self.legenda())
        self.idioma_bot()
        self.montar()
        self.escuro()
        self.update_idletasks()
        self.posicionar()
        self.after(200, self.acompanhar)
        self.after(3000, self.piscar)
        if self.primeira:
            self.after(300, lambda: self.escolher_idioma(True))

    def s(self, chave, **kw):
        texto = T[self.lg][chave]
        return texto.format(**kw) if kw else texto

    def idioma_bot(self):
        idiomas.definir(self.lg if self.lg in idiomas.IDIOMAS else "en")

    # ---------------------------------------------------------------- layout
    def montar(self):
        for w in self.winfo_children():
            w.destroy()

        # Header: keep the original pixel cat and dark-blue visual identity.
        topo = tk.Frame(self, bg=BG)
        topo.pack(fill="x", padx=16, pady=(12, 8))
        self.gato = tk.Label(topo, image=self.gatos[0] if self.gatos else "", bg=BG)
        if self.gatos:
            self.gato.pack(side="left")
        tx = tk.Frame(topo, bg=BG)
        tx.pack(side="left", padx=12)
        tk.Label(tx, text="itu's bot", bg=BG, fg=TEXT, font=("Segoe UI", 18, "bold")).pack(anchor="w")
        tk.Label(tx, text=self.s("tag"), bg=BG, fg=MUTED, font=FONT).pack(anchor="w")

        # Two balanced columns make the window compact and almost square.
        content = tk.Frame(self, bg=BG)
        content.pack(fill="both", expand=True, padx=14, pady=4)
        content.columnconfigure(0, weight=11, uniform="columns")
        content.columnconfigure(1, weight=10, uniform="columns")
        left = tk.Frame(content, bg=PANEL)
        right = tk.Frame(content, bg=PANEL)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        right.grid(row=0, column=1, sticky="nsew", padx=(5, 0))

        tk.Label(left, text=self.s("buy"), bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=12, pady=(10, 5))
        for item in bot.ITENS:
            tk.Checkbutton(left, text=self.s(item.chave), variable=self.marcados[item],
                           indicatoron=False, anchor="w", padx=10, bg=FIELD, fg=MUTED,
                           selectcolor=ACCENT, activebackground=ACCENT_HI,
                           activeforeground="white", relief="flat", bd=0, font=FONT_B,
                           cursor="hand2", pady=7).pack(fill="x", padx=10, pady=3)

        linha = tk.Frame(left, bg=PANEL)
        linha.pack(fill="x", padx=12, pady=(12, 3))
        tk.Label(linha, text=self.s("stones"), bg=PANEL, fg=TEXT, font=FONT).pack(side="left")
        tk.Entry(linha, textvariable=self.pedras, width=8, justify="center", bg=FIELD,
                 fg=GOLD, insertbackground=GOLD, relief="flat", font=FONT_B,
                 highlightthickness=1, highlightbackground="#1e3260",
                 highlightcolor=ACCENT).pack(side="right", ipady=4)
        self.nota = tk.Label(left, text="", bg=PANEL, fg=MUTED, font=("Segoe UI", 8),
                             anchor="w", wraplength=230, justify="left")
        self.nota.pack(fill="x", padx=12, pady=(2, 12))

        tk.Label(right, text=self.s("refreshes"),
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=12, pady=(10, 4))
        stats = tk.Frame(right, bg=PANEL)
        stats.pack(fill="x", padx=8, pady=(0, 4))
        self.valor = {}
        for i, (chave, nome) in enumerate((("ren", "refreshes"), ("ped", "sky"),
                                            ("marca", "marca"), ("medalha", "medalha"))):
            c = tk.Frame(stats, bg=FIELD)
            c.grid(row=i // 2, column=i % 2, sticky="nsew", padx=3, pady=3)
            stats.columnconfigure(i % 2, weight=1)
            self.valor[chave] = tk.Label(c, text="0", bg=FIELD, fg=GOLD,
                                         font=("Segoe UI", 15, "bold"))
            self.valor[chave].pack(pady=(7, 0))
            tk.Label(c, text=self.s(nome), bg=FIELD, fg=MUTED,
                     font=("Segoe UI", 8)).pack(pady=(0, 7))
        self.ouro = tk.Label(right, text="", bg=PANEL, fg=MUTED, font=("Segoe UI", 8))
        self.ouro.pack(pady=(2, 8))

        tk.Label(right, text=self.s("lang"), bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=12, pady=(5, 3))
        self.language_button = botao(
            right, f"{dict(LANGS)[self.lg]}  ▾",
            lambda: self.escolher_idioma(False), FIELD, ACCENT, anchor="w"
        )
        self.language_button.pack(fill="x", padx=10, pady=(0, 8))

        links = tk.Frame(right, bg=PANEL)
        links.pack(fill="x", padx=12, pady=(0, 8))
        for chave, url in (("discord", DISCORD_URL), ("youtube", YOUTUBE_URL)):
            tk.Label(links, text=self.s(chave), bg=PANEL, fg=MUTED,
                     font=("Segoe UI", 8)).pack(anchor="w")
            link(links, url, bg=PANEL).pack(anchor="w", pady=(0, 4))

        controls = tk.Frame(self, bg=BG)
        controls.pack(fill="x", padx=14, pady=(8, 3))
        self.b_iniciar = botao(controls, self.s("start"), self.iniciar, ACCENT, ACCENT_HI)
        self.b_iniciar.pack(side="left", expand=True, fill="x", padx=(0, 4))
        if self.rodando:
            self.b_iniciar.config(state="disabled")
        botao(controls, self.s("stop"), self.parar, "#1e2f55", "#2a4177").pack(
            side="left", expand=True, fill="x", padx=(4, 0))

        self.status = tk.Label(self, text="", bg=BG, fg=MUTED, font=("Segoe UI", 9),
                               wraplength=560, justify="left", anchor="w")
        self.status.pack(fill="x", padx=16, pady=(4, 2))
        tk.Label(self, text=self.s("join"), bg=BG, fg=GOLD,
                 font=("Segoe UI", 8, "bold"), wraplength=560,
                 justify="left").pack(anchor="w", padx=16, pady=(2, 2))
        tk.Label(self, text=self.s("credit"), bg=BG, fg="#4a5d85",
                 font=("Segoe UI", 8)).pack(pady=(2, 8))

        self.escrever(self.s("ready"))
        self.legenda()

    def piscar(self):
        if self.gatos and not self.fechando:
            try:
                self.gato.config(image=self.gatos[1])
                self.after(150, lambda: self.gato.config(image=self.gatos[0]))
            except tk.TclError:
                pass
            self.after(3000, self.piscar)

    # ---------------------------------------------------------------- popups
    def janela(self, fechavel):
        j = tk.Toplevel(self, bg=PANEL)
        j.title("itu's bot")
        j.resizable(False, False)
        j.transient(self)
        if not fechavel:
            j.protocol("WM_DELETE_WINDOW", lambda: None)
        self.update_idletasks()
        return j

    def centrar(self, j):
        j.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - j.winfo_reqwidth()) // 2
        y = self.winfo_rooty() + (self.winfo_height() - j.winfo_reqheight()) // 2
        j.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        j.grab_set()
        j.focus_force()

    def escolher_idioma(self, primeira):
        j = self.janela(not primeira)
        tk.Label(j, text=self.s("pick_lang"), bg=PANEL, fg=TEXT,
                 font=FONT_B).pack(padx=18, pady=(16, 8))

        busca = tk.Entry(j, bg=FIELD, fg=TEXT, insertbackground=TEXT,
                         relief="flat", font=FONT, highlightthickness=1,
                         highlightbackground="#1e3260", highlightcolor=ACCENT)
        busca.pack(fill="x", padx=18, pady=(0, 8), ipady=7)
        lista = tk.Listbox(j, bg=FIELD, fg=TEXT, selectbackground=ACCENT,
                           selectforeground="white", relief="flat", bd=0,
                           font=FONT, height=11, activestyle="none",
                           exportselection=False)
        lista.pack(side="left", fill="both", expand=True)
        scroll = tk.Scrollbar(j, orient="vertical", command=lista.yview)
        scroll.pack(side="right", fill="y", padx=(0, 18), pady=(0, 12))
        lista.configure(yscrollcommand=scroll.set)
        lista.pack_configure(padx=(18, 0), pady=(0, 12))

        visibles = []

        def rellenar(*_):
            query = busca.get().casefold().strip()
            visibles.clear()
            lista.delete(0, "end")
            for codigo, nombre in LANGS:
                if query in nombre.casefold() or query in codigo.casefold():
                    visibles.append((codigo, nombre))
                    lista.insert("end", nombre)
            if visibles:
                lista.selection_clear(0, "end")
                lista.selection_set(0)

        def elegir(_event=None):
            seleccion = lista.curselection()
            if not seleccion:
                return
            codigo = visibles[seleccion[0]][0]
            self.lg = codigo
            self.idioma_bot()
            self.primeira = False
            self.salvar_config()
            j.destroy()
            self.montar()
            self.update_idletasks()
            self.posicionar()
            if primeira:
                self.after(200, self.popup_discord)

        busca.bind("<KeyRelease>", rellenar)
        lista.bind("<Double-Button-1>", elegir)
        lista.bind("<Return>", elegir)
        busca.bind("<Return>", lambda _e: (lista.focus_set(), elegir()))
        rellenar()
        j.geometry("300x360")
        self.centrar(j)
        busca.focus_set()

    def popup_discord(self):
        j = self.janela(True)
        tk.Label(j, text=self.s("popup"), bg=PANEL, fg=GOLD, font=("Segoe UI", 13, "bold")).pack(padx=28, pady=(20, 8))
        link(j, DISCORD_URL, bg=PANEL).pack(padx=28, pady=(0, 14))
        botao(j, self.s("later"), j.destroy, "#1e2f55", "#2a4177", width=18).pack(padx=28, pady=(0, 20))
        self.centrar(j)

    def escuro(self):
        """Dark title bar on Windows 10/11 (silently ignored if not supported)."""
        try:
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            dwm = ctypes.windll.dwmapi
            for atributo, valor in ((20, 1), (35, 0x00281300 | 0x0a)):  # dark mode, caption colour (BGR)
                dwm.DwmSetWindowAttribute(hwnd, atributo, ctypes.byref(ctypes.c_int(valor)), 4)
        except Exception:
            pass

    def posicionar(self):
        w, h = self.winfo_reqwidth() + 16, self.winfo_reqheight() + 39
        jogo, area = retangulos_do_jogo()
        ponto = ao_lado(jogo, area, (w, h)) if jogo else None
        if ponto is None:
            ponto = ((self.winfo_screenwidth() - w) // 2, max((self.winfo_screenheight() - h) // 2 - 30, 0))
        self.geometry(f"+{ponto[0]}+{ponto[1]}")

    # ---------------------------------------------------------------- state
    def escrever(self, texto, cor=MUTED):
        self.status.config(text=texto, fg=cor)

    def ler_config(self):
        try:
            return json.loads(ARQUIVO_CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def salvar_config(self):
        try:
            ARQUIVO_CONFIG.write_text(json.dumps({"itens": [i.chave for i in bot.ITENS if self.marcados[i].get()],
                                                  "pedras": self.pedras.get(), "lang": None if self.primeira else self.lg}),
                                      encoding="utf-8")
        except OSError:
            pass

    def valor_pedras(self):
        texto = self.pedras.get().strip()
        return int(texto) if texto.isdigit() else None

    def legenda(self):
        p = self.valor_pedras()
        if p is None:
            self.nota.config(text=self.s("num"))
        elif p < bot.CUSTO_RENOVACAO:
            self.nota.config(text=self.s("under"))
        else:
            n = p // bot.CUSTO_RENOVACAO
            self.nota.config(text=self.s("eq", n=n, t=tempo(n * SEGUNDOS_POR_RENOVACAO)))

    @property
    def rodando(self):
        return self.trabalho is not None and self.trabalho.is_alive()

    # ---------------------------------------------------------------- run
    def iniciar(self):
        if self.rodando:
            return
        itens = tuple(i for i in bot.ITENS if self.marcados[i].get())
        pedras = self.valor_pedras()
        if not itens:
            return self.escrever(self.s("pick"), BAD)
        if pedras is None:
            return self.escrever(self.s("num"), BAD)
        if bot.jogo_precisa_admin():
            return self.escrever(t("precisa_admin"), BAD)
        self.salvar_config()
        self.pedido_parada = threading.Event()
        self.bot_atual = self.janela_atual = self.resultado = None
        self.inicio = time.monotonic()
        self.limites = bot.Limites(pedras=pedras)
        self.escrever(self.s("starting"), ACCENT_HI)
        self.trabalho = threading.Thread(target=self.trabalhar, args=(itens, self.limites), daemon=True)
        self.trabalho.start()
        self.b_iniciar.config(state="disabled")

    def trabalhar(self, itens, limites):
        try:
            self.janela_atual = bot.Janela(self.pedido_parada)
            self.bot_atual = bot.Bot(self.janela_atual, self.modelos, self.telas, itens)
            self.resultado = bot.executar(self.janela_atual, self.bot_atual, limites)
        except bot.Parada as erro:
            bot.log(t("log_parei", motivo=erro))
            self.resultado = erro
        except Exception:
            bot.log(traceback.format_exc())
            self.resultado = bot.Parada("erro_inesperado")

    def parar(self):
        if self.rodando:
            self.pedido_parada.set()
            self.escrever(self.s("stopping"), MUTED)

    def acompanhar(self):
        b, j = self.bot_atual, self.janela_atual
        if j is not None and j.ajustou:  # the game window was resized and may now cover this one
            j.ajustou = False
            jogo, _ = retangulos_do_jogo()
            if jogo and jogo[0] < self.winfo_rootx() + self.winfo_width() and jogo[2] > self.winfo_rootx():
                self.posicionar()
        if b is not None:
            self.valor["ren"].config(text=str(b.renovacoes))
            self.valor["ped"].config(text=str(b.renovacoes * bot.CUSTO_RENOVACAO))
            self.valor["marca"].config(text=str(b.compras[bot.ITENS[0]]))
            self.valor["medalha"].config(text=str(b.compras[bot.ITENS[1]]))
            self.ouro.config(text=f"{idiomas.formatar(b.ouro_gasto())} {self.s('gold')}")
        if self.rodando:
            if j is not None and j.pausado:
                self.escrever(t(j.pausado), GOLD)
            elif b is not None and not self.pedido_parada.is_set():
                total = self.limites.renovacoes
                self.escrever(self.s("prog", n=b.renovacoes, total=total) if total else self.s("look"), ACCENT_HI)
        elif self.trabalho is not None:
            self.terminou()
        if not self.fechando:
            self.after(150, self.acompanhar)

    def terminou(self):
        self.trabalho = None
        self.b_iniciar.config(state="normal")
        gasto = tempo(time.monotonic() - self.inicio)
        r, b = self.resultado, self.bot_atual
        if r is None:
            self.escrever(self.s("done0") if not b.renovacoes else self.s("done", n=b.renovacoes, t=gasto), OK)
        elif isinstance(r, bot.ParadaPedida):
            self.escrever(self.s("stopped", t=gasto, r=r), MUTED)
        else:
            self.escrever(self.s("stoppedb", r=r), BAD)
        self.deiconify()
        self.lift()

    def fechar(self):
        self.fechando = True
        self.salvar_config()
        if self.rodando:
            self.pedido_parada.set()
            self.withdraw()
            self.after(100, self.fechar)
            return
        self.destroy()

    def report_callback_exception(self, tipo, valor, rastro):
        bot.log("".join(traceback.format_exception(tipo, valor, rastro)))


def main():
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("secretshopcat.epicseven")
    aberto, _trava = ja_aberto()
    if aberto:
        return
    try:
        App().mainloop()
    except Exception as erro:  # no console in the exe: show the error in a box
        bot.log(traceback.format_exc())
        ctypes.windll.user32.MessageBoxW(None, f"could not open the program.\n\n{erro}", "itu's bot", 0x10)


if __name__ == "__main__":
    main()
