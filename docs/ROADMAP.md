# Roadmap

Lavori aperti sulla parte generica del progetto (moduli in `scripts/`). Ogni voce, una volta fatta,
va annotata in `docs/LESSONS.md` con gli errori incontrati e la soluzione.

## Corpo e scheletro

- [ ] Giunture ricavate in automatico dalla mesh del modello base femminile: oggi lo scheletro usa le giunture
      del maschile e sul corpo femminile ginocchio e braccio si attorcigliano (`stress_test.py female`).
      Il calcolo automatico deve valere anche per proporzioni diverse (bambini).
- [ ] Rilanciare `stress_test.py` sui personaggi vestiti: i vestiti cambiano la deformazione.

## Vestiti (`garments.py`)

- [ ] Pieghe dei vestiti dalla mappa di profondità del corpo intero, come `face.relief_from_map` per il viso.
      Serve densificare le mesh con lo scheletro senza "cuocere" la posa.
- [ ] Colletto girocollo per le magliette.
- [ ] Ginocchiere: oggi escono piatte e basse; vanno bombate, centrate sul ginocchio, con bordo e cinghia.
- [ ] Scarpe: lacci e suola marcata.

## Viso (`face.py`, `mp_lib.py`)

- [ ] Materiale degli occhi stile vinyl toy: iride scura, pupilla grande, un solo riflesso.
- [ ] Capelli e sopracciglia meno "a tubo": ciocche o pelo, attaccatura morbida invece del bordo seghettato.
- [ ] Rughe dalla mappa di profondità più marcate dove l'ombra è netta (fronte, zampe di gallina).

## Accessori e posa (`props.py`, `rig.py`)

- [ ] Anello al dito (`props.ring` agganciato alla falange giusta).
- [ ] `rig.hold`: controllo dell'inclinazione dell'attrezzo nel pugno.

## Render (`mp_lib.py`)

- [ ] Luci da studio più morbide: le superfici chiare (fronte) si bruciano.
