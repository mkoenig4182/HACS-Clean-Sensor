# Sauberer Sensor (Filter) für Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)

Nimmt **eine** Entität auf und veröffentlicht nur plausible Werte. Ist die Quelle offline (`unavailable`, `unknown`, `0`) oder liefert sie Unsinn, wird **kein** Wert geschrieben – der letzte gültige Wert bleibt stehen. Damit fallen die typischen Statistik-Sprünge im Energie-Dashboard weg.

Ersetzt dieses Template:

```yaml
- sensor:
    - name: "clean_SMI32 VZ_kWh_Import"
      state: "{{ states('sensor.smi32_ebz_import') | float(0) }}"
      availability: "{{ states('sensor.smi32_ebz_import') not in ['unknown', 'unavailable', '0', 0] }}"
      state_class: total_increasing
      unit_of_measurement: kWh
      device_class: energy
```

– nur über die UI, ohne Template und ohne `float(0)`-Falle.

## Funktionen

* **Eine Quelle, ein Filter:** Bei der Einrichtung wird genau ein Sensor gewählt; Einheit, Geräteklasse und Statistik-Klasse werden exakt übernommen – nichts wird erfunden.
* **Statistik-Klasse wählbar:** `auto` (von der Quelle), `total_increasing` (Zähler), `total`, `measurement` oder `keine`.
* **Einheit kommt mit dem ersten Wert:** Auch wenn die Quelle beim Anlegen offline ist, trägt der erste veröffentlichte Wert bereits die richtige Einheit und Klasse.
* **Halten statt Null:** `unavailable`, `unknown`, `NaN`, `inf`, Text, `0` und negative Werte werden verworfen, solange schon ein gültiger Wert vorliegt.
* **Optionale Grenzen:** Minimal-/Maximalwert und maximaler Sprung zwischen zwei Werten (jeweils `0` = aus).
* **Weiterzählen nach Ausfall (Offset):** Startet die Quelle nach einem Ausfall ihre eigene Zählung neu (typisch: `0`, dann `0,1`, `0,2` …), wird der Zuwachs auf den letzten gültigen Stand aufgesetzt statt verworfen – kein Sprung, kein Blockieren. Umgekehrt: Meldet die Quelle nach dem Ausfall einfach den unveränderten Stand, passiert ohne diese Option korrekt gar nichts.
* **Zähler-Reset bleibt erhalten:** Ein Rückgang unter den letzten Wert wird standardmäßig **durchgelassen**, damit Home Assistant einen echten Reset bei `total_increasing` erkennt. Strenges Verwerfen ist als Option verfügbar.
* **Neuer Zähler bei 0:** Der allererste Wert `0` eines brandneuen Zählers wird einmal übernommen.
* **Neustart-fest:** Der letzte gültige Wert wird wiederhergestellt; der Sensor startet nie bei 0.
* **Transparent:** Attribute `source_entity`, `filter_status` (`ok`/`held`/`waiting`), `filter_reason`, `last_valid_value`, `last_rejected_value`, `last_rejected_at`, `rejected_count`.
* **100 % UI:** Zwei Schritte beim Anlegen, zwei beim Bearbeiten.

### Verhalten im Detail

| Quelle liefert | Ergebnis |
|---|---|
| gültigen Wert | Wert wird übernommen |
| `unavailable` / `unknown` / Text / NaN / inf | letzter gültiger Wert bleibt |
| `0` oder negativ | letzter gültiger Wert bleibt (erster Wert 0 eines neuen Zählers wird übernommen) |
| Wert außerhalb min/max | letzter gültiger Wert bleibt |
| Sprung größer als max_jump | letzter gültiger Wert bleibt |
| Wert kleiner als der letzte (Standard) | wird durchgelassen (Reset-Erkennung) |
| noch kein gültiger Wert | Entität ist `unavailable` |
| Wiedereinstieg nach Ausfall, Offset aktiv, Wert kleiner als letzter Stand | Offset wird gebildet: `letzter Stand + Rohwert` (Kontinuität erhalten) |
| Wiedereinstieg nach Ausfall, Offset aktiv, Spreizung größer als max_jump | verworfen (`filter_reason: jump`), kein Offset |

### Diagnose-Attribute

* `filter_status`: `ok` (Wert übernommen), `held` (ungültiger Wert verworfen, letzter Wert bleibt), `waiting` (noch kein gültiger Wert).
* `filter_reason`: Grund des letzten Verwerfens (`zero`, `range`, `jump`, `decrease`, `invalid`).
* `source_entity`, `last_valid_value`, `last_rejected_value`, `last_rejected_at`, `rejected_count`.

### Statistik-Klasse und Einheit

* `auto` übernimmt die Klasse der Quelle. Hat die Quelle keine, entsteht keine Langzeitstatistik (statt fälschlich `total_increasing`).
* Ein **Zähler** braucht `total_increasing`; ein Wechsel der Klasse führt in Home Assistant genau einmal zu der Rückfrage „Der Mittelwert-Typ hat sich geändert". Dort „Löschen" bestätigen, danach läuft die Statistik sauber weiter.
* Die Einheit der Quelle hat Vorrang. Weicht die gespeicherte Einheit ab, wird sie beim ersten Wert korrigiert.

### Installation via HACS

1. **HACS** öffnen.
2. Drei Punkte → **Benutzerdefinierte Repositories**.
3. URL dieses Repos hinzufügen, Kategorie **Integration**.
4. Installieren und Home Assistant neu starten.

### Einrichtung

1. **Einstellungen** ➔ **Geräte & Dienste** ➔ **Helfer** ➔ **Helfer erstellen** ➔ **Sauberer Sensor (Filter)**.
2. Schritt 1: Name + Quell-Sensor.
3. Schritt 2: Regeln prüfen – für Zähler: „Null und negative Werte verwerfen" **an**, „Rückgang verwerfen" **aus**, „Nach Ausfall weiterzählen (Offset)" **an**, wenn die Quelle ihre eigene Zählung nach einem Neustart bei 0 beginnt.
4. In den Langzeitstatistiken / im Energie-Dashboard die neue Entität statt der Rohquelle verwenden.

Voraussetzung: Home Assistant **2024.11** oder neuer.

---

## Features (English)

* **One source, one filter:** pick exactly one sensor, unit, device class and state class are inherited.
* **Hold instead of zero:** `unavailable`, `unknown`, `NaN`, `inf`, text, `0` and negatives are dropped as soon as a valid value exists.
* **Optional limits:** min/max and maximum jump between two values (`0` = off).
* **Continue counting after an outage (offset):** if the source restarts its own counter at 0, the increase is added on top of the last valid total instead of being dropped.
* **Meter resets still reach Home Assistant:** a decrease is passed through by default so `total_increasing` resets are detected; strict mode is optional.
* **Survives restarts:** the last valid value is restored, the entity never starts at 0.
* **UI only**, two steps to create/edit, full set of diagnostic attributes.

Requires Home Assistant **2024.11** or newer.

<a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=mkoenig4182&repository=HACS-Clean-Sensor&category=integration" rel="nofollow"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open your Home Assistant instance and open a repository inside the Home Assistant Community Store." /></a>
