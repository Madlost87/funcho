# Mini Pop 3D

Pipeline per trasformare immagini di reference (anche generate con IA) in **statuette 3D stile Mini Pop / vinyl toy**
in Blender: testa grande, corpo compatto, occhi lucidi, base con il nome. Tutto è costruito da script Python,
quindi ogni modello si può rigenerare, modificare e mettere in scena.

Pensato per lavorare insieme a [Claude Code](https://claude.com/claude-code) e a
[Blender MCP](https://github.com/ahujasid/blender-mcp), ma gli script girano anche da soli con Blender in background.

![Esempio dal modello base](docs/example_basemesh.png)

## Come funziona

```
reference (immagini + descrizione)
        │
        ├─► scheda del personaggio  characters/<nome>/spec.md   (proporzioni, colori hex, accessori)
        │
        ├─► forma dalle ombre       scripts/depth_from_ref.py   (Depth Anything V2 → profondità, rughe, pieghe)
        │
modello base FBX ─► scripts/basemesh.py   (orienta, scala, adatta proporzioni: testa ~44%, corpo robusto)
        │
        ├─► viso, capelli, vestiti, accessori   scripts/build_<nome>.py  (usa scripts/mp_lib.py)
        ├─► pieghe e rughe proiettate dalla mappa di profondità
        │
        └─► render con la stessa inquadratura ─► scripts/compare.py (affiancato alla reference) ─► iterare
```

Fasi tipiche di un progetto:
1. **Statuette singole** con base e nome.
2. **Scena di gruppo**: gli stessi modelli, senza basi, in posa in un'ambientazione.

## Struttura

| Percorso | Contenuto |
|---|---|
| `scripts/mp_lib.py` | Libreria comune: materiali vinile, occhi lucidi procedurali, forme morbide, base col nome avvolto sul bordo, luci da studio, camera, render, fusione di pezzi in un'unica superficie |
| `scripts/basemesh.py` | Import dei modelli base FBX e adattamento alle proporzioni della guida di stile |
| `scripts/build_example.py` | Esempio completo e funzionante (l'immagine qui sopra) |
| `scripts/depth_from_ref.py` | Stima della forma dalle ombre di una reference ed estrazione del dettaglio fine |
| `scripts/compare.py` | Affianca reference e render per il confronto |
| `scripts/base_body.py` | Prima versione del corpo, fatta da primitive (superata dal modello base, tenuta come riferimento) |
| `characters/_STYLE.md` | Guida di stile: proporzioni, viso, pieghe e ombre, materiali, base |
| `characters/_TEMPLATE.md` | Modello di scheda personaggio |
| `CLAUDE.md` | Istruzioni di progetto per Claude Code (architettura, flusso, convenzioni) |
| `.mcp.json` | Configurazione del server Blender MCP per questo progetto |
| `references/` | Le tue reference e i modelli base (non tracciati, vedi `references/README.md`) |
| `blender/`, `renders/`, `exports/` | Output generati (non tracciati) |

Convenzioni: metri, adulto alto 1.0 m (export 1:10 ≈ 10 cm), piedi a z=0, base sotto z=0, viso verso -Y.

## Requisiti

- **Blender 5.x** (testato con 5.2).
- **Modelli base**: "Funko Base Male" e "Funko Base Female" di Louqeekon (CC BY 4.0), da scaricare da Sketchfab
  (link in `CREDITS.md`) e mettere in `references/basemesh/{male,female}/source/`.
- Font serif bold per le basi (default: Noto Serif ExtraBold in `/usr/share/fonts/noto/`; cambia `FONT_BASE` in `mp_lib.py`).
- Opzionale, per la stima della profondità: un ambiente Python con `requirements-depth.txt` (GPU consigliata).
- Opzionale, per pilotare Blender dal vivo: [uv](https://docs.astral.sh/uv/) e l'addon Blender MCP.

## Avvio rapido

```bash
# 1. statuetta di esempio (render in renders/, file in blender/)
blender -b --factory-startup --python scripts/build_example.py -- male "Mini Pop"

# 2. forma dalle ombre di una tua reference
uv venv .venv-depth && uv pip install -p .venv-depth -r requirements-depth.txt
.venv-depth/bin/python scripts/depth_from_ref.py references/mio_personaggio.png renders/depth/mio

# 3. confronto reference / render
python3 scripts/compare.py references/mio_personaggio.png renders/mio_v01_front.png renders/mio_v01_compare.png
```

### Blender MCP (opzionale)

1. Installa l'addon: `uvx mcp-for-blender install-addon`, poi in Blender *Preferences → Add-ons* attiva "MCP for Blender".
2. Nella vista 3D premi **N** → scheda **MCP for Blender** → **Start MCP Server**.
3. Apri Claude Code in questa cartella: `.mcp.json` registra il server `blender`.

## Creare i propri personaggi

1. Metti le reference in `references/` e compila `characters/<nome>/spec.md` partendo da `_TEMPLATE.md`.
2. Copia `scripts/build_example.py` in `scripts/build_<nome>.py` e aggiungi posa, capelli, vestiti, accessori.
3. Ricava rughe e pieghe con `depth_from_ref.py` e riportale sul modello (regola: ogni ombra della reference è una forma).
4. Renderizza, confronta, ripeti.

## Crediti

Vedi [CREDITS.md](CREDITS.md).
