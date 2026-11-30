from  configobj  import  ConfigObj
from configobj.validate import Validator
import os
import globalVars
import languageHandler
import addonHandler
addonHandler.initTranslation()

# The language Unigram's interface is in, which picks the phrases in data.py that
# UnigramPlus looks for in Unigram's text. In alphabetical order of the English names.
listLanguages = {
	"ar": _("Arabic"),
	"be": _("Belarusian"),
	"my": _("Burmese"),
	"zh_CN": _("Chinese (Simplified)"),
	"zh_TW": _("Chinese (Traditional)"),
	"hr": _("Croatian"),
	"cs": _("Czech"),
	"en": _("English"),
	"fi": _("Finnish"),
	"fr": _("French"),
	"de": _("German"),
	"it": _("Italian"),
	"ne": _("Nepali"),
	"nb": _("Norwegian"),
	"fa": _("Persian"),
	"pl": _("Polish"),
	"pt_BR": _("Portuguese (Brazil)"),
	"pt_PT": _("Portuguese (Portugal)"),
	"ro": _("Romanian"),
	"ru": _("Russian"),
	"sr": _("Serbian"),
	"es": _("Spanish"),
	"tr": _("Turkish"),
	"uk": _("Ukrainian"),
	"vi": _("Vietnamese"),
}

# Keys that older versions saved and the list no longer has: Chinese was once a
# single "zh", and Slovak was stored under "sl", which is Slovenian's code, until 5.8.7.
_RENAMED_LANGUAGES = {
	"zh": "zh_TW",
	"sl": "sk",
}

def getDefaultLang():
	lang = languageHandler.getLanguage()
	if lang in listLanguages:
		return lang
	baseLang = lang.split("_")[0]
	return baseLang if baseLang in listLanguages else "en"

def migrateLanguage(saved, default):
	"""Map a saved interface language onto the current list.

	Portuguese was a single "pt" until 5.8.7. Both Portuguese entries use its
	phrases, so a saved "pt" becomes the variant NVDA itself uses, else Brazil's.
	Anything else the list does not have falls back to the default, so the
	settings panel can always show the saved choice.
	"""
	if saved in listLanguages:
		return saved
	if saved == "pt":
		return default if default in ("pt_BR", "pt_PT") else "pt_BR"
	renamed = _RENAMED_LANGUAGES.get(saved)
	if renamed in listLanguages:
		return renamed
	return default if default in listLanguages else "en"

lang = getDefaultLang()

spec = (
	f"lang = string(default={lang if lang in listLanguages else 'en'})",
	"voiceTypeAfterChatName = string(default=beforeName)",
	"autoFocusChatList = boolean(default=True)",
	"unreadBeforeMessageContent = boolean(default=True)",
	"voiceFolderNames = boolean(default=True)",
	"voiceMessageRecordingIndicator = string(default=audio)",
	"voicingPerformanceIndicators = string(default=upload_download)",
	"fileTransferProgressInterval = integer(default=1, min=1, max=100)",
	# One-shot marker so we can migrate users who had the old default of "none" to
	# the new "upload_download" mode the first time they launch 5.5.3.
	"voicingPerformanceIndicators_migrated_5_5_3 = boolean(default=False)",
	"audioPlaybackWhenDeleted = boolean(default=False)",
	"confirmation_at_deletion = boolean(default=False)",
	"actionDescriptionForLinks = boolean(default=True)",
	"voiceFullDescriptionOfLinkToYoutube = boolean(default=True)",
	"isAnnouncesAnswers = boolean(default=True)",
	"is_automatically_check_for_updates = boolean(default=True)",
	"isFixedToggleButton = boolean(default=False)",
	"saySenderName = string(default=none)",
	"messageHeaderAtTheEnd = boolean(default=False)",
	"voice_the_presence_of_a_reaction = boolean(default=True)",
	"report premium accounts = boolean(default=True)",
	"automatically announce new messages = boolean(default=False)",
	"automatically announce activity in chats = boolean(default=False)",
	"notify administrators in messages = boolean(default=True)",
	"action_when_pressing_up_arrow_in_text_field = string(default=normal)",
	"announce_endthe_message = boolean(default=True)",
	"play_end_of_chat_sound = boolean(default=True)",
	"play_typing_sound = boolean(default=True)",
	# Everything below was added after 5.4 and is on by default, so upgrading
	# changes nothing; each one can be turned off to get the older behavior back.
	# How the voice/video record button is announced (5.5.7).
	"voiceRecordingButtonLabel = string(default=withElapsedTime)",
	# Rich message detection for announcements and ALT+C (5.5.9).
	"richMessageSupport = boolean(default=True)",
	# Name the profile identity button after the chat instead of "Identity root" (5.5.6).
	"labelProfileIdentityButton = boolean(default=True)",
	# Say "Reply"/"Editing" in the message field instead of the usual prompt (5.5.5).
	"announceComposerState = boolean(default=True)",
	# Suppress the transient "list" announcement before a message (5.6.3).
	"suppressMessagesListAnnouncement = boolean(default=True)",
	# Announce the live state of the call Mute and Camera toggles (5.5.8).
	"announceCallControlState = boolean(default=True)",
	# Append the unread count when switching chat folders (5.7.0).
	"announceFolderUnreadCount = boolean(default=True)",
	# Name the message field after the chat it sends to, as LINE MR does (5.8.7).
	"announceMessageFieldChat = boolean(default=True)"
)

class cnf:
	def __init__(self):
		self.path = os.path.join(globalVars.appArgs.configPath, "UnigramPlus.ini")
		self.conf = ConfigObj(self.path, configspec=spec )
		validator = Validator()
		self.conf.validate(validator, copy=True)
		self.conf["lang"] = migrateLanguage(self.conf.get("lang"), getDefaultLang())
		self.conf.write()
	def get(self, key):
		return self.conf[key]
	def set(self, key, value):
		self.conf[key] = value
		self.conf.write()

try: conf = cnf()
except OSError:
	# Environmental failure (e.g. permissions, locked file, full disk): the
	# ini itself may still be valid, so don't destroy it - just propagate.
	raise
except Exception:
	# Anything else (parse/validation errors, unexpected values, etc.) means
	# the ini content itself is the problem: drop it and rebuild from defaults.
	from logHandler import log
	log.error("UnigramPlus.ini could not be loaded, recreating it with defaults", exc_info=True)
	path = os.path.join(globalVars.appArgs.configPath, "UnigramPlus.ini")
	if os.path.exists(path):
		os.remove(path)
	conf = cnf()
