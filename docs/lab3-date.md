# Lab 3: sample data to type into the admin

The lab asks for at least 10 instruments and at least 5 rows in every other table, entered through the admin. Enter them in this order, because instruments point to the other tables. Prices and specifications are approximate.

These are the rows the lab needs. The shop's sample catalogue, `date_exemplu/date.json`, has them and more of the same kind: 33 instruments, 9 brands (Epiphone, Ibanez and Nord too) and 9 recordings, each instrument with the day it was added, so "newest first" mixes the categories. `python manage.py incarca_date` loads all of it.

## 1. Categories (6)

| Name | Description | Colour | Icon | Display order |
|---|---|---|---|---|
| Electric guitars | Solid-body and hollow-body guitars, played through an amplifier. | #2D6B5D | guitar | 1 |
| Acoustic guitars | Steel-string and classical guitars that sound on their own. | #A0612B | guitar | 2 |
| Basses | Electric basses with four, five or six strings. | #3E5C8A | guitar | 3 |
| Keyboards and synthesizers | Digital pianos, stage pianos and synthesizers. | #6B4C9A | music | 4 |
| Drums and percussion | Acoustic and electronic kits, cymbals and hand percussion. | #8A3B3B | drum | 5 |
| Studio and live gear | Amplifiers, audio interfaces and microphones. | #5E4F55 | microphone | 6 |

## 2. Brands (6)

| Name | Country | Website | Founded |
|---|---|---|---|
| Fender | USA | https://www.fender.com | 1946 |
| Gibson | USA | https://www.gibson.com | 1902 |
| Yamaha | Japan | https://www.yamaha.com | 1887 |
| Roland | Japan | https://www.roland.com | 1972 |
| Pearl | Japan | https://pearldrum.com | 1946 |
| Zildjian | USA | https://zildjian.com | 1623 |

## 3. Distributors (5)

These are made-up companies; .example addresses can never belong to anyone.

| Name | Email | Phone |
|---|---|---|
| Carpathia Music Supply | orders@carpathia-music.example | +40 264 000 111 |
| Danube Audio Distribution | sales@danube-audio.example | +40 21 000 2200 |
| Baltic Sound Trading | office@balticsound.example | +48 22 000 3300 |
| Adriatic Instruments | info@adriatic-instruments.example | (leave empty) |
| Euro Percussion Partners | orders@europerc.example | +49 30 000 4400 |

## 4. Services (5)

| Name | Description | Price | Days | Available |
|---|---|---|---|---|
| Basic setup | New strings, neck relief, string height and intonation. | 150 | 2 | yes |
| Full setup | A basic setup, plus fret polish, nut check and cleaned electronics. | 350 | 3 | yes |
| Fret level and polish | Levelling, crowning and polishing the frets. | 400 | 5 | no |
| Electronics repair | Crackling pots and switches, rewiring, pickup swaps. | 120 | 2 | yes |
| Instrument rental | An instrument for a gig or a session. The price is per day. | 80 | 1 | yes |

## 5. Instruments (10)

Leave "Date added" as it is: it fills itself in. "Materials" are typed with commas. An empty cell means: leave the field empty.

| Name | Category | Brand | Condition | Price | Stock | Distributor | Left-handed | Weight | Materials | Services |
|---|---|---|---|---|---|---|---|---|---|---|
| Fender Player II Stratocaster | Electric guitars | Fender | New | 4599 | 3 | Carpathia Music Supply | | 3.6 | alder, maple, rosewood | Basic setup, Full setup |
| Gibson Les Paul Standard 50s | Electric guitars | Gibson | New | 12990 | 1 | Danube Audio Distribution | | 4.3 | mahogany, maple, rosewood | Full setup, Fret level and polish |
| Gibson SG Standard | Electric guitars | Gibson | Used | 5200 | 1 | | | 3.0 | mahogany, rosewood | Full setup |
| Yamaha FG800 | Acoustic guitars | Yamaha | New | 1099 | 5 | Danube Audio Distribution | | | spruce, nato, walnut | Basic setup |
| Yamaha C40 II | Acoustic guitars | Yamaha | New | 599 | 8 | Danube Audio Distribution | | | spruce, meranti | |
| Fender Player II Precision Bass LH | Basses | Fender | New | 4499 | 1 | Carpathia Music Supply | yes | 4.1 | alder, maple, rosewood | Basic setup |
| Yamaha TRBX304 | Basses | Yamaha | Refurbished | 1650 | 1 | | | 3.9 | mahogany, maple | Basic setup |
| Yamaha P-145 | Keyboards and synthesizers | Yamaha | New | 2199 | 4 | Adriatic Instruments | | 11.1 | | |
| Roland TD-07KV | Drums and percussion | Roland | New | 4290 | 2 | Euro Percussion Partners | | | | Instrument rental |
| Pearl Export EXX five-piece kit | Drums and percussion | Pearl | New | 3990 | 2 | Euro Percussion Partners | | | poplar, mahogany | Instrument rental |

Descriptions, in the same order:

1. Alder body, maple neck, three single-coil pickups and a two-point tremolo.
2. Mahogany body with a maple top, two humbuckers and a rounded 50s neck.
3. Cherry finish with light play wear. Checked and set up in our workshop.
4. Solid spruce top and a full dreadnought sound at a beginner's price.
5. Full-size classical guitar with nylon strings, made for first lessons.
6. Left-handed bass with a split-coil pickup and a maple neck.
7. Active electronics with EQ presets. Returned once, fully checked and restrung.
8. Compact 88-key digital piano with weighted keys and built-in speakers.
9. Electronic kit with mesh heads on the snare and toms.
10. Five-piece kit with poplar and mahogany shells, hardware included.

## 6. Recordings (5)

Add them at the bottom of their instrument's page ("Recordings"), or from Recordings in the menu. The files are in `docs/inregistrari-exemplu/`. They're short sounds generated by code (a plucked-string algorithm and synthesized drums), standing in until there are real recordings.

| Instrument | Number | Title | File | Duration (s) | Sound |
|---|---|---|---|---|---|
| Fender Player II Stratocaster | 1 | Neck pickup, clean arpeggio | chitara-electrica-clean.wav | 4 | Clean |
| Fender Player II Stratocaster | 2 | Bridge pickup, power chord | chitara-electrica-overdrive.wav | 3 | Amplified |
| Fender Player II Precision Bass LH | 1 | Fingerstyle bass line | bas-fingerstyle.wav | 4 | Clean |
| Yamaha FG800 | 1 | G major, strummed | chitara-acustica-acord.wav | 4 | Clean |
| Roland TD-07KV | 1 | Two bars of a rock beat | tobe-electronice-ritm.wav | 5 | With effects |
