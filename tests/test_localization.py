import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LOCALE_DIR = ROOT / "addon" / "locale"
DOC_DIR = ROOT / "addon" / "doc"
VERSION_REPORT = "Unigram version: {unigramVersion}.\nUnigramPlus version: {addonVersion}."
VERSION_WINDOW_DESCRIPTION = "Open Unigram and UnigramPlus version information in a read-only window"
AUTO_FOCUS_LABEL = "Automatically move focus to the chat list when Unigram starts"
NAVIGATION_MENU_UNAVAILABLE = "Navigation menu not available"
OPEN_SETTINGS_DESCRIPTION = "Open Unigram settings"
SETTINGS_UNAVAILABLE = "Settings not available"
SWITCH_RECORDING_DESCRIPTION = "Switch between recording voice and video messages"
BUTTON_NOT_FOUND = "Button not found"
# The message field's name, as LINE MR names LINE's (5.8.7).
MESSAGE_TO = "Message to %s"
# While replying: zh_TW "回覆 小明" rather than "回覆, 傳訊息給 小明".
REPLY_TO = "Reply to %s"
MESSAGE_FIELD_CHAT_LABEL = (
	"Announce the chat or topic a message will be sent to in the message edit field. "
	"When unchecked, version 5.4 behavior is used and the field is announced without it"
)
RELEASE_CHANGELOG = (
	"""- Ctrl+Shift+R is a new shortcut that moves the focus to the record button and switches it between voice and video messages.
- Removed Alt+P and Alt+E: use Unigram's own Ctrl+Shift+Space to play or pause the audio player in Unigram 13.0 and later, and Ctrl+Shift+W to close it in Unigram 11.14.1 and later.
- The "Attach file" shortcut is now Alt+Shift+A, because Unigram 13.0 and later use Ctrl+Shift+A to play the previous voice message or song in the audio player.
- The "Interface language in Unigram" list now has Portuguese (Brazil), Portuguese (Portugal) and Nepali, and a Portuguese choice saved before carries over.
- In Unigram 13.0 and later, a message whose file is downloading or uploading again starts with how far it is, such as "5.0 / 50.0 MB", or with a percentage for photos and streamed videos.
- The progress of a download started with Space is announced while the focus stays on the message, and the file transfer progress interval now counts from the last percentage announced.
- In Unigram 13.3 and later, Space on a message goes to Unigram, which plays or opens its media itself and opens the link of a link preview; UnigramPlus still handles Space on albums and round video messages.
- The message edit field is now announced with the chat or forum topic the message will be sent to, such as "Message to Alice"; this can be turned off in the UnigramPlus settings.
- Alt+M (navigation menu), Alt+Shift+M (Unigram settings), Alt+1 in the settings and other shortcuts that look for Unigram's buttons, such as Ctrl+Shift+R and Alt+Shift+A, now also work in Unigram 13.3 and later.
- Updated the Polish and Vietnamese translations."""
)
INTERFACE_LANGUAGE_LABEL = "Interface language in Unigram:"
TRANSFER_INTERVAL_LABEL = "File transfer progress announcement interval (percent):"
PERCENT = "%d percent"


def _interface_language_names():
	"""The language names cnf.listLanguages shows, as msgids."""
	module = ast.parse((ROOT / "addon" / "appModules" / "cnf.py").read_text(encoding="utf-8-sig"))
	(languages,) = [
		node.value
		for node in module.body
		if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "listLanguages"
	]
	return {call.args[0].value for call in languages.values}


def _quoted_label(entries):
	"""How a manual or changelog quotes the setting: its label without the colon."""
	return entries[INTERFACE_LANGUAGE_LABEL].strip().rstrip(":：.").strip()
PREVIOUS_RELEASE_CHANGELOG = (
	"""- Space plays, opens and downloads the media of a message again in Unigram 13.0 and later, including voice messages.
- Space no longer opens stickers or link previews in Unigram 13.0.1 and later.
- Right and Left Arrow on a message with several attachments announce each photo, video, file or song again in Unigram 13.0 and later.
- Ctrl+Space now also selects chats in the chat list: the first press starts selection mode from the chat's context menu, and each press after that selects or unselects the focused chat.
- Alt+Shift+M is a new shortcut that opens Unigram's settings in Unigram 13.1 and later and moves the focus to the top of the settings."""
)
RECORDING_NOTIFICATION_LABEL = "Notification when a voice message recording starts or is sent:"

# The voice recording feature bullet said canceling was accompanied by a sound
# until Unigram 13.0 started announcing a canceled recording itself. Keyed by
# manual language; the root readme.md mirrors the English one.
RECORDING_CANCELED_FEATURE = {
	"en": "Recording, sending and canceling",
	"NE": "रेकर्ड गर्ने, पठाउने र रद्दगर्दा",
	"ar": "وإلغاء تسجيلها",
	"es": "envío y cancelación de mensajes de voz",
	"fa": "ضبط، ارسال و لغو ضبط",
	"fr": "l'envoi et l'annulation de l'enregistrement",
	"hr": "Snimanje, slanje i otkazivanje",
	"pt_BR": "gravar, enviar e cancelar",
	"pt_PT": "gravar, enviar e cancelar",
	"ro": "trimiterea și anularea înregistrării",
	"ru": "Запись, отправка и отмена записи",
	"sr": "i otkazivanje snimanja popraćeni",
	"tr": "kayıt iptaline farklı sesler",
	"uk": "Запис, надсилання та скасування запису",
	"zh_CN": "录制、发送和取消语音消息",
	"zh_TW": "錄製、傳送與取消語音訊息",
}

# The call duration feature bullet each manual carried before Unigram 12.10
# started announcing it natively. Keyed by manual language; the root readme.md
# mirrors the English one.
CALL_DURATION_FEATURE = {
	"en": "the duration of this call is announced",
	"NE": "कलको अवधि समेत घोषणा",
	"ar": "يتم الإعلان عن مدة هذه المكالمة",
	"es": "se anuncia la duración de dicha llamada",
	"fa": "مدت زمان این تماس اعلام می شود",
	"fr": "la durée de celui-ci est annoncée",
	"hr": "najavljuje se trajanje tog poziva",
	"pt_BR": "a duração dessa chamada é anunciada",
	"pt_PT": "a duração dessa chamada é anunciada",
	"ro": "se anunță durata acestui apel",
	"ru": "объявляется продолжительность этого звонка",
	"sr": "objavljuje se trajanje tog poziva",
	"tr": "bu çağrının süresi duyulur",
	"uk": "озвучується тривалість цьього дзвінка",
	# Chinese stated it inside a combined sentence, so the removed words are the marker.
	"zh_CN": "通话消息",
	"zh_TW": "通話訊息",
}

# Only active runtime strings belong here. Historical release notes and removed
# features may correctly be absent from the newest translator-maintained catalogs.
REQUIRED_TRANSLATIONS = {
	"Interface language in Unigram:",
	"Speak the type of chat in the chat list:",
	AUTO_FOCUS_LABEL,
	NAVIGATION_MENU_UNAVAILABLE,
	OPEN_SETTINGS_DESCRIPTION,
	SETTINGS_UNAVAILABLE,
	SWITCH_RECORDING_DESCRIPTION,
	BUTTON_NOT_FOUND,
	MESSAGE_TO,
	REPLY_TO,
	MESSAGE_FIELD_CHAT_LABEL,
	# Ctrl+Shift+R says these during a recording; only pl and vi had them before 5.8.7.
	"Recording a voice message",
	"Recording a video message",
	"Say the sender's name in:",
	RECORDING_NOTIFICATION_LABEL,
	"Select the progress bar notification level:",
	"File transfer progress announcement interval (percent):",
	"Rich message",
	"Move to the next or previous chat with unread mentions",
	"No more chats with unread mentions in this direction",
	"No search results",
	"Toggle whether message headers are announced before or after the message content",
	"Message headers will be announced after the message content",
	"Message headers will be announced before the message content",
	"Announce message headers after the message content",
	"Play a sound when reaching the end of a chat",
	VERSION_WINDOW_DESCRIPTION,
	VERSION_REPORT,
	# Every language name in the "Interface language in Unigram" list (5.8.7).
	*_interface_language_names(),
}


def _parse_po(path: Path, obsolete: bool = False) -> dict[str, str]:
	"""Return singular gettext entries without external dependencies.

	Obsolete (#~) entries are left out unless ``obsolete`` asks for them.
	"""
	entries: dict[str, str] = {}
	msgid_parts: list[str] = []
	msgstr_parts: list[str] = []
	state = None

	def finish_entry():
		if msgid_parts:
			entries["".join(msgid_parts)] = "".join(msgstr_parts)

	for line in path.read_text(encoding="utf-8").splitlines() + [""]:
		if not line:
			finish_entry()
			msgid_parts.clear()
			msgstr_parts.clear()
			state = None
			continue
		if line.startswith("#~"):
			if not obsolete:
				continue
			line = line[2:].lstrip()
		if line.startswith("msgid "):
			msgid_parts.append(ast.literal_eval(line[6:]))
			state = "msgid"
		elif line.startswith("msgstr "):
			msgstr_parts.append(ast.literal_eval(line[7:]))
			state = "msgstr"
		elif line.startswith('"') and state == "msgid":
			msgid_parts.append(ast.literal_eval(line))
		elif line.startswith('"') and state == "msgstr":
			msgstr_parts.append(ast.literal_eval(line))
	return entries


def test_required_strings_are_translated_in_every_locale():
	locale_dirs = sorted(path for path in LOCALE_DIR.iterdir() if path.is_dir())
	assert len(locale_dirs) == 20
	for locale_dir in locale_dirs:
		entries = _parse_po(locale_dir / "LC_MESSAGES" / "nvda.po")
		missing = sorted(key for key in REQUIRED_TRANSLATIONS if not entries.get(key))
		assert not missing, f"{locale_dir.name} has missing translations: {missing}"
		for placeholder in ("{unigramVersion}", "{addonVersion}"):
			assert placeholder in entries[VERSION_REPORT], (
				f"{locale_dir.name} version report is missing {placeholder}"
			)
		assert "\n" in entries[VERSION_REPORT], (
			f"{locale_dir.name} version report does not put UnigramPlus on a new line"
		)


def test_release_version_is_587():
	build_vars = (ROOT / "buildVars.py").read_text(encoding="utf-8")
	pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
	lockfile = (ROOT / "uv.lock").read_text(encoding="utf-8")

	assert 'addon_version="5.8.7"' in build_vars
	assert 'addon_lastTestedNVDAVersion="2026.3.0"' in build_vars
	assert 'version = "5.8.7"' in pyproject
	assert 'name = "unigramplus"\nversion = "5.8.7"' in lockfile

	# addon/manifest.ini is a gitignored build artifact and may be stale, so the
	# template is what gets checked: it is what carries addon_version into the build.
	template = (ROOT / "manifest.ini.tpl").read_text(encoding="utf-8")
	assert "version = {addon_version}" in template


def test_catalogs_keep_the_587_translation_metadata():
	for locale_dir in sorted(path for path in LOCALE_DIR.iterdir() if path.is_dir()):
		catalog_path = locale_dir / "LC_MESSAGES" / "nvda.po"
		catalog = catalog_path.read_text(encoding="utf-8")
		assert '"Project-Id-Version: UnigramPlus 5.8.7\\n"' in catalog


def test_current_release_changelog_comes_from_the_changelog_source():
	changelog = (ROOT / "changelog.py").read_text(encoding="utf-8")
	namespace = {}
	exec(compile(changelog, "changelog.py", "exec"), namespace)

	assert namespace["value"] == RELEASE_CHANGELOG
	for marker in ("Ctrl+Shift+R", "Alt+P", "Alt+E", "Ctrl+Shift+Space", "Unigram 13.0", "Ctrl+Shift+W", "Unigram 11.14.1", "Alt+Shift+A", "Ctrl+Shift+A", "Unigram 13.3", "Message to Alice", "Alt+M", "Alt+Shift+M", "Alt+1", "Polish and Vietnamese"):
		assert marker in changelog, marker


def test_every_catalog_translates_the_current_release_changelog():
	for locale_dir in sorted(path for path in LOCALE_DIR.iterdir() if path.is_dir()):
		entries = _parse_po(locale_dir / "LC_MESSAGES" / "nvda.po")
		assert entries.get(RELEASE_CHANGELOG), locale_dir.name
		assert entries[RELEASE_CHANGELOG].count("\n") == 9, locale_dir.name
		first, second, third, fourth, fifth, sixth, seventh, eighth, ninth, _tenth = entries[RELEASE_CHANGELOG].split("\n")
		# Unigram 13.3 (7c2185cdb) put each page's controls in an element of the page.
		for marker in ("13.3", "Alt+M", "Alt+Shift+M", "Alt+1", "Ctrl+Shift+R"):
			assert marker in ninth, (locale_dir.name, marker)
		# The message field line quotes the field's name as the catalog translates it.
		assert entries[MESSAGE_TO] % "Alice" in eighth, locale_dir.name
		assert "UnigramPlus" in eighth, locale_dir.name
		# The language list line quotes the setting as the catalog names it.
		assert _quoted_label(entries) in fourth, locale_dir.name
		# Unigram 13.0 moved the "5.0 / 50.0 MB" Subtitle inside the file's button.
		for marker in ("13.0", "5.0 / 50.0 MB"):
			assert marker in fifth, (locale_dir.name, marker)
		assert "5.0 / 50.0 MB" not in sixth and "13.0" not in sixth, locale_dir.name
		# Unigram 13.3 (e52878f8f) presses a message's content on Space itself.
		assert "13.3" in seventh and "UnigramPlus" in seventh, locale_dir.name
		# Ctrl+Shift+R is new and needs no particular Unigram version.
		assert "Ctrl+Shift+R" in first and "13." not in first, locale_dir.name
		# Unigram's own replacements and the versions that have them, from its source:
		# MediaPlayPause since 13.0 (3c670c09d), MediaStop since 11.14.1 (6b585cbaa).
		for marker in ("Alt+P", "Alt+E", "Ctrl+Shift+Space", "13.0", "Ctrl+Shift+W", "11.14.1"):
			assert marker in second, (locale_dir.name, marker)
		# Unigram 13.0 took Ctrl+Shift+A for MediaPrevious.
		for marker in ("Alt+Shift+A", "Ctrl+Shift+A", "13.0"):
			assert marker in third, (locale_dir.name, marker)
		# The 5.8.6 notes stay translated in each catalog's history. Poedit keeps
		# them as an obsolete entry once changelog.py moves on.
		history = _parse_po(locale_dir / "LC_MESSAGES" / "nvda.po", obsolete=True)
		assert history.get(PREVIOUS_RELEASE_CHANGELOG), locale_dir.name


def test_the_italian_selected_state_is_italian_only():
	"""It is said before selected messages and chats; it used to end in "Виділено"."""
	entries = _parse_po(LOCALE_DIR / "it" / "LC_MESSAGES" / "nvda.po")

	assert entries["Selected"] == "Selezionato"


def test_the_english_manual_carries_the_current_release():
	for manual in (ROOT / "readme.md", DOC_DIR / "en" / "readme.md"):
		text = manual.read_text(encoding="utf-8")
		version_587 = text.index("5.8.7")
		section_587 = text[version_587:text.index("5.8.6", version_587)]
		assert section_587.count("\n* ") == 11, manual
		assert "UnigramPlusRussianMod" in section_587, manual
		assert "Alt+1 in the settings and other shortcuts that look for Unigram's buttons" in section_587, manual
		assert "now also work in Unigram 13.3 and later, where they did nothing" in section_587, manual
		assert '"Message to Alice", as the LINE MR add-on does in LINE' in section_587, manual
		assert "In a forum topic it names the topic" in section_587, manual
		assert 'While replying it says "Reply to Alice" instead' in section_587, manual
		assert "among the behaviors added after version 5.4" in section_587, manual
		assert '"5.0 / 50.0 MB"' in section_587 and '"1:23 / 3:45"' in section_587, manual
		assert f'"{TRANSFER_INTERVAL_LABEL.rstrip(":")}" setting' in section_587, manual
		assert '"0 percent"' in section_587, manual
		assert '"Interface language in Unigram" list' in section_587, manual
		assert "Portuguese (Brazil) and Portuguese (Portugal)" in section_587, manual
		assert "Slovak is now chosen by default" in section_587, manual
		assert "Unigram 12.10" in section_587, manual
		assert f'"{BUTTON_NOT_FOUND}"' in section_587, manual
		assert "would send it" in section_587, manual
		assert "Ctrl+Shift+Space plays or pauses" in section_587, manual
		assert "Ctrl+Shift+W closes the audio player in Unigram 11.14.1" in section_587, manual
		assert "from Ctrl+Shift+A to Alt+Shift+A" in section_587, manual
		assert "Ctrl+Shift+D" in section_587, manual
		assert "Ctrl+O" in section_587, manual
		assert "In Unigram 13.3 and later, Space on a message goes to Unigram" in section_587, manual
		assert "link preview now opens the link" in section_587, manual
		assert "album or a round video message" in section_587, manual
		assert "Polish and Vietnamese" in section_587, manual
		version_586 = text.index("5.8.6")
		section_586 = text[version_586:text.index("5.8.5", version_586)]
		assert section_586.count("\n* ") == 6, manual
		assert "Unigram 13.0.1" in section_586, manual
		assert "voice-to-text button" in section_586, manual
		assert "Unigram 13.1.1" in section_586, manual
		assert "Escape" in section_586, manual
		assert "stickers or link previews" in section_586, manual
		assert "Right and Left Arrow" in section_586, manual
		assert '"Медіа"' in section_586, manual
		assert "Ctrl+Space now also works in the chat list" in section_586, manual
		assert '"Selected"' in section_586, manual
		assert "Alt+Shift+M" in section_586, manual
		assert "UnigramPlusRussianMod" in section_586, manual
		assert "Add account" in section_586, manual
		assert f'"{SETTINGS_UNAVAILABLE}"' in section_586, manual
		version_585 = text.index("5.8.5")
		section_585 = text[version_585:text.index("5.8.4", version_585)]
		assert section_585.count("\n* ") == 5, manual
		assert "Alt+M" in section_585, manual
		assert "Unigram 13.1" in section_585, manual
		assert "toggle button" in section_585, manual
		assert "Ctrl+Space" in section_585, manual
		assert "Unigram 13.1.1" in section_585, manual
		assert "no Select command" in section_585, manual
		assert "Space and Enter on a message" in section_585, manual
		assert "Backspace" in section_585, manual
		assert f'"{NAVIGATION_MENU_UNAVAILABLE}"' in section_585, manual
		assert "NVDA 2026.3" in section_585, manual
		assert "Polish and Vietnamese" in section_585, manual
		version_584 = text.index("5.8.4")
		section_584 = text[version_584:text.index("5.8.3", version_584)]
		assert section_584.count("\n* ") == 2, manual
		assert f'"{AUTO_FOCUS_LABEL}"' in section_584, manual
		assert "invite link" in section_584, manual
		assert "Since version 5.6.1" in section_584, manual
		assert "Vietnamese translation" in section_584, manual
		version_583 = text.index("5.8.3")
		section_583 = text[version_583:text.index("5.8.2", version_583)]
		assert section_583.count("\n* ") == 4, manual
		assert "version 4.8.0" in section_583, manual
		assert "Unigram 13.0" in section_583, manual
		assert "Emoji, GIFs and Stickers" in section_583, manual
		assert "Alt+1" in section_583, manual
		assert "Unigram 9.5" in section_583, manual
		assert "version 5.2.0" in section_583, manual
		assert "Polish and Vietnamese" in section_583, manual
		version_582 = text.index("5.8.2")
		version_581 = text.index("5.8.1", version_582)
		section_582 = text[version_582:version_581]
		assert section_582.count("\n* ") == 4, manual
		assert "WinUI 3" in section_582, manual
		assert "Since version 5.5.6" in section_582, manual
		assert "Telegram Desktop add-on" in section_582, manual
		assert "Unigram 13.0" in section_582, manual
		assert RECORDING_NOTIFICATION_LABEL.rstrip(":") in section_582, manual
		assert "Polish and Vietnamese" in section_582, manual
		version_581 = text.index("5.8.1")
		version_580 = text.index("5.8.0", version_581)
		section_581 = text[version_581:version_580]
		section_580 = text[version_580:text.index("5.7.3", version_580)]
		assert section_581.count("\n* ") == 4, manual
		assert "call duration workaround" in section_581, manual
		assert "utils.security" in section_581, manual
		assert section_580.count("\n* ") == 10, manual
		assert "main loop" in section_580, manual
		assert "version 5.4" in section_580, manual


def test_every_localized_manual_has_587_586_585_584_583_582_581_and_580_changelogs():
	manuals = [ROOT / "readme.md", *sorted(DOC_DIR.glob("*/readme.md"))]
	assert len(manuals) == 17
	for manual in manuals:
		text = manual.read_text(encoding="utf-8")
		language = manual.parent.name
		if manual == ROOT / "readme.md" or language == "en":
			entries = {
				AUTO_FOCUS_LABEL: AUTO_FOCUS_LABEL,
				NAVIGATION_MENU_UNAVAILABLE: NAVIGATION_MENU_UNAVAILABLE,
				OPEN_SETTINGS_DESCRIPTION: OPEN_SETTINGS_DESCRIPTION,
				SETTINGS_UNAVAILABLE: SETTINGS_UNAVAILABLE,
				SWITCH_RECORDING_DESCRIPTION: SWITCH_RECORDING_DESCRIPTION,
				BUTTON_NOT_FOUND: BUTTON_NOT_FOUND,
				INTERFACE_LANGUAGE_LABEL: INTERFACE_LANGUAGE_LABEL,
				TRANSFER_INTERVAL_LABEL: TRANSFER_INTERVAL_LABEL,
				PERCENT: PERCENT,
				MESSAGE_TO: MESSAGE_TO,
				REPLY_TO: REPLY_TO,
				"Editing": "Editing",
				"Selected": "Selected",
			}
		else:
			# Only the Nepali manual folder is named differently from its catalog.
			catalog = LOCALE_DIR / {"NE": "ne"}.get(language, language) / "LC_MESSAGES" / "nvda.po"
			entries = _parse_po(catalog)
		version_587 = text.index("5.8.7")
		section_587 = text[version_587:text.index("5.8.6", version_587)]
		assert section_587.count("\n* ") == 11, manual
		(
			record_note, removed_note, attach_note, list_note, language_note, transfer_note, space_note,
			unigram_space_note, message_field_note, pages_note,
		) = section_587.split("\n* ")[1:11]
		# Unigram 13.3 (7c2185cdb) put each page's controls in an element of the page.
		for marker in ("13.3", "Alt+M", "Alt+Shift+M", "Alt+1", "Ctrl+Shift+R", "Alt+Shift+A", "UnigramPlus"):
			assert marker in pages_note, (manual, marker)
		# The message field note quotes the field's names and "Editing" as the
		# catalog translates them, and credits LINE MR.
		for marker in (entries[MESSAGE_TO] % "Alice", entries[REPLY_TO] % "Alice", entries["Editing"], "LINE MR", "5.4"):
			assert marker in message_field_note, (manual, marker)
		# Unigram 13.3 (e52878f8f) presses a message's content on Space itself;
		# the add-on keeps albums and round video messages.
		for marker in ("13.3", "GIF", "UnigramPlus", "Escape" if language != "fr" else "Échap"):
			marker = "Esc" if language in ("zh_CN", "zh_TW") and marker == "Escape" else marker
			assert marker in unigram_space_note, (manual, marker)
		# Unigram 13.0 moved the progress inside the file's button.
		for marker in ("13.0", "5.0 / 50.0 MB", "1:23 / 3:45", "UnigramPlus"):
			assert marker in transfer_note, (manual, marker)
		# The Space note names the interval setting and "0 percent" as the catalog does.
		assert entries[TRANSFER_INTERVAL_LABEL].strip().rstrip(":：").strip() in space_note, manual
		assert entries[PERCENT] % 0 in space_note, manual
		# The language list note quotes the setting as the catalog names it.
		assert _quoted_label(entries) in language_note, manual
		assert "Unigram" in language_note and "NVDA" in language_note, manual
		for marker in ("Ctrl+Shift+R", "UnigramPlusRussianMod", "12.10"):
			assert marker in record_note, (manual, marker)
		# It quotes what is said without a record button, as the catalog translates it.
		assert entries[BUTTON_NOT_FOUND].rstrip(".") in record_note, manual
		for marker in ("Alt+P", "Alt+E", "Ctrl+Shift+Space", "13.0", "Ctrl+Shift+W", "11.14.1"):
			assert marker in removed_note, (manual, marker)
		for marker in ("Ctrl+Shift+A", "Alt+Shift+A", "13.0", "Ctrl+Shift+D", "Ctrl+O"):
			assert marker in attach_note, (manual, marker)
		for marker in ("Ctrl+Shift+Space", "Ctrl+Shift+W", "Ctrl+Shift+A", "Ctrl+Shift+D"):
			assert marker in list_note, (manual, marker)
		# The shortcut table names Ctrl+Shift+R as the catalog describes the script.
		row = f"| **Ctrl+Shift+R** | UnigramPlus | {entries[SWITCH_RECORDING_DESCRIPTION]} |"
		assert text.count(row) == 1, manual
		assert text.index(row) < text.index("<!-- shortcut-table-end -->"), manual
		version_586 = text.index("5.8.6")
		section_586 = text[version_586:text.index("5.8.5", version_586)]
		assert section_586.count("\n* ") == 6, manual
		# Space, Escape and the arrows are named in each language's own words.
		# The album note quotes the placeholder word the add-on used to say.
		for marker in ("13.0", "13.0.1", "13.1.1", "GIF", "UnigramPlus", "Медіа", "Ctrl+Space"):
			assert marker in section_586, (manual, marker)
		# The chat-list note quotes what is said before a selected chat, as the
		# catalog translates it.
		chat_list_note = section_586.split("\n* ")[5]
		assert "Ctrl+Space" in chat_list_note, manual
		assert entries["Selected"].rstrip(".") in chat_list_note, manual
		# The Alt+Shift+M note quotes what is said without a Settings tab.
		settings_note = section_586.split("\n* ")[6]
		for marker in ("Alt+Shift+M", "13.1", "UnigramPlusRussianMod"):
			assert marker in settings_note, (manual, marker)
		assert entries[SETTINGS_UNAVAILABLE].rstrip(".") in settings_note, manual
		# The shortcut table names it as the catalog describes the script.
		row = f"| **ALT+Shift+M** | UnigramPlus | {entries[OPEN_SETTINGS_DESCRIPTION]} |"
		assert text.count(row) == 1, manual
		assert text.index(row) < text.index("<!-- shortcut-table-end -->"), manual
		version_585 = text.index("5.8.5")
		section_585 = text[version_585:text.index("5.8.4", version_585)]
		assert section_585.count("\n* ") == 5, manual
		# Single keys such as Backspace are named in each language's own words.
		for marker in ("Alt+M", "13.1", "Ctrl+Space", "13.1.1", "2026.3"):
			assert marker in section_585, (manual, marker)
		# Each manual quotes the message Alt+M spoke, as its catalog translates it.
		assert entries[NAVIGATION_MENU_UNAVAILABLE].rstrip(".") in section_585, manual
		version_584 = text.index("5.8.4")
		section_584 = text[version_584:text.index("5.8.3", version_584)]
		assert section_584.count("\n* ") == 2, manual
		assert "5.6.1" in section_584, manual
		# Each manual names the setting as its language's catalog translates it.
		assert entries[AUTO_FOCUS_LABEL] in section_584, manual
		version_583 = text.index("5.8.3")
		section_583 = text[version_583:text.index("5.8.2", version_583)]
		assert section_583.count("\n* ") == 4, manual
		for marker in ("4.8.0", "13.0", "Alt+1", "GIF", "9.5", "5.2.0"):
			assert marker in section_583, (manual, marker)
		assert "Enter" in section_583 or "Entrée" in section_583, manual
		version_582 = text.index("5.8.2")
		section_582 = text[version_582:text.index("5.8.1", version_582)]
		assert section_582.count("\n* ") == 4, manual
		for marker in ("WinUI 3", "5.5.6", "IME", "UWP", "Telegram Desktop", "13.0", "Ctrl+D"):
			assert marker in section_582, (manual, marker)
		version_581 = text.index("5.8.1")
		version_580 = text.index("5.8.0", version_581)
		version_573 = text.index("5.7.3", version_580)
		assert text[version_581:version_580].count("\n* ") == 4, manual
		assert text[version_580:version_573].count("\n* ") == 10, manual
		assert "12.10" in text[version_581:version_580], manual
		assert "utils.security" in text[version_581:version_580], manual


def test_the_call_duration_workaround_is_gone_everywhere():
	"""Unigram 12.10 names the duration itself, so the add-on must not add it."""
	source = (ROOT / "addon" / "appModules" / "unigram.py").read_text(encoding="utf-8-sig")
	assert "Checking if a message is a call" not in source

	for manual in [ROOT / "readme.md", *sorted(DOC_DIR.glob("*/readme.md"))]:
		language = "en" if manual.parent == ROOT else manual.parent.name
		text = manual.read_text(encoding="utf-8")
		# Everything before the current release notes: the feature list, the
		# shortcut tables and every historical changelog entry. The phrase only
		# ever appeared in the feature list, so it must not appear here at all.
		# The 5.8.1 notes themselves do describe the removal, in Chinese using
		# the same words, which is why they are excluded.
		assert CALL_DURATION_FEATURE[language] not in text[:text.index("5.8.1")], manual


def test_feature_lists_leave_canceled_recordings_to_unigram():
	"""Unigram 13.0 announces a canceled recording, so the add-on no longer claims to."""
	for manual in [ROOT / "readme.md", *sorted(DOC_DIR.glob("*/readme.md"))]:
		language = "en" if manual.parent == ROOT else manual.parent.name
		text = manual.read_text(encoding="utf-8")
		# The feature list ends at the first ### heading. Older release notes,
		# which some manuals keep above 5.8.2, still describe the sound.
		features = text[:text.index("###")]
		assert RECORDING_CANCELED_FEATURE[language] not in features, manual
		assert "Unigram 13.0" in features, manual


def test_every_localized_manual_has_573_through_559_and_updated_558_changelogs():
	manuals = [ROOT / "readme.md", *sorted(DOC_DIR.glob("*/readme.md"))]
	assert len(manuals) == 17
	for manual in manuals:
		text = manual.read_text(encoding="utf-8")
		version_573 = text.index("5.7.3")
		version_572 = text.index("5.7.2", version_573)
		version_571 = text.index("5.7.1", version_572)
		version_570 = text.index("5.7.0", version_571)
		version_569 = text.index("5.6.9", version_570)
		version_568 = text.index("5.6.8", version_569)
		version_567 = text.index("5.6.7", version_568)
		version_566 = text.index("5.6.6", version_567)
		version_565 = text.index("5.6.5", version_566)
		version_564 = text.index("5.6.4", version_565)
		version_563 = text.index("5.6.3", version_564)
		version_562 = text.index("5.6.2", version_563)
		version_561 = text.index("5.6.1", version_562)
		version_560 = text.index("5.6.0", version_561)
		version_559 = text.index("5.5.9", version_560)
		version_558 = text.index("5.5.8", version_559)
		section_573 = text[version_573:version_572]
		section_572 = text[version_572:version_571]
		section_571 = text[version_571:version_570]
		section_570 = text[version_570:version_569]
		section_569 = text[version_569:version_568]
		section_568 = text[version_568:version_567]
		section_567 = text[version_567:version_566]
		section_566 = text[version_566:version_565]
		section_565 = text[version_565:version_564]
		section_564 = text[version_564:version_563]
		section_563 = text[version_563:version_562]
		section_562 = text[version_562:version_561]
		section_561 = text[version_561:version_560]
		section_560 = text[version_560:version_559]
		assert section_573.count("\n* ") == 1, manual
		assert "NVDA+Alt+V" in section_573, manual
		assert section_572.count("\n* ") == 1, manual
		assert "NVDA+Alt+V" in section_572, manual
		assert section_571.count("\n* ") == 1, manual
		assert "12.10.2" in section_571, manual
		assert section_570.count("\n* ") == 2, manual
		assert "12.10.1+" in section_569, manual
		assert section_569.count("\n* ") == 5, manual
		assert "Alt+C" in section_568, manual
		assert "WhatsApp Enhancer" in section_568, manual
		assert section_568.count("\n* ") == 1, manual
		assert "NVDA+Alt+V" in section_567, manual
		assert "Shift+Delete" in section_567 or "Shift+Suppr" in section_567, manual
		assert section_567.count("\n* ") == 2, manual
		assert "NVDA+Shift+V" in section_566 or "NVDA+Maj+V" in section_566, manual
		assert "12.9.1" in section_566, manual
		assert section_566.count("\n* ") == 3, manual
		assert "Enter" in section_565 or "Entrée" in section_565, manual
		assert "Alt+Shift+R" in section_565 or "Alt+Maj+R" in section_565, manual
		assert "Alt+C" in section_565, manual
		assert section_565.count("\n* ") == 3, manual
		assert "Shift+Delete" in section_564, manual
		assert "Alt+2" in section_564, manual
		assert "Alt+C" in section_564, manual
		assert "12.9" in section_564, manual
		assert section_564.count("\n* ") == 6, manual
		assert "NVDA" in section_563, manual
		assert "Alt+[" in section_563, manual
		assert section_563.count("\n* ") == 3, manual
		assert "Ctrl+Alt+Left/Right" in section_562, manual
		assert "Alt+I" in section_562, manual
		assert "Alt+[" in section_562, manual
		assert section_562.count("\n* ") == 3, manual
		assert "Ctrl+Alt+Up/Down" in section_561, manual
		assert section_561.count("\n* ") == 3, manual
		assert "Ctrl+R" in section_560, manual
		assert section_560.count("\n* ") == 3, manual
		assert "Alt+C" in text[version_559:version_558], manual
		assert "GitHub" in text[version_558:text.find("5.5.7", version_558)], manual


def test_every_manual_still_documents_the_file_duration_it_does_announce():
	"""The audio file's own duration is a separate, still-present feature."""
	kept = {
		"en": "name and duration",
		"es": "nombre y duración",
		"fr": "son nom et sa durée",
		"hr": "naziv i trajanje",
		"ro": "numele și durata",
		"ru": "название и продолжительность",
		"uk": "назва і тривалість",
	}
	for language, phrase in kept.items():
		manual = ROOT / "readme.md" if language == "en" else DOC_DIR / language / "readme.md"
		assert phrase in manual.read_text(encoding="utf-8"), language


def test_removed_web_view_setting_is_absent_but_historical_changelogs_remain():
	setting = "Display message text in a web view when pressing Alt+C"
	runtime_hint = "Rich message. Press Alt+C to browse"
	for locale_dir in sorted(path for path in LOCALE_DIR.iterdir() if path.is_dir()):
		entries = _parse_po(locale_dir / "LC_MESSAGES" / "nvda.po")
		assert setting not in entries, locale_dir
		assert runtime_hint not in entries, locale_dir
	manuals = [ROOT / "readme.md", *sorted(DOC_DIR.glob("*/readme.md"))]
	for manual in manuals:
		text = manual.read_text(encoding="utf-8")
		section_564 = text[text.index("5.6.4"):text.index("5.6.3", text.index("5.6.4"))]
		section_559 = text[text.index("5.5.9"):text.index("5.5.8", text.index("5.5.9"))]
		assert "Alt+C" in section_564, manual
		assert "Alt+C" in section_559, manual
