# Changelog

Versionsschema: `YYYY.MM.NNN`. Die Zaehler `NNN` beginnt mit jedem Monatswechsel neu bei `001` (z. B. `2026.12.001`, `2027.01.001`).

## 2026.12.001

* **Erste Version:** Integration `clean_sensor` ("Sauberer Sensor (Filter)") als UI-Helfer.
* Nimmt genau einen Quell-Sensor auf; Einheit, Geraeteklasse und Statistik-Klasse werden automatisch von der Quelle uebernommen.
* Ungueltige Werte (`unavailable`, `unknown`, Text, NaN, inf, `0`, negative Werte, min/max, max. Sprung) werden **nicht** geschrieben - der letzte gueltige Wert bleibt stehen (kein 0-Eintrag, keine Statistik-Spruenge).
* Rueckgang unter den letzten Wert wird standardmaessig durchgelassen, damit `total_increasing` echte Zaehler-Resets erkennt (strenge Variante als Option).
* Erster Wert `0` eines neuen Zaehlers wird einmal uebernommen; ohne gueltigen Wert ist die Entitaet `unavailable`.
* Letzter gueltiger Wert wird nach einem Neustart wiederhergestellt (`RestoreEntity`).
* Diagnose-Attribute: `source_entity`, `filter_status`, `filter_reason`, `last_valid_value`, `last_rejected_value`, `last_rejected_at`, `rejected_count`.
* Zweistufiger Config- und Options-Flow, deutsche und englische Uebersetzungen, Pytest-Suite mit 12 Tests.
