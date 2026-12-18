# Guida di stile — statuette Mini Pop (vinyl toy)

Regole comuni a tutti i personaggi di una collezione. Le decisioni specifiche di una collezione
(nomi, altezze dei singoli, eccezioni) vanno in un file a parte, per esempio `characters/_TEAM.md`.

## Fasi tipiche
1. **Statuette singole**, ognuna con base e nome, nella posa della propria reference.
2. **Scena di gruppo**: gli stessi modelli, senza basi, rimessi in posa in un'ambientazione.

## Proporzioni
- Scala di lavoro: figura umana adulta (piedi → sommità testa, senza base) = **1.0 m** in Blender. Export reale in scala 1:10 (≈ 10 cm).
- Testa ≈ **42–44%** dell'altezza della figura; larghezza testa ≈ 1.4–1.6 × larghezza spalle.
- Corpo compatto, mani grandi e morbide, piedi/scarpe grandi.
- Bambini, sempre in stile chibi (valori di esempio):
  - 7–8 anni: figura ≈ 0.85 m (85% adulto), testa ≈ 45% della figura.
  - 4–5 anni: figura ≈ 0.75 m (75% adulto), testa ≈ 48% della figura, guance più piene, arti più corti.
- Animali domestici: proporzionati agli umani (es. un cane di taglia media seduto ≈ 60–65% di un umano).

## Viso
- Occhi molto grandi, sferici, lucidi (iride colorata + pupilla nera + 1–2 riflessi bianchi). Distanza tra gli occhi ≈ 1 occhio.
- Naso piccolo e arrotondato, bocca semplice (sorriso), orecchie piccole e morbide.
- Ciglia stilizzate sul lato esterno dell'occhio dove la reference le mostra.

## Forme, pieghe e ombre
- Le forme devono essere **armoniche e continue**, come una statuetta scolpita in un pezzo: niente pezzi assemblati con giunture nette ("omino Lego").
- **Ogni piega e ombra visibile nella reference va modellata in geometria**, non solo dipinta: pieghe dei vestiti (gomiti, cavallo, ginocchia, orli, maniche), rughe, arcata sopraccigliare, palpebre, pieghe della bocca, nocche, lacci, cuciture, tasche, bordi delle suole.
- Le ombre devono nascere dalla geometria (occlusione nelle pieghe) e dalla luce, come nel render della reference.
- Strumento: `scripts/depth_from_ref.py` stima la forma dalle ombre della reference; il dettaglio estratto si proietta sul modello.

## Materiali
- Vinile opaco con lieve satinatura (roughness ≈ 0.45–0.6), subsurface leggero sulla pelle.
- Occhi: lucidi (roughness ≈ 0.05), con coat.
- Capelli scolpiti a ciocche (non particelle).

## Base
- Disco nero opaco `#27221F`, bordo leggermente svasato; diametro ≈ 1.35 × larghezza testa; altezza ≈ 8% della figura.
- Nome in rilievo sul fronte, crema `#F1E3C8`, font serif bold arrotondato.

## Palette condivisa
| Uso | Hex |
|-----|-----|
| Base | `#27221F` |
| Testo base | `#F1E3C8` |
| Pelle adulti (media) | `#F6B482` |
| Riflesso occhi | `#FFFFFF` |
| Pupilla | `#0A0A0A` |
