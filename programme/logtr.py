"""Uebersetzt Log-Zeilen (Quelle: Deutsch) in die eingestellte Oberflaechensprache. Unbekannte Zeilen bleiben unveraendert."""
__version__ = "6.0.0"      # Programmversion, bei JEDER Änderung erhöhen (siehe Aenderungen.txt)
import re
import i18n

# (deutscher Textteil, (en, fr, ja)) - laengere Teile zuerst ersetzt; Zahlen/Namen bleiben unveraendert
T = [
    # Studio
    ("Prüfung neu begonnen - alle Prüfzähler zurückgesetzt, Dateien werden neu eingelesen.", ("Check restarted - all check counters reset, files are being re-read.", "Vérification relancée - compteurs remis à zéro, fichiers relus.", "チェックをやり直し - カウンターをリセットし、ファイルを再読込します。")),
    ("Live-Sync holt/prüft gerade Dateien - Produktion wartet, bis alles übertragen ist.", ("Live sync is fetching/checking files - production waits until everything is transferred.", "La synchro en direct récupère/vérifie des fichiers - la production attend la fin du transfert.", "ライブ同期がファイルを取得/確認中 - 転送完了まで作成を待ちます。")),
    ("Szene(n) zur Produktion eingereiht.", ("scene(s) queued for production.", "scène(s) mise(s) en file de production.", "件のシーンを作成キューに追加しました。")),
    ("fehlgeschlagene Szene(n) werden erneut versucht ...", ("failed scene(s) are being retried ...", "scène(s) échouée(s) relancée(s) ...", "件の失敗シーンを再試行します ...")),
    ("Untertitel-Datei(en) neu", ("subtitle file(s)", "fichier(s) de sous-titres", "個の字幕ファイル")),
    ("schreibe ", ("rewriting ", "réécriture de ", "書き直し: ")),
    ("(Spielername:", ("(player name:", "(nom du joueur :", "(プレイヤー名:")),
    ("Clips mit Endung 04 gefunden", ("clips ending in 04 found", "clips se terminant par 04 trouvés", "件の末尾04のクリップが見つかりました")),
    ("Untertitel .ass neu geschrieben", ("subtitles .ass rewritten", "sous-titres .ass réécrits", "字幕 .ass を書き直しました")),
    ("Untertitel .srt neu geschrieben", ("subtitles .srt rewritten", "sous-titres .srt réécrits", "字幕 .srt を書き直しました")),
    ("Untertitel nicht geschrieben", ("subtitles not written", "sous-titres non écrits", "字幕は書き込まれませんでした")),
    ("Untertitel nicht geschrieben", ("subtitles not written", "sous-titres non écrits", "字幕は書き込まれませんでした")),
    ("Haken bei", ("Checkmark reset for", "Coche retirée pour", "チェックをリセット:")),
    ("zurückgesetzt", ("", "", "")),
    ("Kopiere aufs Handy:", ("Copying to phone:", "Copie vers le téléphone :", "スマホへコピー中:")),
    ("Ein Bot-Prozess lief noch", ("A bot process was still running", "Un processus du bot tournait encore", "ボットのプロセスがまだ動いていました")),
    ("nicht von diesem Studio gestartet", ("not started by this Studio", "non lancé par ce Studio", "このStudioからは起動されていません")),
    ("beendet.", ("stopped.", "arrêté.", "終了しました。")),
    ("Sync wird jetzt erzwungen ...", ("Forcing sync now ...", "Synchro forcée maintenant ...", "同期を強制実行します ...")),
    ("Sync-Signal nicht geschrieben:", ("Sync signal not written:", "Signal de synchro non écrit :", "同期シグナルを書き込めませんでした:")),
    ("Bot-Zielliste:", ("Bot target list:", "Liste cible du bot :", "ボットの対象リスト:")),
    ("Charaktere (gelbe Szenen)", ("characters (yellow scenes)", "personnages (scènes jaunes)", "キャラクター（黄色のシーン）")),
    ("Zielliste nicht geschrieben:", ("Target list not written:", "Liste cible non écrite :", "対象リストを書き込めませんでした:")),
    ("Konfiguration konnte nicht gespeichert werden:", ("Settings could not be saved:", "Impossible d'enregistrer la configuration :", "設定を保存できませんでした:")),
    ("Produziere ", ("Producing ", "Production de ", "作成中: ")),
    ("Skript fehlt - nur aus Clips und Bildern", ("script missing - clips and pictures only", "script manquant - clips et images seulement", "スクリプトなし - クリップと画像のみ")),
    ("nicht erzeugt:", ("not created:", "non créé :", "作成されませんでした:")),
    ("Datei nicht mehr im Ausgabeordner (schon verschoben?)", ("file no longer in the output folder (already moved?)", "fichier absent du dossier de sortie (déjà déplacé ?)", "出力フォルダにファイルがありません（移動済み？）")),
    ("verschieben", ("move", "déplacer", "移動")), ("kopieren", ("copy", "copier", "コピー")),
    ("Nur noch ", ("Only ", "Il ne reste que ", "残り ")), ("GB frei auf dem Export-Laufwerk - Produktion pausiert, bitte Platz schaffen.", ("GB free on the export drive - production paused, please free up space.", "Go libres sur le lecteur d'export - production en pause, libérez de l'espace.", "GBのみ空き（エクスポート先）- 作成を一時停止、空き容量を確保してください。")),
    # Sync
    ("Handy-Ordner lesbar. Lokal:", ("Phone folder readable. Local:", "Dossier du téléphone lisible. Local :", "スマホのフォルダを読み取れました。ローカル:")),
    ("Lokal vorhanden:", ("Present locally:", "Présents en local :", "ローカルにある:")),
    ("Sync erzwungen - pruefe Handy sofort (ohne Wartezeit)", ("Sync forced - checking phone immediately (no wait)", "Synchro forcée - vérification immédiate du téléphone", "同期を強制 - 待たずにスマホを確認します")),
    ("Handy lieferte keine Dateiliste (gesperrt/getrennt?) - versuche es spaeter erneut", ("Phone returned no file list (locked/disconnected?) - will retry later", "Le téléphone n'a pas renvoyé de liste (verrouillé/déconnecté ?) - nouvel essai plus tard", "スマホからファイル一覧が返りません（ロック/切断？）- 後で再試行します")),
    ("Erzwungener Sync: alles vollstaendig und gleich gross", ("Forced sync: everything complete and same size", "Synchro forcée : tout est complet et de même taille", "強制同期: すべて完全で同じサイズです")),
    ("Pruefung:", ("Check:", "Vérification :", "チェック:")),
    ("Dateien auf dem Handy", ("files on the phone", "fichiers sur le téléphone", "個のファイル（スマホ上）")),
    ("mit anderer Groesse", ("with different size", "de taille différente", "サイズ違い")),
    ("Groessenvergleich:", ("Size comparison:", "Comparaison des tailles :", "サイズ比較:")),
    ("abweichend:", ("differs:", "diffère :", "相違:")),
    ("Uebertragung unvollstaendig (Versuch", ("transfer incomplete (attempt", "transfert incomplet (essai", "転送が不完全（試行")),
    ("5x fehlgeschlagen - wird vorerst uebergangen", ("failed 5 times - skipped for now", "échec 5 fois - ignoré pour l'instant", "5回失敗 - 一旦スキップします")),
    ("Dateien geholt und auf Groesse geprueft", ("files fetched and size-checked", "fichiers récupérés et vérifiés", "個のファイルを取得しサイズ確認済み")),
    ("davon ersetzt", ("of them replaced", "dont remplacés", "うち置換")),
    ("Umwandlung nach 60 Minuten abgebrochen (haengt?) - die Dateien werden trotzdem einsortiert", ("Conversion aborted after 60 minutes (stuck?) - files are filed anyway", "Conversion interrompue après 60 minutes (bloquée ?) - fichiers rangés quand même", "60分で変換を中止（停止？）- ファイルは振り分けます")),
    ("Groesse nach dem Einsortieren falsch - wird erneut geholt", ("size wrong after filing - will be fetched again", "taille incorrecte après rangement - nouvelle récupération", "振り分け後のサイズが不正 - 再取得します")),
    ("Fertig, Dateien nach 'resource' einsortiert.", ("Done, files filed into 'resource'.", "Terminé, fichiers rangés dans 'resource'.", "完了。ファイルを 'resource' に振り分けました。")),
    ("adb hat nicht geantwortet", ("adb did not respond", "adb n'a pas répondu", "adb が応答しません")),
    ("starte adb neu", ("restarting adb", "redémarrage d'adb", "adb を再起動します")),
    ("Warnung:", ("Warning:", "Avertissement :", "警告:")),
    ("nur ", ("only ", "seulement ", "")), (" Dateien gelistet", (" files listed", " fichiers listés", " 個のみ一覧取得")),
    # Bot
    ("Stopp-Datei gefunden - Bot beendet sich.", ("Stop file found - bot is exiting.", "Fichier d'arrêt trouvé - le bot se termine.", "停止ファイルを検出 - ボットを終了します。")),
    ("Handy verbunden, Bildschirm", ("Phone connected, screen", "Téléphone connecté, écran", "スマホ接続済み、画面")),
    ("Skalierung", ("scale", "échelle", "拡大率")),
    ("Szene laeuft - schaue", ("scene running - watching", "scène en cours - observation", "シーン再生中 - 視聴")),
    ("s zu, dann SKIP", ("s, then SKIP", "s, puis SKIP", "秒後にSKIP")),
    ("gedrueckt", ("pressed", "appuyé", "押しました")),
    ("blind gedrueckt", ("pressed blindly", "appuyé à l'aveugle", "ブラインドで押しました")),
    ("SKIP wirkt nicht - breche diese Szene ab", ("SKIP has no effect - aborting this scene", "SKIP sans effet - scène abandonnée", "SKIPが効きません - このシーンを中止します")),
    ("nicht vorhanden (Score", ("not present (score", "absent (score", "なし（スコア")),
    ("fehlgeschlagen - versuche zurueck zur Episoden-Ansicht", ("failed - trying to go back to the episode view", "échec - retour à la vue des épisodes", "失敗 - エピソード画面へ戻ります")),
    ("Abbruch: Bildschirm nicht erkannt. Siehe Ordner debug.", ("Aborted: screen not recognized. See the debug folder.", "Abandon : écran non reconnu. Voir le dossier debug.", "中止: 画面を認識できません。debugフォルダを参照してください。")),
    ("Charaktere hintereinander mit Fehlern - Abbruch.", ("characters in a row with errors - aborting.", "personnages d'affilée avec erreurs - abandon.", "キャラクター連続でエラー - 中止します。")),
    ("Wieder beim ersten Charakter -", ("Back at the first character -", "De retour au premier personnage -", "最初のキャラクターに戻りました -")),
    ("Pfeil bewegt nichts mehr - Ende der Liste,", ("Arrow no longer moves anything - end of list,", "La flèche ne bouge plus - fin de la liste,", "矢印が動きません - リストの終わり、")),
    ("Bereits besuchte Charaktere wiedererkannt -", ("Already visited characters recognized -", "Personnages déjà visités reconnus -", "訪問済みキャラクターを再認識 -")),
    ("Zielliste leer - es fehlt nichts, was der Bot holen koennte. Ende.", ("Target list empty - nothing the bot could fetch is missing. Done.", "Liste cible vide - rien à récupérer pour le bot. Fin.", "対象リストが空 - ボットが取得できるものはありません。終了。")),
    ("Zielliste:", ("Target list:", "Liste cible :", "対象リスト:")),
    ("Charaktere (Name wird per Texterkennung gelesen)", ("characters (name read via text recognition)", "personnages (nom lu par reconnaissance de texte)", "キャラクター（名前はOCRで読み取り）")),
    ("Texterkennung nicht verfuegbar", ("Text recognition not available", "Reconnaissance de texte indisponible", "文字認識は利用できません")),
    ("besuche alle Charaktere", ("visiting all characters", "visite de tous les personnages", "全キャラクターを訪問します")),
    ("adb nicht gefunden - lade Google platform-tools (einmalig) ...", ("adb not found - downloading Google platform-tools (one time) ...", "adb introuvable - téléchargement des platform-tools Google (une fois) ...", "adb が見つかりません - Google platform-tools をダウンロード中（初回のみ）...")),
    ("FERTIG. Jetzt den Ordner 'resource' vom Handy neu auf den PC kopieren.", ("DONE. Now copy the 'resource' folder from the phone to the PC again.", "TERMINÉ. Copiez à nouveau le dossier 'resource' du téléphone vers le PC.", "完了。'resource' フォルダをスマホからPCへ再度コピーしてください。")),
    # Produktion/Import
    ("Szene besteht nur aus Standbildern", ("scene consists only of stills", "la scène ne contient que des images fixes", "このシーンは静止画のみです")),
    ("Standbild-Video", ("still-image video", "vidéo d'images fixes", "静止画ビデオ")),
    ("uebersprungen, es fehlt noch:", ("skipped, still missing:", "ignorée, il manque encore :", "スキップ、不足:")),
    ("uebersprungen, Standbild fehlt:", ("skipped, still image missing:", "ignorée, image fixe manquante :", "スキップ、静止画なし:")),
    ("uebersprungen", ("skipped", "ignoré", "スキップ")),
    ("Schnittqualitaet (Posenabweichung je Uebergang, ~1-3 sauber):", ("Cut quality (pose deviation per transition, ~1-3 clean):", "Qualité de montage (écart de pose par transition, ~1-3 propre) :", "カット品質（遷移ごとのポーズずれ、約1〜3が良好）:")),
    ("Startphasen", ("start phases", "phases de départ", "開始フェーズ")), ("Climax-Phase", ("climax phase", "phase climax", "クライマックスフェーズ")),
    ("Dauer ", ("Duration ", "Durée ", "長さ ")),
    ("erzeugt", ("created", "créé(s)", "作成")), ("schon vorhanden", ("already present", "déjà présent(s)", "既存")),
    ("unvollstaendig uebersprungen", ("incomplete skipped", "incomplet(s) ignoré(s)", "不完全のためスキップ")),
    ("Fertig:", ("Done:", "Terminé :", "完了:")), ("fertig:", ("done:", "terminé :", "完了:")), ("fertig", ("done", "terminé", "完了")),
    ("Quelle:", ("Source:", "Source :", "ソース:")), ("Dateien in der Quelle:", ("files in the source:", "fichiers dans la source :", "個のファイル（ソース内）:")),
    ("schon vorhanden,", ("already present,", "déjà présents,", "既存、")),
    ("(bleiben unveraendert)", ("(stay unchanged)", "(restent inchangés)", "（変更なし）")),
    ("uebersprungen (leer/unlesbar)", ("skipped (empty/unreadable)", "ignorés (vides/illisibles)", "スキップ（空/読取不可）")),
    ("anders gross:", ("different size:", "taille différente :", "サイズ違い:")), ("lokale Datei bleibt", ("local file stays", "le fichier local est conservé", "ローカルのファイルはそのまま")),
    ("Nichts zu ergaenzen.", ("Nothing to add.", "Rien à ajouter.", "追加するものはありません。")),
    ("Kopie unvollstaendig", ("copy incomplete", "copie incomplète", "コピー不完全")), ("nicht lesbar", ("not readable", "illisible", "読み取れません")),
    ("Dateien kopiert, konvertiere nach Export ...", ("files copied, converting to Export ...", "fichiers copiés, conversion vers Export ...", "個のファイルをコピー、Exportへ変換中 ...")),
    ("nach 'resource' ergaenzt und nach Export konvertiert", ("added to 'resource' and converted to Export", "ajoutés à 'resource' et convertis vers Export", "'resource' に追加しExportへ変換しました")),
    ("Dateien gefunden", ("files found", "fichiers trouvés", "個のファイルが見つかりました")),
    ("Dateien", ("files", "fichiers", "個のファイル")),
    # Tags
    ("[Untertitel]", ("[Subtitles]", "[Sous-titres]", "[字幕]")), ("[untertitel]", ("[subtitles]", "[sous-titres]", "[字幕]")),
    ("[Bibliothek]", ("[Library]", "[Bibliothèque]", "[ライブラリ]")), ("[Produktion]", ("[Production]", "[Production]", "[作成]")),
    ("Fehler", ("error", "erreur", "エラー")),
]
_I = {"en": 0, "fr": 1, "ja": 2}
T.sort(key=lambda x: -len(x[0]))


def tr(line):
    lang = i18n.lang()
    if lang == "de" or lang not in _I:
        return line
    k = _I[lang]
    for de, vals in T:
        if de in line:
            line = line.replace(de, vals[k])
    # Zaehlwort "neu" nur als ganzes Wort
    line = re.sub(r"\bneu\b", {"en": "new", "fr": "nouveau", "ja": "新規"}[lang], line)
    line = re.sub(r"\blokal\b", {"en": "local", "fr": "local", "ja": "ローカル"}[lang], line)
    line = re.sub(r"\bnach\b", {"en": "after", "fr": "après", "ja": "後"}[lang], line)
    return re.sub(r"\s+\)", ")", line)
