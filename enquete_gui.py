"""
Interface graphique pour EcoAuditMod.

Lance:
    python enquete_gui.py

Necessite uniquement la stdlib + requests. Pas d'autre dependance.
"""

from __future__ import annotations

import csv
import os
import subprocess
import sys
import threading
import traceback
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import tkinter as tk
from tkinter import ttk, filedialog, messagebox


# ---------------- Bootstrap dependances ----------------

def _ensure(pkg: str, import_name: str | None = None) -> None:
    """Installe pkg via pip si l'import echoue. Leve SystemExit si l'install rate."""
    name = import_name or pkg
    try:
        __import__(name)
        return
    except ImportError:
        pass
    print(f"[setup] '{name}' manquant, installation via pip…")
    try:
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--quiet", pkg]
        )
    except subprocess.CalledProcessError as ex:
        print(f"[setup] echec pip install {pkg} : {ex}", file=sys.stderr)
        sys.exit(2)
    try:
        __import__(name)
    except ImportError as ex:
        print(f"[setup] import '{name}' impossible meme apres install : {ex}", file=sys.stderr)
        sys.exit(2)


_ensure("requests")

import requests  # noqa: E402


# Adresse du serveur Eco + port WebServer (3001 par defaut).
# Surcharge possible via la variable d'environnement ECO_AUDIT_HOST.
DEFAULT_HOST = os.environ.get("ECO_AUDIT_HOST", "localhost:3001")

EVENT_TYPES = [
    "(tous)",
    "user.login",
    "user.logout",
    "user.join_first",
    "chat.message",
    "block.mined",
    "item.pickup",
    "food.eaten",
]

# Libelles francais (verbes) pour l'affichage. Si la clef n'est pas listee, on
# derive automatiquement un libelle humain a partir du nom de la classe GameAction.
TYPE_LABELS: dict[str, str] = {
    # Hooks dedies
    "user.login":          "s'est connecte",
    "user.logout":         "s'est deconnecte",
    "user.join_first":     "a rejoint le serveur",
    "chat.message":        "a parle",
    "block.mined":         "a mine un bloc",
    "item.pickup":         "a ramasse",
    "food.eaten":          "a mange",
    # GameActions Eco connues (action.*)
    "action.DeleteBlock":        "a casse un bloc",
    "action.PlaceBlock":         "a pose un bloc",
    "action.ChangeBlock":        "a modifie un bloc",
    "action.ChopTree":           "a coupe un arbre",
    "action.TreeDamage":         "a frappe un arbre",
    "action.TreeFell":           "a abattu un arbre",
    "action.HarvestPlant":       "a recolte une plante",
    "action.DestroyPlant":       "a detruit une plante",
    "action.PlantSeeds":         "a plante des graines",
    "action.Fertilize":          "a fertilise",
    "action.PickupItem":         "a ramasse un objet",
    "action.PickupRubbles":      "a ramasse des debris",
    "action.DropItem":           "a jete un objet",
    "action.AddToInventory":     "a ajoute a son inventaire",
    "action.TakeFromInventory":  "a retire de son inventaire",
    "action.MoveOrPlaceItem":    "a deplace un objet",
    "action.MoveItem":           "a deplace un objet",
    "action.GrabItem":           "a attrape un objet",
    "action.PutInInventory":     "a depose dans un inventaire",
    "action.TakeFromStorage":    "a retire d'un stockage",
    "action.StoreItem":          "a depose dans un stockage",
    "action.CompleteWorkOrder":  "a termine un craft",
    "action.StartWorkOrder":     "a lance un craft",
    "action.CraftRecipe":        "a lance un craft",
    "action.Craft":              "a craft",
    "action.UseSkill":           "a utilise une competence",
    "action.LearnSkill":         "a appris une competence",
    "action.EarnXP":             "a gagne de l'XP",
    "action.LevelUp":            "a monte de niveau",
    "action.Eat":                "a mange",
    "action.Drink":              "a bu",
    "action.ClaimProperty":      "a revendique un terrain",
    "action.UnclaimProperty":    "a libere un terrain",
    "action.Trade":              "a fait un echange",
    "action.Purchase":           "a achete",
    "action.Sell":               "a vendu",
    "action.DepositCurrency":    "a depose de l'argent",
    "action.WithdrawCurrency":   "a retire de l'argent",
    "action.Currency":           "transaction",
    "action.Pay":                "a paye",
    "action.Attack":             "a attaque",
    "action.Damage":             "a blesse",
    "action.Kill":               "a tue",
    "action.Death":              "est mort",
    "action.EnterVehicle":       "est monte dans un vehicule",
    "action.ExitVehicle":        "est descendu d'un vehicule",
    "action.UseTool":            "a utilise un outil",
    "action.BurnCalories":       "a brule des calories",
    "action.HitBlock":           "a frappe un bloc",
    "action.PlaceObject":        "a pose un objet",
    "action.PickupObject":       "a ramasse un objet",
    "action.DemolishObject":     "a demoli un objet",
    "action.Vote":               "a vote",
    "action.ProposeLaw":         "a propose une loi",
    "action.ChangeSettings":     "a change un reglage",
    "action.ReadEcopedia":       "a consulte l'ecopedia",
    # Variantes observees sur le serveur reel
    "action.Play":                  "a joue une animation",
    "action.OpenAction":            "a ouvert",
    "action.CloseAction":           "a ferme",
    "action.InventoryAction":       "action d'inventaire",
    "action.ChopStump":             "a coupe une souche",
    "action.CleanupTreeDebris":     "a nettoye des debris d'arbre",
    "action.DropOrPickupBlock":     "a pris ou pose un bloc",
    "action.DigOrMine":             "a creuse ou mine",
    "action.HarvestOrHunt":         "a recolte ou chasse",
    "action.Dig":                   "a creuse",
    "action.Mine":                  "a mine",
    "action.Harvest":               "a recolte",
    "action.Hunt":                  "a chasse",
    "action.Build":                 "a construit",
    "action.Plant":                 "a plante",
    "action.Till":                  "a laboure",
    "action.Water":                 "a arrose",
    "action.FishCatch":             "a peche",
    "action.Fish":                  "a peche",
}

_CAMEL_RE = __import__("re").compile(r"(?<!^)(?=[A-Z])")

# Libellés français des colonnes de tableau (clés internes -> libellé affiché)
COLUMN_LABELS: dict[str, str] = {
    "id":        "ID",
    "timestamp": "Date / Heure",
    "type":      "Action",
    "player":    "Joueur",
    "target":    "Cible",
    "qty":       "Qté",
    "tool":      "Outil",
    "object":    "Objet",
    "location":  "Position",
    "details":   "Détails",
    "extra":     "Autres",
    # stats
    "clef":      "Valeur",
    "total":     "Total",
}

BY_LABEL: dict[str, str] = {
    "type":   "action",
    "player": "joueur",
    "target": "cible",
}


def label_for_type(raw: str | None) -> str:
    """Retourne un libelle francais pour un event_type. Fallback: humanise le
    nom de la classe en decoupant le CamelCase."""
    if not raw:
        return ""
    if raw in TYPE_LABELS:
        return TYPE_LABELS[raw]
    if raw.startswith("action."):
        suffix = raw.split(".", 1)[1]
        pretty = " ".join(_CAMEL_RE.split(suffix)).lower()
        return f"a fait : {pretty}"
    return raw


# -------------------- API --------------------


class Api:
    TIMEOUT = 30

    def __init__(self, host: str):
        self.base = f"http://{host}/api/audit"
        self.host = host

    def _get(self, path: str, params: dict | None = None) -> Any:
        try:
            r = requests.get(f"{self.base}{path}", params=params, timeout=self.TIMEOUT)
        except requests.ConnectionError as ex:
            raise RuntimeError(
                f"Connexion refusee a {self.host}. Le serveur Eco est peut-etre eteint, "
                f"ou le port est different (verifiez Network.eco : WebServerPort)."
            ) from ex
        except requests.Timeout as ex:
            raise RuntimeError(
                f"Timeout sur {self.host}{path}. Le serveur repond mais la route "
                f"n'existe pas (mod pas encore deploye ?) ou le serveur est sature."
            ) from ex
        if r.status_code == 404:
            raise RuntimeError(
                f"Route inconnue (404) : {path}. Le mod EcoAuditMod est-il bien copie dans "
                f"Mods/UserCode/EcoAuditMod/ et le serveur a-t-il ete relance ?"
            )
        if r.status_code >= 400:
            raise RuntimeError(f"HTTP {r.status_code} sur {path} : {r.text[:200]}")
        if not r.text.strip():
            raise RuntimeError(
                f"Reponse vide sur {path}. Route probablement inconnue cote mod "
                f"(ancien DLL ?) — redeploie EcoAuditMod.dll et relance le serveur."
            )
        try:
            return r.json()
        except ValueError as ex:
            raise RuntimeError(
                f"Reponse non-JSON sur {path} : {r.text[:120]}"
            ) from ex

    def status(self) -> dict:
        return self._get("/status")

    def events(self, **filters) -> dict:
        params = {k: v for k, v in filters.items() if v not in (None, "", "(tous)")}
        return self._get("/events", params=params)

    def timeline(self, player: str, limit: int = 300, offset: int = 0) -> dict:
        return self._get(f"/players/{player}/timeline", params={"limit": limit, "offset": offset})

    def stats(self, by: str) -> dict:
        mapping = {"type": "by-type", "player": "by-player", "target": "by-target"}
        return self._get(f"/stats/{mapping[by]}")

    def distinct(self, field: str) -> list[str]:
        """field: event_type | player_name | target_type | tool | world_object"""
        data = self._get(f"/distinct/{field}")
        return data.get("values", []) or []


# -------------------- Helpers --------------------


def parse_since(spec: str | None) -> str | None:
    if not spec:
        return None
    spec = spec.strip().lower()
    if not spec:
        return None
    now = datetime.now(timezone.utc)
    try:
        if spec.endswith("m"):
            return (now - timedelta(minutes=int(spec[:-1]))).isoformat()
        if spec.endswith("h"):
            return (now - timedelta(hours=int(spec[:-1]))).isoformat()
        if spec.endswith("d"):
            return (now - timedelta(days=int(spec[:-1]))).isoformat()
    except ValueError:
        pass
    return spec


def fmt_ts(iso: str) -> str:
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return (iso or "")[:19]


def fmt_loc(loc: Any) -> str:
    if not loc or not isinstance(loc, dict):
        return ""
    parts = []
    for k in ("x", "y", "z"):
        v = loc.get(k)
        # Newtonsoft peut wrapper un nullable: {"$type": "...", "value": 42}
        if isinstance(v, dict):
            v = v.get("value")
        if v is None:
            continue
        try:
            parts.append(f"{float(v):.0f}")
        except (TypeError, ValueError):
            pass
    return ",".join(parts)


def _clean_scalar(v: Any) -> str:
    """Convertit None/{} en '' et autre chose en str(v)."""
    if v is None:
        return ""
    if isinstance(v, dict):
        # Newtonsoft peut wrapper les nullable en objet avec $type — ignore
        val = v.get("value") if "value" in v else None
        if val is None:
            return ""
        return str(val)
    return str(v)


def flatten_event(e: dict) -> dict:
    raw_type = e.get("type", "")
    qty_str = _clean_scalar(e.get("quantity"))
    if qty_str in ("0", ""):
        qty_str = ""
    return {
        "id": e.get("id", ""),
        "timestamp": fmt_ts(e.get("timestamp", "")),
        "type": label_for_type(raw_type),
        "raw_type": raw_type,
        "player": e.get("player") or "-",
        "target": e.get("target_name") or e.get("target_type") or "",
        "qty": qty_str,
        "tool": e.get("tool") or "",
        "object": e.get("world_object") or "",
        "details": (e.get("details") or "").replace("\n", " "),
        "location": fmt_loc(e.get("location")),
        "extra": (e.get("extra") or "").replace("\n", " "),
    }


# -------------------- Background tasks --------------------


def run_async(app: "App", task: Callable[[], Any], on_done: Callable[[Any], None]) -> None:
    """Execute task in a thread, dispatch on_done back to the Tk mainloop."""
    def worker():
        try:
            result = task()
            app.root.after(0, lambda: on_done(result))
        except Exception as ex:
            err_text = str(ex)
            tb = traceback.format_exc()
            app.root.after(0, lambda: app.show_error(err_text, tb))

    threading.Thread(target=worker, daemon=True).start()


# -------------------- App --------------------


class App:
    AUTO_REFRESH_MS = 5000

    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Enquete — EcoAuditMod")
        root.geometry("1400x820")

        self.api = Api(DEFAULT_HOST)
        self.auto_refresh_job: str | None = None

        self._build_ui()
        # Initial load after mainloop starts
        root.after(100, self._initial_load)

    def _initial_load(self) -> None:
        self.refresh_status()
        self.refresh_distincts()

    # --------- UI construction ---------

    def _build_ui(self) -> None:
        # Top bar -------------------------------------------------
        top = ttk.Frame(self.root, padding=8)
        top.pack(fill=tk.X)

        ttk.Label(top, text="Serveur :").pack(side=tk.LEFT)
        self.host_var = tk.StringVar(value=DEFAULT_HOST)
        host_entry = ttk.Entry(top, textvariable=self.host_var, width=40)
        host_entry.pack(side=tk.LEFT, padx=(4, 8))
        host_entry.bind("<Return>", lambda e: self.on_host_change())

        self.connect_btn = ttk.Button(top, text="Connecter", command=self.on_host_change)
        self.connect_btn.pack(side=tk.LEFT)
        ttk.Button(top, text="🔎 Rechercher", command=self.refresh_events).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Separator(top, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)

        self.status_var = tk.StringVar(value="(non connecte)")
        ttk.Label(top, textvariable=self.status_var, foreground="#0066cc").pack(side=tk.LEFT)

        # Notebook (tabs) ----------------------------------------
        self.nb = ttk.Notebook(self.root)
        self.nb.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        self._build_events_tab()
        self._build_timeline_tab()
        self._build_stats_tab()

        # Status bar ----------------------------------------------
        self.msg_var = tk.StringVar(value="")
        ttk.Label(self.root, textvariable=self.msg_var, anchor="w", padding=(8, 2)).pack(
            fill=tk.X, side=tk.BOTTOM
        )

    def _build_events_tab(self) -> None:
        tab = ttk.Frame(self.nb, padding=6)
        self.nb.add(tab, text="Événements")

        # --- Filtres -----------------------------------------------------
        filt = ttk.LabelFrame(tab, text="Filtres", padding=6)
        filt.pack(fill=tk.X, pady=(0, 6))

        # StringVars
        self.ev_player = tk.StringVar()
        self.ev_type = tk.StringVar()
        self.ev_target = tk.StringVar()
        self.ev_tool = tk.StringVar()
        self.ev_object = tk.StringVar()
        self.ev_since = tk.StringVar()
        self.ev_until = tk.StringVar()
        self.ev_qty_min = tk.StringVar()
        self.ev_qty_max = tk.StringVar()
        self.ev_x_min = tk.StringVar()
        self.ev_x_max = tk.StringVar()
        self.ev_y_min = tk.StringVar()
        self.ev_y_max = tk.StringVar()
        self.ev_z_min = tk.StringVar()
        self.ev_z_max = tk.StringVar()
        self.ev_details = tk.StringVar()
        self.ev_extra = tk.StringVar()
        self.ev_limit = tk.StringVar(value="200")

        # Row 0 — dropdowns principaux (listes dynamiques)
        ttk.Label(filt, text="Joueur :").grid(row=0, column=0, sticky="e", padx=3, pady=2)
        self.cmb_player = ttk.Combobox(filt, textvariable=self.ev_player, width=22, values=["(tous)"])
        self.cmb_player.grid(row=0, column=1, sticky="we", padx=3)

        ttk.Label(filt, text="Type :").grid(row=0, column=2, sticky="e", padx=3)
        self.cmb_type = ttk.Combobox(filt, textvariable=self.ev_type, width=32, values=["(tous)"])
        self.cmb_type.grid(row=0, column=3, sticky="we", padx=3)

        ttk.Label(filt, text="Cible :").grid(row=0, column=4, sticky="e", padx=3)
        self.cmb_target = ttk.Combobox(filt, textvariable=self.ev_target, width=22, values=["(tous)"])
        self.cmb_target.grid(row=0, column=5, sticky="we", padx=3)

        ttk.Button(filt, text="↻ Listes", width=10, command=self.refresh_distincts).grid(
            row=0, column=6, padx=(10, 2)
        )

        # Row 1 — autres dropdowns
        ttk.Label(filt, text="Outil :").grid(row=1, column=0, sticky="e", padx=3, pady=2)
        self.cmb_tool = ttk.Combobox(filt, textvariable=self.ev_tool, width=22, values=["(tous)"])
        self.cmb_tool.grid(row=1, column=1, sticky="we", padx=3)

        ttk.Label(filt, text="Objet :").grid(row=1, column=2, sticky="e", padx=3)
        self.cmb_object = ttk.Combobox(filt, textvariable=self.ev_object, width=32, values=["(tous)"])
        self.cmb_object.grid(row=1, column=3, sticky="we", padx=3)

        # Row 2 — periode + details contient
        ttk.Label(filt, text="Depuis :").grid(row=2, column=0, sticky="e", padx=3, pady=2)
        ttk.Entry(filt, textvariable=self.ev_since, width=22).grid(row=2, column=1, sticky="we", padx=3)
        ttk.Label(filt, text="(1h, 30m, 2d, ISO)", foreground="#888").grid(row=2, column=2, sticky="w", padx=3)

        ttk.Label(filt, text="Jusqu'a :").grid(row=2, column=3, sticky="e", padx=3)
        ttk.Entry(filt, textvariable=self.ev_until, width=22).grid(row=2, column=4, sticky="we", padx=3)

        # Row 3 — quantite
        ttk.Label(filt, text="Quantite :").grid(row=3, column=0, sticky="e", padx=3, pady=2)
        qty_frame = ttk.Frame(filt)
        qty_frame.grid(row=3, column=1, columnspan=3, sticky="w")
        ttk.Label(qty_frame, text="min").pack(side=tk.LEFT)
        ttk.Entry(qty_frame, textvariable=self.ev_qty_min, width=6).pack(side=tk.LEFT, padx=3)
        ttk.Label(qty_frame, text="max").pack(side=tk.LEFT, padx=(10, 0))
        ttk.Entry(qty_frame, textvariable=self.ev_qty_max, width=6).pack(side=tk.LEFT, padx=3)

        ttk.Label(filt, text="Details contient :").grid(row=3, column=4, sticky="e", padx=3)
        ttk.Entry(filt, textvariable=self.ev_details, width=24).grid(row=3, column=5, sticky="we", padx=3)

        # Row 4 — position (XYZ min/max)
        ttk.Label(filt, text="Position X :").grid(row=4, column=0, sticky="e", padx=3, pady=2)
        x_frame = ttk.Frame(filt)
        x_frame.grid(row=4, column=1, sticky="w")
        ttk.Label(x_frame, text="min").pack(side=tk.LEFT)
        ttk.Entry(x_frame, textvariable=self.ev_x_min, width=7).pack(side=tk.LEFT, padx=2)
        ttk.Label(x_frame, text="max").pack(side=tk.LEFT, padx=(8, 0))
        ttk.Entry(x_frame, textvariable=self.ev_x_max, width=7).pack(side=tk.LEFT, padx=2)

        ttk.Label(filt, text="Y :").grid(row=4, column=2, sticky="e", padx=3)
        y_frame = ttk.Frame(filt)
        y_frame.grid(row=4, column=3, sticky="w")
        ttk.Label(y_frame, text="min").pack(side=tk.LEFT)
        ttk.Entry(y_frame, textvariable=self.ev_y_min, width=7).pack(side=tk.LEFT, padx=2)
        ttk.Label(y_frame, text="max").pack(side=tk.LEFT, padx=(8, 0))
        ttk.Entry(y_frame, textvariable=self.ev_y_max, width=7).pack(side=tk.LEFT, padx=2)

        ttk.Label(filt, text="Z :").grid(row=4, column=4, sticky="e", padx=3)
        z_frame = ttk.Frame(filt)
        z_frame.grid(row=4, column=5, sticky="w")
        ttk.Label(z_frame, text="min").pack(side=tk.LEFT)
        ttk.Entry(z_frame, textvariable=self.ev_z_min, width=7).pack(side=tk.LEFT, padx=2)
        ttk.Label(z_frame, text="max").pack(side=tk.LEFT, padx=(8, 0))
        ttk.Entry(z_frame, textvariable=self.ev_z_max, width=7).pack(side=tk.LEFT, padx=2)

        # Row 5 — extra contient + limite + actions
        ttk.Label(filt, text="Extra contient :").grid(row=5, column=0, sticky="e", padx=3, pady=2)
        ttk.Entry(filt, textvariable=self.ev_extra, width=24).grid(row=5, column=1, sticky="we", padx=3)

        ttk.Label(filt, text="Limite :").grid(row=5, column=2, sticky="e", padx=3)
        ttk.Entry(filt, textvariable=self.ev_limit, width=7).grid(row=5, column=3, sticky="w", padx=3)

        btn_frame = ttk.Frame(filt)
        btn_frame.grid(row=5, column=4, columnspan=3, sticky="e", padx=3)
        ttk.Button(btn_frame, text="Effacer", command=self.clear_event_filters).pack(side=tk.LEFT, padx=2)
        self.auto_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(btn_frame, text="Auto 5s", variable=self.auto_var, command=self.toggle_auto).pack(
            side=tk.LEFT, padx=(10, 2)
        )
        ttk.Button(btn_frame, text="CSV…", command=self.export_csv).pack(side=tk.LEFT, padx=(10, 2))

        # Colonnes flexibles
        for c in (1, 3, 5):
            filt.columnconfigure(c, weight=1)

        # --- Table -------------------------------------------------------
        self.ev_tree = self._make_tree(
            tab,
            columns=("id", "timestamp", "type", "player", "target", "qty", "tool", "object", "location", "details", "extra"),
            widths=(50, 135, 175, 110, 170, 45, 130, 160, 95, 240, 260),
        )
        self.ev_tree.bind("<Double-1>", self.on_event_double_click)
        self.ev_tree.bind("<Button-3>", self.on_event_right_click)

    def _build_timeline_tab(self) -> None:
        tab = ttk.Frame(self.nb, padding=6)
        self.nb.add(tab, text="Chronologie joueur")

        f = ttk.Frame(tab)
        f.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(f, text="Joueur :").pack(side=tk.LEFT, padx=2)
        self.tl_player = tk.StringVar()
        ttk.Entry(f, textvariable=self.tl_player, width=25).pack(side=tk.LEFT, padx=2)
        ttk.Label(f, text="Limite :").pack(side=tk.LEFT, padx=(10, 2))
        self.tl_limit = tk.StringVar(value="300")
        ttk.Entry(f, textvariable=self.tl_limit, width=6).pack(side=tk.LEFT, padx=2)
        ttk.Button(f, text="Afficher", command=self.refresh_timeline).pack(side=tk.LEFT, padx=(10, 2))

        self.tl_tree = self._make_tree(
            tab,
            columns=("id", "timestamp", "type", "target", "qty", "tool", "object", "location", "details", "extra"),
            widths=(50, 135, 180, 170, 45, 120, 160, 95, 260, 280),
        )

    def _build_stats_tab(self) -> None:
        tab = ttk.Frame(self.nb, padding=6)
        self.nb.add(tab, text="Statistiques")

        bar = ttk.Frame(tab)
        bar.pack(fill=tk.X, pady=(0, 6))
        ttk.Button(bar, text="Par type", command=lambda: self.refresh_stats("type")).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Par joueur", command=lambda: self.refresh_stats("player")).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Par cible", command=lambda: self.refresh_stats("target")).pack(side=tk.LEFT, padx=2)

        self.stats_label = ttk.Label(bar, text="", foreground="#666")
        self.stats_label.pack(side=tk.LEFT, padx=(20, 0))

        self.stats_tree = self._make_tree(tab, columns=("clef", "total"), widths=(420, 140))

        # Double-click on a stat row → filter events tab
        self.stats_tree.bind("<Double-1>", self.on_stat_double_click)

    def _make_tree(self, parent, columns: tuple[str, ...], widths: tuple[int, ...]) -> ttk.Treeview:
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.BOTH, expand=True)

        tree = ttk.Treeview(frame, columns=columns, show="headings", selectmode="extended")
        for col, w in zip(columns, widths):
            label = COLUMN_LABELS.get(col, col)
            tree.heading(col, text=label, command=lambda c=col, t=tree: self._sort_column(t, c, False))
            anchor = tk.E if col in ("id", "qty", "total") else tk.W
            tree.column(col, width=w, anchor=anchor, stretch=(col == "extra"))
        vsb = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=tree.yview)
        hsb = ttk.Scrollbar(frame, orient=tk.HORIZONTAL, command=tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

        # Zebra striping
        tree.tag_configure("odd", background="#f5f5f5")

        return tree

    # --------- Sorting ---------

    def _sort_column(self, tree: ttk.Treeview, col: str, reverse: bool) -> None:
        data = [(tree.set(k, col), k) for k in tree.get_children("")]
        try:
            data.sort(key=lambda t: float(t[0]) if t[0] else 0, reverse=reverse)
        except ValueError:
            data.sort(reverse=reverse)
        for idx, (_, k) in enumerate(data):
            tree.move(k, "", idx)
            tree.item(k, tags=("odd",) if idx % 2 else ())
        tree.heading(col, command=lambda: self._sort_column(tree, col, not reverse))

    # --------- Event handlers ---------

    def on_host_change(self) -> None:
        self.api = Api(self.host_var.get().strip())
        self.refresh_status()
        self.refresh_distincts()

    def clear_event_filters(self) -> None:
        for var in (
            self.ev_player, self.ev_type, self.ev_target, self.ev_tool, self.ev_object,
            self.ev_since, self.ev_until,
            self.ev_qty_min, self.ev_qty_max,
            self.ev_x_min, self.ev_x_max, self.ev_y_min, self.ev_y_max, self.ev_z_min, self.ev_z_max,
            self.ev_details, self.ev_extra,
        ):
            var.set("")
        self.ev_limit.set("200")
        self.refresh_events()

    def refresh_distincts(self) -> None:
        """Remplit les dropdowns avec les valeurs distinctes presentes en base.
        En cas d'erreur (ancien DLL deploye), degrade silencieusement et laisse
        les combobox editables a la main."""
        def _safe(field: str) -> list[str]:
            try:
                return self.api.distinct(field)
            except Exception as ex:
                return [f"__ERR__: {ex}"]

        def task():
            return {
                "player_name":  _safe("player_name"),
                "event_type":   _safe("event_type"),
                "target_type":  _safe("target_type"),
                "tool":         _safe("tool"),
                "world_object": _safe("world_object"),
            }

        def on_done(data):
            errors: list[str] = []
            def with_all(xs):
                if xs and isinstance(xs[0], str) and xs[0].startswith("__ERR__"):
                    errors.append(xs[0][9:])
                    return ["(tous)"]
                return ["(tous)"] + list(xs)
            def with_all_labeled(xs):
                """Comme with_all mais affiche 'libellé FR — raw' pour les types."""
                if xs and isinstance(xs[0], str) and xs[0].startswith("__ERR__"):
                    errors.append(xs[0][9:])
                    return ["(tous)"]
                labeled = [f"{label_for_type(raw)} — {raw}" for raw in xs]
                return ["(tous)"] + labeled
            self.cmb_player.configure(values=with_all(data["player_name"]))
            self.cmb_type.configure(values=with_all_labeled(data["event_type"]))
            self.cmb_target.configure(values=with_all(data["target_type"]))
            self.cmb_tool.configure(values=with_all(data["tool"]))
            self.cmb_object.configure(values=with_all(data["world_object"]))
            if errors:
                self.msg_var.set(
                    "Listes non dispo (redeploie le nouveau DLL). "
                    "Tu peux quand meme taper les valeurs a la main."
                )
            else:
                counts = {k: len(v) for k, v in data.items()}
                self.msg_var.set(
                    f"Listes: {counts['player_name']} joueurs · "
                    f"{counts['event_type']} types · {counts['target_type']} cibles · "
                    f"{counts['tool']} outils · {counts['world_object']} objets"
                )
        run_async(self, task, on_done)

    def toggle_auto(self) -> None:
        if self.auto_var.get():
            self._schedule_auto()
        elif self.auto_refresh_job:
            self.root.after_cancel(self.auto_refresh_job)
            self.auto_refresh_job = None

    def _schedule_auto(self) -> None:
        self.refresh_events()
        self.auto_refresh_job = self.root.after(self.AUTO_REFRESH_MS, self._schedule_auto)

    def on_event_double_click(self, _event) -> None:
        sel = self.ev_tree.selection()
        if not sel:
            return
        values = self.ev_tree.item(sel[0], "values")
        if not values:
            return
        player = values[3]
        if player and player != "-":
            self.tl_player.set(player)
            self.nb.select(1)
            self.refresh_timeline()

    def on_event_right_click(self, event) -> None:
        row = self.ev_tree.identify_row(event.y)
        col = self.ev_tree.identify_column(event.x)
        if not row or not col:
            return
        self.ev_tree.selection_set(row)
        col_idx = int(col.replace("#", "")) - 1
        values = self.ev_tree.item(row, "values")
        if col_idx >= len(values):
            return
        value = values[col_idx]

        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label=f"Copier : {value[:40]}", command=lambda: self._clip(value))
        col_name = self.ev_tree["columns"][col_idx]
        if col_name == "player" and value and value != "-":
            menu.add_command(label=f"Filtrer joueur = {value}", command=lambda: self._apply_filter(player=value))
            menu.add_command(label=f"Timeline de {value}", command=lambda: self._open_timeline(value))
        if col_name == "type" and value:
            menu.add_command(label=f"Filtrer type = {value}", command=lambda: self._apply_filter(type_=value))
        if col_name == "target" and value:
            menu.add_command(label=f"Filtrer cible = {value}", command=lambda: self._apply_filter(target=value))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _clip(self, value: str) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(str(value))

    def _apply_filter(self, player: str | None = None, type_: str | None = None, target: str | None = None) -> None:
        if player is not None:
            self.ev_player.set(player)
        if type_ is not None:
            self.ev_type.set(type_)
        if target is not None:
            self.ev_target.set(target)
        self.refresh_events()

    def _open_timeline(self, player: str) -> None:
        self.tl_player.set(player)
        self.nb.select(1)
        self.refresh_timeline()

    def on_stat_double_click(self, _event) -> None:
        sel = self.stats_tree.selection()
        if not sel:
            return
        iid = sel[0]
        # Cle brute stockee dans l'iid (voir _on_stats)
        if iid.startswith("raw::"):
            key = iid[len("raw::"):]
        else:
            key = self.stats_tree.item(iid, "values")[0]
        by = getattr(self, "_current_stats_by", "type")
        if by == "type":
            self._apply_filter(type_=key)
        elif by == "player":
            self._apply_filter(player=key)
        elif by == "target":
            self._apply_filter(target=key)
        self.nb.select(0)

    # --------- Data loading ---------

    def refresh_status(self) -> None:
        self.status_var.set("Connexion…")
        run_async(self, self.api.status, self._on_status)

    def _on_status(self, s: dict) -> None:
        total = s.get("total_events")
        writer = s.get("writer", "")
        self.status_var.set(f"OK · {total} events · {writer}")
        self.msg_var.set(f"Endpoint : {self.api.base}")
        now = datetime.now().strftime("%H:%M:%S")
        try:
            self.connect_btn.config(text=f"Connecter (MAJ {now})")
        except Exception:
            pass

    def _build_event_params(self, limit: int | None = None) -> dict:
        """Construit les params /events a partir des filtres courants. Si limit est None, prend ev_limit."""
        if limit is None:
            try:
                limit = int(self.ev_limit.get() or "200")
            except ValueError:
                limit = 200

        def int_or_none(s: str) -> int | None:
            s = (s or "").strip()
            try:
                return int(s) if s else None
            except ValueError:
                return None

        def float_or_none(s: str) -> float | None:
            s = (s or "").strip().replace(",", ".")
            try:
                return float(s) if s else None
            except ValueError:
                return None

        # Le combo type affiche "libellé FR — raw.type" ; on extrait la cle brute.
        type_val = self.ev_type.get().strip()
        if " — " in type_val:
            type_val = type_val.rsplit(" — ", 1)[-1].strip()
        if type_val == "(tous)":
            type_val = ""

        params = {
            "player":  self.ev_player.get().strip() or None,
            "type":    type_val or None,
            "target":  self.ev_target.get().strip() or None,
            "tool":    self.ev_tool.get().strip() or None,
            "object":  self.ev_object.get().strip() or None,
            "details": self.ev_details.get().strip() or None,
            "extra":   self.ev_extra.get().strip() or None,
            "qty_min": int_or_none(self.ev_qty_min.get()),
            "qty_max": int_or_none(self.ev_qty_max.get()),
            "x_min":   float_or_none(self.ev_x_min.get()),
            "x_max":   float_or_none(self.ev_x_max.get()),
            "y_min":   float_or_none(self.ev_y_min.get()),
            "y_max":   float_or_none(self.ev_y_max.get()),
            "z_min":   float_or_none(self.ev_z_min.get()),
            "z_max":   float_or_none(self.ev_z_max.get()),
            "limit":   limit,
        }
        since_iso = parse_since(self.ev_since.get())
        if since_iso: params["from"] = since_iso
        until_iso = parse_since(self.ev_until.get())
        if until_iso: params["to"] = until_iso
        return params

    def refresh_events(self) -> None:
        params = self._build_event_params()
        self.msg_var.set("Chargement des evenements…")
        run_async(self, lambda: self.api.events(**params), self._on_events)

    def _on_events(self, data: dict) -> None:
        events = data.get("events", [])
        print(f"[debug] /events -> {len(events)} event(s), filters={data.get('filters')}")
        self._populate_tree(
            self.ev_tree,
            events,
            columns=("id", "timestamp", "type", "player", "target", "qty", "tool", "object", "location", "details", "extra"),
        )
        self.msg_var.set(f"{len(events)} evenement(s) affiche(s)")
        # Refresh status count too
        run_async(self, self.api.status, self._on_status)

    def refresh_timeline(self) -> None:
        player = self.tl_player.get().strip()
        if not player:
            messagebox.showinfo("Timeline", "Entre un nom de joueur.")
            return
        try:
            limit = int(self.tl_limit.get() or "300")
        except ValueError:
            limit = 300
        self.msg_var.set(f"Timeline de {player}…")
        run_async(self, lambda: self.api.timeline(player, limit=limit), self._on_timeline)

    def _on_timeline(self, data: dict) -> None:
        events = data.get("events", [])
        self._populate_tree(
            self.tl_tree,
            events,
            columns=("id", "timestamp", "type", "target", "qty", "tool", "object", "location", "details", "extra"),
        )
        self.msg_var.set(f"{len(events)} evenement(s) pour {data.get('player', '?')}")

    def refresh_stats(self, by: str) -> None:
        self._current_stats_by = by
        self.stats_label.config(text=f"Chargement par {by}…")
        run_async(self, lambda: self.api.stats(by), lambda d: self._on_stats(d, by))

    def _on_stats(self, data: dict, by: str) -> None:
        rows = sorted(data.items(), key=lambda kv: kv[1], reverse=True)
        self.stats_tree.delete(*self.stats_tree.get_children())
        total = 0
        for idx, (k, v) in enumerate(rows):
            total += v
            # Pour les stats par type, on affiche le libelle FR mais on garde la clef brute en iid
            # pour que le double-clic puisse filtrer sur la vraie valeur.
            display_key = label_for_type(k) if by == "type" else k
            iid = f"raw::{k}"
            tags = ("odd",) if idx % 2 else ()
            if tags:
                self.stats_tree.insert("", "end", iid=iid, values=(display_key, v), tags=tags)
            else:
                self.stats_tree.insert("", "end", iid=iid, values=(display_key, v))
        self.stats_label.config(
            text=f"{len(rows)} entrées · total {total} (par {BY_LABEL.get(by, by)} — double-clic pour filtrer)"
        )

    def _populate_tree(self, tree: ttk.Treeview, events: list[dict], columns: tuple[str, ...]) -> None:
        tree.delete(*tree.get_children())
        if events:
            print(f"[debug] 1er event brut: {events[0]!r}")
        for idx, e in enumerate(events):
            if not isinstance(e, dict):
                print(f"[debug] event #{idx} n'est pas un dict: {e!r}")
                continue
            flat = flatten_event(e)
            values = tuple(str(flat.get(c, "") if flat.get(c) is not None else "") for c in columns)
            try:
                if idx % 2:
                    tree.insert("", "end", values=values, tags=("odd",))
                else:
                    tree.insert("", "end", values=values)
            except Exception as ex:
                print(f"[debug] insert #{idx} failed: {ex} values={values}")

    # --------- Export ---------

    def export_csv(self) -> None:
        """Exporte TOUS les events correspondant aux filtres (pagination 5000/appel
        pour contourner le cap serveur). L'UI affiche toujours ev_limit lignes, mais
        le CSV contient tout."""
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")],
            initialfile=f"audit_{datetime.now():%Y%m%d_%H%M%S}.csv",
        )
        if not path:
            return

        cols = self.ev_tree["columns"]
        PAGE = 5000  # cap serveur

        self.msg_var.set("Export en cours (pagination)…")

        def fetch_all() -> list:
            all_rows = []
            offset = 0
            page_num = 0
            while True:
                page_num += 1
                params = self._build_event_params(limit=PAGE)
                params["offset"] = offset
                data = self.api.events(**params)
                batch = data.get("events", []) or []
                if not batch:
                    break
                all_rows.extend(batch)
                if len(batch) < PAGE:
                    break
                offset += PAGE
                # Garde-fou anti-infini
                if page_num > 500:
                    break
            return all_rows

        def on_done(all_events: list) -> None:
            try:
                with open(path, "w", newline="", encoding="utf-8") as f:
                    w = csv.writer(f, delimiter=";")
                    w.writerow(cols)
                    for ev in all_events:
                        if not isinstance(ev, dict):
                            continue
                        flat = flatten_event(ev)
                        w.writerow([str(flat.get(c, "") if flat.get(c) is not None else "") for c in cols])
                self.msg_var.set(f"Exporte {len(all_events)} lignes : {path}")
            except Exception as e:
                self.show_error(f"Erreur ecriture CSV : {e}")

        run_async(self, fetch_all, on_done)

    # --------- Errors ---------

    def show_error(self, msg: str, detail: str = "") -> None:
        self.status_var.set("Erreur")
        self.msg_var.set(msg[:250])
        messagebox.showerror("Erreur", msg)
        if detail:
            print(detail)


def main() -> None:
    root = tk.Tk()
    try:
        style = ttk.Style(root)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        elif "clam" in style.theme_names():
            style.theme_use("clam")
    except Exception:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
