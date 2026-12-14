from configobj import ConfigObj
from configobj.validate import Validator
import os
import globalVars
import languageHandler
import addonHandler
addonHandler.initTranslation()

lang = languageHandler.getLanguage().split("_")[0]

listLanguages = {
    "ar": _("Arabic"),
    "be": _("Belarus"),
    "cs": _("Czech"),
    "en": _("English"),
    "fr": _("French"),
    "fi": _("Finnish"),
    "sl": _("Slovak"),
    "nb": _("Norwegian"),
    "de": _("German"),
    "it": _("Italian"),
    "fa": _("Persian"),
    "pl": _("Polish"),
    "pt": _("Portuguese"),
    "ru": _("Russian"),
    "es": _("Spanish"),
    "tr": _("Turkish"),
    "uk": _("Ukrainian"),
    "hr": _("Croatian"),
    "sr": _("Serbian"),
    "zh": _("Chinese (Traditional)"),
    "ro": _("Romanian"),
}

spec = (
    f"lang = string(default='{lang if lang in listLanguages else 'en'}')",
    "voiceTypeAfterChatName = string(default='beforeName')",
    "unreadBeforeMessageContent = boolean(default=True)",
    "voiceFolderNames = boolean(default=True)",
    "voiceMessageRecordingIndicator = string(default='audio')",
    "voicingPerformanceIndicators = string(default='none')",
    "audioPlaybackWhenDeleted = boolean(default=False)",
    "confirmation_at_deletion = boolean(default=False)",
    "actionDescriptionForLinks = boolean(default=True)",
    "voiceFullDescriptionOfLinkToYoutube = boolean(default=True)",
    "isAnnouncesAnswers = boolean(default=True)",
    "is_automatically_check_for_updates = boolean(default=True)",
    "isFixedToggleButton = boolean(default=False)",
    "saySenderName = string(default='none')",
    "voice_the_presence_of_a_reaction = boolean(default=True)",
    "report premium accounts = boolean(default=True)",
    "automatically announce new messages = boolean(default=False)",
    "automatically announce activity in chats = boolean(default=False)",
    "notify administrators in messages = boolean(default=True)",
    "action_when_pressing_up_arrow_in_text_field = string(default='normal')",
    "announce_endthe_message = boolean(default=True)",
    # Play Typing.wav in a loop while the other side is typing in the open chat
    "play_typing_sound = boolean(default=True)",
    # Dodane postavke za najavu na popisu razgovora
    "announce_premium_accounts = boolean(default=True)",
    "announce_verified_accounts = boolean(default=True)",
    "announce_muted_chats = boolean(default=True)",
    "announce_pinned_chats = boolean(default=True)",
    # TRANSLATORS: Setting for announcing online status in chat list
    "announce_online_status = boolean(default=True)",
    # The label of the reply part of a message in Telegram Desktop, in its language, learned from the chats
    "telegram_desktop_reply_label = string(default='')",
    # The sender of one's own messages in Telegram Desktop ("Me"), in its language, learned from the chats
    "telegram_desktop_from_me = string(default='')",
    # Further words of Telegram Desktop's language learned from the chats: the read state of a read
    # message, and the labels of the name and of the delivery status of a chat in the chat list
    "telegram_desktop_seen = string(default='')",
    "telegram_desktop_chat_name_label = string(default='')",
    "telegram_desktop_chat_delivery_label = string(default='')",
    "telegram_desktop_chat_muted_label = string(default='')",
)

# Values that the builds of the fork (5.5-5.8.7, the same add-on id) saved and this version
# does not have, mapped to the closest value of this version. The fork renamed Chinese, Slovak
# and Portuguese, and its default progress bar mode is "upload_download".
_FORK_VALUES = {
    "lang": {"zh_CN": "zh", "zh_TW": "zh", "sk": "sl", "pt_BR": "pt", "pt_PT": "pt"},
    # Until now such a value acted as "all": only "none" turned the progress bars off
    "voicingPerformanceIndicators": {"upload_download": "all"},
    "action_when_pressing_up_arrow_in_text_field": {"to_last_focused_message": "to_messages"},
}

# The values each choice of the settings panel can have. The panel shows the label of the saved
# value, so an unknown one stopped the panel halfway, and NVDA showed what it had built over
# another settings panel. Any other value is replaced with the default from spec.
_CHOICES = {
    "lang": tuple(listLanguages),
    "voiceTypeAfterChatName": ("beforeName", "afterName", "don'tVoice"),
    "voiceMessageRecordingIndicator": ("none", "text", "audio"),
    "voicingPerformanceIndicators": ("all", "none"),
    "saySenderName": ("none", "sent", "received", "all"),
    "action_when_pressing_up_arrow_in_text_field": ("block", "normal", "to_messages"),
}


class cnf:
    def __init__(self):
        self.path = os.path.join(globalVars.appArgs.configPath, "UnigramPlus.ini")
        self.conf = ConfigObj(self.path, configspec=spec, encoding="utf-8")
        validator = Validator()
        self.conf.validate(validator, copy=True)
        if self._fix_unknown_choices():
            # Puts the defaults in place of the removed values
            self.conf.validate(validator, copy=True)
        # validate(copy=True) gives the file the encoding of the spec, which has none, and the file
        # was then written as ASCII, failing on any other letter
        self.conf.encoding = "utf-8"
        self.conf.write()

    def _fix_unknown_choices(self):
        """Maps the values of the fork and removes the other unknown ones. True if any was removed."""
        removed = False
        for key, allowed in _CHOICES.items():
            value = self.conf.get(key)
            value = _FORK_VALUES.get(key, {}).get(value, value)
            if value in allowed:
                self.conf[key] = value
            else:
                self.conf.pop(key, None)
                removed = True
        return removed
    
    def get(self, key, default=None):
        try:
            return self.conf[key]
        except KeyError:
            return default
    
    def set(self, key, value):
        self.conf[key] = value
        self.conf.write()

try: 
    conf = cnf()
except:
    path = os.path.join(globalVars.appArgs.configPath, "UnigramPlus.ini")
    if os.path.exists(path):
        os.remove(path)
    conf = cnf()