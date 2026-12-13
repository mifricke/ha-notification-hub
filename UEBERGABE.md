# Übergabe: Integration „Benachrichtigungszentrale“ für Home Assistant

Diese Übergabe beschreibt eine bestehende, selbst gebaute Lösung (Skripte, Template-Sensor, eigene Dashboard-Karte) und den Auftrag, daraus **eine eigenständige, universell installierbare Custom Integration** zu machen. Funktion und Aussehen sollen **genau so** bleiben, wie sie heute sind. Wo unten „heute“ steht, ist das der verbindliche Sollzustand.

Zur Übergabe gehört die Datei `referenz/message-history-card.js`. Das ist der aktuelle, produktiv laufende Quelltext der Karte (SHA-256 `575c3d07…ace23e`). **Er ist die Vorlage für Optik und Verhalten der Karte.** Übernimm ihn so weit wie möglich unverändert und tausche nur die Datenquelle aus (siehe Abschnitt 6).

---

## 1. Rahmenbedingungen

- **Zielversion:** Home Assistant 2026.12 (Referenzinstallation läuft auf 2026.12.2). In `hacs.json` und im Manifest eine passende Mindestversion angeben.
- **Universell installierbar:** Die Integration darf **nichts** über eine bestimmte Installation fest einbauen. Keine Geräte-IDs, keine Personennamen, keine Nabu-Casa-Adresse, keine Dashboard-Pfade, keine Entitäten. Alles, was heute fest im Skript steht, wird Einstellung (Optionsfluss) oder Aktionsfeld.
- **Installation:** über HACS als benutzerdefiniertes Repository (`hacs.json`, Struktur `custom_components/<domain>/`), alternativ manuell.
- **Sprache:** Oberfläche zweisprachig (`translations/de.json`, `translations/en.json`). Die deutschen Texte unten sind die heutigen und werden 1:1 übernommen.
- **Domain-Vorschlag:** `notification_hub`, Anzeigename „Benachrichtigungszentrale“ (en: „Notification Hub“). Vor dem Festlegen prüfen, dass es in HACS/Core keinen gleichnamigen Domain gibt.
- **Nur Bordmittel:** Keine Abhängigkeit von HACS-Karten oder card-mod. Die Karte ist heute schon eigenständig (Web Component ohne Lit, Shadow DOM).
- **Datenschutz:** Ins Repository kommen **keine** persönlichen Daten der Referenzinstallation (Adressen, Geräte-IDs, Namen, URLs). Das Repository kann öffentlich werden.

---

## 2. Heutiger Aufbau (zum Verständnis)

| Teil | Aufgabe |
|---|---|
| Skript `script.benachrichtigung` „Benachrichtigung senden (mit Verlauf)“ | Hauptlogik: Empfänger auflösen, Snapshot/Video, Push-Daten je Priorität, Verlaufseintrag, kritische Wiederholung bis Bestätigung |
| Skript `script.benachrichtigung_senden` „Benachrichtigung an ein Gerät senden (intern)“ | Sendet an genau einen Notify-Dienst. Wird per `script.turn_on` gestartet, damit ein fehlerhafter Empfänger die anderen nicht abbricht |
| Skript `script.benachrichtigung_bestaetigen` | Feuert `mobile_app_notification_action` mit `action: BESTAETIGT_<kennung>` (wie der Push-Knopf) |
| Skript `script.benachrichtigung_loeschen` | Feuert `benachrichtigung_verlauf_loeschen` mit `zeit` oder `alle` |
| Trigger-Template-Sensor `sensor.benachrichtigungsverlauf` (YAML) | Hält die Einträge im Attribut `eintraege` (max. 50, neueste zuerst); reagiert auf die Events `benachrichtigung_verlauf` (neu), `…_loeschen`, `…_video`, `…_status`; Recorder-Ausschluss |
| Dashboard-Ressource (inline) + `custom:benachrichtigungs-verlauf-card` | Anzeige, Löschen, Video-Player, Bestätigen-Knopf |
| `shell_command` + tägliche Automation (03:17) | Löscht Bilder/Clips älter als 30 Tage |
| Kamera-Einstellung „Stream vorladen“ | nötig für 5 s Vorlauf beim Video |

Die Integration ersetzt **alle** diese Teile.

---

## 3. Aktion `senden` (heute `script.benachrichtigung`)

### 3.1 Felder (Reihenfolge, Texte und Standardwerte genau so)

Die Aktion muss im Automations-Editor **vollständig grafisch** bearbeitbar sein, also in `services.yaml` mit Selektoren. Hintergrund: Ein früherer Umbau mit `script.turn_on` und `variables:` zwang den YAML-Editor, das war für den Nutzer ein Problem.

| # | Feld | Name (de) | Beschreibung (de) | Selektor / Standard |
|---|---|---|---|---|
| 1 | `titel` | Titel | Überschrift der Nachricht. | Text, **Pflicht**, Beispiel „Haustür“ |
| 2 | `nachricht` | Nachricht | Text der Nachricht. | Text mehrzeilig, **Pflicht**, Beispiel „Es hat geklingelt“ |
| 3 | `empfaenger` | Empfänger | Geräte mit der HA-App, die die Nachricht bekommen (beliebig viele). Leer = Standard-Empfänger. | Gerät, mehrfach, Filter `integration: mobile_app` |
| 4 | `kamera` | Kamera | Optional: Snapshot dieser Kamera speichern und an die Nachricht hängen. | Entität, Domain `camera` |
| 5 | `video` | Video statt Bild | Nur mit Kamera: zusätzlich einen 15-Sekunden-Clip aufnehmen (5 s vor dem Auslösen, 10 s danach). Im Verlauf steht sofort das Bild, nach etwa 15 s wird es durch das Video ersetzt. Die Push-Nachricht kommt sofort mit Bild. | Boolean, Standard aus |
| 6 | `prioritaet` | Priorität | Wie stark die Nachricht auf dem iPhone auffällt. Dringend und Kritisch müssen in den iOS-Mitteilungseinstellungen der HA-App erlaubt sein. | Auswahl als Liste, Standard `normal`, Optionen siehe 3.2 |
| 7 | `systemnachricht` | Systemnachricht | Nur an den System-Empfänger senden. Die Auswahl unter „Empfänger“ wird dann ignoriert. | Boolean, Standard aus |
| 8 | `abstand_minuten` | Kritisch: Wiederholen alle | Abstand zwischen den Wiederholungen. Nur bei Priorität „Kritisch“. | Zahl 1–30, Schritt 1, Einheit min, Box, Standard 2 |
| 9 | `max_wiederholungen` | Kritisch: Höchstzahl Wiederholungen | Danach wird aufgehört, auch ohne Bestätigung. Nur bei Priorität „Kritisch“. | Zahl 1–50, Box, Standard 10 |
| 10 | `im_verlauf` | Im Verlauf speichern | Nachricht in den Benachrichtigungsverlauf eintragen. Aus = nur Push, kein Eintrag. | Boolean, Standard an, **immer das letzte Feld** |

Abwärtskompatibilität: Das alte Feld `kritisch: true` wird als Priorität „kritisch“ verstanden, wenn `prioritaet` fehlt.

### 3.2 Prioritäten (Bezeichnungen und Push-Daten genau so)

| Wert | Anzeigetext in der Auswahl | `data` der iOS-Push |
|---|---|---|
| `leise` | Leise – kein Ton, Bildschirm bleibt aus, landet still in der Mitteilungszentrale | `push: {interruption-level: passive}` |
| `normal` | Normal – Ton und Banner; bei Lautlos nur Vibration, im Fokus stumm | nichts Zusätzliches |
| `dringend` | Dringend – wie Normal, kommt aber auch im Fokus/Nicht stören durch | `push: {interruption-level: time-sensitive}` |
| `kritisch` | Kritisch – klingelt auch bei Lautlos und Fokus, wird wiederholt bis „Bestätigen“ | `tag: <kennung>`, `push: {sound: {name: default, critical: 1, volume: 1.0}, interruption-level: critical}`, `actions: [{action: BESTAETIGT_<kennung>, title: Bestätigen}]` |

Immer in `data`: `url: <Tipp-Ziel>`, die Ansicht, die beim Tippen auf die Push öffnet. Das ist eine Einstellung, siehe Abschnitt 7; heute ist es die Verlaufsansicht im Dashboard. Mit Kamera kommt `image: <absolute externe URL des Snapshots>` dazu.

### 3.3 Empfänger auflösen

- Jede Geräte-ID wird in den Notify-Dienst `notify.mobile_app_<slugify(Gerätename)>` übersetzt (Gerätename = ursprünglicher Name des Geräts, nicht der vom Nutzer umbenannte). In Python besser über die mobile_app-Daten bzw. das Geräteregister ermitteln und mit `hass.services.has_service("notify", …)` prüfen.
- Statt Geräte-IDs sind auch Dienstnamen erlaubt (`mobile_app_xyz` oder `notify.mobile_app_xyz`).
- **Unbekannte Geräte oder Dienste werden übersprungen** (mit Warnung im Log), nie Abbruch.
- Doppelte Empfänger werden entfernt.
- Ist die Liste danach leer, oder ist `systemnachricht` an, gehen die Nachrichten an den **System-Empfänger** (Einstellung). Heute ist das fest ein bestimmtes iPhone. In der Integration muss man in den Optionen ein oder mehrere Geräte wählen können.
- **Ein Fehler beim Senden an einen Empfänger darf weder die anderen Empfänger noch die Wiederholungen abbrechen.** Heute ist das über das Hilfsskript gelöst; in der Integration jeden Versand einzeln absichern (eigene Tasks bzw. try/except, Fehler ins Log).

### 3.4 Kamera: Snapshot

- Dateiname: `JJJJMMTT_HHMMSS_<10 Zufallsziffern>.jpg`. Daraus entsteht die **Kennung** `meldung_JJJJMMTT_HHMMSS_<ziffern>`.
- Speichern mit `camera.snapshot`. Heute liegt die Datei unter `/config/www/snapshots/`, damit unter `/local/snapshots/…` und **ohne Anmeldung** öffentlich abrufbar. Siehe 8.2 zur Verbesserung.
- Die Push bekommt eine **absolute externe URL**. Heute ist die Nabu-Casa-Adresse fest eingetragen; in der Integration `homeassistant.helpers.network.get_url(hass, prefer_external=True, allow_cloud=True)` nutzen, notfalls eine Einstellung.
- Die Push wird **sofort** gesendet, nicht erst nach dem Video.

### 3.5 Kamera: Video

- Nur wenn `video` an **und** eine Kamera gesetzt ist.
- `camera.record` mit `duration: 10`, `lookback: 5`, Datei `JJJJMMTT_HHMMSS_<ziffern>.mp4` im Clip-Ordner (heute `/config/www/clips/` → `/local/clips/…`). Clip-Länge und Vorlauf als Einstellung anbieten, Standard 10 und 5.
- Wichtig, im Test herausgefunden: `camera.record` **blockiert so lange wie die Aufnahme**. Deshalb muss die Aufnahme parallel zum Senden laufen, sonst kommt die Push 15 s zu spät.
- Ablauf heute:
  1. Verlaufseintrag **sofort** mit Bild und leerem `video`.
  2. Aufnahme läuft parallel.
  3. Danach wird beim Eintrag mit demselben Bildpfad das Feld `video` nachgetragen.
  4. Die Karte tauscht das Bild gegen den Player, ohne den Rest neu aufzubauen.
- Für den Vorlauf muss bei der Kamera „Stream vorladen“ (`camera/update_prefs`, `preload_stream: true`) an sein. Ohne das wird ohne Vorlauf aufgenommen. Die Integration soll das **nicht** heimlich umstellen. Stattdessen soll sie einen Hinweis zeigen, etwa als Repair-Issue oder im Optionsfluss: „Für Vorlauf bei Kamera X ‚Stream vorladen‘ einschalten“.

### 3.6 Kritische Nachrichten (Wiederholen bis Bestätigung)

- Senden an alle Empfänger, dann bis `abstand_minuten` auf das Event `mobile_app_notification_action` mit `action == "BESTAETIGT_<kennung>"` warten.
- Ohne Bestätigung: erneut senden. Höchstens `max_wiederholungen` Durchläufe insgesamt.
- Bei Bestätigung:
  - an alle Empfänger `message: clear_notification` mit `data: {tag: <kennung>}` schicken (entfernt die Meldung auf allen Geräten),
  - im Verlauf `status: bestaetigt` und `status_zeit` setzen.
- **Nur ein Tippen auf die Push öffnet die Ansicht und bestätigt nicht.** Nur der Knopf „Bestätigen“ (oder der Knopf in der Karte) bestätigt.
- Mehrere kritische Meldungen laufen **parallel und unabhängig** (heute `mode: parallel`, max 10).
- Verlaufseintrag einer kritischen Meldung: `kennung`, `offen_bis` = Startzeit + `abstand_minuten × max_wiederholungen` (ISO). Daran erkennt die Karte, ob noch bestätigt werden kann.
- Heute bekannte Schwäche, in der Integration beheben: Ein Neustart von HA (oder heute das Speichern eines Skripts) bricht laufende Wiederholungen ab. **Offene kritische Meldungen speichern und nach dem Start fortsetzen** (Store + Wiederaufnahme beim Setup).

### 3.7 Rückgabe und Ereignisse

- Die Aktion soll `kennung` und `zeit` des Eintrags als Antwort liefern können (`supports_response: optional`).
- Ereignisse für eigene Automationen (neu, empfohlen): `notification_hub_bestaetigt` (kennung, titel, Quelle: App/Karte, Gerät falls bekannt) und `notification_hub_unbestaetigt` (alle Wiederholungen ohne Bestätigung abgelaufen).

---

## 4. Weitere Aktionen

| Aktion | Felder | Verhalten |
|---|---|---|
| `bestaetigen` | `kennung` (Text, Pflicht) | Wirkt genau wie der „Bestätigen“-Knopf in der Push. Heute feuert das Skript dafür das Event `mobile_app_notification_action` mit `action: BESTAETIGT_<kennung>` und `quelle: dashboard`; intern darf es direkter gehen. Darf von **allen** Benutzern aufgerufen werden. |
| `loeschen` | `zeit` (Text) **oder** `alle` (Boolean) | Löscht einen Eintrag (über `zeit`) oder alle. |

---

## 5. Verlauf (Datenmodell)

Ein Eintrag hat heute diese Felder. **Namen beibehalten**, damit die Karte unverändert funktioniert:

| Feld | Inhalt |
|---|---|
| `zeit` | ISO-Zeitstempel mit Zeitzone; dient auch als eindeutiger Schlüssel (Löschen, DOM-Abgleich) |
| `titel`, `text` | Titel und Nachricht |
| `bild` | Pfad/URL des Snapshots oder leer |
| `video` | Pfad/URL des Clips oder leer (wird nachgetragen) |
| `kamera` | Entitäts-ID oder leer |
| `kritisch` | bool (Altlast; `prioritaet` ist maßgeblich) |
| `system` | bool |
| `prioritaet` | `leise` / `normal` / `dringend` / `kritisch` |
| `kennung` | nur bei kritisch, sonst leer |
| `offen_bis` | nur bei kritisch, ISO-Zeit |
| `status`, `status_zeit` | `bestaetigt` + Zeit, sobald bestätigt |

- Neueste zuerst, **höchstens 50 Einträge** (Einstellung).
- Speichern in `homeassistant.helpers.storage.Store` statt in einem Sensor-Attribut. Heute braucht es einen Recorder-Ausschluss, und große Attribute stoßen an die 16-KB-Grenze.
- Dazu ein schlanker Sensor, zum Beispiel Anzahl Einträge, Zeit der letzten Meldung und Anzahl offener kritischer Meldungen, für Automationen und Abzeichen. Keine Einträge als Attribut.
- **Aufräumen:** Bilder und Clips älter als 30 Tage (Einstellung) täglich löschen. Heute macht das `find … -mtime +30 -delete` um 03:17. In der Integration per `async_track_time_change` und Dateioperationen im Executor. Verlaufseinträge bleiben dabei bestehen; die Karte zeigt Medien nur für `bild_tage` Tage.

---

## 6. Dashboard-Karte (optisch und funktional exakt wie heute)

**Vorlage ist `referenz/message-history-card.js`.** Element-Name `benachrichtigungs-verlauf-card`, Editor `benachrichtigungs-verlauf-card-editor`. Für die universelle Version darf ein neutraler Name gewählt werden. Dann muss aber der alte Name als Alias weiter funktionieren, weil bestehende Dashboards ihn nutzen.

### 6.1 Was zu ändern ist (nur die Datenquelle)

- Heute liest die Karte `hass.states[entity].attributes.eintraege` und ruft Skripte über `hass.callService('script', …)` auf.
- Neu:
  - Einträge über eine eigene WebSocket-Schnittstelle holen und Änderungen abonnieren (z. B. `notification_hub/list` und `notification_hub/subscribe`).
  - Löschen und Bestätigen über die Aktionen der Integration.
- Die Abgleich-Logik (`_teile()` und `_render()`) **unverändert lassen**. Sie baut nur geänderte Einträge neu und hält laufende Videos am Leben.
- Die Karte wird von der Integration selbst registriert (statischer Pfad + `frontend.add_extra_js_url`), damit niemand eine Ressource anlegen muss. Cache-Busting über die Versionsnummer in der URL.

### 6.2 Optik (aus der Vorlage, nicht verändern)

- `ha-card` mit `border-radius: 12px`, `padding: 16px`. Optionaler **Titel** oben (Schrift wie HA-Kartentitel: `--ha-card-header-font-size` 24px, Zeilenhöhe 32px), ausgeblendet wenn leer.
- **Tagesüberschriften** als `h3`: „Heute“, „Gestern“, sonst `TT.MM.JJJJ` (13px, fett, Großbuchstaben, sekundäre Textfarbe).
- **Eintrag:** links runder Icon-Kreis (32px), Mitte Titel (15px fett) + Abzeichen + Zeilenumbruch + Text (14px), rechts eine Spalte mit **Datum/Uhrzeit** im Format `13. Dez. 08:14` (Monatsnamen `Jan., Feb., März, Apr., Mai, Juni, Juli, Aug., Sep., Okt., Nov., Dez.`) und darunter der Mülleimer. Die rechte Spalte hat **10px Abstand zum Rand**, und das Bild/Video endet auf derselben Linie (Bild: `margin: 6px 10px 0 42px`).
- **Icons und Farben** (Reihenfolge der Prüfung):
  1. kritisch: `mdi:alert-octagon`, rot
  2. mit Bild: `mdi:cctv`, blau/Primärfarbe
  3. dringend: `mdi:alert-circle-outline`, orange
  4. System: `mdi:cog-outline`, grau
  5. leise: `mdi:bell-sleep-outline`, grau
  6. sonst: `mdi:bell-outline`, gelb
- **Abzeichen:** „Kritisch“ (rot), „Dringend“ (orange), „Leise“ (grau), „System“ (grau), „Bestätigt“ (grün), „Unbestätigt“ (grau).
- **Bild:** 16:9, `object-fit: cover`, Ecken 8px. Antippen öffnet das Bild in einem neuen Fenster. Bilder und Videos nur für Einträge jünger als `bild_tage` (30) Tage.

### 6.3 Funktionen (aus der Vorlage, nicht verändern)

- **Löschen einzelner Einträge:** Mülleimer; erster Tipp zeigt rot „Löschen?“, zweiter Tipp innerhalb von 4 s löscht. Der Eintrag wird sofort halbtransparent. **Kein „Alle löschen“-Knopf.**
- **Nur Administratoren** sehen und benutzen den Mülleimer (`hass.user.is_admin`); abschaltbar mit `nur_admin: false`. Hinweis an den Nutzer heute: Das ist eine reine Oberflächen-Sperre. In der Integration bitte zusätzlich **serverseitig** prüfen (Aktion `loeschen` nur für Admins, `call.context.user_id` → `hass.auth.async_get_user` → `is_admin`).
- **Video-Player** (eigene Steuerung, keine iOS-Systemsteuerung):
  - Vorher Snapshot als eigenes `img` über dem Video plus runder Play-Knopf (52px, `rgba(0,0,0,0.5)`). Der Snapshot verschwindet erst bei `playing` oder `seeked` (kein schwarzer Blitz).
  - Tippen = Abspielen/Pause. Video `muted`, `playsinline`, `preload="none"`, `disablepictureinpicture`, `disableremoteplayback`, **ohne** `controls`.
  - Dezenter Fortschrittsbalken unten: Spur `rgba(255,255,255,0.18)`, Füllung `rgba(255,255,255,0.6)`, 3px, beim Schieben 6px. Sichtbar nur während Wiedergabe/Schieben.
  - **Waagerecht wischen = Position verschieben** (absolute Position unter dem Finger, Schwelle 8px, `touch-action: pan-y`, damit senkrechtes Scrollen bleibt). War das Video vorher an, läuft es nach dem Loslassen weiter.
- **Bestätigen-Knopf** bei kritischen Einträgen:
  - offen (`offen_bis` in der Zukunft, kein Status): roter Knopf „✓ Bestätigen“ unter dem Text; nach Tipp „Wird bestätigt …“ und deaktiviert, bei Fehler zurück.
  - bestätigt: Abzeichen „Bestätigt“.
  - abgelaufen ohne Bestätigung: Abzeichen „Unbestätigt“.
  - Für **alle** Benutzer sichtbar.
  - Die Karte gleicht sich jede Minute neu ab, damit abgelaufene Knöpfe verschwinden.
- **Nur betroffene Einträge neu bauen:** neue Einträge oben einfügen, geänderte (Video nachgetragen, Status) einzeln ersetzen, gelöschte entfernen. Alle anderen DOM-Knoten bleiben, damit ein laufendes Video nicht stoppt.
- **Leer:** „Noch keine Benachrichtigungen.“
- **Breite:** `getGridOptions()` liefert `{columns: 'full', rows: 'auto'}`.
- Alle Texte aus den Daten werden HTML-escaped (`bvEsc`).

### 6.4 Kartenkonfiguration und grafischer Editor

| Option | Standard | Editor-Bezeichnung (de) |
|---|---|---|
| `titel` | leer | Titel |
| `bild_tage` | 30 | Bilder und Videos anzeigen für (Tage, 1–365) |
| `nur_admin` | true | Löschen nur für Administratoren |

`getStubConfig()` liefert `{titel: 'Benachrichtigungen'}`. Der Editor nutzt `ha-form` mit den Selektoren aus der Vorlage. Heutige interne Optionen `entity`, `script`, `script_bestaetigen` entfallen bzw. werden durch die Integration ersetzt.

---

## 7. Einstellungen der Integration (Config Flow + Options Flow)

Die Einrichtung erfolgt komplett über die Oberfläche, eine Instanz pro Installation:

- **Standard-Empfänger** (Geräte, mobile_app), wenn `empfaenger` leer ist.
- **System-Empfänger** (Geräte) für `systemnachricht` und als letzte Rückfallebene.
- **Tipp-Ziel** der Push (Dashboard-Pfad, z. B. `/dashboard-xyz/messages`). Leer = kein `url`.
- **Externe Basis-URL** für Push-Bilder: Standard automatisch (`get_url`), überschreibbar.
- **Max. Einträge** (50), **Medien aufbewahren** (30 Tage), **Clip-Länge** (10 s), **Vorlauf** (5 s).

---

## 8. Verbesserungen gegenüber heute (Optik und Bedienung bleiben gleich)

1. **Wiederaufnahme kritischer Meldungen nach Neustart** (siehe 3.6).
2. **Medien nicht mehr öffentlich:** Heute ist alles unter `/local/` ohne Anmeldung abrufbar. Stattdessen eigene `HomeAssistantView` mit Anmeldung; für die Push (iOS lädt ohne Sitzung) und für `img`/`video` in der Karte **signierte Pfade** (`async_sign_path`, Ablauf z. B. 24 h für Push, Karte holt frische Signaturen). Dateien unter `/config/<domain>/media/` statt `www`.
3. **Video fertig erkennen** statt fester Wartezeit.
4. **Empfänger vor dem Senden prüfen** (`has_service`) statt Hilfsskript.
5. **Kein YAML** für Nutzer: kein Template-Sensor, kein `shell_command`, kein Recorder-Ausschluss, keine Dashboard-Ressource.
6. **Serverseitige Admin-Prüfung** beim Löschen.

---

## 9. Umstellung einer bestehenden Installation (Referenzinstallation)

Wird erst gemacht, wenn die Integration getestet ist. Die alte Lösung bleibt bis dahin **unverändert aktiv**. Bei der Referenzinstallation hängen echte Rauch-, Wasser- und Einbruchsalarme daran.

1. **Import-Funktion** (einmalige Aktion oder Schritt im Config Flow): Einträge aus `sensor.benachrichtigungsverlauf` (Attribut `eintraege`) übernehmen. Pfade `/local/snapshots/…` und `/local/clips/…` weiter anzeigen können, oder die Dateien in den neuen Medienordner verschieben.
2. **Übergang:** `script.benachrichtigung` kann als dünne Hülle stehen bleiben, die nur noch die neue Aktion aufruft (gleiche Felder). Dann müssen die Automationen nicht sofort angepasst werden.
3. **Automationen**, die heute `script.benachrichtigung` aufrufen und später direkt auf die neue Aktion umgestellt werden: Wassermelder, Rauchmelder, Klingel, Person/Fahrzeug in der Auffahrt, die vier Alarmo-Automationen (ausgelöst, scharf, deaktiviert, Scharfschaltung fehlgeschlagen), Neustart-Push, Staubsauger EG/OG, XSENSE-Heartbeat, Annäherungs- und Arbeitsplatz-Automationen. Die genaue Liste liefert in der Referenzinstallation eine Suche nach `script.benachrichtigung`.
4. **Danach entfernen:** die vier Skripte, den Template-Sensor (YAML) samt Recorder-Ausschluss, den `shell_command`, die Aufräum-Automation und die Inline-Dashboard-Ressource. Auf dem Dashboard den Kartentyp tauschen, falls er umbenannt wurde.

---

## 10. Technische Hinweise

- **Struktur:** `custom_components/<domain>/` mit `__init__.py`, `manifest.json` (`config_flow: true`, `iot_class: local_push`, `dependencies: [mobile_app, camera, frontend, http, websocket_api]` soweit nötig), `config_flow.py`, `services.yaml`, `strings.json` + `translations/`, `const.py`, `store.py`, `sender.py` (Versand/Wiederholung), `media.py`, `websocket.py`, `sensor.py`, `frontend/notification-hub-card.js`.
- **Repository-Root:** `hacs.json`, `README.md` (de/en, mit Screenshots), `LICENSE`, GitHub-Workflows für `hassfest` und die HACS-Validierung.
- **Tests:** `pytest-homeassistant-custom-component` mit Fokus auf:
  - Empfänger-Auflösung inkl. unbekannter Geräte,
  - Push-Daten je Priorität,
  - kritische Wiederholung: Bestätigung per Event, Abbruch nach Höchstzahl, Wiederaufnahme nach Neustart,
  - Verlauf: neu, Video nachtragen, Status, Löschen, Begrenzung,
  - Admin-Prüfung,
  - Aufräumen.
- **Karte testen:** headless Chromium mit Playwright und einem Stub-`hass`. So wurde die heutige Karte geprüft: Rendering, HTML-Escaping, Zwei-Tipp-Löschen, Abgleich nur betroffener Einträge, Tippen/Wischen beim Video, Bestätigen-Knopf in allen drei Zuständen.
- **iOS-Besonderheiten:**
  - Bilder in Pushes sind in der Companion-App teils fehlerhaft (bekannter App-Fehler #5838). Kein Grund, das Bild wegzulassen.
  - „Dringend“ und „Kritisch“ müssen in den iOS-Einstellungen der HA-App erlaubt sein; im README erwähnen.

---

## 11. Arbeitsweise

- In **Phasen** arbeiten. Nach jeder Phase committen, pushen und im Repository eine kurze Notiz `STAND.md` aktualisieren (erledigt / offen / nächster Schritt), damit eine neue Sitzung nahtlos weitermachen kann.
  1. Grundgerüst, Config/Options Flow, Aktion `senden` (ohne Kamera, ohne kritisch), Verlauf im Store, WebSocket, Karte registriert und an neue Datenquelle angebunden, Tests.
  2. Kritische Meldungen inkl. Bestätigen (App + Karte), Wiederaufnahme nach Neustart, Ereignisse, Tests.
  3. Kamera: Snapshot, Video mit Nachtragen, geschützte Medien mit signierten Pfaden, Aufräumen, Repair-Hinweis „Stream vorladen“.
  4. Import/Umstellung, README, HACS-Validierung, Release `v1.0.0`.
- Jede Phase muss für sich installierbar sein und darf die bestehende Lösung nicht stören (andere Domain, andere Event-Namen, anderer Kartenname während der Testphase).
- Nichts in die Referenzinstallation schreiben, ohne den Nutzer zu fragen. Echte kritische Test-Pushes klingeln laut, also vorher ankündigen.
