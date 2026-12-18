# Lezioni imparate

Cosa ha funzionato, cosa no e perché. Da leggere prima di iniziare un personaggio nuovo;
da aggiornare ogni volta che si scopre qualcosa.

## Forme e modellazione

- **Corpo da primitive = "omino Lego".** Assemblare il corpo con sfere, tubi e box arrotondati (`base_body.py`)
  dà giunture nette e forme poco armoniche, anche con buone proporzioni. Non basta fonderle a posteriori:
  il remesh a voxel + smussatura (`mp_lib.fuse`) lascia bordi seghettati tra i materiali e sfaccetta la testa.
  → Partire da un **modello base con topologia pulita** (`basemesh.py`) e adattarne le proporzioni.
- I modelli base Funko hanno testa squadrata (~50% dell'altezza) e corpo esile: per lo stile Mini Pop la testa
  va arrotondata verso un ellissoide (`adapt(roundness=…)`), portata al ~44% e il corpo allargato (~1.5×).
- Orecchie e pezzi attaccati alla testa vanno spostati con il punto di testa più vicino (KD-tree),
  non deformati insieme al guscio, altrimenti si schiacciano.
- Le pose si fanno con uno scheletro (`rig.py`) e IK su polsi/caviglie, non spostando i pezzi a mano:
  lo stesso scheletro serve poi per la scena di gruppo. Lo scheletro fa parte del modello base (`build_base`).
- Scheletro completo fin dall'inizio, **dita comprese** (2 falangi per dito): servono per pugni, mani che
  reggono oggetti e pose di gruppo. Le dita si trovano tagliando la mano a quote decrescenti finché risultano
  5 pezzi separati (`rig.detect_fingers`); il pollice è il pezzo più lontano dagli altri.
- Orientare il "roll" delle falangi con l'asse Z verso il palmo: chiudere il pugno = una rotazione su X.
  Il pollice invece va orientato con Z verso +Y, così si chiude sopra le dita invece di sporgere in avanti.
- IK: provare l'angolo di polo a passi di 15° e tenere quello che porta gomito/ginocchio più vicino al polo;
  a passi di 90° il gomito finiva in alto ("zombie").
- **Mani saldate al busto** (`basemesh.weld_hands`, già in `build_base`). Nel modello base la mano è un pezzo
  separato con un tubo che sale nascosto dentro l'avambraccio fin oltre il gomito. Tentativi falliti, da non rifare:
  1. pesi automatici per pezzo: al polso piegato manica e polsino si strappano e si compenetrano;
  2. copiare i pesi del braccio sul polsino (`sync_weights`): meglio, ma il tubo nascosto esce dalla piega del gomito;
  3. tagliare il tubo e dare ai due pezzi pesi identici in una fascia attorno al polso: con il polso molto piegato
     si vede ancora l'interno.
  Soluzione: tagliare la mano con un piano 6 mm sotto l'anello aperto della manica, unirla al busto e collegare
  i due anelli con un ponte di facce (`bmesh.ops.bridge_loops`, accetta anelli con numero di vertici diverso).
  Una superficie sola = nessuno strappo possibile. Il ponte fa da bordo della manica.
- `material_index` si perde se il mesh non ha ancora slot materiale: per segnare parti (es. pelle delle mani)
  usare un attributo di faccia (`mp_skin`) e convertirlo in slot quando si assegnano i materiali (`basemesh.paint`).
- Pezzi che restano separati e si toccano (busto/pantaloni in vita): `rig.sync_weights` copia i pesi del pezzo
  principale sul secondario entro 12 mm, sfumando fino a 30 mm, così si muovono insieme.
- Correttivi di default su ogni mesh con scheletro (`rig.add_correctives`, chiamato da `skin`): "conserva volume"
  dell'armatura + Corrective Smooth (factor 0.5, 8 iterazioni, `LENGTH_WEIGHTED`, `rest_source="ORCO"`)
  subito dopo l'armatura e prima del Subsurf. Gomiti e spalle restano pieni e morbidi.

- **Da controllare sempre dopo ogni posa:** come si deforma la forma attorno alle articolazioni (gomiti,
  ginocchia, spalle, anche, polsi, dita). Niente pieghe innaturali, perdita di volume ("tubo strizzato"),
  compenetrazioni o parti che spariscono. Test di stress con piegature forti e primi piani:
  `scripts/stress_test.py` (stessa posa estrema, inquadrature fisse di gomito, polso, ginocchio, spalla).
  Per capire di chi è un difetto, rifare il primo piano nascondendo un pezzo alla volta.

## Pieghe, rughe e ombre

- Ogni ombra della reference è una forma da modellare (arcata, rughe, pieghe della bocca, pieghe dei vestiti).
- **Depth Anything V2 (Small)** su una reference renderizzata stile vinile separa bene forma e colore:
  gli occhi colorati diventano dischi lisci, la maglia colorata sparisce, restano rughe, pieghe, nocche, cuciture.
  Ritagliare la zona (es. solo la testa) dà più dettaglio. Il dettaglio fine = profondità − profondità sfocata.
- La mappa di dettaglio ha un alone sul contorno della figura: restringere (erodere) la maschera prima di usarla.
- `depth_from_ref.py` salva il ritaglio in `<out>_meta.json`: senza, bisogna ricavarlo per confronto d'immagine.

## Viso dalla reference (`scripts/face.py`)

- **Tratti indicati in pixel sulla reference** e portati sul 3D con un raggio dalla camera (`RefMap.hit`).
  Si prendono i punti su un ritaglio ingrandito con griglia (occhi, sopracciglia, bocca, naso).
- Taratura di `RefMap`: la **scala dall'altezza cima-cranio → mento**, il centro dai bordi delle guance.
  Non usare la larghezza del viso per la scala: è proprio dove il nostro viso differisce dalla reference
  (con la larghezza vicino al mento gli occhi venivano del 30% troppo piccoli).
- Controllare il **verso dell'inclinazione della testa** con un elemento NON posizionato dalla reference
  (le orecchie): gli occhi messi dai pixel combaciano comunque e nascondono l'errore di segno.
- Per scolpire serve un mesh fitto: `densify(head, 4)` (418 → ~99k vertici) prima di rughe e rilievi.
- **Mai leggere `v.normal` mentre si spostano i vertici**: Blender ricalcola le normali sulla superficie già in
  parte spostata e il rilievo si accartoccia. Leggere tutte posizioni e normali prima (`_verts`, numpy),
  calcolare gli spostamenti e scriverli in blocco. È anche 20 volte più veloce.
- La testa del modello base è fatta di due gusci (davanti/dietro) con una fessura di 1.5 mm: `close_seams`.
- Naso, guance, fossette: **scolpiti nella testa** (`bump`, `carve`), non pezzi appoggiati (il naso del modello
  base si toglie). Il materiale bianco sovraesposto nei test nasconde le forme: provare con la pelle.
- Rughe automatiche: `relief_from_map` sposta lungo la normale secondo la mappa di dettaglio, solo dove la
  reference è pelle (`skin_mask` per tinta/saturazione: le pieghe scure restano dentro; un test sul colore
  esatto le escludeva). Senza maschera la trama dei capelli diventa bozzi sulla calotta.
- **Occhi**: prima le orbite (`eye_sockets`, conca a fondo piatto poco profonda), poi l'occhio a cupola
  (profondità 0.6 del raggio, affondato 0.05). Occhi piatti o affondati vengono coperti dalla pelle attorno
  e sembrano piccoli anche se il raggio è giusto. Stile statuetta: niente bianco (`eye_mat(sclera=False)`).
- **Capelli** (`hair_shell`): davanti dove la reference mostra capelli (`hair_mask`), dietro/sopra per regola
  (dietro le orecchie e sopra la nuca, cima della testa). I capelli della reference stanno FUORI dalla sagoma
  del cranio: proiettati sulla testa ne coprono solo una striscia → soglia di visibilità bassa e guscio spesso.
- Primo piano per il confronto: `scripts/closeup.py` sul `.blend` salvato.

## Vestiti e accessori (`scripts/garments.py`, `scripts/props.py`)

- Le modifiche al corpo (maniche corte, pancia, pantaloni larghi, scarpe, orecchie) si fanno a riposo con
  `build_base(..., prep=fn)`, dopo la saldatura delle mani e prima dei pesi.
- Maniche corte: le facce del braccio si trovano **risalendo dalla mano** fino al piano di taglio; un cilindro
  attorno all'osso prende anche il fianco (a riposo il braccio lo tocca quasi).
- Zone di colore di un pezzo (pelle, scarpe, suole) come attributi di faccia `mp_skin` / `mp_zone`,
  convertiti in slot da `basemesh.paint`.
- Gambe vicine al colore della base nera spariscono nel render: scarpe di colore diverso aiutano a leggere la posa.
  Per capire una posa, viste ortogonali senza colori (davanti, lato, sopra).
- Oggetti in mano: costruiti con il manico lungo Z locale e la presa nell'origine, poi `rig.hold` li mette nel
  pugno secondo l'osso della mano (seguono qualsiasi posa). Cintura, ginocchiere: costruite sul corpo già in posa
  (raggi sulla superficie valutata) e attaccate all'osso.
- Abbassare il bacino (`hips_offset`) per piegare le ginocchia con i piedi a terra.
- Acciaio troppo metallico sotto le luci dello studio viene bianco: metallic ~0.35, roughness ~0.45.

## Import FBX (modelli base)

- Alcuni pezzi hanno **scala negativa**: dopo aver applicato la trasformazione le facce risultano rovesciate.
- Gli oggetti importati dall'FBX, anche con geometria corretta, **non comparivano nel render** dopo la
  trasformazione (né in Cycles né in Workbench). Soluzione: creare **mesh e oggetti nuovi** con solo
  vertici e facce (`basemesh.import_base`) ed eliminare quelli importati.
- Il modello guarda +X: ruotare di −90° su Z per portarlo a −Y.
- Calcolare le matrici di tutti i pezzi **prima** di staccare i genitori (orecchie/occhi sono figli della testa).

## Render e confronto

- Luci troppo forti + view transform "Standard" = colori slavati: luci da studio moderate (key ~170 W) e mondo basso.
- Per il confronto: stessa risoluzione e inquadratura della reference, camera leggermente dall'alto (`camera_front`).
- Quando si itera, salvare ogni versione con un **nome nuovo** (`_v01`, `_v02`, …): alcuni visualizzatori
  tengono in cache l'immagine con lo stesso nome e sembra che nulla sia cambiato.

## Blender in background

- `Object.ray_cast` usa la matrice dell'oggetto: chiamare `view_layer.update()` dopo averlo spostato.
- Non usare `read_factory_settings` per pulire la scena: in un Blender aperto via MCP resetterebbe le preferenze.
- L'elenco dei motori di render può essere incompleto: impostare `CYCLES` dentro `try/except TypeError`.
