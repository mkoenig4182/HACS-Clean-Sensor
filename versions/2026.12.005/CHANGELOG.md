# Changelog

Versionsschema: `YYYY.MM.NNN`. Die Zaehler `NNN` beginnt mit jedem Monatswechsel neu bei `001` (z. B. `2026.12.001`, `2027.01.001`).

## 2026.12.005

* **Grenzwerte mit eigenem Schalter:** `min_value`, `max_value` und `max_jump` haben jetzt je einen Schalter (`use_min_value`, `use_max_value`, `use_max_jump`). Aus = die Zahl wird ignoriert, an = die Zahl gilt exakt - **auch `0`**. Bisher bedeutete `0` "aus", dadurch war ein echter Grenzwert `0` (z. B. fuer einen 0-W-Sensor) nicht moeglich.
* **Echte 0 wird veroeffentlicht:** Mit "Null und negative Werte verwerfen" aus, Minimalwert `0` eingeschaltet (und ggf. Maximalwert) kommt `0` als gueltiger Wert an - auch als erster Wert. Vorher blieb die Entitaet bei `unavailable`, wenn man `0.000001` als Minimalwert eintrug.
* **"Null und negative Werte verwerfen" greift jetzt auch beim ersten Wert:** Mit eingeschaltetem Schalter wird `0` immer verworfen (Schutz vor Statistik-Spruengen); ein neuer Zaehler braucht einmal einen echten Wert.
* **Validierung:** Sind Minimal- und Maximalwert beide aktiv, muss min < max sein (`0/0` wird abgelehnt).
* **Migration auf Eintrags-Version 3:** Alter Wert `0` wird zu "Schalter aus", jeder andere Wert zu "Schalter an" mit unveraendertem Wert - das Verhalten bestehender Filter bleibt identisch.
* **Neue Attribute:** `min_value`, `max_value`, `max_jump` zeigen den wirksamen Grenzwert (`null` = Schalter aus).
* Formular und Uebersetzungen (DE/EN) ohne "0 = aus"-Hinweise, mit Beispiel fuer 0-W-Sensoren.
* **Umbenennung:** Integration heisst jetzt ueberall **Clean-Sensor** (HACS-Name, Manifest, Formulartitel, README) statt "Sauberer Sensor (Filter)". Domain `clean_sensor`, Entitaeten und Eintraege bleiben unveraendert; das GitHub-Repo wird auf `Clean-Sensor` umbenannt (alte Links leiten weiter).

## 2026.12.004

* **Keine erfundene Statistik-Klasse mehr:** Bisher wurde `total_increasing` gesetzt, wenn die Quelle keine `state_class` hatte - das erzeugte in Home Assistant den Repair "Der Mittelwert-Typ hat sich geaendert". Neue Eintraege uebernehmen jetzt exakt die Klasse der Quelle; neues Feld **Statistik-Klasse** (`auto` / `total_increasing` / `total` / `measurement` / `keine`).
* **Einheit und Klassen kommen mit dem ersten Wert:** Ist die Quelle beim Anlegen offline, werden Einheit, Geraeteklasse und Statistik-Klasse vor dem ersten veroeffentlichten Wert nachgezogen - keine Einheiten-Repairs, keine Statistikpunkte ohne Einheit.
* **Quelle hat Vorrang bei der Einheit:** Weicht die gespeicherte Einheit ab, wird die Quelle uebernommen (einmalige Log-Warnung).
* **Migration auf Eintrags-Version 2:** Bestehende Eintraege behalten ihre Statistik-Klasse unveraendert (keine stille Aenderung laufender Statistiken) und koennen im Options-Dialog auf `auto` gestellt werden.

## 2026.12.003

* **Manifest korrigiert:** Schluessel sortiert (`domain`, `name`, dann alphabetisch) und gueltige Kategorien (`energy.meters_monitoring`, `helpers.store_value`) statt der unbekannten `helper`/`sensor` - hassfest und HACS-Check laufen damit gruen.

## 2026.12.002

* **Neue Option "Nach Ausfall weiterzählen" (`continue_on_increase`):** Beginnt die Quelle nach einem Ausfall ihre eigene Zaehlung neu (z. B. `0`, `0,1`, `0,2`), wird der Zuwachs auf den letzten gueltigen Stand aufgesetzt statt verworfen. Ohne Ausfallphase wird kein Offset gebildet.
* `max_jump` wird **vor** der Offset-Bildung geprueft: zu weit entfernte Wiedereinstiegswerte werden verworfen (`filter_reason: jump`).
* Neue Attribute `continue_on_increase`, `offset`; `filter_reason` meldet `offset` bzw. `gap`.
* Formularhinweise: "Rueckgang verwerfen" fuer Zaehler aus lassen; Erklaerung der Offset-Option.
* Manifest: `categories` fuer hassfest ergaenzt (in 2026.12.003 korrigiert).
* GitHub-Workflow auf `actions/checkout@v6` und `actions/setup-python@v6` aktualisiert (Node 24), Pytest-Job ergaenzt.
* Repo-Topics fuer den HACS-Check gesetzt.

## 2026.12.001

* **Erste Version:** Integration `clean_sensor` ("Sauberer Sensor (Filter)") als UI-Helfer.
* Nimmt genau einen Quell-Sensor auf; Einheit, Geraeteklasse und Statistik-Klasse werden automatisch von der Quelle uebernommen.
* Ungueltige Werte (`unavailable`, `unknown`, Text, NaN, inf, `0`, negative Werte, min/max, max. Sprung) werden **nicht** geschrieben - der letzte gueltige Wert bleibt stehen (kein 0-Eintrag, keine Statistik-Spruenge).
* Rueckgang unter den letzten Wert wird standardmaessig durchgelassen, damit `total_increasing` echte Zaehler-Resets erkennt (strenge Variante als Option).
* Erster Wert `0` eines neuen Zaehlers wird einmal uebernommen; ohne gueltigen Wert ist die Entitaet `unavailable`.
* Letzter gueltiger Wert wird nach einem Neustart wiederhergestellt (`RestoreEntity`).
* Diagnose-Attribute: `source_entity`, `filter_status`, `filter_reason`, `last_valid_value`, `last_rejected_value`, `last_rejected_at`, `rejected_count`.
* Zweistufiger Config- und Options-Flow, deutsche und englische Uebersetzungen, Pytest-Suite mit 12 Tests.
