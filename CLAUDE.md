# Mini Pop 3D — statuette vinyl toy in Blender

Obiettivo: ricreare in 3D, il più fedeli possibile, personaggi in stile "Mini Pop" (statuette vinyl toy con testa grande)
partendo da immagini di reference (anche generate con IA) e da una descrizione testuale.
Blender (5.x) viene pilotato da Claude Code via **Blender MCP** (server `uvx mcp-for-blender`, configurato in `.mcp.json`;
addon in Blender sulla porta 9876), oppure gli script girano con Blender in background.

Se esiste `CLAUDE.local.md`, contiene il progetto specifico dell'utente (personaggi, decisioni): leggilo.
Non copiare mai dati personali (nomi, foto, schede, render) nei file tracciati da git: il repository è pubblico.

## Struttura

- `references/` — immagini originali e testi, così come sono arrivati. Non modificarli. Non tracciata.
  - `references/basemesh/{male,female}/source/*.fbx` — modelli base (vedi `CREDITS.md` per dove scaricarli).
- `characters/_STYLE.md` — regole di stile comuni; `characters/_TEMPLATE.md` — modello di scheda.
- `characters/<nome>/spec.md` — scheda tecnica del personaggio (non tracciata).
- `scripts/` — codice Python riutilizzabile; ogni modello deve poter essere ricostruito da script:
  - `mp_lib.py` — materiali, forme morbide, base col nome, luci, camera, render, fusione dei pezzi.
  - `basemesh.py` — import dei modelli base FBX e adattamento alle proporzioni della guida di stile.
  - `base_body.py` — corpo procedurale da primitive (prima versione, superata dal modello base: tenuto come riferimento).
  - `depth_from_ref.py` — stima della forma dalle ombre della reference (Depth Anything V2) ed estrazione di rughe e pieghe.
  - `compare.py` — affianca reference e render per il confronto.
  - `rig.py` — scheletro con dita, pesi automatici (sincronizzati tra pezzi, con correttivi) e pose con IK.
  - `stress_test.py` — posa estrema e primi piani delle articolazioni: rilanciarlo dopo ogni modifica al corpo o al rig.
  - `garments.py` — vestiti sul corpo base: maniche corte, pancia, pantaloni larghi, scarpe, cintura, ginocchiere.
  - `face.py` — viso guidato dalla reference: punti in pixel → 3D (`RefMap`), occhi e orbite, naso/guance/bocca scolpiti, rughe dalla mappa di profondità, capelli.
  - `props.py` — attrezzi e accessori riusabili (impugnati con `rig.hold`).
  - `closeup.py` — primo piano del viso da un `.blend` salvato.
  - `build_example.py` — esempio completo di statuetta; `build_<personaggio>.py` per i propri personaggi (non tracciati).
- `blender/` — file `.blend`; `renders/` — render di confronto; `exports/` — GLB/FBX/STL. Non tracciate.

## Flusso di lavoro per ogni personaggio

Prima di iniziare leggi `docs/LESSONS.md`; quando scopri qualcosa (un errore, un trucco, un limite) aggiornalo subito.
I lavori aperti sui moduli generici sono in `docs/ROADMAP.md`: aggiornala quando ne chiudi o ne scopri uno.
Tutto ciò che serve a più personaggi va in un modulo di `scripts/`, non nello script del singolo personaggio.

1. Leggere reference e descrizione → compilare `characters/<nome>/spec.md` (proporzioni, colori in hex, parti, accessori). Chiedere conferma sui punti ambigui.
2. Partire dal modello base adattato (`scripts/basemesh.py`), metterlo in posa, poi viso, vestiti e accessori del personaggio.
3. Stimare la forma della reference con `scripts/depth_from_ref.py` e riportare sul modello rughe e pieghe (vedi `_STYLE.md`).
4. Render dalla stessa inquadratura della reference e confronto affiancato (`scripts/compare.py`); iterare finché non combacia.
5. Salvare il `.blend` e lo script che lo genera; annotare nella scheda cosa è stato fatto.

## Convenzioni

- Unità: metri; adulto alto 1.0 m; il personaggio sta in piedi sull'origine, guarda verso -Y (vista frontale = camera su -Y); la base sta sotto z=0.
- Nomi oggetti: `<nome>_<parte>` (es. `mia_head`, `mia_hair`). Materiali: `MP_<colore/funzione>`.
- Preferire codice `bpy` deterministico (via MCP `execute_blender_code` o `blender -b --python`) a modifiche manuali, così tutto è riproducibile.
- Le integrazioni esterne dell'addon (Hyper3D, Sketchfab, Poly Haven, Premium) restano spente salvo richiesta esplicita.
