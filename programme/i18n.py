"""Oberflaechen-Sprachen fuer LegeClo Studio (de, en, fr, ja). Deutsch ist die Quellsprache der Texte im Code."""
__version__ = "6.3.13"      # Programmversion, bei JEDER Änderung erhöhen (siehe Aenderungen.txt)
LANGS = [("de", "Deutsch"), ("en", "English"), ("fr", "Français"), ("ja", "日本語")]
_lang = "de"

# Deutsch -> (en, fr, ja)
D = {
    "Pause": ("Pause", "Pause", "一時停止"),
    "Weiter": ("Resume", "Reprendre", "再開"),
    "pausiert - 'Weiter' drücken": ("paused - press 'Resume'", "en pause - appuyez sur 'Reprendre'", "一時停止中 - 「再開」を押す"),
    "Hält den Bot an (nach der laufenden Aktion). 'Weiter' macht genau dort weiter, wo er stand - Wartezeiten laufen in der Pause nicht ab.": ("Pauses the bot (after the current action). 'Resume' continues exactly where it stopped - waiting times do not run down during the pause.", "Met le bot en pause (après l'action en cours). 'Reprendre' continue exactement là où il s'est arrêté - les temps d'attente ne s'écoulent pas pendant la pause.", "ボットを一時停止します（現在の動作の後）。「再開」で止まった所から続行します。待ち時間は一時停止中は進みません。"),
    # --- Charakter-Story (Von Anfang an), Story-Tab, Render-Optionen (neu) ---
    "Charakter-Story": ("Character Story", "Histoire des personnages", "キャラクターストーリー"),
    "Story": ("Story", "Histoire", "ストーリー"),
    "Suchen (Charakter, Szene) …": ("Search (character, scene) …", "Rechercher (personnage, scène) …", "検索（キャラクター、シーン）…"),
    "Suchen (z. B. main1) …": ("Search (e.g. main1) …", "Rechercher (p. ex. main1) …", "検索（例: main1）…"),
    "Alle Teile": ("All parts", "Toutes les parties", "すべての部分"),
    "Episode (_01)": ("Episode (_01)", "Épisode (_01)", "エピソード（_01）"),
    "Szene 1 (_02)": ("Scene 1 (_02)", "Scène 1 (_02)", "シーン1（_02）"),
    "Szene 2 (_03)": ("Scene 2 (_03)", "Scène 2 (_03)", "シーン2（_03）"),
    "Szene 1": ("Scene 1", "Scène 1", "シーン1"),
    "Szene 2": ("Scene 2", "Scène 2", "シーン2"),
    "Episode": ("Episode", "Épisode", "エピソード"),
    "Episoden ausblenden": ("Hide episodes", "Masquer les épisodes", "エピソードを隠す"),
    "Effektton": ("Sound effect", "Effet sonore", "効果音"),
    "Dateien": ("files", "fichiers", "ファイル"),
    "vorhanden": ("present", "présents", "あり"),
    "werden geholt": ("will be fetched", "seront récupérés", "取得されます"),
    "fehlen": ("missing", "manquants", "不足"),
    "Noch nicht gerendert": ("Not rendered yet", "Pas encore rendues", "未レンダリング"),
    "Bereit zum Rendern": ("Ready to render", "Prêtes à rendre", "レンダリング可能"),
    "Fertig gerendert": ("Rendered", "Rendues", "レンダリング済み"),
    "Charakter": ("Character", "Personnage", "キャラクター"),
    "Szene": ("Scene", "Scène", "シーン"),
    "Teil": ("Part", "Partie", "部分"),
    "Datei": ("File", "Fichier", "ファイル"),
    "Dauer": ("Duration", "Durée", "長さ"),
    "Szene wählen": ("Select a scene", "Choisir une scène", "シーンを選択"),
    "Vorschau": ("Preview", "Aperçu", "プレビュー"),
    "Vorschau fehlt": ("Preview missing", "Aperçu manquant", "プレビューなし"),
    "Rendern": ("Render", "Rendre", "レンダリング"),
    "▶  Ansehen": ("▶  Watch", "▶  Regarder", "▶  再生"),
    "Alle bereiten rendern": ("Render all ready", "Rendre toutes les prêtes", "準備完了をすべてレンダリング"),
    "Ordner öffnen": ("Open folder", "Ouvrir le dossier", "フォルダーを開く"),
    "Bilder/s:": ("Frames/s:", "Images/s :", "フレーム/秒:"),
    "Qualität:": ("Quality:", "Qualité :", "品質:"),
    "Vorhandene überspringen": ("Skip existing", "Ignorer l'existant", "既存をスキップ"),
    "Episode vor die Szene setzen (ein Video)": ("Put the episode before the scene (one video)", "Mettre l'épisode avant la scène (une vidéo)", "エピソードをシーンの前に付ける（1本の動画）"),
    "Textzeilen": ("text lines", "lignes de texte", "テキスト行"),
    "Szenen gewählt": ("scenes selected", "scènes sélectionnées", "シーンを選択中"),
    "Fehlt:": ("Missing:", "Manquant :", "不足:"),
    "Nichts gewählt.": ("Nothing selected.", "Rien de sélectionné.", "何も選択されていません。"),
    "Alles schon vorhanden.": ("Everything already exists.", "Tout existe déjà.", "すべて作成済みです。"),
    "Läuft ... (Fortschritt im Protokoll)": ("Running ... (progress in the log)", "En cours ... (progression dans le journal)", "実行中 …（進捗はログに表示）"),
    "Prüfe Skripte ...": ("Checking scripts ...", "Vérification des scripts ...", "スクリプトを確認中 …"),
    "Keine Skripte gefunden - zuerst unter Einstellungen die Spieldaten umwandeln (Text/adv/scenario).": ("No scripts found - convert the game data in Settings first (Text/adv/scenario).", "Aucun script trouvé - convertissez d'abord les données du jeu dans les paramètres (Text/adv/scenario).", "スクリプトが見つかりません。先に設定でゲームデータを変換してください（Text/adv/scenario）。"),
    "fertig": ("done", "terminé", "完了"),
    "bereit": ("ready", "prêt", "準備完了"),
    "unvollständig": ("incomplete", "incomplet", "不完全"),
    "nicht lesbar": ("unreadable", "illisible", "読み取り不可"),
    "Merker zurücksetzen": ("Reset marks", "Réinitialiser les marques", "マークをリセット"),
    "Alle Merker zurücksetzen": ("Reset all marks", "Réinitialiser toutes les marques", "すべてのマークをリセット"),
    "Fertig umschalten": ("Toggle done", "Basculer « terminé »", "完了を切り替え"),
    "Neu produzieren": ("Produce again", "Reproduire", "再作成"),
    "Produzieren": ("Produce", "Produire", "作成"),
    "Exportieren ...": ("Export ...", "Exporter ...", "エクスポート ..."),
    "Hinweis": ("Note", "Remarque", "お知らせ"),
    "Von Anfang an nicht möglich:": ("Not possible from the start:", "Impossible depuis le début :", "最初からは作成できません:"),
    "Keine Szene gewählt - Merker für ALLE löschen, auch von Hand gesetzte?": ("No scene selected - delete marks for ALL, including manual ones?", "Aucune scène sélectionnée - supprimer les marques de TOUTES, y compris manuelles ?", "シーン未選択 - 手動分も含め全てのマークを削除しますか？"),
    "löscht den Merker \"fertig/exportiert\" (auch von Hand gesetzte): für die gewählten Szenen, ohne Auswahl für alle. Danach gelten sie als offen, sofern kein Video im Ausgabeordner liegt. Dateien werden nicht gelöscht.": ("Deletes the \"done/exported\" mark (including manual ones): for the selected scenes, for all if none selected. They count as open afterwards unless a video is in the output folder. No files are deleted.", "Supprime la marque « terminé/exporté » (y compris manuelle) : pour les scènes sélectionnées, pour toutes sans sélection. Elles sont ensuite ouvertes sauf si une vidéo est dans le dossier de sortie. Aucun fichier n'est supprimé.", "「完了/エクスポート済み」マークを削除します（手動分も含む）。選択したシーン、未選択なら全て。出力フォルダーに動画がなければ未完了になります。ファイルは削除されません。"),
    "setzt die Prüfzähler der unvollständigen Szenen (z. B. fehlendes Skript) zurück und liest alle Dateien neu ein": ("Resets the check counters of incomplete scenes (e.g. missing script) and re-reads all files", "Réinitialise les compteurs de vérification des scènes incomplètes (p. ex. script manquant) et relit tous les fichiers", "不完全なシーンのチェック回数（例: スクリプト不足）をリセットし、全ファイルを再読み込みします"),
    "Prüfung neu beginnen": ("Restart check", "Relancer la vérification", "チェックをやり直す"),
    # Einstellungen
    "H-Szenen: Umfang": ("H scenes: scope", "Scènes H : étendue", "Hシーン: 範囲"),
    "Nur Reward-Szene (Clips wie bisher)": ("Reward scene only (clips as before)", "Scène de récompense seulement (clips comme avant)", "報酬シーンのみ（従来どおりのクリップ）"),
    "Von Anfang an (Szene komplett aus den Spieldaten)": ("From the start (scene fully from the game data)", "Depuis le début (scène complète à partir des données du jeu)", "最初から（ゲームデータからシーン全体）"),
    "Zugehörige Episode davor einbeziehen (gilt nur für H-Szenen, nicht für die Hauptstory)": ("Include the matching episode (H scenes only, not the main story)", "Inclure l'épisode correspondant (scènes H seulement, pas l'histoire principale)", "対応するエピソードも含める（Hシーンのみ、メインストーリーは対象外）"),
    "Produktion": ("Production", "Production", "制作"),
    "Bereite Szenen automatisch produzieren (Produktion startet von selbst)": ("Produce ready scenes automatically (production starts by itself)", "Produire automatiquement les scènes prêtes (démarre tout seul)", "準備完了のシーンを自動で作成（自動的に開始）"),
    "Szenen-Render": ("Scene render", "Rendu des scènes", "シーンのレンダリング"),
    "Hybrid: Standbilder/Filme per ffmpeg, Rest OpenGL (schnellste Variante)": ("Hybrid: stills/movies via ffmpeg, rest OpenGL (fastest)", "Hybride : images fixes/films via ffmpeg, reste OpenGL (le plus rapide)", "ハイブリッド: 静止画/動画はffmpeg、残りはOpenGL（最速）"),
    "OpenGL: alles Bild für Bild über die Grafikkarte (Abbruch mit Fehler, wenn OpenGL fehlt)": ("OpenGL: everything frame by frame on the GPU (fails with an error if OpenGL is missing)", "OpenGL : tout image par image sur le GPU (erreur si OpenGL manque)", "OpenGL: すべてGPUで1フレームずつ（OpenGLがない場合はエラー）"),
    "Nur CPU: alles Bild für Bild ohne Grafikkarte (langsam)": ("CPU only: everything frame by frame without GPU (slow)", "CPU seulement : tout image par image sans GPU (lent)", "CPUのみ: GPUなしで1フレームずつ（低速）"),
    "Von Anfang an / Reward: unter Einstellungen → H-Szenen. Episode hier und dort gleich.": ("From the start / reward: in Settings → H scenes. Episode is the same here and there.", "Depuis le début / récompense : dans Paramètres → Scènes H. L'épisode est identique ici et là.", "最初から/報酬: 設定 → Hシーン。エピソードはどちらでも同じです。"),
    "Episode (EPISODE)": ("Episode (EPISODE)", "Épisode (EPISODE)", "エピソード（EPISODE）"),
    "Aus - unter Einstellungen → Produktion einschalten.": ("Off - enable under Settings → Production.", "Désactivé - activer dans Paramètres → Production.", "オフ - 設定 → 制作 で有効にします。"),
    # Detail-Checkliste
    "Skript": ("Script", "Script", "スクリプト"),
    "Stimme": ("Voice", "Voix", "ボイス"),
    "Musik": ("Music", "Musique", "音楽"),
    "Hintergrund": ("Background", "Arrière-plan", "背景"),
    "Standbild": ("Still", "Image fixe", "静止画"),
    "Film": ("Movie", "Film", "ムービー"),
    "Figur": ("Figure", "Figure", "キャラ"),
    "wird beim Rendern geholt": ("fetched when rendering", "récupéré lors du rendu", "レンダリング時に取得"),
    "Anfang noch nicht ausgepackt": ("Beginning not yet extracted", "Début pas encore extrait", "冒頭は未展開"),
    "Teile": ("parts", "parties", "個"),
    "wird beim Produzieren geholt": ("fetched when producing", "récupéré lors de la production", "作成時に取得"),
    "Clip": ("Clip", "Clip", "クリップ"),
    "Video": ("Video", "Vidéo", "動画"),
    "Export": ("Export", "Export", "エクスポート"),
    "Video nur Reward - Anfangsteil fehlt, neu produzieren": ("Video is reward-only - beginning missing, produce again", "Vidéo récompense seule - début manquant, reproduire", "報酬のみの動画 - 冒頭なし、再作成してください"),
    "Prüfung läuft": ("check running", "vérification en cours", "チェック中"),
    "Abschlussbild": ("End image", "Image finale", "終了画像"),
    "Startbild": ("Start image", "Image de départ", "開始画像"),
    "Aktualisieren": ("Refresh", "Actualiser", "更新"),
    "Alle bereiten produzieren": ("Produce all ready", "Produire tous les prêts", "準備完了をすべて作成"),
    "Alles starten (Sync + Bot + Automatik)": ("Start all (sync + bot + automatic)", "Tout démarrer (sync + bot + auto)", "すべて開始（同期＋ボット＋自動）"),
    "Alles stoppen": ("Stop all", "Tout arrêter", "すべて停止"),
    "Aufs Handy": ("To phone", "Vers le téléphone", "スマホへ"),
    "Automatik": ("Automatic", "Automatique", "自動化"),
    "Begonnene": ("Started", "Commencées", "開始済み"),
    "Alle": ("All", "Toutes", "すべて"),
    "Bereit zum Produzieren": ("Ready to produce", "Prêtes à produire", "作成可能"),
    "Fertig produziert": ("Produced", "Produites", "作成済み"),
    "Noch nicht exportiert": ("Not yet exported", "Pas encore exportées", "未エクスポート"),
    "Exportiert": ("Exported", "Exportées", "エクスポート済み"),
    "Fehlgeschlagen": ("Failed", "Échouées", "失敗"),
    "Unvollständig": ("Incomplete", "Incomplètes", "不完全"),
    "Beim Export verschieben (aus dem Ausgabeordner entfernen)": ("Move on export (remove from output folder)", "Déplacer à l'export (retirer du dossier de sortie)", "エクスポート時に移動（出力フォルダから削除）"),
    "Bereite Szenen automatisch produzieren (Standard: aus - stattdessen \"Alle bereiten produzieren\" in der Bibliothek)": (
        "Produce ready scenes automatically (default: off - use \"Produce all ready\" in the library instead)",
        "Produire automatiquement les scènes prêtes (par défaut : désactivé - utiliser « Produire tous les prêts »)",
        "準備完了のシーンを自動で作成（既定: オフ。代わりにライブラリの「準備完了をすべて作成」を使用）"),
    "Bibliothek": ("Library", "Bibliothèque", "ライブラリ"),
    "Charakter-Story": ("Character Story", "Histoire des personnages", "キャラクターストーリー"),
    "Handy & Bot": ("Phone & Bot", "Téléphone & Bot", "スマホ＆ボット"),
    "Einstellungen": ("Settings", "Paramètres", "設定"),
    "Protokoll": ("Log", "Journal", "ログ"),
    "Bilder": ("Images", "Images", "画像"),
    "Charakter": ("Character", "Personnage", "キャラクター"),
    "Szene": ("Scene", "Scène", "シーン"),
    "Clips": ("Clips", "Clips", "クリップ"),
    "Status": ("Status", "Statut", "状態"),
    "Export": ("Export", "Export", "出力"),
    "Bot starten": ("Start bot", "Démarrer le bot", "ボット開始"),
    "Bot stoppen": ("Stop bot", "Arrêter le bot", "ボット停止"),
    "Live-Sync starten": ("Start live sync", "Démarrer la synchro", "ライブ同期開始"),
    "Live-Sync stoppen": ("Stop live sync", "Arrêter la synchro", "ライブ同期停止"),
    "Exportieren …": ("Export …", "Exporter …", "エクスポート …"),
    "Fehlgeschlagene neu prüfen": ("Re-check failed", "Revérifier les échecs", "失敗を再確認"),
    "Ganzen resource-Ordner neu konvertieren": ("Re-convert whole resource folder", "Reconvertir tout le dossier resource", "resourceフォルダ全体を再変換"),
    "Videoqualitaet:": ("Video quality:", "Qualité vidéo :", "動画品質:"),
    "Unkomprimiert (verlustfrei)": ("Uncompressed (lossless)", "Non compressé (sans perte)", "無圧縮（ロスレス）"),
    "Gross (sehr gut)": ("Large (very good)", "Grande (très bonne)", "大（高画質）"),
    "Mittel": ("Medium", "Moyenne", "中"),
    "Klein": ("Small", "Petite", "小"),
    "ca. %s pro Minute, 10 Minuten Szene ca. %s": ("approx. %s per minute, 10-minute scene approx. %s", "env. %s par minute, scène de 10 minutes env. %s", "約 %s／分、10分のシーンで約 %s"),
    "Grafikkarte (NVIDIA NVENC) zum Kodieren nutzen - schneller, Dateien etwas groesser": ("Use graphics card (NVIDIA NVENC) for encoding - faster, slightly larger files", "Utiliser la carte graphique (NVIDIA NVENC) pour l'encodage - plus rapide, fichiers un peu plus gros", "エンコードにGPU（NVIDIA NVENC）を使用 - 高速、ファイルはやや大きい"),
    "Handy: prüfe …": ("Phone: checking …", "Téléphone : vérification …", "スマホ: 確認中 …"),
    "Langsam-Modus: jede Szene so lange laufen lassen (0 = sofort skippen)": ("Slow mode: let each scene run this long (0 = skip immediately)", "Mode lent : laisser chaque scène tourner ce temps (0 = passer tout de suite)", "スロー モード: 各シーンをこの時間再生（0 = すぐスキップ）"),
    "Läuft: ": ("Running: ", "En cours : ", "実行中: "),
    "Main überspringen": ("Skip main", "Ignorer main", "メインをスキップ"),
    "Support überspringen": ("Skip support", "Ignorer support", "サポートをスキップ"),
    "Modus": ("Mode", "Mode", "モード"),
    "Merker der markierten Szenen löschen, danach neu bauen": ("Clear the record of the selected scenes, then rebuild", "Effacer l'enregistrement des scènes sélectionnées, puis reconstruire", "選択したシーンの記録を消して再作成"),
    "Neu produzieren": ("Produce again", "Reproduire", "作り直す"),
    "Nur Charaktere besuchen, bei denen noch Dateien fehlen (Name wird vom Bildschirm gelesen)": ("Only visit characters with missing files (name is read from the screen)", "Ne visiter que les personnages avec des fichiers manquants (nom lu à l'écran)", "ファイルが不足しているキャラのみ訪問（名前は画面から読取）"),
    "Ordner öffnen": ("Open folder", "Ouvrir le dossier", "フォルダを開く"),
    "Parallele Konvertierungen": ("Parallel conversions", "Conversions parallèles", "並列変換数"),
    "Parallele Produktionen (Videos gleichzeitig)": ("Parallel productions (videos at once)", "Productions parallèles (vidéos simultanées)", "並列作成数（同時動画数）"),
    "Produzieren": ("Produce", "Produire", "作成"),
    "Speichern": ("Save", "Enregistrer", "保存"),
    "Spielername (ersetzt <name></name> in Untertiteln)": ("Player name (replaces <name></name> in subtitles)", "Nom du joueur (remplace <name></name> dans les sous-titres)", "プレイヤー名（字幕の<name></name>を置換）"),
    "Suchen (Charakter, Szene) …": ("Search (character, scene) …", "Rechercher (personnage, scène) …", "検索（キャラ、シーン）…"),
    "Sync jetzt erzwingen": ("Force sync now", "Forcer la synchro", "今すぐ同期"),
    "Szene wählen": ("Choose a scene", "Choisir une scène", "シーンを選択"),
    "Szenen-Videos im Originalablauf (Sprache, Pausen, Untertitel als .ass)": ("Scene videos in original flow (voice, pauses, subtitles)", "Vidéos de scène dans le déroulement d'origine (voix, pauses, sous-titres)", "シーン動画を元の流れで作成（音声、間、字幕）"),
    "Untertitel in neuen Videos": ("Subtitles in new videos", "Sous-titres dans les nouvelles vidéos", "新しい動画の字幕"),
    "Untertitel neu schreiben": ("Rewrite subtitles", "Réécrire les sous-titres", "字幕を書き直す"),
    "Wählen": ("Choose", "Choisir", "選択"),
    "Während die Szene läuft einmal pro Sekunde auf den Bildschirm tippen (nur im Langsam-Modus)": ("Tap the screen once per second while the scene plays (slow mode only)", "Toucher l'écran une fois par seconde pendant la scène (mode lent uniquement)", "シーン再生中に1秒に1回画面をタップ（スローモードのみ）"),
    "holt neue Dateien vom Handy und konvertiert sie sofort": ("fetches new files from the phone and converts them immediately", "récupère les nouveaux fichiers du téléphone et les convertit aussitôt", "スマホから新しいファイルを取得してすぐに変換"),
    "lädt die H-Szenen im Spiel herunter (Spiel in Story › Char Story, Charakterliste, Handy per USB)": ("downloads the scenes in the game (game on Story › Char Story, character list, phone via USB)", "télécharge les scènes dans le jeu (jeu sur Story › Char Story, liste des personnages, téléphone en USB)", "ゲーム内でシーンをダウンロード（ストーリー › キャラストーリー、キャラ一覧、USB接続）"),
    "schreibt .ass und .srt aller (bzw. markierter) fertigen Videos mit dem aktuellen Spielernamen neu": ("rewrites .ass and .srt of all (or selected) finished videos with the current player name", "réécrit les .ass et .srt de toutes les vidéos terminées (ou sélectionnées) avec le nom actuel", "完成した（または選択した）動画の.assと.srtを現在の名前で書き直す"),
    "vergisst die Fehler (rot) und versucht diese Szenen erneut zu produzieren": ("forgets the errors (red) and tries to produce these scenes again", "oublie les erreurs (rouge) et réessaie de produire ces scènes", "エラー（赤）を忘れてこれらのシーンを再作成"),
    "▶  Ansehen": ("▶  Watch", "▶  Regarder", "▶  再生"),
    "Quellordner resource (vom Handy)": ("Source folder resource (from phone)", "Dossier source resource (du téléphone)", "ソースフォルダ resource（スマホから）"),
    "Zusätzliche Quelle (Ordner von anderen, wird nur ergänzt)": ("Additional source (folder from others, only adds)", "Source supplémentaire (dossier d'autres joueurs, ajoute seulement)", "追加ソース（他の人のフォルダ、追加のみ）"),
    "Zusätzliche Quelle importieren": ("Import additional source", "Importer la source supplémentaire", "追加ソースをインポート"),
    "Prüfung neu beginnen": ("Restart check", "Relancer la vérification", "チェックをやり直す"),
    "Export-Ordner": ("Export folder", "Dossier d'export", "出力フォルダ"),
    "Zielordner für \"Exportieren\" (leer = jedes Mal fragen)": ("Target folder for \"Export\" (empty = ask each time)", "Dossier cible pour « Exporter » (vide = demander à chaque fois)", "「エクスポート」の保存先（空 = 毎回確認）"),
    "Datei .ass daneben (Standard)": ("Separate .ass file (default)", "Fichier .ass à côté (par défaut)", "別ファイル .ass（既定）"),
    "Keine Untertitel": ("No subtitles", "Pas de sous-titres", "字幕なし"),
    "Eingebettet, im Player umschaltbar": ("Embedded, switchable in the player", "Intégrés, activables dans le lecteur", "埋め込み、プレイヤーで切替可"),
    "Keine Untertitel (Standard)": ("No subtitles (default)", "Pas de sous-titres (par défaut)", "字幕なし（既定）"),
    "Eingebettet, im Player umschaltbar (empfohlen)": ("Embedded, switchable in the player (recommended)", "Intégrés, activables dans le lecteur (recommandé)", "埋め込み、プレイヤーで切替可（推奨）"),
    "Datei .ass daneben (mit Stil)": ("Separate .ass file (styled)", "Fichier .ass à côté (avec style)", "別ファイル .ass（スタイル付き）"),
    "Datei .srt daneben (ohne Stil, fast überall)": ("Separate .srt file (unstyled, works almost everywhere)", "Fichier .srt à côté (sans style, presque partout)", "別ファイル .srt（スタイルなし、ほぼ全対応）"),
    "Fest ins Bild eingebrannt": ("Burned into the picture", "Incrustés dans l'image", "映像に焼き込み"),
    "Sprache der Oberfläche": ("Interface language", "Langue de l'interface", "表示言語"),
    "Sprache der Untertitel": ("Subtitle language", "Langue des sous-titres", "字幕の言語"),
    "Fehlt die Übersetzung": ("If translation is missing", "Si la traduction manque", "翻訳がない場合"),
    "Video nicht erstellen": ("Do not create the video", "Ne pas créer la vidéo", "動画を作成しない"),
    "Englisch verwenden": ("Use English", "Utiliser l'anglais", "英語を使用"),
    "Übersetzung anfordern (Datei mit offenen Zeilen)": ("Request translation (file with open lines)", "Demander la traduction (fichier des lignes ouvertes)", "翻訳を依頼（未翻訳行のファイル）"),
    "Offene Übersetzungen": ("Open translations", "Traductions ouvertes", "未翻訳"),
    "Alle bereiten produzieren (Hinweis)": ("", "", ""),
    "komplett - bereit": ("complete - ready", "complet - prêt", "完了 - 準備OK"),
    "fertig produziert": ("produced", "produit", "作成済み"),
    "fertig · exportiert": ("produced · exported", "produit · exporté", "作成済み・エクスポート済み"),
    "kein Climax-Clip (…04)": ("no climax clip (…04)", "pas de clip final (…04)", "クライマックスクリップなし（…04）"),
    "unvollstaendig: ": ("incomplete: ", "incomplet : ", "不完全: "),
    "bereit, aber Fehler: ": ("ready, but error: ", "prêt, mais erreur : ", "準備OKだがエラー: "),
    "im Katalog": ("in catalog", "au catalogue", "カタログ内"),
    "begonnen": ("started", "commencées", "開始済み"),
    "bereit": ("ready", "prêtes", "準備OK"),
    "fertig": ("done", "terminées", "完了"),
    "exportiert": ("exported", "exportées", "出力済み"),
    "Fehler": ("errors", "erreurs", "エラー"),
    "Standbilder": ("Stills only", "Images fixes", "静止画のみ"),
    "komplett - bereit (nur Standbilder)": ("complete - ready (stills only)", "complet - prêt (images fixes)", "完了 - 準備OK（静止画のみ）"),
    "komplett - bereit (ohne Skript, nur Bilder)": ("complete - ready (no script, pictures only)", "complet - prêt (sans script, images seules)", "完了 - 準備OK（スクリプトなし、画像のみ）"),
    "Export zurücksetzen": ("Reset export", "Réinitialiser l'export", "エクスポートをリセット"),
    "nicht exportiert": ("not exported", "non exporté", "未エクスポート"),
    "Endlos": ("Loop", "Boucle", "ループ"),
    "Pause": ("Pause", "Pause", "一時停止"),
    "Produktion": ("Production", "Production", "制作"),
    "Handy": ("Phone", "Téléphone", "スマホ"),
    "Sync": ("Sync", "Sync", "同期"),
    "Umwandlung": ("Conversion", "Conversion", "変換"),
    "verbunden": ("connected", "connecté", "接続済み"),
    "getrennt": ("disconnected", "déconnecté", "未接続"),
    "überträgt": ("transferring", "transfert", "転送中"),
    "wartet auf Neues": ("waiting for new files", "attend du nouveau", "新規待ち"),
    "aus": ("off", "désactivé", "オフ"),
    "läuft": ("running", "en cours", "実行中"),
    "wartet": ("waiting", "en attente", "待機中"),
    "offen": ("open", "ouvert", "未処理"),
    "komplett": ("complete", "complet", "完了"),
    "alles exportiert": ("all exported", "tout exporté", "すべて出力済み"),
    "Warteschlange": ("Queue", "File d'attente", "キュー"),
    "Warteschlange leeren": ("Clear queue", "Vider la file", "キューを空にする"),
    "Vollständigkeit & Probleme": ("Completeness & problems", "Complétude & problèmes", "完全性と問題"),
    "Stand": ("Status", "État", "状況"),
    "Szene / Punkt": ("Scene / item", "Scène / élément", "シーン／項目"),
    "Was fehlt oder ist schiefgegangen": ("What is missing or went wrong", "Ce qui manque ou a échoué", "不足・失敗の内容"),
    "Nichts in Arbeit": ("Nothing in progress", "Rien en cours", "作業中なし"),
    "Fertig, noch nicht exportiert": ("Done, not yet exported", "Terminé, pas encore exporté", "完了・未出力"),
    "bereit zum Export": ("ready to export", "prêt pour l'export", "出力可能"),
    "Alles vollständig.": ("Everything complete.", "Tout est complet.", "すべて完了しています。"),
    "fehlgeschlagen": ("failed", "échoué", "失敗"),
    "unvollständig": ("incomplete", "incomplet", "不完全"),
    "Eintrag aufklappen für Details.": ("expand an entry for details.", "développez une entrée pour les détails.", "項目を開くと詳細が表示されます。"),
    "Teil(e) fehlen": ("part(s) missing", "élément(s) manquant(s)", "件不足"),
    "Hinweis": ("Note", "Remarque", "ヒント"),
    "Ursache beheben, dann 'Fehlgeschlagene neu prüfen'. Details: produktion_fehler.txt": ("Fix the cause, then 'Re-check failed'. Details: produktion_fehler.txt", "Corrigez la cause, puis « Revérifier les échecs ». Détails : produktion_fehler.txt", "原因を解決し、「失敗を再確認」を押してください。詳細: produktion_fehler.txt"),
    "Jetzt synchronisieren": ("Sync now", "Synchroniser maintenant", "今すぐ同期"),
    "Multi-Render (Prozesse)": ("Multi-render (processes)", "Multi-rendu (processus)", "マルチレンダー（プロセス数）"),
    "Automatisch": ("Automatic", "Automatique", "自動"),
    "Parallele Render-Prozesse für die Bild-für-Bild-Abschnitte (Multi-Render). 1 = wie bisher, Automatisch = bis zu 4. Ergebnis ist bildgleich; jeder Prozess braucht zusätzlichen Arbeitsspeicher.": ("Parallel render processes for the frame-by-frame sections (multi-render). 1 = as before, Automatic = up to 4. The result is identical; each process needs additional memory.", "Processus de rendu parallèles pour les sections image par image (multi-rendu). 1 = comme avant, Automatique = jusqu'à 4. Résultat identique ; chaque processus utilise de la mémoire supplémentaire.", "フレーム単位の区間を並列レンダリングするプロセス数（マルチレンダー）。1＝従来どおり、自動＝最大4。結果は同一で、プロセスごとに追加のメモリが必要です。"),
    "Liste unvollständiger Charaktere (txt)": ("List of incomplete characters (txt)", "Liste des personnages incomplets (txt)", "未完成キャラクターの一覧（txt）"),
    "schreibt Unvollstaendige_Charaktere.txt in den Studio-Ordner: je Charakter, was fehlt": ("writes Unvollstaendige_Charaktere.txt to the Studio folder: what is missing per character", "écrit Unvollstaendige_Charaktere.txt dans le dossier du Studio : ce qui manque par personnage", "Unvollstaendige_Charaktere.txt をStudioフォルダに書き出します：キャラクターごとの不足内容"),
    "UNVOLLSTAENDIGE CHARAKTERE": ("INCOMPLETE CHARACTERS", "PERSONNAGES INCOMPLETS", "未完成キャラクター"),
    "(begonnene Szenen, bei denen noch Dateien fehlen; Stand der Pruefung im Studio)": ("(started scenes that still lack files; status of the Studio check)", "(scènes commencées auxquelles il manque encore des fichiers ; état de la vérification du Studio)", "（開始済みでファイルがまだ不足しているシーン。Studioのチェック時点の状態）"),
    "Teile fehlen": ("parts missing", "parties manquantes", "部分が不足"),
    "unvollstaendig": ("incomplete", "incomplet", "未完成"),
    "HAEUFIGSTE FEHLTEILE": ("MOST FREQUENT MISSING PARTS", "PARTIES MANQUANTES LES PLUS FRÉQUENTES", "不足の多い部分"),
    "Liste geschrieben": ("List written", "Liste écrite", "一覧を書き出しました"),
    "Liste nicht geschrieben": ("List not written", "Liste non écrite", "一覧を書き出せませんでした"),
    "Alles umwandeln": ("Convert all", "Tout convertir", "すべて変換"),
    "holt fehlende Dateien vom Handy und wandelt sie um": ("fetches missing files from the phone and converts them", "récupère les fichiers manquants du téléphone et les convertit", "不足ファイルをスマホから取得して変換します"),
    "wandelt bereits geholte Rohdateien nach Export um": ("converts already fetched raw files into Export", "convertit les fichiers bruts déjà récupérés vers Export", "取得済みの元ファイルをExportへ変換します"),
    "setzt die Prüfzähler zurück und liest alle Dateien neu ein": ("resets the check counters and re-reads all files", "réinitialise les compteurs et relit tous les fichiers", "確認カウンターをリセットして全ファイルを読み直します"),
    "vergisst die roten Fehler und versucht es erneut": ("forgets the red errors and tries again", "oublie les erreurs rouges et réessaie", "赤いエラーを消して再試行します"),
    "Clip fehlt - Sync holt ihn vom Handy (Handy & Bot → Live-Sync), danach Umwandlung": ("Clip missing - sync fetches it from the phone (Phone & Bot → Live sync), then conversion", "Clip manquant - la sync le récupère du téléphone (Téléphone & Bot → Live-Sync), puis conversion", "クリップ不足 - 同期でスマホから取得し、その後変換（スマホ＆ボット→ライブ同期）"),
    "Standbild fehlt - Sync holt es vom Handy, danach Umwandlung": ("Still missing - sync fetches it from the phone, then conversion", "Image fixe manquante - la sync la récupère, puis conversion", "静止画不足 - 同期で取得し、その後変換"),
    "Stimmdatei fehlt - Sync/Umwandlung nachholen; fehlt sie im Spiel, bleibt die Szene stumm": ("Voice file missing - catch up sync/conversion; if the game has none, the scene stays silent", "Fichier vocal manquant - rattraper sync/conversion ; s'il n'existe pas dans le jeu, la scène reste muette", "音声ファイル不足 - 同期/変換をやり直し。ゲームに無い場合は無音になります"),
    "Skript fehlt - Sync holt es; nach mehreren Prüfungen wird ohne Skript aus Bildern gebaut": ("Script missing - sync fetches it; after several checks the video is built from pictures without a script", "Script manquant - la sync le récupère ; après plusieurs vérifications la vidéo est faite à partir des images", "スクリプト不足 - 同期で取得。複数回確認後は画像のみで作成します"),
    "Einrichtungsassistent": ("Setup assistant", "Assistant de configuration", "セットアップアシスタント"),
    "Einrichtungsassistent …": ("Setup assistant …", "Assistant de configuration …", "セットアップアシスタント …"),
    "Prüfpunkt": ("Check", "Contrôle", "確認項目"),
    "Ergebnis": ("Result", "Résultat", "結果"),
    "Hilfe": ("Help", "Aide", "ヘルプ"),
    "Erneut prüfen": ("Check again", "Revérifier", "再確認"),
    "Schließen": ("Close", "Fermer", "閉じる"),
    "Alles bereit.": ("All set.", "Tout est prêt.", "準備完了です。"),
    "Problem(e)": ("problem(s)", "problème(s)", "件の問題"),
    "Hinweis(e)": ("note(s)", "remarque(s)", "件のヒント"),
    "Details in der Liste.": ("details in the list.", "détails dans la liste.", "詳細は一覧を参照。"),
    "installiert": ("installed", "installé", "インストール済み"),
    "fehlt": ("missing", "manquant", "なし"),
    "gefunden": ("found", "trouvé", "検出"),
    "nicht gefunden": ("not found", "introuvable", "見つかりません"),
    "Oberfläche (PySide6)": ("Interface (PySide6)", "Interface (PySide6)", "画面 (PySide6)"),
    "UnityPy (Spieldateien lesen)": ("UnityPy (read game files)", "UnityPy (lire les fichiers du jeu)", "UnityPy（ゲームファイル読込）"),
    "Pillow (Bilder)": ("Pillow (images)", "Pillow (images)", "Pillow（画像）"),
    "OpenCV (Bot-Bilderkennung)": ("OpenCV (bot image recognition)", "OpenCV (reconnaissance d'image du bot)", "OpenCV（ボット画像認識）"),
    "Start über Start_Studio.bat installiert alles automatisch": ("Starting via Start_Studio.bat installs everything automatically", "Le démarrage via Start_Studio.bat installe tout automatiquement", "Start_Studio.bat から起動すると自動でインストールされます"),
    "Quellordner resource": ("Source folder resource", "Dossier source resource", "ソースフォルダ resource"),
    "Ziel für fertige Videos": ("Target for finished videos", "Cible des vidéos terminées", "完成動画の保存先"),
    "unter Einstellungen ändern": ("change under Settings", "modifier dans Paramètres", "設定で変更"),
    "USB-Debugging einschalten und Verbindung am Handy erlauben (nur für Sync/Bot nötig)": ("Enable USB debugging and allow the connection on the phone (only needed for sync/bot)", "Activez le débogage USB et autorisez la connexion sur le téléphone (seulement pour sync/bot)", "USBデバッグをオンにし、スマホで接続を許可（同期/ボットのみ必要）"),
    "nicht gesetzt": ("not set", "non défini", "未設定"),
    "leer": ("empty", "vide", "空"),
    "leer - beim Exportieren wird jedes Mal gefragt": ("empty - asks every time you export", "vide - demande à chaque export", "空 - エクスポート時に毎回確認"),
    "Ordner existiert nicht": ("folder does not exist", "le dossier n'existe pas", "フォルダが存在しません"),
    "Ordner gefunden": ("folder found", "dossier trouvé", "フォルダを確認"),
    "Ordner ist leer (noch nichts synchronisiert?)": ("folder is empty (nothing synced yet?)", "dossier vide (rien synchronisé ?)", "フォルダが空です（未同期？）"),
    "zeigt auf einen Unterordner - wird beim Start auf den Hauptordner Export korrigiert": ("points to a subfolder - corrected to the main Export folder on start", "pointe vers un sous-dossier - corrigé vers le dossier Export au démarrage", "サブフォルダを指しています - 起動時にExport本体へ修正されます"),
    "Export-Ordner mit Sound/Text/Video": ("Export folder with Sound/Text/Video", "dossier Export avec Sound/Text/Video", "Sound/Text/Videoを含むExportフォルダ"),
    "Ordner ohne Sound/Text (noch leer?)": ("folder without Sound/Text (still empty?)", "dossier sans Sound/Text (encore vide ?)", "Sound/Textがありません（空？）"),
    "Ordner wird beim ersten Export angelegt": ("folder is created on first export", "le dossier sera créé au premier export", "初回エクスポート時に作成されます"),
    "Laufwerk/Elternordner nicht erreichbar": ("drive/parent folder not reachable", "lecteur/dossier parent inaccessible", "ドライブ／親フォルダにアクセスできません"),
    "Rundlauf: alle Quellen nacheinander abarbeiten (Import-Ordner → Kabel → IP; jede Quelle komplett fertig, dann trennen; erst danach neue Bibliotheksdateien prüfen)": ("Sync cycle: work through all sources one after another (import folder → cable → IP; each source completely finished, then disconnected; only then check for new library files)", "Cycle : traiter toutes les sources l'une après l'autre (dossier d'import → câble → IP ; chaque source entièrement terminée, puis déconnectée ; ensuite seulement vérifier les nouveaux fichiers de la bibliothèque)", "サイクル：すべてのソースを順番に処理（インポートフォルダ → ケーブル → IP。各ソースを完全に終えてから切断。その後で初めてライブラリの新規ファイルを確認）"),
    "Rundlauf": ("Sync cycle", "Cycle de synchronisation", "同期サイクル"),
    "arbeitet nacheinander Import-Ordner → Kabel → IP ab (jede Quelle komplett fertig, dann trennen) und prüft erst danach neue Bibliotheksdateien": ("works through import folder → cable → IP one after another (each source completely finished, then disconnected) and only then checks for new library files", "traite dossier d'import → câble → IP l'un après l'autre (chaque source entièrement terminée, puis déconnectée) et ne vérifie les nouveaux fichiers de la bibliothèque qu'ensuite", "インポートフォルダ → ケーブル → IP の順に1つずつ完全に処理し（切断してから次へ）、その後で初めてライブラリの新しいファイルを確認します"),
    "Pause (Min.):": ("Pause (min):", "Pause (min) :", "間隔（分）:"),
    "Rundlauf starten": ("Start sync cycle", "Démarrer le cycle", "サイクル開始"),
    "Rundlauf stoppen": ("Stop sync cycle", "Arrêter le cycle", "サイクル停止"),
    "Der Rundlauf läuft und arbeitet den Import-Ordner als ersten Schritt selbst ab. Zum manuellen Import den Rundlauf erst stoppen.": ("The sync cycle is running and handles the import folder itself as its first step. Stop the cycle first to import manually.", "Le cycle est en cours et traite lui-même le dossier d'import en premier. Arrêtez d'abord le cycle pour importer manuellement.", "サイクル実行中は最初の手順としてインポートフォルダも自動処理されます。手動でインポートするには先にサイクルを停止してください。"),
    "Live-Sync automatisch starten, sobald das Handy verbunden ist": ("Start live sync automatically once the phone is connected", "Démarrer la live-sync automatiquement dès que le téléphone est connecté", "スマホ接続時にライブ同期を自動開始"),
    "Änderungen werden automatisch gespeichert.": ("Changes are saved automatically.", "Les modifications sont enregistrées automatiquement.", "変更は自動的に保存されます。"),
    "Details ▾": ("Details ▾", "Détails ▾", "詳細 ▾"),
    "Details ▸": ("Details ▸", "Détails ▸", "詳細 ▸"),
    "Gespeichert": ("Saved", "Enregistré", "保存しました"),
    "Fortschritt": ("Progress","Progression","進行状況"),
    "Clip": ("Clip","Clip","クリップ"),
    "Standbild": ("Still","Image fixe","静止画"),
    "Video": ("Video","Vidéo","動画"),
    "Zusätzliche Quelle gesetzt - Import startet automatisch ...": ("Extra source set - import starts automatically ...","Source supplémentaire définie - l'import démarre automatiquement ...","追加ソースを設定 - 自動でインポートを開始します ..."),
    "Teile": ("Parts", "Parties", "構成"),
    "Vorbereitung": ("Preparing", "Préparation", "準備"),
    "Video bauen": ("Building video", "Création de la vidéo", "動画作成"),
    "Ton und Untertitel": ("Audio and subtitles", "Audio et sous-titres", "音声と字幕"),
    "Skript": ("Script", "Script", "スクリプト"),
    "Stimme": ("Voice", "Voix", "音声"),
    "Handlungsbedarf": ("Needs attention","À traiter","要対応"),
    "GPU (NVENC) an": ("GPU (NVENC) on", "GPU (NVENC) actif", "GPU (NVENC) オン"),
    "CPU-Kodierung": ("CPU encoding", "Encodage CPU", "CPUエンコード"),
    "frei": ("free", "libres", "空き"),
    "pausiert": ("paused", "en pause", "一時停止中"),
    "Sync, Bot und Produktion laufen selbständig.": ("Sync, bot and production run on their own.", "Sync, bot et production tournent seuls.", "同期・ボット・制作は自動で動作中です。"),
    "Aus - unter Handy & Bot oder Einstellungen einschalten.": ("Off - enable under Phone & Bot or Settings.", "Désactivé - à activer dans Téléphone & Bot ou Paramètres.", "オフ - スマホ＆ボットまたは設定で有効化"),
    "Fortsetzen": ("Resume", "Reprendre", "再開"),
    "Pausieren": ("Pause", "Mettre en pause", "一時停止"),
    "Alle Charaktere": ("All characters", "Tous les personnages", "全キャラクター"),
    "Sortieren: Wichtigstes zuerst": ("Sort: most important first", "Tri : priorité d'abord", "並び替え: 重要順"),
    "Sortieren: Name": ("Sort: name", "Tri : nom", "並び替え: 名前"),
    "Sortieren: Fortschritt": ("Sort: progress", "Tri : progression", "並び替え: 進行"),
    "Sortieren: Status": ("Sort: status", "Tri : état", "並び替え: 状態"),
    "Szenen gewählt": ("scenes selected", "scènes sélectionnées", "シーン選択中"),
    "Exportieren ...": ("Export ...", "Exporter ...", "エクスポート ..."),
    "Auswahl aufheben": ("Clear selection", "Effacer la sélection", "選択解除"),
    "produziert": ("produced", "produit", "作成"),
    "noch nicht exportiert": ("not yet exported", "pas encore exporté", "未エクスポート"),
    "Vorschau fehlt": ("No preview", "Pas d'aperçu", "プレビューなし"),
    "fertig produziert - noch nicht exportiert": ("produced - not exported yet", "produit - pas encore exporté", "作成済み - 未エクスポート"),
    "Produziere: ": ("Producing: ", "Production : ", "作成中: "),
    "sync": ("Sync", "Sync", "同期"),
    "import": ("Import", "Import", "インポート"),
    "konvertieren": ("Converting", "Conversion", "変換"),
    "bot": ("Bot", "Bot", "ボット"),
    "läuft …": ("running …", "en cours …", "実行中 …"),
    "läuft noch (alter Prozess, Stoppen beendet ihn)": ("still running (old process, Stop ends it)", "tourne encore (ancien processus, Arrêter le termine)", "まだ実行中（古いプロセス、停止で終了）"),
    "Kein Handy verbunden (USB-Debugging an? Verbindung erlauben?)": ("No phone connected (USB debugging on? Allow the connection?)", "Aucun téléphone connecté (débogage USB activé ? Autoriser la connexion ?)", "スマホ未接続（USBデバッグはオン？接続を許可？）"),
    "adb nicht gefunden (wird beim ersten StoryBot-Start geladen)": ("adb not found (downloaded on first StoryBot start)", "adb introuvable (téléchargé au premier lancement de StoryBot)", "adbが見つかりません（StoryBot初回起動時にダウンロード）"),
    "Handy verbunden: ": ("Phone connected: ", "Téléphone connecté : ", "スマホ接続済み: "),
    "adb-Fehler: ": ("adb error: ", "Erreur adb : ", "adbエラー: "),
    "Abspielen": ("Play", "Lire", "再生"),
    # --- Menues/Meldungen (nachgetragen)
    "ADB-Gerät (BlueStacks)": ("ADB device (BlueStacks)", "Appareil ADB (BlueStacks)", "ADBデバイス（BlueStacks）"),
    "leer = Handy per USB;  BlueStacks: 127.0.0.1:5555": ("empty = phone via USB;  BlueStacks: 127.0.0.1:5555", "vide = téléphone en USB ;  BlueStacks : 127.0.0.1:5555", "空 = USB接続のスマホ;  BlueStacks: 127.0.0.1:5555"),
    "Auswahl neu prüfen": ("Recheck selection", "Revérifier la sélection", "選択を再確認"),
    "liest Dateien neu ein und prüft nur die unvollständigen Einträge neu (fehlende Daten); komplette Einträge und ihre Prüfzähler bleiben unverändert. Alles zurücksetzen: \"Prüfung neu beginnen\"": ("rereads the files and rechecks only the incomplete entries (missing data); complete entries and their check counters stay unchanged. Reset everything: \"Restart check\"", "relit les fichiers et ne revérifie que les entrées incomplètes (données manquantes) ; les entrées complètes et leurs compteurs restent inchangés. Tout réinitialiser : « Relancer la vérification »", "ファイルを読み直し、不完全なエントリ（データ不足）だけを再チェックします。完了済みのエントリとチェック回数は変わりません。すべてリセット:「チェックをやり直す」"),
    "setzt den Check nur der markierten Zeilen zurück (Prüfzähler) und prüft sie neu (Skripte und Dateien werden neu eingelesen); die übrige Liste bleibt unverändert": ("resets the check of the selected rows only (check counter) and rechecks them (scripts and files are reread); the rest of the list stays unchanged", "réinitialise la vérification des lignes sélectionnées uniquement (compteur) et les revérifie (scripts et fichiers relus) ; le reste de la liste reste inchangé", "選択した行のチェック（チェック回数）だけをリセットして再チェックします（スクリプトとファイルを読み直し）。残りの一覧は変わりません"),
    "setzt bei den markierten (oder allen) Videos den Haken 'exportiert' zurück, damit sie erneut exportiert werden können": ("clears the 'exported' mark on the selected (or all) videos so they can be exported again", "retire la marque « exporté » des vidéos sélectionnées (ou de toutes) pour pouvoir les exporter à nouveau", "選択した（またはすべての）動画の「出力済み」マークを外し、再度エクスポートできるようにします"),
    "Szene 1 (SECRET1)": ("Scene 1 (SECRET1)", "Scène 1 (SECRET1)", "シーン1（SECRET1）"),
    "Szene 2 (SECRET2)": ("Scene 2 (SECRET2)", "Scène 2 (SECRET2)", "シーン2（SECRET2）"),
    "ca. 90 MB pro Minute, 10 Minuten Szene ca. 900 MB": ("approx. 90 MB per minute, a 10-minute scene approx. 900 MB", "env. 90 Mo par minute, une scène de 10 minutes env. 900 Mo", "1分あたり約90 MB、10分のシーンで約900 MB"),
    "Check dieser Zeile zurücksetzen": ("Reset check of this row", "Réinitialiser la vérification de cette ligne", "この行のチェックをリセット"),
    "Einstellungen gespeichert.": ("Settings saved.", "Paramètres enregistrés.", "設定を保存しました。"),
    "Erst Einträge markieren": ("Select entries first", "Sélectionnez d'abord des entrées", "先にエントリを選択してください"),
    "Exportieren": ("Export", "Exporter", "エクスポート"),
    "Import": ("Import", "Importer", "インポート"),
    "Konvertieren": ("Convert", "Convertir", "変換"),
    "Beenden": ("Quit", "Quitter", "終了"),
    "Ordner wählen": ("Choose folder", "Choisir un dossier", "フォルダーを選択"),
    "verschieben": ("move", "déplacer", "移動"),
    "kopieren": ("copy", "copier", "コピー"),
    "Nichts zu exportieren (keine fertigen, noch nicht exportierten Videos im Ausgabeordner).": ("Nothing to export (no finished, not yet exported videos in the output folder).", "Rien à exporter (aucune vidéo terminée et pas encore exportée dans le dossier de sortie).", "エクスポートするものがありません（出力フォルダーに未エクスポートの完成動画がありません）。"),
    "alle noch nicht exportierten fertigen Videos": ("all finished videos not yet exported", "toutes les vidéos terminées pas encore exportées", "未エクスポートの完成動画すべて"),
    "{n} markierte Video(s)": ("{n} selected video(s)", "{n} vidéo(s) sélectionnée(s)", "選択した動画 {n} 本"),
    "alle {n} exportierten Videos": ("all {n} exported videos", "toutes les {n} vidéos exportées", "エクスポート済みの動画 {n} 本すべて"),
    "Zielordner für {what}": ("Target folder for {what}", "Dossier cible pour {what}", "{what} の保存先フォルダー"),
    "{what} nach\n{d}\n{verb}?": ("{verb} {what} to\n{d}?", "{verb} {what} vers\n{d} ?", "{what} を\n{d}\nへ{verb}しますか？"),
    "Keine fehlgeschlagenen Szenen (rot).": ("No failed scenes (red).", "Aucune scène échouée (rouge).", "失敗したシーンはありません（赤）。"),
    "Keine fertigen Videos im Ausgabeordner.": ("No finished videos in the output folder.", "Aucune vidéo terminée dans le dossier de sortie.", "出力フォルダーに完成した動画がありません。"),
    "Keine exportierten Videos.": ("No exported videos.", "Aucune vidéo exportée.", "エクスポート済みの動画はありません。"),
    "Den Haken 'exportiert' bei {what} zurücksetzen?": ("Clear the 'exported' mark on {what}?", "Retirer la marque « exporté » de {what} ?", "{what} の「出力済み」マークを外しますか？"),
    "{n} davon wurden beim Export verschoben und liegen nicht mehr im Ausgabeordner; sie müssen für einen erneuten Export neu produziert werden ('Neu produzieren').": ("{n} of them were moved during export and are no longer in the output folder; they must be produced again for a new export ('Produce again').", "{n} d'entre elles ont été déplacées lors de l'export et ne sont plus dans le dossier de sortie ; elles doivent être reproduites pour un nouvel export (« Reproduire »).", "そのうち {n} 本はエクスポート時に移動され、出力フォルダーにありません。再エクスポートするには再作成が必要です（「再作成」）。"),
    "Merker für {n} Szene(n) löschen? Sie werden danach neu gebaut (vorhandene Datei bleibt, Neubau nur wenn sie fehlt).": ("Delete the marks of {n} scene(s)? They will be rebuilt afterwards (an existing file is kept, rebuilt only if missing).", "Supprimer les marques de {n} scène(s) ? Elles seront reconstruites ensuite (un fichier existant est conservé, reconstruit seulement s'il manque).", "{n} 件のシーンのマークを削除しますか？ その後作り直されます（既存ファイルは残り、無い場合のみ再作成）。"),
    "Merker für {n} gewählte Szene(n) löschen (auch von Hand gesetzte)?\nEs werden keine Dateien gelöscht.": ("Delete the marks of {n} selected scene(s) (including manually set ones)?\nNo files are deleted.", "Supprimer les marques de {n} scène(s) sélectionnée(s) (y compris celles posées à la main) ?\nAucun fichier n'est supprimé.", "選択した {n} 件のシーンのマークを削除しますか（手動で付けたものも）？\nファイルは削除されません。"),
    "Keine Szene gewählt - Merker für ALLE ({d} fertige, {f} Fehlschläge) löschen, auch von Hand gesetzte?\nEs werden keine Dateien gelöscht.": ("No scene selected - delete the marks for ALL ({d} done, {f} failed), including manually set ones?\nNo files are deleted.", "Aucune scène sélectionnée - supprimer les marques de TOUTES ({d} terminées, {f} échecs), y compris celles posées à la main ?\nAucun fichier n'est supprimé.", "シーンが選択されていません - すべて（完了 {d} 件、失敗 {f} 件）のマークを削除しますか（手動で付けたものも）？\nファイルは削除されません。"),
    "Nichts zu produzieren.": ("Nothing to produce.", "Rien à produire.", "作成するものはありません。"),
    "Nichts zu produzieren:\n": ("Nothing to produce:\n", "Rien à produire :\n", "作成するものはありません:\n"),
    "Von Anfang an nicht möglich:\n": ("Not possible from the start:\n", "Impossible depuis le début :\n", "最初からは作成できません:\n"),
    "läuft schon / steht in der Warteschlange": ("already running / in the queue", "déjà en cours / dans la file", "実行中／待機中"),
    "unvollständig - ": ("incomplete - ", "incomplet - ", "不完全 - "),
    "Keine bereiten Szenen (alle Clips, Bilder, Skript und Stimme da) ohne fertiges Video.": ("No ready scenes (all clips, images, script and voice present) without a finished video.", "Aucune scène prête (clips, images, script et voix présents) sans vidéo terminée.", "完成動画のない準備完了シーン（クリップ、画像、スクリプト、ボイスが揃っている）はありません。"),
    "adb nicht gefunden oder noch keine fertigen Videos.": ("adb not found or no finished videos yet.", "adb introuvable ou pas encore de vidéos terminées.", "adbが見つからないか、完成動画がまだありません。"),
    "Bitte zuerst in den Einstellungen den Ordner der zusätzlichen Quelle wählen und speichern.": ("Please choose and save the folder of the additional source in the settings first.", "Veuillez d'abord choisir et enregistrer le dossier de la source supplémentaire dans les paramètres.", "先に設定で追加ソースのフォルダーを選択して保存してください。"),
    "Live-Sync holt gerade Dateien - bitte gleich nochmal versuchen.": ("Live sync is fetching files right now - please try again in a moment.", "La synchro en direct récupère des fichiers - réessayez dans un instant.", "ライブ同期がファイルを取得中です。少し待ってからもう一度お試しください。"),
    "Live-Sync holt/prüft gerade Dateien - Produktion wartet, bis alles übertragen ist.": ("Live sync is fetching/checking files - production waits until everything is transferred.", "La synchro en direct récupère/vérifie des fichiers - la production attend la fin du transfert.", "ライブ同期がファイルを取得／確認中です。転送が終わるまで作成は待機します。"),
    "Nur noch {free} GB frei auf dem Export-Laufwerk (Mindestfreier Platz in den Einstellungen).": ("Only {free} GB left on the export drive (minimum free space in the settings).", "Il ne reste que {free} Go sur le disque d'export (espace libre minimal dans les paramètres).", "エクスポート先ドライブの空きは {free} GB のみです（設定の最小空き容量）。"),
    "Fehlende Dateien aus der zusätzlichen Quelle ergänzen? Eine größere Datei ersetzt eine kleinere lokale (vollständiger), sonst bleibt alles wie es ist.": ("Add missing files from the additional source? A larger file replaces a smaller local one (more complete); everything else stays as it is.", "Compléter les fichiers manquants depuis la source supplémentaire ? Un fichier plus grand remplace un fichier local plus petit (plus complet), le reste ne change pas.", "追加ソースから不足ファイルを補いますか？ 大きいファイルは小さいローカルファイルを置き換えます（より完全）。それ以外は変わりません。"),
    "Ganzen resource-Ordner neu durchgehen? Fertige Dateien werden übersprungen, es kann lange dauern.": ("Go through the whole resource folder again? Finished files are skipped; this can take a long time.", "Reparcourir tout le dossier resource ? Les fichiers terminés sont ignorés, cela peut être long.", "resourceフォルダー全体をもう一度処理しますか？ 完了済みのファイルはスキップされますが、時間がかかる場合があります。"),
    "Es laufen noch Prozesse. Alle beenden und schließen?": ("Processes are still running. Stop them all and close?", "Des processus sont encore en cours. Tout arrêter et fermer ?", "まだ処理が実行中です。すべて停止して閉じますか？"),
    "Ordner und Pfade": ("Folders and paths", "Dossiers et chemins", "フォルダーとパス"),
    "Szenen und Produktion": ("Scenes and production", "Scènes et production", "シーンと作成"),
    "Sprache und Untertitel": ("Language and subtitles", "Langue et sous-titres", "言語と字幕"),
    "Aktuelle Ansicht": ("Current view", "Vue actuelle", "現在の画面"),
}
IDX = {"en": 0, "fr": 1, "ja": 2}


def set_lang(l):
    global _lang
    _lang = l if l in ("de", "en", "fr", "ja") else "de"


def lang():
    return _lang


_PFX = {   # Anfangswort einer Fehlt-Zeile ("Figur 0123", "Hintergrund ab_001", ...)
    "Figur ": ("Figure ", "Figure ", "キャラ "), "Hintergrund ": ("Background ", "Arrière-plan ", "背景 "), "Sprache ": ("Voice ", "Voix ", "ボイス "),
    "Stimme ": ("Voice ", "Voix ", "ボイス "), "Musik ": ("Music ", "Musique ", "音楽 "), "Film ": ("Movie ", "Film ", "ムービー "),
    "Figuren-Stimme ": ("Figure voice ", "Voix de figure ", "キャラボイス "), "Effektton ": ("Sound effect ", "Effet sonore ", "効果音 "),
    "Standbild ": ("Still ", "Image fixe ", "静止画 "), "Skript ": ("Script ", "Script ", "スクリプト "), "Effekt ": ("Effect ", "Effet ", "エフェクト "),
}


def _tr_skript(rest):
    """'Skript fehlt (cs_x_01, ...)' -> übersetzt."""
    if rest.startswith("Skript fehlt"):
        return {"en": "Script missing", "fr": "Script manquant", "ja": "スクリプト不足"}[_lang] + rest[len("Skript fehlt"):]
    return rest


def tr(s):
    if _lang == "de" or not s:
        return s
    v = D.get(s)
    if v and v[IDX[_lang]]:
        return v[IDX[_lang]]
    if s.startswith("Spielername · "):
        return {"en": "Player name · ", "fr": "Nom du joueur · ", "ja": "プレイヤー名 · "}[_lang] + s[len("Spielername · "):]
    _p = _PFX.get(s.split(" ", 1)[0] + " ") if " " in s else None
    if _p and not s.startswith("Von Anfang"):
        return _p[IDX[_lang]] + s.split(" ", 1)[1]
    if s.startswith("Anfang noch nicht ausgepackt ("):
        n_ = s.split("(")[1].split(" ")[0]
        return {"en": f"Beginning not yet extracted ({n_} parts) - fetched when producing", "fr": f"Début pas encore extrait ({n_} parties) - récupéré lors de la production", "ja": f"冒頭は未展開（{n_}個）- 作成時に取得"}[_lang]
    if s.startswith("Episode: "):
        return {"en": "Episode: ", "fr": "Épisode : ", "ja": "エピソード: "}[_lang] + tr(s[len("Episode: "):])
    if s.startswith("Von Anfang an nicht möglich: "):
        return {"en": "Not possible from the start: ", "fr": "Impossible depuis le début : ", "ja": "最初からは作成できません: "}[_lang] + _tr_skript(s[len("Von Anfang an nicht möglich: "):])
    if s.startswith("unvollständig: "):
        return tr("unvollstaendig: ") + ", ".join(tr(x) for x in s[len("unvollständig: "):].split(", "))
    for k in ("unvollstaendig: ", "bereit, aber Fehler: ", "Handy verbunden: ", "adb-Fehler: ", "Läuft: ", "Produziere: "):      # Status mit angehaengtem Text
        if s.startswith(k):
            return tr(k) + s[len(k):]
    return s


def retranslate(root):
    """Alle Texte im Fenster in die gewaehlte Sprache setzen (Originaltext wird je Widget gemerkt)."""
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel, QLineEdit, QListWidget, QTreeWidget, QWidget
    for w in [root] + root.findChildren(QWidget):
        try:
            if isinstance(w, (QLabel, QAbstractButton)):
                de = w.property("_de")
                if de is None:
                    de = w.text()
                    if de in D or de.startswith("Spielername · "):
                        w.setProperty("_de", de)
                    else:
                        de = None
                if de is not None:
                    w.setText(tr(de))
            tt = w.property("_de_tt")
            if tt is None and w.toolTip() in D:
                tt = w.toolTip()
                w.setProperty("_de_tt", tt)
            if tt is not None:
                w.setToolTip(tr(tt))
            if isinstance(w, QLineEdit):
                ph = w.property("_de_ph")
                if ph is None and w.placeholderText() in D:
                    ph = w.placeholderText()
                    w.setProperty("_de_ph", ph)
                if ph is not None:
                    w.setPlaceholderText(tr(ph))
            if isinstance(w, QComboBox):
                items = w.property("_de_items")
                if items is None:
                    cur = [w.itemText(i) for i in range(w.count())]
                    if any(x in D for x in cur):
                        items = cur
                        w.setProperty("_de_items", items)
                if items is not None:
                    w.blockSignals(True)
                    for i, x in enumerate(items):
                        w.setItemText(i, tr(x))
                    w.blockSignals(False)
            if isinstance(w, QListWidget):
                items = w.property("_de_items")
                if items is None:
                    cur = [w.item(i).text() for i in range(w.count())]
                    if any(x in D for x in cur):
                        items = cur
                        w.setProperty("_de_items", items)
                if items is not None:
                    for i, x in enumerate(items):
                        w.item(i).setText(tr(x))
            if isinstance(w, QTreeWidget):
                hs = w.property("_de_hdr")
                if hs is None:
                    cur = [w.headerItem().text(i) for i in range(w.columnCount())]
                    if any(x in D for x in cur):
                        hs = cur
                        w.setProperty("_de_hdr", hs)
                if hs is not None:
                    w.setHeaderLabels([tr(x) for x in hs])
        except RuntimeError:
            pass
