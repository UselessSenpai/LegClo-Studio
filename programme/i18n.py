"""Interface languages for LegeClo Studio (en, de, fr, ja). English is the source language of the texts in the code."""
__version__ = "0.1.0"
import re
LANGS = [("en", "English"), ("de", "Deutsch"), ("fr", "Français"), ("ja", "日本語")]
_lang = "en"

# English -> (de, fr, ja)
D = {
    "Pause": ("Pause", "Pause", "一時停止"),
    "Resume": ("Weiter", "Reprendre", "再開"),
    "paused - press 'Resume'": ("pausiert - 'Weiter' drücken", "en pause - appuyez sur 'Reprendre'", "一時停止中 - 「再開」を押す"),
    "Pauses the bot (after the current action). 'Resume' continues exactly where it stopped - waiting times do not run down during the pause.": ("Hält den Bot an (nach der laufenden Aktion). 'Weiter' macht genau dort weiter, wo er stand - Wartezeiten laufen in der Pause nicht ab.", "Met le bot en pause (après l'action en cours). 'Reprendre' continue exactement là où il s'est arrêté - les temps d'attente ne s'écoulent pas pendant la pause.", "ボットを一時停止します（現在の動作の後）。「再開」で止まった所から続行します。待ち時間は一時停止中は進みません。"),
    "Character Story": ("Charakter-Story", "Histoire des personnages", "キャラクターストーリー"),
    "Story": ("Story", "Histoire", "ストーリー"),
    "Search (character, scene) …": ("Suchen (Charakter, Szene) …", "Rechercher (personnage, scène) …", "検索（キャラ、シーン）…"),
    "Search (e.g. main1) …": ("Suchen (z. B. main1) …", "Rechercher (p. ex. main1) …", "検索（例: main1）…"),
    "All parts": ("Alle Teile", "Toutes les parties", "すべての部分"),
    "Episode (_01)": ("Episode (_01)", "Épisode (_01)", "エピソード（_01）"),
    "Scene 1 (_02)": ("Szene 1 (_02)", "Scène 1 (_02)", "シーン1（_02）"),
    "Scene 2 (_03)": ("Szene 2 (_03)", "Scène 2 (_03)", "シーン2（_03）"),
    "Scene 1": ("Szene 1", "Scène 1", "シーン1"),
    "Scene 2": ("Szene 2", "Scène 2", "シーン2"),
    "Episode": ("Episode", "Épisode", "エピソード"),
    "Hide episodes": ("Episoden ausblenden", "Masquer les épisodes", "エピソードを隠す"),
    "Sound effect": ("Effektton", "Effet sonore", "効果音"),
    "files": ("Dateien", "fichiers", "ファイル"),
    "present": ("vorhanden", "présents", "あり"),
    "will be fetched": ("werden geholt", "seront récupérés", "取得されます"),
    "missing": ("fehlen", "manquants", "不足"),
    "Not rendered yet": ("Noch nicht gerendert", "Pas encore rendues", "未レンダリング"),
    "Ready to render": ("Bereit zum Rendern", "Prêtes à rendre", "レンダリング可能"),
    "Rendered": ("Fertig gerendert", "Rendues", "レンダリング済み"),
    "Character": ("Charakter", "Personnage", "キャラクター"),
    "Scene": ("Szene", "Scène", "シーン"),
    "Part": ("Teil", "Partie", "部分"),
    "File": ("Datei", "Fichier", "ファイル"),
    "Duration": ("Dauer", "Durée", "長さ"),
    "Choose a scene": ("Szene wählen", "Choisir une scène", "シーンを選択"),
    "Preview": ("Vorschau", "Aperçu", "プレビュー"),
    "No preview": ("Vorschau fehlt", "Pas d'aperçu", "プレビューなし"),
    "Render": ("Rendern", "Rendre", "レンダリング"),
    "▶  Watch": ("▶  Ansehen", "▶  Regarder", "▶  再生"),
    "Render all ready": ("Alle bereiten rendern", "Rendre toutes les prêtes", "準備完了をすべてレンダリング"),
    "Open folder": ("Ordner öffnen", "Ouvrir le dossier", "フォルダを開く"),
    "Frames/s:": ("Bilder/s:", "Images/s :", "フレーム/秒:"),
    "Quality:": ("Qualität:", "Qualité :", "品質:"),
    "Skip existing": ("Vorhandene überspringen", "Ignorer l'existant", "既存をスキップ"),
    "Put the episode before the scene (one video)": ("Episode vor die Szene setzen (ein Video)", "Mettre l'épisode avant la scène (une vidéo)", "エピソードをシーンの前に付ける（1本の動画）"),
    "text lines": ("Textzeilen", "lignes de texte", "テキスト行"),
    "scenes selected": ("Szenen gewählt", "scènes sélectionnées", "シーン選択中"),
    "Missing:": ("Fehlt:", "Manquant :", "不足:"),
    "Nothing selected.": ("Nichts gewählt.", "Rien de sélectionné.", "何も選択されていません。"),
    "Everything already exists.": ("Alles schon vorhanden.", "Tout existe déjà.", "すべて作成済みです。"),
    "Running ... (progress in the log)": ("Läuft ... (Fortschritt im Protokoll)", "En cours ... (progression dans le journal)", "実行中 …（進捗はログに表示）"),
    "Checking scripts ...": ("Prüfe Skripte ...", "Vérification des scripts ...", "スクリプトを確認中 …"),
    "No scripts found - convert the game data in Settings first (Text/adv/scenario).": ("Keine Skripte gefunden - zuerst unter Einstellungen die Spieldaten umwandeln (Text/adv/scenario).", "Aucun script trouvé - convertissez d'abord les données du jeu dans les paramètres (Text/adv/scenario).", "スクリプトが見つかりません。先に設定でゲームデータを変換してください（Text/adv/scenario）。"),
    "done": ("fertig", "terminées", "完了"),
    "ready": ("bereit", "prêtes", "準備OK"),
    "incomplete": ("unvollständig", "incomplet", "不完全"),
    "unreadable": ("nicht lesbar", "illisible", "読み取り不可"),
    "Reset marks": ("Merker zurücksetzen", "Réinitialiser les marques", "マークをリセット"),
    "Reset all marks": ("Alle Merker zurücksetzen", "Réinitialiser toutes les marques", "すべてのマークをリセット"),
    "Toggle done": ("Fertig umschalten", "Basculer « terminé »", "完了を切り替え"),
    "Produce again": ("Neu produzieren", "Reproduire", "作り直す"),
    "Produce": ("Produzieren", "Produire", "作成"),
    "Export ...": ("Exportieren ...", "Exporter ...", "エクスポート ..."),
    "Note": ("Hinweis", "Remarque", "ヒント"),
    "Not possible from the start:": ("Von Anfang an nicht möglich:", "Impossible depuis le début :", "最初からは作成できません:"),
    "No scene selected - delete marks for ALL, including manual ones?": ("Keine Szene gewählt - Merker für ALLE löschen, auch von Hand gesetzte?", "Aucune scène sélectionnée - supprimer les marques de TOUTES, y compris manuelles ?", "シーン未選択 - 手動分も含め全てのマークを削除しますか？"),
    "Deletes the \"done/exported\" mark (including manual ones): for the selected scenes, for all if none selected. They count as open afterwards unless a video is in the output folder. No files are deleted.": ("löscht den Merker \"fertig/exportiert\" (auch von Hand gesetzte): für die gewählten Szenen, ohne Auswahl für alle. Danach gelten sie als offen, sofern kein Video im Ausgabeordner liegt. Dateien werden nicht gelöscht.", "Supprime la marque « terminé/exporté » (y compris manuelle) : pour les scènes sélectionnées, pour toutes sans sélection. Elles sont ensuite ouvertes sauf si une vidéo est dans le dossier de sortie. Aucun fichier n'est supprimé.", "「完了/エクスポート済み」マークを削除します（手動分も含む）。選択したシーン、未選択なら全て。出力フォルダーに動画がなければ未完了になります。ファイルは削除されません。"),
    "Resets the check counters of incomplete scenes (e.g. missing script) and re-reads all files": ("setzt die Prüfzähler der unvollständigen Szenen (z. B. fehlendes Skript) zurück und liest alle Dateien neu ein", "Réinitialise les compteurs de vérification des scènes incomplètes (p. ex. script manquant) et relit tous les fichiers", "不完全なシーンのチェック回数（例: スクリプト不足）をリセットし、全ファイルを再読み込みします"),
    "Restart check": ("Prüfung neu beginnen", "Relancer la vérification", "チェックをやり直す"),
    "H scenes: scope": ("H-Szenen: Umfang", "Scènes H : étendue", "Hシーン: 範囲"),
    "Reward scene only (clips as before)": ("Nur Reward-Szene (Clips wie bisher)", "Scène de récompense seulement (clips comme avant)", "報酬シーンのみ（従来どおりのクリップ）"),
    "From the start (scene fully from the game data)": ("Von Anfang an (Szene komplett aus den Spieldaten)", "Depuis le début (scène complète à partir des données du jeu)", "最初から（ゲームデータからシーン全体）"),
    "Include the matching episode (H scenes only, not the main story)": ("Zugehörige Episode davor einbeziehen (gilt nur für H-Szenen, nicht für die Hauptstory)", "Inclure l'épisode correspondant (scènes H seulement, pas l'histoire principale)", "対応するエピソードも含める（Hシーンのみ、メインストーリーは対象外）"),
    "Production": ("Produktion", "Production", "制作"),
    "Produce ready scenes automatically (production starts by itself)": ("Bereite Szenen automatisch produzieren (Produktion startet von selbst)", "Produire automatiquement les scènes prêtes (démarre tout seul)", "準備完了のシーンを自動で作成（自動的に開始）"),
    "Scene render": ("Szenen-Render", "Rendu des scènes", "シーンのレンダリング"),
    "Hybrid: stills/movies via ffmpeg, rest OpenGL (fastest)": ("Hybrid: Standbilder/Filme per ffmpeg, Rest OpenGL (schnellste Variante)", "Hybride : images fixes/films via ffmpeg, reste OpenGL (le plus rapide)", "ハイブリッド: 静止画/動画はffmpeg、残りはOpenGL（最速）"),
    "OpenGL: everything frame by frame on the GPU (fails with an error if OpenGL is missing)": ("OpenGL: alles Bild für Bild über die Grafikkarte (Abbruch mit Fehler, wenn OpenGL fehlt)", "OpenGL : tout image par image sur le GPU (erreur si OpenGL manque)", "OpenGL: すべてGPUで1フレームずつ（OpenGLがない場合はエラー）"),
    "CPU only: everything frame by frame without GPU (slow)": ("Nur CPU: alles Bild für Bild ohne Grafikkarte (langsam)", "CPU seulement : tout image par image sans GPU (lent)", "CPUのみ: GPUなしで1フレームずつ（低速）"),
    "From the start / reward: in Settings → H scenes. Episode is the same here and there.": ("Von Anfang an / Reward: unter Einstellungen → H-Szenen. Episode hier und dort gleich.", "Depuis le début / récompense : dans Paramètres → Scènes H. L'épisode est identique ici et là.", "最初から/報酬: 設定 → Hシーン。エピソードはどちらでも同じです。"),
    "Episode (EPISODE)": ("Episode (EPISODE)", "Épisode (EPISODE)", "エピソード（EPISODE）"),
    "Off - enable under Settings → Production.": ("Aus - unter Einstellungen → Produktion einschalten.", "Désactivé - activer dans Paramètres → Production.", "オフ - 設定 → 制作 で有効にします。"),
    "Script": ("Skript", "Script", "スクリプト"),
    "Voice": ("Stimme", "Voix", "音声"),
    "Music": ("Musik", "Musique", "音楽"),
    "Background": ("Hintergrund", "Arrière-plan", "背景"),
    "Still": ("Standbild", "Image fixe", "静止画"),
    "Movie": ("Film", "Film", "ムービー"),
    "fetched when rendering": ("wird beim Rendern geholt", "récupéré lors du rendu", "レンダリング時に取得"),
    "Beginning not yet extracted": ("Anfang noch nicht ausgepackt", "Début pas encore extrait", "冒頭は未展開"),
    "Parts": ("Teile", "Parties", "構成"),
    "fetched when producing": ("wird beim Produzieren geholt", "récupéré lors de la production", "作成時に取得"),
    "Clip": ("Clip", "Clip", "クリップ"),
    "Video": ("Video", "Vidéo", "動画"),
    "Export": ("Export", "Export", "出力"),
    "Video is reward-only - beginning missing, produce again": ("Video nur Reward - Anfangsteil fehlt, neu produzieren", "Vidéo récompense seule - début manquant, reproduire", "報酬のみの動画 - 冒頭なし、再作成してください"),
    "check running": ("Prüfung läuft", "vérification en cours", "チェック中"),
    "End image": ("Abschlussbild", "Image finale", "終了画像"),
    "Start image": ("Startbild", "Image de départ", "開始画像"),
    "Refresh": ("Aktualisieren", "Actualiser", "更新"),
    "Produce all ready": ("Alle bereiten produzieren", "Produire tous les prêts", "準備完了をすべて作成"),
    "Start all (sync + bot + automatic)": ("Alles starten (Sync + Bot + Automatik)", "Tout démarrer (sync + bot + auto)", "すべて開始（同期＋ボット＋自動）"),
    "Stop all": ("Alles stoppen", "Tout arrêter", "すべて停止"),
    "To phone": ("Aufs Handy", "Vers le téléphone", "スマホへ"),
    "Automatic": ("Automatik", "Automatique", "自動化"),
    "Started": ("Begonnene", "Commencées", "開始済み"),
    "All": ("Alle", "Toutes", "すべて"),
    "Ready to produce": ("Bereit zum Produzieren", "Prêtes à produire", "作成可能"),
    "Produced": ("Fertig produziert", "Produites", "作成済み"),
    "Not yet exported": ("Noch nicht exportiert", "Pas encore exportées", "未エクスポート"),
    "Exported": ("Exportiert", "Exportées", "エクスポート済み"),
    "Failed": ("Fehlgeschlagen", "Échouées", "失敗"),
    "Incomplete": ("Unvollständig", "Incomplètes", "不完全"),
    "Move on export (remove from output folder)": ("Beim Export verschieben (aus dem Ausgabeordner entfernen)", "Déplacer à l'export (retirer du dossier de sortie)", "エクスポート時に移動（出力フォルダから削除）"),
    "Produce ready scenes automatically (default: off - use \"Produce all ready\" in the library instead)": ("Bereite Szenen automatisch produzieren (Standard: aus - stattdessen \"Alle bereiten produzieren\" in der Bibliothek)", "Produire automatiquement les scènes prêtes (par défaut : désactivé - utiliser « Produire tous les prêts »)", "準備完了のシーンを自動で作成（既定: オフ。代わりにライブラリの「準備完了をすべて作成」を使用）"),
    "Library": ("Bibliothek", "Bibliothèque", "ライブラリ"),
    "Phone & Bot": ("Handy & Bot", "Téléphone & Bot", "スマホ＆ボット"),
    "Settings": ("Einstellungen", "Paramètres", "設定"),
    "Log": ("Protokoll", "Journal", "ログ"),
    "Images": ("Bilder", "Images", "画像"),
    "Clips": ("Clips", "Clips", "クリップ"),
    "Status": ("Status", "Statut", "状態"),
    "Start bot": ("Bot starten", "Démarrer le bot", "ボット開始"),
    "Stop bot": ("Bot stoppen", "Arrêter le bot", "ボット停止"),
    "Start live sync": ("Live-Sync starten", "Démarrer la synchro", "ライブ同期開始"),
    "Stop live sync": ("Live-Sync stoppen", "Arrêter la synchro", "ライブ同期停止"),
    "Export …": ("Exportieren …", "Exporter …", "エクスポート …"),
    "Re-check failed": ("Fehlgeschlagene neu prüfen", "Revérifier les échecs", "失敗を再確認"),
    "Re-convert whole resource folder": ("Ganzen resource-Ordner neu konvertieren", "Reconvertir tout le dossier resource", "resourceフォルダ全体を再変換"),
    "Video quality:": ("Videoqualitaet:", "Qualité vidéo :", "動画品質:"),
    "Uncompressed (lossless)": ("Unkomprimiert (verlustfrei)", "Non compressé (sans perte)", "無圧縮（ロスレス）"),
    "Large (very good)": ("Gross (sehr gut)", "Grande (très bonne)", "大（高画質）"),
    "Medium": ("Mittel", "Moyenne", "中"),
    "Small": ("Klein", "Petite", "小"),
    "approx. %s per minute, 10-minute scene approx. %s": ("ca. %s pro Minute, 10 Minuten Szene ca. %s", "env. %s par minute, scène de 10 minutes env. %s", "約 %s／分、10分のシーンで約 %s"),
    "Use graphics card (NVIDIA NVENC) for encoding - faster, slightly larger files": ("Grafikkarte (NVIDIA NVENC) zum Kodieren nutzen - schneller, Dateien etwas groesser", "Utiliser la carte graphique (NVIDIA NVENC) pour l'encodage - plus rapide, fichiers un peu plus gros", "エンコードにGPU（NVIDIA NVENC）を使用 - 高速、ファイルはやや大きい"),
    "Phone: checking …": ("Handy: prüfe …", "Téléphone : vérification …", "スマホ: 確認中 …"),
    "Slow mode: let each scene run this long (0 = skip immediately)": ("Langsam-Modus: jede Szene so lange laufen lassen (0 = sofort skippen)", "Mode lent : laisser chaque scène tourner ce temps (0 = passer tout de suite)", "スロー モード: 各シーンをこの時間再生（0 = すぐスキップ）"),
    "Running: ": ("Läuft: ", "En cours : ", "実行中: "),
    "Skip main": ("Main überspringen", "Ignorer main", "メインをスキップ"),
    "Skip support": ("Support überspringen", "Ignorer support", "サポートをスキップ"),
    "Mode": ("Modus", "Mode", "モード"),
    "Clear the record of the selected scenes, then rebuild": ("Merker der markierten Szenen löschen, danach neu bauen", "Effacer l'enregistrement des scènes sélectionnées, puis reconstruire", "選択したシーンの記録を消して再作成"),
    "Only visit characters with missing files (name is read from the screen)": ("Nur Charaktere besuchen, bei denen noch Dateien fehlen (Name wird vom Bildschirm gelesen)", "Ne visiter que les personnages avec des fichiers manquants (nom lu à l'écran)", "ファイルが不足しているキャラのみ訪問（名前は画面から読取）"),
    "Parallel conversions": ("Parallele Konvertierungen", "Conversions parallèles", "並列変換数"),
    "Parallel productions (videos at once)": ("Parallele Produktionen (Videos gleichzeitig)", "Productions parallèles (vidéos simultanées)", "並列作成数（同時動画数）"),
    "Save": ("Speichern", "Enregistrer", "保存"),
    "Player name (replaces <name></name> in subtitles)": ("Spielername (ersetzt <name></name> in Untertiteln)", "Nom du joueur (remplace <name></name> dans les sous-titres)", "プレイヤー名（字幕の<name></name>を置換）"),
    "Force sync now": ("Sync jetzt erzwingen", "Forcer la synchro", "今すぐ同期"),
    "Scene videos in original flow (voice, pauses, subtitles)": ("Szenen-Videos im Originalablauf (Sprache, Pausen, Untertitel als .ass)", "Vidéos de scène dans le déroulement d'origine (voix, pauses, sous-titres)", "シーン動画を元の流れで作成（音声、間、字幕）"),
    "Subtitles in new videos": ("Untertitel in neuen Videos", "Sous-titres dans les nouvelles vidéos", "新しい動画の字幕"),
    "Rewrite subtitles": ("Untertitel neu schreiben", "Réécrire les sous-titres", "字幕を書き直す"),
    "Choose": ("Wählen", "Choisir", "選択"),
    "Tap the screen once per second while the scene plays (slow mode only)": ("Während die Szene läuft einmal pro Sekunde auf den Bildschirm tippen (nur im Langsam-Modus)", "Toucher l'écran une fois par seconde pendant la scène (mode lent uniquement)", "シーン再生中に1秒に1回画面をタップ（スローモードのみ）"),
    "fetches new files from the phone and converts them immediately": ("holt neue Dateien vom Handy und konvertiert sie sofort", "récupère les nouveaux fichiers du téléphone et les convertit aussitôt", "スマホから新しいファイルを取得してすぐに変換"),
    "downloads the scenes in the game (game on Story › Char Story, character list, phone via USB)": ("lädt die H-Szenen im Spiel herunter (Spiel in Story › Char Story, Charakterliste, Handy per USB)", "télécharge les scènes dans le jeu (jeu sur Story › Char Story, liste des personnages, téléphone en USB)", "ゲーム内でシーンをダウンロード（ストーリー › キャラストーリー、キャラ一覧、USB接続）"),
    "rewrites .ass and .srt of all (or selected) finished videos with the current player name": ("schreibt .ass und .srt aller (bzw. markierter) fertigen Videos mit dem aktuellen Spielernamen neu", "réécrit les .ass et .srt de toutes les vidéos terminées (ou sélectionnées) avec le nom actuel", "完成した（または選択した）動画の.assと.srtを現在の名前で書き直す"),
    "forgets the errors (red) and tries to produce these scenes again": ("vergisst die Fehler (rot) und versucht diese Szenen erneut zu produzieren", "oublie les erreurs (rouge) et réessaie de produire ces scènes", "エラー（赤）を忘れてこれらのシーンを再作成"),
    "Source folder resource (from phone)": ("Quellordner resource (vom Handy)", "Dossier source resource (du téléphone)", "ソースフォルダ resource（スマホから）"),
    "Additional source (folder from others, only adds)": ("Zusätzliche Quelle (Ordner von anderen, wird nur ergänzt)", "Source supplémentaire (dossier d'autres joueurs, ajoute seulement)", "追加ソース（他の人のフォルダ、追加のみ）"),
    "Import additional source": ("Zusätzliche Quelle importieren", "Importer la source supplémentaire", "追加ソースをインポート"),
    "Export folder": ("Export-Ordner", "Dossier d'export", "出力フォルダ"),
    "Target folder for \"Export\" (empty = ask each time)": ("Zielordner für \"Exportieren\" (leer = jedes Mal fragen)", "Dossier cible pour « Exporter » (vide = demander à chaque fois)", "「エクスポート」の保存先（空 = 毎回確認）"),
    "Separate .ass file (default)": ("Datei .ass daneben (Standard)", "Fichier .ass à côté (par défaut)", "別ファイル .ass（既定）"),
    "No subtitles": ("Keine Untertitel", "Pas de sous-titres", "字幕なし"),
    "Embedded, switchable in the player": ("Eingebettet, im Player umschaltbar", "Intégrés, activables dans le lecteur", "埋め込み、プレイヤーで切替可"),
    "No subtitles (default)": ("Keine Untertitel (Standard)", "Pas de sous-titres (par défaut)", "字幕なし（既定）"),
    "Embedded, switchable in the player (recommended)": ("Eingebettet, im Player umschaltbar (empfohlen)", "Intégrés, activables dans le lecteur (recommandé)", "埋め込み、プレイヤーで切替可（推奨）"),
    "Separate .ass file (styled)": ("Datei .ass daneben (mit Stil)", "Fichier .ass à côté (avec style)", "別ファイル .ass（スタイル付き）"),
    "Separate .srt file (unstyled, works almost everywhere)": ("Datei .srt daneben (ohne Stil, fast überall)", "Fichier .srt à côté (sans style, presque partout)", "別ファイル .srt（スタイルなし、ほぼ全対応）"),
    "Burned into the picture": ("Fest ins Bild eingebrannt", "Incrustés dans l'image", "映像に焼き込み"),
    "Interface language": ("Sprache der Oberfläche", "Langue de l'interface", "表示言語"),
    "Subtitle language": ("Sprache der Untertitel", "Langue des sous-titres", "字幕の言語"),
    "If translation is missing": ("Fehlt die Übersetzung", "Si la traduction manque", "翻訳がない場合"),
    "Do not create the video": ("Video nicht erstellen", "Ne pas créer la vidéo", "動画を作成しない"),
    "Use English": ("Englisch verwenden", "Utiliser l'anglais", "英語を使用"),
    "Request translation (file with open lines)": ("Übersetzung anfordern (Datei mit offenen Zeilen)", "Demander la traduction (fichier des lignes ouvertes)", "翻訳を依頼（未翻訳行のファイル）"),
    "Open translations": ("Offene Übersetzungen", "Traductions ouvertes", "未翻訳"),
    "Alle bereiten produzieren (Hinweis)": ("Alle bereiten produzieren (Hinweis)", "", ""),
    "complete - ready": ("komplett - bereit", "complet - prêt", "完了 - 準備OK"),
    "produced": ("fertig produziert", "produit", "作成済み"),
    "produced · exported": ("fertig · exportiert", "produit · exporté", "作成済み・エクスポート済み"),
    "no climax clip (…04)": ("kein Climax-Clip (…04)", "pas de clip final (…04)", "クライマックスクリップなし（…04）"),
    "incomplete: ": ("unvollstaendig: ", "incomplet : ", "不完全: "),
    "ready, but error: ": ("bereit, aber Fehler: ", "prêt, mais erreur : ", "準備OKだがエラー: "),
    "in catalog": ("im Katalog", "au catalogue", "カタログ内"),
    "started": ("begonnen", "commencées", "開始済み"),
    "exported": ("exportiert", "exportées", "出力済み"),
    "errors": ("Fehler", "erreurs", "エラー"),
    "Stills only": ("Standbilder", "Images fixes", "静止画のみ"),
    "complete - ready (stills only)": ("komplett - bereit (nur Standbilder)", "complet - prêt (images fixes)", "完了 - 準備OK（静止画のみ）"),
    "complete - ready (no script, pictures only)": ("komplett - bereit (ohne Skript, nur Bilder)", "complet - prêt (sans script, images seules)", "完了 - 準備OK（スクリプトなし、画像のみ）"),
    "Reset export": ("Export zurücksetzen", "Réinitialiser l'export", "エクスポートをリセット"),
    "not exported": ("nicht exportiert", "non exporté", "未エクスポート"),
    "Loop": ("Endlos", "Boucle", "ループ"),
    "Phone": ("Handy", "Téléphone", "スマホ"),
    "Sync": ("Sync", "Sync", "同期"),
    "Conversion": ("Umwandlung", "Conversion", "変換"),
    "connected": ("verbunden", "connecté", "接続済み"),
    "disconnected": ("getrennt", "déconnecté", "未接続"),
    "transferring": ("überträgt", "transfert", "転送中"),
    "waiting for new files": ("wartet auf Neues", "attend du nouveau", "新規待ち"),
    "off": ("aus", "désactivé", "オフ"),
    "running": ("läuft", "en cours", "実行中"),
    "waiting": ("wartet", "en attente", "待機中"),
    "open": ("offen", "ouvert", "未処理"),
    "complete": ("komplett", "complet", "完了"),
    "all exported": ("alles exportiert", "tout exporté", "すべて出力済み"),
    "Queue": ("Warteschlange", "File d'attente", "キュー"),
    "Clear queue": ("Warteschlange leeren", "Vider la file", "キューを空にする"),
    "Completeness & problems": ("Vollständigkeit & Probleme", "Complétude & problèmes", "完全性と問題"),
    "Scene / item": ("Szene / Punkt", "Scène / élément", "シーン／項目"),
    "What is missing or went wrong": ("Was fehlt oder ist schiefgegangen", "Ce qui manque ou a échoué", "不足・失敗の内容"),
    "Nothing in progress": ("Nichts in Arbeit", "Rien en cours", "作業中なし"),
    "Done, not yet exported": ("Fertig, noch nicht exportiert", "Terminé, pas encore exporté", "完了・未出力"),
    "ready to export": ("bereit zum Export", "prêt pour l'export", "出力可能"),
    "Everything complete.": ("Alles vollständig.", "Tout est complet.", "すべて完了しています。"),
    "failed": ("fehlgeschlagen", "échoué", "失敗"),
    "expand an entry for details.": ("Eintrag aufklappen für Details.", "développez une entrée pour les détails.", "項目を開くと詳細が表示されます。"),
    "part(s) missing": ("Teil(e) fehlen", "élément(s) manquant(s)", "件不足"),
    "Fix the cause, then 'Re-check failed'. Details: produktion_fehler.txt": ("Ursache beheben, dann 'Fehlgeschlagene neu prüfen'. Details: produktion_fehler.txt", "Corrigez la cause, puis « Revérifier les échecs ». Détails : produktion_fehler.txt", "原因を解決し、「失敗を再確認」を押してください。詳細: produktion_fehler.txt"),
    "Sync now": ("Jetzt synchronisieren", "Synchroniser maintenant", "今すぐ同期"),
    "Multi-render (processes)": ("Multi-Render (Prozesse)", "Multi-rendu (processus)", "マルチレンダー（プロセス数）"),
    "Parallel render processes for the frame-by-frame sections (multi-render). 1 = as before, Automatic = up to 4. The result is identical; each process needs additional memory.": ("Parallele Render-Prozesse für die Bild-für-Bild-Abschnitte (Multi-Render). 1 = wie bisher, Automatisch = bis zu 4. Ergebnis ist bildgleich; jeder Prozess braucht zusätzlichen Arbeitsspeicher.", "Processus de rendu parallèles pour les sections image par image (multi-rendu). 1 = comme avant, Automatique = jusqu'à 4. Résultat identique ; chaque processus utilise de la mémoire supplémentaire.", "フレーム単位の区間を並列レンダリングするプロセス数（マルチレンダー）。1＝従来どおり、自動＝最大4。結果は同一で、プロセスごとに追加のメモリが必要です。"),
    "List of incomplete characters (txt)": ("Liste unvollständiger Charaktere (txt)", "Liste des personnages incomplets (txt)", "未完成キャラクターの一覧（txt）"),
    "writes Unvollstaendige_Charaktere.txt to the Studio folder: what is missing per character": ("schreibt Unvollstaendige_Charaktere.txt in den Studio-Ordner: je Charakter, was fehlt", "écrit Unvollstaendige_Charaktere.txt dans le dossier du Studio : ce qui manque par personnage", "Unvollstaendige_Charaktere.txt をStudioフォルダに書き出します：キャラクターごとの不足内容"),
    "INCOMPLETE CHARACTERS": ("UNVOLLSTAENDIGE CHARAKTERE", "PERSONNAGES INCOMPLETS", "未完成キャラクター"),
    "(started scenes that still lack files; status of the Studio check)": ("(begonnene Szenen, bei denen noch Dateien fehlen; Stand der Pruefung im Studio)", "(scènes commencées auxquelles il manque encore des fichiers ; état de la vérification du Studio)", "（開始済みでファイルがまだ不足しているシーン。Studioのチェック時点の状態）"),
    "parts missing": ("Teile fehlen", "parties manquantes", "部分が不足"),
    "MOST FREQUENT MISSING PARTS": ("HAEUFIGSTE FEHLTEILE", "PARTIES MANQUANTES LES PLUS FRÉQUENTES", "不足の多い部分"),
    "List written": ("Liste geschrieben", "Liste écrite", "一覧を書き出しました"),
    "List not written": ("Liste nicht geschrieben", "Liste non écrite", "一覧を書き出せませんでした"),
    "Convert all": ("Alles umwandeln", "Tout convertir", "すべて変換"),
    "fetches missing files from the phone and converts them": ("holt fehlende Dateien vom Handy und wandelt sie um", "récupère les fichiers manquants du téléphone et les convertit", "不足ファイルをスマホから取得して変換します"),
    "converts already fetched raw files into Export": ("wandelt bereits geholte Rohdateien nach Export um", "convertit les fichiers bruts déjà récupérés vers Export", "取得済みの元ファイルをExportへ変換します"),
    "resets the check counters and re-reads all files": ("setzt die Prüfzähler zurück und liest alle Dateien neu ein", "réinitialise les compteurs et relit tous les fichiers", "確認カウンターをリセットして全ファイルを読み直します"),
    "forgets the red errors and tries again": ("vergisst die roten Fehler und versucht es erneut", "oublie les erreurs rouges et réessaie", "赤いエラーを消して再試行します"),
    "Clip missing - sync fetches it from the phone (Phone & Bot → Live sync), then conversion": ("Clip fehlt - Sync holt ihn vom Handy (Handy & Bot → Live-Sync), danach Umwandlung", "Clip manquant - la sync le récupère du téléphone (Téléphone & Bot → Live-Sync), puis conversion", "クリップ不足 - 同期でスマホから取得し、その後変換（スマホ＆ボット→ライブ同期）"),
    "Still missing - sync fetches it from the phone, then conversion": ("Standbild fehlt - Sync holt es vom Handy, danach Umwandlung", "Image fixe manquante - la sync la récupère, puis conversion", "静止画不足 - 同期で取得し、その後変換"),
    "Voice file missing - catch up sync/conversion; if the game has none, the scene stays silent": ("Stimmdatei fehlt - Sync/Umwandlung nachholen; fehlt sie im Spiel, bleibt die Szene stumm", "Fichier vocal manquant - rattraper sync/conversion ; s'il n'existe pas dans le jeu, la scène reste muette", "音声ファイル不足 - 同期/変換をやり直し。ゲームに無い場合は無音になります"),
    "Script missing - sync fetches it; after several checks the video is built from pictures without a script": ("Skript fehlt - Sync holt es; nach mehreren Prüfungen wird ohne Skript aus Bildern gebaut", "Script manquant - la sync le récupère ; après plusieurs vérifications la vidéo est faite à partir des images", "スクリプト不足 - 同期で取得。複数回確認後は画像のみで作成します"),
    "Setup assistant": ("Einrichtungsassistent", "Assistant de configuration", "セットアップアシスタント"),
    "Setup assistant …": ("Einrichtungsassistent …", "Assistant de configuration …", "セットアップアシスタント …"),
    "Check": ("Prüfpunkt", "Contrôle", "確認項目"),
    "Result": ("Ergebnis", "Résultat", "結果"),
    "Help": ("Hilfe", "Aide", "ヘルプ"),
    "Check again": ("Erneut prüfen", "Revérifier", "再確認"),
    "Close": ("Schließen", "Fermer", "閉じる"),
    "All set.": ("Alles bereit.", "Tout est prêt.", "準備完了です。"),
    "problem(s)": ("Problem(e)", "problème(s)", "件の問題"),
    "note(s)": ("Hinweis(e)", "remarque(s)", "件のヒント"),
    "details in the list.": ("Details in der Liste.", "détails dans la liste.", "詳細は一覧を参照。"),
    "installed": ("installiert", "installé", "インストール済み"),
    "found": ("gefunden", "trouvé", "検出"),
    "not found": ("nicht gefunden", "introuvable", "見つかりません"),
    "Interface (PySide6)": ("Oberfläche (PySide6)", "Interface (PySide6)", "画面 (PySide6)"),
    "UnityPy (read game files)": ("UnityPy (Spieldateien lesen)", "UnityPy (lire les fichiers du jeu)", "UnityPy（ゲームファイル読込）"),
    "Pillow (images)": ("Pillow (Bilder)", "Pillow (images)", "Pillow（画像）"),
    "OpenCV (bot image recognition)": ("OpenCV (Bot-Bilderkennung)", "OpenCV (reconnaissance d'image du bot)", "OpenCV（ボット画像認識）"),
    "Starting via Legacy/Start_Studio.bat installs everything automatically": ("Start über Legacy/Start_Studio.bat installiert alles automatisch", "Le démarrage via Legacy/Start_Studio.bat installe tout automatiquement", "Legacy/Start_Studio.bat から起動すると自動でインストールされます"),
    "Source folder resource": ("Quellordner resource", "Dossier source resource", "ソースフォルダ resource"),
    "Target for finished videos": ("Ziel für fertige Videos", "Cible des vidéos terminées", "完成動画の保存先"),
    "change under Settings": ("unter Einstellungen ändern", "modifier dans Paramètres", "設定で変更"),
    "Enable USB debugging and allow the connection on the phone (only needed for sync/bot)": ("USB-Debugging einschalten und Verbindung am Handy erlauben (nur für Sync/Bot nötig)", "Activez le débogage USB et autorisez la connexion sur le téléphone (seulement pour sync/bot)", "USBデバッグをオンにし、スマホで接続を許可（同期/ボットのみ必要）"),
    "not set": ("nicht gesetzt", "non défini", "未設定"),
    "empty": ("leer", "vide", "空"),
    "empty - asks every time you export": ("leer - beim Exportieren wird jedes Mal gefragt", "vide - demande à chaque export", "空 - エクスポート時に毎回確認"),
    "folder does not exist": ("Ordner existiert nicht", "le dossier n'existe pas", "フォルダが存在しません"),
    "folder found": ("Ordner gefunden", "dossier trouvé", "フォルダを確認"),
    "folder is empty (nothing synced yet?)": ("Ordner ist leer (noch nichts synchronisiert?)", "dossier vide (rien synchronisé ?)", "フォルダが空です（未同期？）"),
    "points to a subfolder - corrected to the main Export folder on start": ("zeigt auf einen Unterordner - wird beim Start auf den Hauptordner Export korrigiert", "pointe vers un sous-dossier - corrigé vers le dossier Export au démarrage", "サブフォルダを指しています - 起動時にExport本体へ修正されます"),
    "Export folder with Sound/Text/Video": ("Export-Ordner mit Sound/Text/Video", "dossier Export avec Sound/Text/Video", "Sound/Text/Videoを含むExportフォルダ"),
    "folder without Sound/Text (still empty?)": ("Ordner ohne Sound/Text (noch leer?)", "dossier sans Sound/Text (encore vide ?)", "Sound/Textがありません（空？）"),
    "folder is created on first export": ("Ordner wird beim ersten Export angelegt", "le dossier sera créé au premier export", "初回エクスポート時に作成されます"),
    "drive/parent folder not reachable": ("Laufwerk/Elternordner nicht erreichbar", "lecteur/dossier parent inaccessible", "ドライブ／親フォルダにアクセスできません"),
    "Sync cycle: work through all sources one after another (import folder → cable → IP; each source completely finished, then disconnected; only then check for new library files)": ("Rundlauf: alle Quellen nacheinander abarbeiten (Import-Ordner → Kabel → IP; jede Quelle komplett fertig, dann trennen; erst danach neue Bibliotheksdateien prüfen)", "Cycle : traiter toutes les sources l'une après l'autre (dossier d'import → câble → IP ; chaque source entièrement terminée, puis déconnectée ; ensuite seulement vérifier les nouveaux fichiers de la bibliothèque)", "サイクル：すべてのソースを順番に処理（インポートフォルダ → ケーブル → IP。各ソースを完全に終えてから切断。その後で初めてライブラリの新規ファイルを確認）"),
    "Sync cycle": ("Rundlauf", "Cycle de synchronisation", "同期サイクル"),
    "works through import folder → cable → IP one after another (each source completely finished, then disconnected) and only then checks for new library files": ("arbeitet nacheinander Import-Ordner → Kabel → IP ab (jede Quelle komplett fertig, dann trennen) und prüft erst danach neue Bibliotheksdateien", "traite dossier d'import → câble → IP l'un après l'autre (chaque source entièrement terminée, puis déconnectée) et ne vérifie les nouveaux fichiers de la bibliothèque qu'ensuite", "インポートフォルダ → ケーブル → IP の順に1つずつ完全に処理し（切断してから次へ）、その後で初めてライブラリの新しいファイルを確認します"),
    "Pause (min):": ("Pause (Min.):", "Pause (min) :", "間隔（分）:"),
    "Start sync cycle": ("Rundlauf starten", "Démarrer le cycle", "サイクル開始"),
    "Stop sync cycle": ("Rundlauf stoppen", "Arrêter le cycle", "サイクル停止"),
    "The sync cycle is running and handles the import folder itself as its first step. Stop the cycle first to import manually.": ("Der Rundlauf läuft und arbeitet den Import-Ordner als ersten Schritt selbst ab. Zum manuellen Import den Rundlauf erst stoppen.", "Le cycle est en cours et traite lui-même le dossier d'import en premier. Arrêtez d'abord le cycle pour importer manuellement.", "サイクル実行中は最初の手順としてインポートフォルダも自動処理されます。手動でインポートするには先にサイクルを停止してください。"),
    "Start live sync automatically once the phone is connected": ("Live-Sync automatisch starten, sobald das Handy verbunden ist", "Démarrer la live-sync automatiquement dès que le téléphone est connecté", "スマホ接続時にライブ同期を自動開始"),
    "Changes are saved automatically.": ("Änderungen werden automatisch gespeichert.", "Les modifications sont enregistrées automatiquement.", "変更は自動的に保存されます。"),
    "Details ▾": ("Details ▾", "Détails ▾", "詳細 ▾"),
    "Details ▸": ("Details ▸", "Détails ▸", "詳細 ▸"),
    "Saved": ("Gespeichert", "Enregistré", "保存しました"),
    "Progress": ("Fortschritt", "Progression", "進行状況"),
    "Extra source set - import starts automatically ...": ("Zusätzliche Quelle gesetzt - Import startet automatisch ...", "Source supplémentaire définie - l'import démarre automatiquement ...", "追加ソースを設定 - 自動でインポートを開始します ..."),
    "Preparing": ("Vorbereitung", "Préparation", "準備"),
    "Building video": ("Video bauen", "Création de la vidéo", "動画作成"),
    "Audio and subtitles": ("Ton und Untertitel", "Audio et sous-titres", "音声と字幕"),
    "Needs attention": ("Handlungsbedarf", "À traiter", "要対応"),
    "GPU (NVENC) on": ("GPU (NVENC) an", "GPU (NVENC) actif", "GPU (NVENC) オン"),
    "CPU encoding": ("CPU-Kodierung", "Encodage CPU", "CPUエンコード"),
    "free": ("frei", "libres", "空き"),
    "paused": ("pausiert", "en pause", "一時停止中"),
    "Sync, bot and production run on their own.": ("Sync, Bot und Produktion laufen selbständig.", "Sync, bot et production tournent seuls.", "同期・ボット・制作は自動で動作中です。"),
    "Off - enable under Phone & Bot or Settings.": ("Aus - unter Handy & Bot oder Einstellungen einschalten.", "Désactivé - à activer dans Téléphone & Bot ou Paramètres.", "オフ - スマホ＆ボットまたは設定で有効化"),
    "All characters": ("Alle Charaktere", "Tous les personnages", "全キャラクター"),
    "Sort: most important first": ("Sortieren: Wichtigstes zuerst", "Tri : priorité d'abord", "並び替え: 重要順"),
    "Sort: name": ("Sortieren: Name", "Tri : nom", "並び替え: 名前"),
    "Sort: progress": ("Sortieren: Fortschritt", "Tri : progression", "並び替え: 進行"),
    "Sort: status": ("Sortieren: Status", "Tri : état", "並び替え: 状態"),
    "Clear selection": ("Auswahl aufheben", "Effacer la sélection", "選択解除"),
    "not yet exported": ("noch nicht exportiert", "pas encore exporté", "未エクスポート"),
    "produced - not exported yet": ("fertig produziert - noch nicht exportiert", "produit - pas encore exporté", "作成済み - 未エクスポート"),
    "Producing: ": ("Produziere: ", "Production : ", "作成中: "),
    "Import": ("import", "Import", "インポート"),
    "Converting": ("konvertieren", "Conversion", "変換"),
    "Bot": ("bot", "Bot", "ボット"),
    "running …": ("läuft …", "en cours …", "実行中 …"),
    "still running (old process, Stop ends it)": ("läuft noch (alter Prozess, Stoppen beendet ihn)", "tourne encore (ancien processus, Arrêter le termine)", "まだ実行中（古いプロセス、停止で終了）"),
    "No phone connected (USB debugging on? Allow the connection?)": ("Kein Handy verbunden (USB-Debugging an? Verbindung erlauben?)", "Aucun téléphone connecté (débogage USB activé ? Autoriser la connexion ?)", "スマホ未接続（USBデバッグはオン？接続を許可？）"),
    "adb not found (downloaded on first StoryBot start)": ("adb nicht gefunden (wird beim ersten StoryBot-Start geladen)", "adb introuvable (téléchargé au premier lancement de StoryBot)", "adbが見つかりません（StoryBot初回起動時にダウンロード）"),
    "Phone connected: ": ("Handy verbunden: ", "Téléphone connecté : ", "スマホ接続済み: "),
    "adb error: ": ("adb-Fehler: ", "Erreur adb : ", "adbエラー: "),
    "Play": ("Abspielen", "Lire", "再生"),
    "ADB device (BlueStacks)": ("ADB-Gerät (BlueStacks)", "Appareil ADB (BlueStacks)", "ADBデバイス（BlueStacks）"),
    "empty = phone via USB;  BlueStacks: 127.0.0.1:5555": ("leer = Handy per USB;  BlueStacks: 127.0.0.1:5555", "vide = téléphone en USB ;  BlueStacks : 127.0.0.1:5555", "空 = USB接続のスマホ;  BlueStacks: 127.0.0.1:5555"),
    "Recheck selection": ("Auswahl neu prüfen", "Revérifier la sélection", "選択を再確認"),
    "rereads the files and rechecks only the incomplete entries (missing data); complete entries and their check counters stay unchanged. Reset everything: \"Restart check\"": ("liest Dateien neu ein und prüft nur die unvollständigen Einträge neu (fehlende Daten); komplette Einträge und ihre Prüfzähler bleiben unverändert. Alles zurücksetzen: \"Prüfung neu beginnen\"", "relit les fichiers et ne revérifie que les entrées incomplètes (données manquantes) ; les entrées complètes et leurs compteurs restent inchangés. Tout réinitialiser : « Relancer la vérification »", "ファイルを読み直し、不完全なエントリ（データ不足）だけを再チェックします。完了済みのエントリとチェック回数は変わりません。すべてリセット:「チェックをやり直す」"),
    "resets the check of the selected rows only (check counter) and rechecks them (scripts and files are reread); the rest of the list stays unchanged": ("setzt den Check nur der markierten Zeilen zurück (Prüfzähler) und prüft sie neu (Skripte und Dateien werden neu eingelesen); die übrige Liste bleibt unverändert", "réinitialise la vérification des lignes sélectionnées uniquement (compteur) et les revérifie (scripts et fichiers relus) ; le reste de la liste reste inchangé", "選択した行のチェック（チェック回数）だけをリセットして再チェックします（スクリプトとファイルを読み直し）。残りの一覧は変わりません"),
    "clears the 'exported' mark on the selected (or all) videos so they can be exported again": ("setzt bei den markierten (oder allen) Videos den Haken 'exportiert' zurück, damit sie erneut exportiert werden können", "retire la marque « exporté » des vidéos sélectionnées (ou de toutes) pour pouvoir les exporter à nouveau", "選択した（またはすべての）動画の「出力済み」マークを外し、再度エクスポートできるようにします"),
    "Scene 1 (SECRET1)": ("Szene 1 (SECRET1)", "Scène 1 (SECRET1)", "シーン1（SECRET1）"),
    "Scene 2 (SECRET2)": ("Szene 2 (SECRET2)", "Scène 2 (SECRET2)", "シーン2（SECRET2）"),
    "approx. 90 MB per minute, a 10-minute scene approx. 900 MB": ("ca. 90 MB pro Minute, 10 Minuten Szene ca. 900 MB", "env. 90 Mo par minute, une scène de 10 minutes env. 900 Mo", "1分あたり約90 MB、10分のシーンで約900 MB"),
    "Reset check of this row": ("Check dieser Zeile zurücksetzen", "Réinitialiser la vérification de cette ligne", "この行のチェックをリセット"),
    "Settings saved.": ("Einstellungen gespeichert.", "Paramètres enregistrés.", "設定を保存しました。"),
    "Select entries first": ("Erst Einträge markieren", "Sélectionnez d'abord des entrées", "先にエントリを選択してください"),
    "Convert": ("Konvertieren", "Convertir", "変換"),
    "Quit": ("Beenden", "Quitter", "終了"),
    "Choose folder": ("Ordner wählen", "Choisir un dossier", "フォルダーを選択"),
    "move": ("verschieben", "déplacer", "移動"),
    "copy": ("kopieren", "copier", "コピー"),
    "Nothing to export (no finished, not yet exported videos in the output folder).": ("Nichts zu exportieren (keine fertigen, noch nicht exportierten Videos im Ausgabeordner).", "Rien à exporter (aucune vidéo terminée et pas encore exportée dans le dossier de sortie).", "エクスポートするものがありません（出力フォルダーに未エクスポートの完成動画がありません）。"),
    "all finished videos not yet exported": ("alle noch nicht exportierten fertigen Videos", "toutes les vidéos terminées pas encore exportées", "未エクスポートの完成動画すべて"),
    "{n} selected video(s)": ("{n} markierte Video(s)", "{n} vidéo(s) sélectionnée(s)", "選択した動画 {n} 本"),
    "all {n} exported videos": ("alle {n} exportierten Videos", "toutes les {n} vidéos exportées", "エクスポート済みの動画 {n} 本すべて"),
    "Target folder for {what}": ("Zielordner für {what}", "Dossier cible pour {what}", "{what} の保存先フォルダー"),
    "{verb} {what} to\n{d}?": ("{what} nach\n{d}\n{verb}?", "{verb} {what} vers\n{d} ?", "{what} を\n{d}\nへ{verb}しますか？"),
    "No failed scenes (red).": ("Keine fehlgeschlagenen Szenen (rot).", "Aucune scène échouée (rouge).", "失敗したシーンはありません（赤）。"),
    "No finished videos in the output folder.": ("Keine fertigen Videos im Ausgabeordner.", "Aucune vidéo terminée dans le dossier de sortie.", "出力フォルダーに完成した動画がありません。"),
    "No exported videos.": ("Keine exportierten Videos.", "Aucune vidéo exportée.", "エクスポート済みの動画はありません。"),
    "Clear the 'exported' mark on {what}?": ("Den Haken 'exportiert' bei {what} zurücksetzen?", "Retirer la marque « exporté » de {what} ?", "{what} の「出力済み」マークを外しますか？"),
    "{n} of them were moved during export and are no longer in the output folder; they must be produced again for a new export ('Produce again').": ("{n} davon wurden beim Export verschoben und liegen nicht mehr im Ausgabeordner; sie müssen für einen erneuten Export neu produziert werden ('Neu produzieren').", "{n} d'entre elles ont été déplacées lors de l'export et ne sont plus dans le dossier de sortie ; elles doivent être reproduites pour un nouvel export (« Reproduire »).", "そのうち {n} 本はエクスポート時に移動され、出力フォルダーにありません。再エクスポートするには再作成が必要です（「再作成」）。"),
    "Delete the marks of {n} scene(s)? They will be rebuilt afterwards (an existing file is kept, rebuilt only if missing).": ("Merker für {n} Szene(n) löschen? Sie werden danach neu gebaut (vorhandene Datei bleibt, Neubau nur wenn sie fehlt).", "Supprimer les marques de {n} scène(s) ? Elles seront reconstruites ensuite (un fichier existant est conservé, reconstruit seulement s'il manque).", "{n} 件のシーンのマークを削除しますか？ その後作り直されます（既存ファイルは残り、無い場合のみ再作成）。"),
    "Delete the marks of {n} selected scene(s) (including manually set ones)?\nNo files are deleted.": ("Merker für {n} gewählte Szene(n) löschen (auch von Hand gesetzte)?\nEs werden keine Dateien gelöscht.", "Supprimer les marques de {n} scène(s) sélectionnée(s) (y compris celles posées à la main) ?\nAucun fichier n'est supprimé.", "選択した {n} 件のシーンのマークを削除しますか（手動で付けたものも）？\nファイルは削除されません。"),
    "No scene selected - delete the marks for ALL ({d} done, {f} failed), including manually set ones?\nNo files are deleted.": ("Keine Szene gewählt - Merker für ALLE ({d} fertige, {f} Fehlschläge) löschen, auch von Hand gesetzte?\nEs werden keine Dateien gelöscht.", "Aucune scène sélectionnée - supprimer les marques de TOUTES ({d} terminées, {f} échecs), y compris celles posées à la main ?\nAucun fichier n'est supprimé.", "シーンが選択されていません - すべて（完了 {d} 件、失敗 {f} 件）のマークを削除しますか（手動で付けたものも）？\nファイルは削除されません。"),
    "Nothing to produce.": ("Nichts zu produzieren.", "Rien à produire.", "作成するものはありません。"),
    "Nothing to produce:\n": ("Nichts zu produzieren:\n", "Rien à produire :\n", "作成するものはありません:\n"),
    "Not possible from the start:\n": ("Von Anfang an nicht möglich:\n", "Impossible depuis le début :\n", "最初からは作成できません:\n"),
    "already running / in the queue": ("läuft schon / steht in der Warteschlange", "déjà en cours / dans la file", "実行中／待機中"),
    "incomplete - ": ("unvollständig - ", "incomplet - ", "不完全 - "),
    "No ready scenes (all clips, images, script and voice present) without a finished video.": ("Keine bereiten Szenen (alle Clips, Bilder, Skript und Stimme da) ohne fertiges Video.", "Aucune scène prête (clips, images, script et voix présents) sans vidéo terminée.", "完成動画のない準備完了シーン（クリップ、画像、スクリプト、ボイスが揃っている）はありません。"),
    "adb not found or no finished videos yet.": ("adb nicht gefunden oder noch keine fertigen Videos.", "adb introuvable ou pas encore de vidéos terminées.", "adbが見つからないか、完成動画がまだありません。"),
    "Please choose and save the folder of the additional source in the settings first.": ("Bitte zuerst in den Einstellungen den Ordner der zusätzlichen Quelle wählen und speichern.", "Veuillez d'abord choisir et enregistrer le dossier de la source supplémentaire dans les paramètres.", "先に設定で追加ソースのフォルダーを選択して保存してください。"),
    "Live sync is fetching files right now - please try again in a moment.": ("Live-Sync holt gerade Dateien - bitte gleich nochmal versuchen.", "La synchro en direct récupère des fichiers - réessayez dans un instant.", "ライブ同期がファイルを取得中です。少し待ってからもう一度お試しください。"),
    "Live sync is fetching/checking files - production waits until everything is transferred.": ("Live-Sync holt/prüft gerade Dateien - Produktion wartet, bis alles übertragen ist.", "La synchro en direct récupère/vérifie des fichiers - la production attend la fin du transfert.", "ライブ同期がファイルを取得／確認中です。転送が終わるまで作成は待機します。"),
    "Only {free} GB left on the export drive (minimum free space in the settings).": ("Nur noch {free} GB frei auf dem Export-Laufwerk (Mindestfreier Platz in den Einstellungen).", "Il ne reste que {free} Go sur le disque d'export (espace libre minimal dans les paramètres).", "エクスポート先ドライブの空きは {free} GB のみです（設定の最小空き容量）。"),
    "Add missing files from the additional source? A larger file replaces a smaller local one (more complete); everything else stays as it is.": ("Fehlende Dateien aus der zusätzlichen Quelle ergänzen? Eine größere Datei ersetzt eine kleinere lokale (vollständiger), sonst bleibt alles wie es ist.", "Compléter les fichiers manquants depuis la source supplémentaire ? Un fichier plus grand remplace un fichier local plus petit (plus complet), le reste ne change pas.", "追加ソースから不足ファイルを補いますか？ 大きいファイルは小さいローカルファイルを置き換えます（より完全）。それ以外は変わりません。"),
    "Go through the whole resource folder again? Finished files are skipped; this can take a long time.": ("Ganzen resource-Ordner neu durchgehen? Fertige Dateien werden übersprungen, es kann lange dauern.", "Reparcourir tout le dossier resource ? Les fichiers terminés sont ignorés, cela peut être long.", "resourceフォルダー全体をもう一度処理しますか？ 完了済みのファイルはスキップされますが、時間がかかる場合があります。"),
    "Processes are still running. Stop them all and close?": ("Es laufen noch Prozesse. Alle beenden und schließen?", "Des processus sont encore en cours. Tout arrêter et fermer ?", "まだ処理が実行中です。すべて停止して閉じますか？"),
    "Folders and paths": ("Ordner und Pfade", "Dossiers et chemins", "フォルダーとパス"),
    "Scenes and production": ("Szenen und Produktion", "Scènes et production", "シーンと作成"),
    "Language and subtitles": ("Sprache und Untertitel", "Langue et sous-titres", "言語と字幕"),
    "Current view": ("Aktuelle Ansicht", "Vue actuelle", "現在の画面"),
    "Subtitles English": ("Untertitel englisch", "", ""),
    "Subtitles not English - disappears by itself as soon as an English script is imported.": ("Untertitel nicht englisch - verschwindet von selbst, sobald ein englisches Skript importiert ist.", "", ""),
    "{what} to\n{d}\n{verb}?": ("{what} nach\n{d}\n{verb}?", "", ""),
    "Delete the markers for {n} selected scene(s) (also those set by hand)?\nNo files are deleted.": ("Merker für {n} gewählte Szene(n) löschen (auch von Hand gesetzte)?\nEs werden keine Dateien gelöscht.", "", ""),
    "No scene selected - delete the markers for ALL ({d} done, {f} failed), also those set by hand?\nNo files are deleted.": ("Keine Szene gewählt - Merker für ALLE ({d} fertige, {f} Fehlschläge) löschen, auch von Hand gesetzte?\nEs werden keine Dateien gelöscht.", "", ""),
    "Not possible from the start:\n": ("Von Anfang an nicht möglich:\n", "", ""),
    "Nothing to produce:\n": ("Nichts zu produzieren:\n", "", ""),
    "The sync cycle is running and converts missing files itself (on the first pass after the start). To convert manually stop the sync cycle first.": ("Der Rundlauf läuft und wandelt fehlende Dateien selbst um (beim ersten Durchlauf nach dem Start). Zum manuellen Umwandeln den Rundlauf erst stoppen.", "", ""),
    "Only the reward scene (engine, from the reward scene on)": ("Nur Reward-Szene (Engine, ab der Belohnungsszene)", "", ""),
    "60 frames/s (game frame rate, original)": ("60 Bilder/s (Spielbildrate, Original)", "", ""),
    "30 frames/s (half the render time and file size)": ("30 Bilder/s (halbe Renderzeit und Dateigröße)", "", ""),
    "Fast (default)": ("Schnell (Standard)", "", ""),
    "Smaller (same quality, smaller file, longer encoding time)": ("Kleiner (gleiche Qualität, kleinere Datei, längere Kodierzeit)", "", ""),
    "about %s per minute, 10 minute scene about %s (guide value; lossless becomes very large)": ("ca. %s pro Minute, 10 Minuten Szene ca. %s (Richtwert; verlustfrei wird sehr groß)", "", ""),
    "Video format: preset": ("Videoformat: Voreinstellung", "", ""),
    "Resolution": ("Auflösung", "", ""),
    "Frame rate": ("Bildrate", "", ""),
    "Quality": ("Qualität", "", ""),
    "Encoding": ("Kodierung", "", ""),
    "Video format": ("Videoformat", "", ""),
    "frames/s": ("Bilder/s", "", ""),
    "change under Settings → Production": ("ändern unter Einstellungen → Produktion", "", ""),
}
IDX = {"de": 0, "fr": 1, "ja": 2}


def set_lang(l):
    global _lang
    _lang = l if l in dict(LANGS) else "en"


def lang():
    return _lang


_PFX = {   # first word of a "missing" line ("Character 0123", "Background ab_001", ...)
    "Character ": ("Figur ", "Figure ", "キャラ "), "Background ": ("Hintergrund ", "Arrière-plan ", "背景 "),
    "Voice ": ("Stimme ", "Voix ", "ボイス "), "Voices ": ("Stimmen ", "Voix ", "ボイス "), "Music ": ("Musik ", "Musique ", "音楽 "), "Movie ": ("Film ", "Film ", "ムービー "),
    "Still ": ("Standbild ", "Image fixe ", "静止画 "), "Script ": ("Skript ", "Script ", "スクリプト "), "Effect ": ("Effekt ", "Effet ", "エフェクト "),
}
# texts with something appended: the beginning is translated, the rest translated on its own when known
_START = ("Player name · ", "Episode: ", "Not possible from the start: ", "Script missing", "incomplete: ", "ready, but error: ", "Phone connected: ", "adb error: ", "Running: ", "Producing: ")
_START_TEXT = {
    "Player name · ": ("Spielername · ", "Nom du joueur · ", "プレイヤー名 · "), "Episode: ": ("Episode: ", "Épisode : ", "エピソード: "),
    "Not possible from the start: ": ("Von Anfang an nicht möglich: ", "Impossible depuis le début : ", "最初からは作成できません: "),
    "Script missing": ("Skript fehlt", "Script manquant", "スクリプト不足"),
}


def tr(s):
    """English source text -> selected language (unknown texts stay English)."""
    if _lang == "en" or not s:
        return s
    v = D.get(s)
    if v and v[IDX[_lang]]:
        return v[IDX[_lang]]
    m = re.match(r"Beginning not yet extracted \((\d+) parts\)", s)
    if m:
        return {"de": "Anfang noch nicht ausgepackt (%s Teile) - wird beim Produzieren geholt", "fr": "Début pas encore extrait (%s parties) - récupéré lors de la production", "ja": "冒頭は未展開（%s個）- 作成時に取得"}[_lang] % m.group(1)
    for k in _START:
        if s.startswith(k) and s != k:
            head = (_START_TEXT.get(k) or D.get(k) or (k, k, k))[IDX[_lang]] or k
            return head + ", ".join(tr(x) for x in s[len(k):].split(", "))
    p = _PFX.get(s.split(" ", 1)[0] + " ") if " " in s else None
    return p[IDX[_lang]] + s.split(" ", 1)[1] if p else s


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
