# EcoAuditMod

Mod serveur **Eco** (Strange Loop Games, version 0.13+) qui **journalise toute l'activite des joueurs** dans une base locale, avec une API REST pour la consultation et un **outil graphique Python** pour l'exploration.

Pensez-le comme l'equivalent d'un `grain log` dans Factorio, ou des plugins Logs/CoreProtect dans Minecraft : tout ce qui se passe sur le serveur laisse une trace consultable (qui a mine quoi, ou, quand, avec quel outil, pour quel gain).

## Table des matieres

- [Fonctionnalites](#fonctionnalites)
- [Architecture](#architecture)
- [Installation](#installation)
- [Outil d'exploration Python](#outil-dexploration-python)
- [API REST](#api-rest)
- [Donnees collectees](#donnees-collectees)
- [Retention et archivage](#retention-et-archivage)
- [Diagnostic et depannage](#diagnostic-et-depannage)
- [Build](#build)
- [Licence](#licence)

---

## Fonctionnalites

- **Capture exhaustive** : tous les `GameAction` d'Eco sont journalises (recolte, chasse, mine, craft, construction, echange, paiement, level up, claim/unclaim, etc.) + les hooks haut niveau (login/logout/chat/ramassage/mange).
- **Stockage LiteDB local** : pas de dependance externe, pas de base SQL a installer. Fichier unique `audit.db`.
- **Retention automatique** : les events > 7 jours sont archives en `.jsonl.gz` (JSON Lines + gzip) dans un dossier `archives/` puis supprimes de la base live. La base live reste donc petite et rapide.
- **API REST** (`/api/audit/...`) avec filtres multi-criteres : type, joueur, item cible, outil, intervalle de temps, zone geographique, quantite, etc.
- **Outil GUI Python** (`enquete_gui.py`) base sur Tkinter : interface d'enquete avec filtres, tri, timeline par joueur, stats et **export CSV avec pagination automatique**.

## Architecture

```
  ┌──────────┐   GameAction   ┌──────────┐   BSON    ┌──────────┐
  │ Serveur  │  ────────────► │   Mod    │ ────────► │  LiteDB  │
  │   Eco    │                │ EcoAudit │           │ audit.db │
  └──────────┘                └────┬─────┘           └────┬─────┘
                                   │                      │  > 7j
                                   │                      ▼
                                   │               ┌───────────────┐
                                   │               │ archives/.gz  │
                                   │               └───────────────┘
                                   │ API REST (port 3001)
                                   ▼
                         ┌────────────────────┐
                         │  enquete_gui.py    │
                         │  (Tkinter)         │
                         └────────────────────┘
```

Le mod s'abonne aux `GameAction` d'Eco via `ActionUtil`, serialise chaque event en `AuditEntry` (id, timestamp, type, joueur, cible, outil, quantite, position, details), le met en file via une `ConcurrentQueue`, et un thread dedie vide la file vers LiteDB. L'API REST lit cette meme base.

## Installation

### 1. Telecharger le DLL compile

Recuperez le DLL depuis la section **Releases** du repo (ou compilez vous-meme, voir [Build](#build)).

### 2. Deposer le DLL sur le serveur

Copiez `EcoAuditMod.dll` dans :

```
<serveur_eco>/Mods/EcoAuditMod.dll
```

### 3. Redemarrer le serveur Eco

Au demarrage, verifiez dans la console que le plugin est bien charge :

```
Initializing EcoAuditPlugin ... Finished in 0.0XX sec
```

Le mod creera automatiquement le dossier et la base :

```
<serveur_eco>/Mods/UserCode/EcoAuditMod/audit.db
<serveur_eco>/Mods/UserCode/EcoAuditMod/archives/   (cree au premier archivage)
```

### 4. Verifier que la collecte fonctionne

Depuis une autre machine (ou le serveur lui-meme), appelez :

```bash
curl http://<adresse-serveur>:3001/api/audit/status
```

Reponse attendue :
```json
{"online":true,"total_events":42,"writer":"OK (42 written)","server_time":"..."}
```

## Outil d'exploration

Un outil graphique (Tkinter) permet d'explorer les events sans toucher au fichier `audit.db`. **Deux faÃ§ons de le lancer** : soit l'executable Windows prebuild (recommande pour les utilisateurs), soit directement le script Python (recommande pour les developpeurs).

### Option A — Executable Windows (recommande)

1. Telechargez `EnqueteEcoAudit.exe` depuis la section **Releases** du repo.
2. Double-cliquez dessus — aucune installation requise (Python inclus).
3. Dans le champ **Host** en haut de la fenetre, tapez l'adresse de votre serveur Eco, ex : `192.168.1.10:3001` (ou laissez `localhost:3001` si l'outil tourne sur la meme machine que le serveur).
4. Cliquez sur **Connecter**. C'est tout.

> Au premier lancement, Windows SmartScreen peut afficher un avertissement "Editeur inconnu" (l'exe n'est pas signe). Cliquez sur "Informations complementaires" → "Executer quand meme".

### Option B — Script Python (developpeurs)

#### Pre-requis

- Python 3.10+
- `tkinter` (livre avec Python, parfois via paquet `python3-tk` sur Linux)
- `requests` : `pip install requests`

#### Lancer

```bash
python enquete_gui.py
```

Le champ **Host** dans la fenetre se modifie de la meme maniere qu'avec l'exe. Optionnel : pre-remplir via variable d'environnement :

```bash
ECO_AUDIT_HOST=192.168.1.10:3001 python enquete_gui.py   # Linux/macOS
set ECO_AUDIT_HOST=192.168.1.10:3001 && python enquete_gui.py   # Windows cmd
```

### Fonctions de l'outil

- **Onglet Events** : filtres multi-criteres (type, joueur, item, outil, dates, quantites, zone XYZ). Affichage tableau avec tri/pagination. Bouton **CSV…** pour exporter tous les events matchant les filtres (pagination automatique, pas de limite a 5000).
- **Onglet Timeline** : reconstitue l'activite d'un joueur chronologiquement.
- **Onglet Stats** : agregats par type d'event, par joueur, ou par cible.

## API REST

Toutes les routes sont sous `/api/audit/`. Pas d'authentification requise — **si vous exposez votre serveur Eco sur Internet, placez un reverse proxy avec auth devant** (nginx + basic auth ou equivalent).

| Methode | Chemin | Description |
|---------|--------|-------------|
| `GET`   | `/api/audit/status` | Nombre total d'events, etat du writer. |
| `GET`   | `/api/audit/events` | Recherche d'events avec filtres (voir plus bas). |
| `GET`   | `/api/audit/distinct/{field}` | Valeurs distinctes pour un champ (`player_name`, `event_type`, `target_type`, `tool`, `world_object`). Utile pour remplir des dropdowns. |
| `GET`   | `/api/audit/players/{name}/timeline` | Timeline d'un joueur (equivaut a `/events?player={name}` ordonne). |
| `GET`   | `/api/audit/stats/by-type` | Agregat : nb d'events par type. |
| `GET`   | `/api/audit/stats/by-player` | Agregat : nb d'events par joueur. |
| `GET`   | `/api/audit/stats/by-target` | Agregat : nb d'events par cible (item/creature). |

### Filtres sur `/api/audit/events`

| Param | Type | Description |
|-------|------|-------------|
| `type` | `string` | Type d'event (ex: `block.mined`, `action.harvest_or_hunt`). |
| `player` | `string` | Nom du joueur. |
| `target` | `string` | Type de cible (ex: `CornItem`, `OakSpecies`). |
| `tool` | `string` | Outil utilise (ex: `WoodenShovelItem`). |
| `object` | `string` | Objet du monde (ex: `Campfire`). |
| `from`, `to` | `ISO datetime` | Intervalle de temps (UTC). |
| `qty_min`, `qty_max` | `int` | Quantite min/max. |
| `x_min`, `x_max`, `y_min`, `y_max`, `z_min`, `z_max` | `float` | Bounding box spatiale. |
| `details`, `extra` | `string` | Substring a chercher dans les champs libres. |
| `limit` | `int` | Max 5000 par requete (pagination cote client). |
| `offset` | `int` | Pour paginer au-dela de 5000. |

**Exemple :** tous les minages de fer par le joueur Alice hier apres-midi :

```bash
curl "http://srv:3001/api/audit/events?\
type=action.dig_or_mine&\
player=Alice&\
target=IronOreItem&\
from=2026-04-13T14:00:00Z&\
to=2026-04-13T18:00:00Z"
```

## Donnees collectees

Chaque event est un objet avec ces champs :

| Champ | Type | Exemple |
|-------|------|---------|
| `Id` | `long` | `132919` |
| `Timestamp` | `DateTime UTC` | `"2026-04-14T01:43:10Z"` |
| `EventType` | `string` | `"action.dig_or_mine"` |
| `PlayerId` | `int?` | `3548` |
| `PlayerName` | `string` | `"Alice"` |
| `TargetType` | `string` | `"DirtItem"` |
| `Qty` | `int` | `1` |
| `Tool` | `string` | `"WoodenShovelItem"` |
| `WorldObject` | `string` | `"Campfire"` ou null |
| `LocationX/Y/Z` | `float` | `465, 62, 262` |
| `Details` | `string` | `"Species=DaisySpecies · DestroyingOrganism"` |
| `Extra` | `string` | Champs techniques Eco (liens TMP, ids internes). |

## Retention et archivage

- **Retention live** : 7 jours (configurable dans [`AuditStore.cs`](EcoAuditMod/Storage/AuditStore.cs) via `RetentionDays`).
- **Archivage automatique** : une fois par heure, le mod prend les events du jour le plus vieux > 7 jours, les serialise en JSONL (`audit_YYYY-MM-DD.jsonl.gz`), les gzip, les ecrit dans `Mods/UserCode/EcoAuditMod/archives/`, puis les supprime de la base.
- **Relecture** des archives : pour le moment pas d'outil integre, mais le format `.jsonl.gz` est trivial a parser :
  ```python
  import gzip, json
  with gzip.open("audit_2026-04-13.jsonl.gz", "rt") as f:
      for line in f:
          ev = json.loads(line)
          print(ev)
  ```

## Diagnostic et depannage

### L'API repond 404 sur `/api/audit/status`

→ Le mod n'est pas charge. Verifiez `Mods/EcoAuditMod.dll` present, et la console Eco au boot : `Initializing EcoAuditPlugin ... Finished`.

### Aucun event n'est remonte (`total_events` reste a 0)

→ Les joueurs n'ont rien fait ou les hooks ne sont pas enregistres. Verifiez la console au boot pour des erreurs. Les hooks sont enregistres dans `EventHooks.Register()`.

### `enquete_gui.py` affiche "Connexion refusee"

→ Port incorrect ou serveur Eco eteint. Par defaut Eco expose son WebServer sur **3001** ; si votre serveur utilise un autre port, surchargez `ECO_AUDIT_HOST`.

### La base `audit.db` devient enorme

→ Normalement l'archivage automatique s'en occupe (>7j → gzip). Si elle grossit malgre tout, verifiez :
1. Que l'archivage tourne (regarder la taille du dossier `archives/` apres quelques jours).
2. Que le mod est bien redemarre apres un changement de config (le timer se lance a l'init).

## Build

### Pre-requis : pointer vers votre installation Eco

1. Copiez `EcoLibPath.props.example` → `EcoLibPath.props`.
2. Modifiez la valeur pour pointer vers **votre** installation, ex :
   ```xml
   <EcoLibPath>C:\EcoServer\.net\EcoServer\XxxxX=</EcoLibPath>
   ```

Alternative : variable d'environnement `ECO_SERVER_PATH`.

### Compiler

```bash
dotnet build -c Release
```

Sortie : `bin/Release/net10.0/EcoAuditMod.dll`

## Dependances

- **.NET 10** (requis par Eco 0.13+)
- **Eco Server SDK** 0.13+
- **LiteDB** (fournie avec Eco)
- **Newtonsoft.Json** (fournie avec Eco)
- **Python 3.10+** pour l'outil d'enquete (avec `tkinter` et `requests`)

## Licence

MIT — voir [LICENSE](LICENSE).
