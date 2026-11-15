Mastr-Tool bietet standardmäßig einen vollumfänglichem Tile-Server zur Anbindung an beliebige GIS-Anwendungen an.

Der Tile-Server liefert die Einheiten des Marktstammdatenregisters im **Mapbox Vector Tiles (MVT)**-Format. Für jeden
Energieträger (Wind, Solar, Verbernnung, ...) existiert je ein Layer. Eine ausgelfierte Kachel (tile) enthält nur die
Punkte der jeweiligen Einheiten, diese sind mit vielen Metadaten angereichert (Attributtabelle weiter unten).

Der öffentliche Tile-Server läuft unter **{{TILES_URL}}** und ist für jeden frei nutzbar. Möchte man z.B. den Layer
für Windenergie nutzen, verwendet man die URL {{TILES_URL}}/tiles.wind/{z}/{x}/{y}.

### Endpunkte

Folgende Endpunkte bietet der Tile-Server an, hier am Beispiel vom Energieträger Wind (`tiles.wind`). Die Übersicht
über alle verfügbaren Layer ist in der Tabelle [Layer und Zoomstufen](#layer-und-zoomstufen) zu finden.

| Adresse                       | Inhalt                                                                |
|-------------------------------|-----------------------------------------------------------------------|
| `GET /catalog`                | alle Layer                                                            |
| `GET /tiles.wind`             | TileJSON eines Layers (Kachel-URL, Zoom, Bounds, Attribution, Felder) |
| `GET /tiles.wind/{z}/{x}/{y}` | die Kachel                                                            |

#### TileJSON

Für jeden Layer steht eine TileJson zur Verfügung die, die wichtigstem Metadaten für den jeweiligen Layer enthält, wie
z.B.: `tiles`-URL, `description`, `minzoom`/`maxzoom`, `bounds`, `center`, `attribution` (MaStR-Datenlizenz
dl-de/by-2-0), `format` (`pbf`), `scheme` (`xyz`) und `vector_layers` mit allen Feldnamen und Typen (`String`, `Number`,
`Boolean`).

#### Kacheln/Tiles

Die Kachel-URL hat keine Endung; `…/{z}/{x}/{y}.pbf` leitet mit `301` auf die endungslose URL um, ebenso ein
`/tiles/`-Präfix. Eine Kachel ohne Punkte antwortet mit `204 No Content`. Koordinaten außerhalb der Zoomstufe (`x` oder
`y` ≥ 2^z) antworten ebenfalls `204`.

### Layer und Zoomstufen

Ein Layer je Energieträger, jeweils als Quelle `tiles.<layer>`. Alle Layer liefern die Zoomstufen 0–14 aus, aber in
niedrigeren Zoomstufen nur gebündelte Informationen. Z.B. sind die einzelnen Einheiten (Features) beim Energieträger
Solar erst ab der Zoomstufe 10 (`z10`) in der Kachel enthalten, alles kleiner als `z10` enthält nur
die Attribute `anzahl` und die aggregierte Leistung aller Solaranlagen in dieser Kachel im Feld `kw`.

| Layer                    | Inhalt                                               | Zoom | Bündelung                                            |
|--------------------------|------------------------------------------------------|------|------------------------------------------------------|
| `tiles.wind`             | Windenergieanlagen                                   | 0–14 | z0–6 je Rasterzelle (`anzahl`, `kw`), ab z7 einzeln  |
| `tiles.solar`            | Solaranlagen                                         | 0–14 | z0–9 je Rasterzelle (`anzahl`, `kw`), ab z10 einzeln |
| `tiles.biomasse`         | Biomasseanlagen                                      | 0–14 | z0–6 je Rasterzelle (`anzahl`, `kw`), ab z7 einzeln  |
| `tiles.wasser`           | Wasserkraftanlagen                                   | 0–14 | z0–6 je Rasterzelle (`anzahl`, `kw`), ab z7 einzeln  |
| `tiles.geothermie`       | Geothermie-, Grubengas- und Druckentspannungsanlagen | 0–14 | z0–6 je Rasterzelle (`anzahl`, `kw`), ab z7 einzeln  |
| `tiles.stromspeicher`    | Stromspeicher                                        | 0–14 | z0–9 je Rasterzelle (`anzahl`, `kw`), ab z10 einzeln |
| `tiles.kernkraft`        | Kernkraftwerke                                       | 0–14 | z0–6 je Rasterzelle (`anzahl`, `kw`), ab z7 einzeln  |
| `tiles.verbrennung`      | Verbrennungsanlagen                                  | 0–14 | z0–6 je Rasterzelle (`anzahl`, `kw`), ab z7 einzeln  |
| `tiles.gaserzeuger`      | Gaserzeuger                                          | 0–14 | z0–6 je Rasterzelle (`anzahl`, `kw`), ab z7 einzeln  |
| `tiles.gasspeicher`      | Gasspeicher                                          | 0–14 | z0–6 je Rasterzelle (`anzahl`, `kw`), ab z7 einzeln  |
| `tiles.gasverbraucher`   | Gasverbraucher                                       | 0–14 | z0–6 je Rasterzelle (`anzahl`, `kw`), ab z7 einzeln  |
| `tiles.stromverbraucher` | Stromverbrauchseinheiten                             | 0–14 | z0–6 je Rasterzelle (`anzahl`), ab z7 einzeln        |

### Attribute

Jedes Feature hat `mastr_nr`, `name`, `kw` (Nettonennleistung; bei Gaserzeugern, Gas- und Stromspeichern die jeweilige
Leistungsspalte, `tiles.stromverbraucher` hat keine Leistungsspalte und daher kein `kw`), `status` (Betriebsstatus als
Text, z. B. `In Betrieb` oder `Endgültig stillgelegt`) und, wenn vorhanden, `park` (Windpark, Solarpark, Kraftwerk).
Dazu kommen für alle Layer `inbetriebnahme` und `stillgelegt_am` (ISO-Datum als Text), `betreiber` (Firmenname des
Anlagenbetreibers, bei natürlichen Personen Vor- und Nachname), `gemeinde`, `gemeindeschluessel` und `aktualisiert_am`.
In den Strom-Erzeugungs- und Speichertabellen zusätzlich `brutto_kw`, `fernsteuerbar_nb`, `fernsteuerbar_dv` und
`hochspannung`.

| Layer                    | zusätzliche Felder                                                                                                                                                                                                                                                                                                                          |
|--------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `tiles.wind`             | `nabenhoehe`, `rotordurchmesser`, `hersteller`, `typ`, `offshore`, `buergerenergie`, `einspeisungsart`, `rotorblattenteisung`, `nachtkennzeichnung`, `auflage_leistungsbegrenzung`, `auflage_schall_nachts`, `auflage_schall_tagsueber`, `auflage_schattenwurf`, `auflage_tierschutz`, `auflage_eiswurf`, `auflage_sonstige`, `wassertiefe` |
| `tiles.solar`            | `art`, `module`, `ausrichtung`, `neigung`, `flaeche_ha`, `speicher_am_ort`, `buergerenergie`, `einspeisungsart`, `leistungsbegrenzung`, `nutzungsbereich`, `solaranlagenkategorie`                                                                                                                                                          |
| `tiles.biomasse`         | `brennstoff`, `biomasseart`, `technologie`, `einspeisungsart`, `netzreserve`, `kapazitaetsreserve`                                                                                                                                                                                                                                          |
| `tiles.wasser`           | `art`, `einspeisungsart`, `netzreserve`, `kapazitaetsreserve`, `art_des_zuflusses`, `minderung_stromerzeugung`, `bestandteil_grenzkraftwerk`                                                                                                                                                                                                |
| `tiles.geothermie`       | `technologie`, `einspeisungsart`, `netzreserve`, `kapazitaetsreserve`                                                                                                                                                                                                                                                                       |
| `tiles.stromspeicher`    | `batterietechnologie`, `acdc`, `einsatzort`, `pumpspeicher`, `notstrom`, `wechselrichter`, `einspeisungsart`, `netzreserve`, `kapazitaetsreserve`, `technologie`, `eeg_anlagentyp`, `pumpbetrieb_leistungsaufnahme`                                                                                                                         |
| `tiles.kernkraft`        | `block`, `technologie`, `einspeisungsart`, `netzreserve`, `kapazitaetsreserve`                                                                                                                                                                                                                                                              |
| `tiles.verbrennung`      | `brennstoff`, `kombibetrieb`, `einsatzort`, `notstrom`, `block`, `einspeisungsart`, `netzreserve`, `kapazitaetsreserve`, `weiterer_hauptbrennstoff`, `technologie`, `datum_baubeginn`, `sicherheitsbereitschaft_ab`                                                                                                                         |
| `tiles.gaserzeuger`      | `technologie`                                                                                                                                                                                                                                                                                                                               |
| `tiles.gasspeicher`      | `speicherart`, `arbeitsgasvolumen`, `ausspeicherleistung`, `brennwert`                                                                                                                                                                                                                                                                      |
| `tiles.gasverbraucher`   | `dient_der_stromerzeugung`                                                                                                                                                                                                                                                                                                                  |
| `tiles.stromverbraucher` | `anzahl_groesser_50mw`                                                                                                                                                                                                                                                                                                                      |

### CLient

#### QGIS

*Layer → Add Layer → Add Vector Tile Layer → New Generic Connection*, URL `{{TILES_URL}}/tiles.wind/{z}/{x}/{y}`,
Zoom 0–14, Style URL leer. Für die anderen Energieträger nur `tiles.wind` ersetzt werden siehe Laxer-Tabelle.

#### MapLibre GL JS

Am besten man benutzt einfach das TileJSON-URL als Quelle. MapLibre liest dann Zoombereich, Bounds, Attribution und
Felder direkt aus dem JSON:

```js
map.addSource("mastr-wind", {type: "vector", url: "{{TILES_URL}}/tiles.wind"});
```

#### curl

```bash
curl -s "{{TILES_URL}}/tiles.wind/10/541/342" -o tile.pbf
```

### Aktualität und Caching

Die Daten stammen aus dem **täglichen** import des Marktsatammdatenregisters der Bundesnetzargentur.
Der Zeitpunkt des letzten Imports kann
[hier](https://mastr-static.nachtsieb.de/export/import_timestamp) angefragt werden. Der Tile-Server hält die
Kacheln für 24 h im Cache, nach jedem Import wird der gesamte Cache geleert, damit sofort die aktuellsten Daten
ausgeliefert werden.

### Wichtig

Enthalten sind nur Einheiten mit Koordinaten – das MaStR veröffentlicht Koordinaten erst ab 30 kW Nettonennleistung.
