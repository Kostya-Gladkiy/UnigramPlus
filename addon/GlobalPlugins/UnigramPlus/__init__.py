# -*- coding: utf-8 -*-
import globalPluginHandler
import globalVars
import addonHandler
from scriptHandler import script
import api
import gui
from gui import guiHelper, nvdaControls
from gui.settingsDialogs import SettingsPanel
import wx
import urllib.request
import urllib.parse
import json
import re
import core
import globalVars
import os
addonHandler.initTranslation()
import languageHandler
import queueHandler
from utils.security import objectBelowLockScreenAndWindowsIsLocked
import threading, time, queue, random
from appModules.cnf import conf, listLanguages
from logHandler import log
from appModules.unigram import AppModule, Typing_sound_tracking
from ui import message

# Updates are taken from the GitHub releases of this repository over HTTPS.
# A release must have the .nvda-addon file attached; its tag is the version (e.g. "5.4.3")
# and its description is shown to the user as the list of changes.
UPDATE_REPO = "Kostya-Gladkiy/UnigramPlus"
UPDATE_API_URL = "https://api.github.com/repos/%s/releases/latest" % UPDATE_REPO

def _alert_dialog(text, caption, icon=wx.ICON_INFORMATION):
    # NVDA 2025.1 deprecated gui.messageBox in favour of MessageDialog.
    # Older NVDA versions have no MessageDialog, so they keep the message box.
    try:
        from gui.message import DialogType, MessageDialog
        from gui.guiHelper import wxCallOnMain
    except ImportError:
        gui.messageBox(text, caption, wx.OK | icon)
        return
    # MessageDialog.alert always shows a standard dialog. Build the same OK-only
    # dialog here so that a warning keeps its icon and sound.
    dialogType = DialogType.WARNING if icon == wx.ICON_WARNING else DialogType.STANDARD
    wxCallOnMain(lambda: MessageDialog(None, text, caption, dialogType).ShowModal())

def no_updates_dialog():
    # TRANSLATORS: Title for dialog when no updates are available
    _alert_dialog(_("No updates available"), _("UnigramPlus update"))

def _http_get(url, timeout=30):
    request = urllib.request.Request(url, headers={
        "User-Agent": "UnigramPlus-updater",
        "Accept": "application/vnd.github+json",
    })
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()

def _parse_version(text):
    """"5.4.10" -> (5, 4, 10), so that versions are compared as numbers.
    The old int("5.4.10".replace(".", "")) gave 5410, which is more than 550 for 5.5.0."""
    parts = []
    for piece in str(text).lstrip("vV").split("."):
        # Only take the leading digits of each segment, so a prerelease suffix
        # like "10-rc1" parses as 10, not as 101.
        match = re.match(r"\d+", piece)
        parts.append(int(match.group()) if match else 0)
    return tuple(parts) if parts else (0,)

def _addon_asset_url(release):
    # Only accept HTTPS download URLs served by GitHub itself, so a compromised
    # or spoofed API response can't redirect the installer to another host.
    for asset in release.get("assets") or ():
        name = str(asset.get("name") or "")
        url = str(asset.get("browser_download_url") or "")
        if not name.lower().endswith(".nvda-addon"):
            continue
        parsed = urllib.parse.urlsplit(url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme == "https" and (host == "github.com" or host.endswith(".githubusercontent.com")):
            return url
    return None

def onCheckForUpdates(event = False, is_start = False):
    # Runs the network check on a background thread so a slow/unreachable
    # GitHub API doesn't freeze the NVDA UI, whether triggered at startup or
    # from the settings button.
    threading.Thread(target=_checkForUpdates, args=(is_start,), daemon=True).start()

def _checkForUpdates(is_start):
    addon_version = addonHandler.getCodeAddon().manifest["version"]
    try:
        release = json.loads(_http_get(UPDATE_API_URL).decode("utf-8"))
        str_last_version = str(release.get("tag_name") or "").lstrip("vV")
        url = _addon_asset_url(release)
    except Exception:
        log.debugWarning("UnigramPlus update check failed", exc_info=True)
        if not is_start: wx.CallAfter(no_updates_dialog)
        return
    if url and _parse_version(str_last_version) > _parse_version(addon_version):
        changelog = str(release.get("body") or "")
        wx.CallAfter(window_for_update, None, str_last_version, url, changelog)
    elif not is_start: wx.CallAfter(no_updates_dialog)

class window_for_update(wx.Frame):
    def __init__(self, parent, str_last_version, url, changelog=""):
        # TRANSLATORS: Title for update dialog
        title = _("UnigramPlus update")
        # TRANSLATORS: Text in update dialog asking if user wants to update
        text = _("A new version of the add-on is available. Do you want to update UnigramPlus to version %version?").replace("%version", str_last_version)
        if changelog:
            # TRANSLATORS: Label for changes section in update dialog
            text += "\n"+_("Changes in this version:")+"\n"+changelog
        else:
            # TRANSLATORS: Message when no update information is available
            text += "\n"+_("No update information")
        no_resize = wx.DEFAULT_FRAME_STYLE & ~ (wx.RESIZE_BORDER | wx.MAXIMIZE_BOX)
        wx.Frame.__init__(self, parent, title = title, size = (640, 360), style=no_resize)
        self.url = str(url)
        self.str_last_version = str_last_version
        self.Centre()
        panel = wx.Panel(self, wx.ID_ANY)
        self.text = wx.TextCtrl(panel, -1, text, style = wx.TE_MULTILINE | wx.TE_READONLY)
        self.text.SetValue(text)
        self.text.SetFocus()
        # TRANSLATORS: Button label for confirming update
        self.button_ok = wx.Button(panel, label=_("Yes, update"), id=-1)
        # TRANSLATORS: Button label for declining update
        self.button_close= wx.Button(panel, label=_("No, not now"), id=-1)
        self.button_ok.Bind(wx.EVT_BUTTON,self.download_update)
        self.button_close.Bind(wx.EVT_BUTTON,self.window_close)
        sizer = wx.BoxSizer(wx.VERTICAL)
        buttons_sizer = wx.BoxSizer(wx.HORIZONTAL)
        buttons_sizer.Add(self.button_ok)
        buttons_sizer.Add(self.button_close)
        sizer.Add(self.text, 1, wx.EXPAND)
        sizer.Add(buttons_sizer, flag = wx.ALL | wx.ALIGN_RIGHT, border=5)
        panel.SetSizer(sizer)
        self.Raise()
        self.Show(True)

    def download_update(self, event):
        # TRANSLATORS: Download progress message
        self.text.SetValue(_("Download in progress"))
        self.text.SetFocus()
        self.button_ok.Disable()
        self.button_close.Disable()
        # Download on a background thread, so that NVDA does not freeze while it lasts
        threading.Thread(target=self._download, daemon=True).start()

    def _download(self):
        try:
            response_addon = _http_get(self.url, timeout=120)
        except Exception:
            log.error("UnigramPlus update download failed", exc_info=True)
            wx.CallAfter(self._download_failed)
            return
        fp = os.path.join(globalVars.appArgs.configPath, "unigramplus.nvda-addon")
        try:
            with open(fp, 'wb') as addon:
                addon.write(response_addon)
        except Exception:
            log.error("Could not save the UnigramPlus update bundle", exc_info=True)
            wx.CallAfter(self._download_failed)
            return
        wx.CallAfter(self.setup_update, fp)

    def _download_failed(self):
        no_updates_dialog()
        self.Close()

    def window_close(self, event):
        self.Close()

    def setup_update(self, fp):
        try:
            bundle = addonHandler.AddonBundle(fp)
            bundleName = bundle.manifest['name']
            # Refuse bundles that aren't this add-on or that target a newer NVDA.
            if bundleName != addonHandler.getCodeAddon().manifest['name']:
                raise ValueError("Downloaded bundle %r does not match this add-on" % bundleName)
            try:
                from addonHandler import addonVersionCheck
                compatible = addonVersionCheck.isAddonCompatible(bundle)
            except ImportError:
                compatible = True
            if not compatible:
                _alert_dialog(
                    # TRANSLATORS: Message when the new version of the add-on requires a newer NVDA
                    _("The new version of UnigramPlus is not compatible with this version of NVDA. Please update NVDA first."),
                    _("UnigramPlus update"),
                    wx.ICON_WARNING)
                self.Close()
                return
        except Exception:
            log.error("The downloaded UnigramPlus update bundle failed validation", exc_info=True)
            try: os.remove(fp)
            except OSError: pass
            self._download_failed()
            return
        curAddons = addonHandler.getAvailableAddons()
        prevAddon = next((addon for addon in curAddons if not addon.isPendingRemove and bundleName == addon.manifest['name']), None)
        if prevAddon: prevAddon.requestRemove()
        addonHandler.installAddonBundle(bundle)
        core.restart()


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
    scriptCategory = "UnigramPlus"
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        gui.settingsDialogs.NVDASettingsDialog.categoryClasses.append(UnigramPlusSettings)
        # Check if the user folder contains a temporary add-on file, if so, then delete it
        fp = os.path.join(globalVars.appArgs.configPath, "unigramplus.nvda-addon")
        if os.path.exists(fp): os.remove(fp)
        # Checking for updates
        if conf.get("is_automatically_check_for_updates") and not globalVars.appArgs.secure:
            onCheckForUpdates(False, True)

    @script(
        # TRANSLATORS: Input help message for opening settings window
        description=_("Open UnigramPlus settings window"),
        gesture="kb:NVDA+ALT+U"
    )
    def script_open_settings_dialog(self, gesture, arg = False):
        wx.CallAfter(gui.mainFrame.popupSettingsDialog, gui.settingsDialogs.NVDASettingsDialog, UnigramPlusSettings)

    # Call answer
    @script(
        # TRANSLATORS: Input help message for accepting calls
        description=_("Accept call"),
        gesture="kb:ALT+Y"
    )
    def script_answeringCall(self, gesture):
        gesture.send()
        desctop = api.getDesktopObject()
        notification = next((item.firstChild.firstChild for item in desctop.children if item.firstChild and hasattr(item.firstChild, "UIAAutomationId") and item.firstChild.UIAAutomationId == "ToastCenterScrollViewer"), False)
        if not notification:
            return
        button = next((item for item in notification.children if item.UIAAutomationId == "VerbButton"), None)
        if button: button.doAction()

    # End a call, decline call, or leave a voice chat
    @script(
        # TRANSLATORS: Input help message for declining/ending calls
        description=_("Press \"Decline call\" button if there is an incoming call, \"End call\" button if a call is in progress or leave voice chat if it is active."),
        gesture="kb:ALT+N"
    )
    def script_callCancellation(self, gesture):
        gesture.send()
        desctop = api.getDesktopObject()
        notification = next((item.firstChild.firstChild for item in desctop.children if item.firstChild and hasattr(item.firstChild, "UIAAutomationId") and item.firstChild.UIAAutomationId == "ToastCenterScrollViewer"), False)
        if not notification:
            # The live Unigram app module: calling the method on the AppModule class failed with TypeError
            appMod = getattr(api.getFocusObject(), "appModule", None)
            if isinstance(appMod, AppModule):
                appMod.script_callCancellation(gesture)
            return
        button = next((item.next for item in notification.children if item.UIAAutomationId == "VerbButton"), None)
        if button:
            button.doAction()
            return


class UnigramPlusSettings(SettingsPanel):
    title = "UnigramPlus"
    listVoiceTypeAfterChatName = {
        "beforeName": _("Before chat name"),
        "afterName": _("After chat name"),
        "don'tVoice": _("Do not speak chat type")
    }
    listVoiceMessageRecordingIndicator = {
        "none": _("Revert to standard voice message recording behavior"),
        "text": _("Text notification"),
        "audio": _("sound notification")
    }
    listVoicingPerformanceIndicators = {
        "all": _("Announce all progress bars"),
        "none": _("Do not announce any progress bars"),
    }
    listSaySenderName = {
        "none": _("Do not say at all"),
        "sent": _("Only in sent messages"),
        "received": _("Only in received messages"),
        "all": _("In all messages")
    }
    list_actions_when_pressing_up_arrow_in_text_field = {
        "block": _("Do nothing"),
        "normal": _("Activate editing of last sent message"),
        "to_messages": _("Move focus to the last message in a chat"),
    }
    
    @staticmethod
    def _select(control, labels, value):
        """Selects the label of value, or the first item when value has no label.
        A missing label used to stop makeSettings halfway, and NVDA then showed the half-built
        panel over another settings panel (the ini of the fork builds has values this version lacks)."""
        if value in labels:
            control.SetStringSelection(labels[value])
        else:
            control.SetSelection(0)

    def makeSettings(self, settingsSizer):
        settingsSizerHelper = gui.guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
        # TRANSLATORS: Label for language selection combo box in settings
        self.lang = settingsSizerHelper.addLabeledControl(_("Interface language in Unigram:"), wx.Choice, choices=list(listLanguages.values()))
        self._select(self.lang, listLanguages, conf.get("lang"))
        # TRANSLATORS: Label for chat type announcement combo box in settings
        self.voiceTypeAfterChatName = settingsSizerHelper.addLabeledControl(_("Speak the type of chat in the chat list:"), wx.Choice, choices=[self.listVoiceTypeAfterChatName[item] for item in self.listVoiceTypeAfterChatName])
        self._select(self.voiceTypeAfterChatName, self.listVoiceTypeAfterChatName, conf.get("voiceTypeAfterChatName"))
        
        # TRANSLATORS: Label for the list of chat list announcements in settings
        chat_list_announcements_label = _("Announce on chat list:")
        self.chatListAnnouncementsLabel = wx.StaticText(self, label=chat_list_announcements_label)
        settingsSizerHelper.addItem(self.chatListAnnouncementsLabel)
        
        # TRANSLATORS: List of items to announce in chat list
        self.chatListAnnouncementsList = settingsSizerHelper.addItem(nvdaControls.CustomCheckListBox(
            self, 
            choices=[
                _("Muted chat"),
                _("Pinned chat"),
                _("Premium account"),
                _("Verified account"),
                _("Online status")
            ]
        ))
        self.chatListAnnouncementsList.Bind(wx.EVT_CHECKLISTBOX, self.onChatListAnnouncementsChange)
        
        # Set initial check states based on configuration
        self.updateChatListAnnouncementsCheckStates()
        
        # Select first item by default for better keyboard navigation
        if self.chatListAnnouncementsList.GetCount() > 0:
            self.chatListAnnouncementsList.Select(0)
        
        # TRANSLATORS: Label for message sender announcement combo box in settings
        self.saySenderName = settingsSizerHelper.addLabeledControl(_("Say the sender's name in:"), wx.Choice, choices=[self.listSaySenderName[item] for item in self.listSaySenderName])
        self._select(self.saySenderName, self.listSaySenderName, conf.get("saySenderName"))
        # TRANSLATORS: Label for action when pressing up arrow in edit field combo box
        self.action_when_pressing_up_arrow_in_text_field = settingsSizerHelper.addLabeledControl(
            _("Action when pressing the up arrow in the message edit field"), wx.Choice, choices=list(self.list_actions_when_pressing_up_arrow_in_text_field.values()))
        self._select(self.action_when_pressing_up_arrow_in_text_field, self.list_actions_when_pressing_up_arrow_in_text_field, conf.get("action_when_pressing_up_arrow_in_text_field"))
        # TRANSLATORS: Checkbox for announcing "Not seen" before message content
        self.unreadBeforeMessageContent = settingsSizerHelper.addItem(wx.CheckBox(self, label=_("Speak \"Not Seen\" before reading contents of a message")))
        self.unreadBeforeMessageContent.SetValue(conf.get("unreadBeforeMessageContent"))
        # TRANSLATORS: Checkbox for announcing roles such as administrator/owner in communities
        self.notify_administrators_in_messages = settingsSizerHelper.addItem(wx.CheckBox(
            self, label=_('Announce the roles such as "Administrator" and "Owner" on messages in communities')))
        self.notify_administrators_in_messages.SetValue(
            conf.get("notify administrators in messages"))
        # TRANSLATORS: Checkbox for announcing folder names when switching
        self.voiceFolderNames = settingsSizerHelper.addItem(wx.CheckBox(self, label=_("Speak folder names when switching between them")))
        self.voiceFolderNames.SetValue(conf.get("voiceFolderNames"))
        # TRANSLATORS: Checkbox for sound notification when deleting
        self.audioPlaybackWhenDeleted = settingsSizerHelper.addItem(wx.CheckBox(self, label=_("Notify about deleting a message and chat with a sound")))
        self.audioPlaybackWhenDeleted.SetValue(conf.get("audioPlaybackWhenDeleted"))
        # TRANSLATORS: Checkbox for confirmation dialog when deleting
        self.confirmation_at_deletion = settingsSizerHelper.addItem(wx.CheckBox(self, label=_("Display confirmation dialog when deleting messages and chats")))
        self.confirmation_at_deletion.SetValue(conf.get("confirmation_at_deletion"))
        # TRANSLATORS: Label for voice message recording notification combo box
        self.voiceMessageRecordingIndicator = settingsSizerHelper.addLabeledControl(_("Set voice message recording notification method as:"), wx.Choice, choices=[self.listVoiceMessageRecordingIndicator[item] for item in self.listVoiceMessageRecordingIndicator])
        self._select(self.voiceMessageRecordingIndicator, self.listVoiceMessageRecordingIndicator, conf.get("voiceMessageRecordingIndicator"))
        # TRANSLATORS: Label for progress bar announcement combo box
        self.voicingPerformanceIndicators = settingsSizerHelper.addLabeledControl(_("Select the progress bar notification level:"), wx.Choice, choices=[self.listVoicingPerformanceIndicators[item] for item in self.listVoicingPerformanceIndicators])
        self._select(self.voicingPerformanceIndicators, self.listVoicingPerformanceIndicators, conf.get("voicingPerformanceIndicators"))
        # TRANSLATORS: Checkbox for reading URL descriptions
        self.actionDescriptionForLinks = settingsSizerHelper.addItem(wx.CheckBox(self, label=_("Read description of URLs attached to messages")))
        self.actionDescriptionForLinks.SetValue(conf.get("actionDescriptionForLinks"))
        # TRANSLATORS: Checkbox for reading full YouTube descriptions
        self.voiceFullDescriptionOfLinkToYoutube = settingsSizerHelper.addItem(wx.CheckBox(self, label=_("Read full video description in YouTube URLs")))
        self.voiceFullDescriptionOfLinkToYoutube.SetValue(conf.get("voiceFullDescriptionOfLinkToYoutube"))
        # TRANSLATORS: Checkbox for announcing message reactions
        self.voice_the_presence_of_a_reaction = settingsSizerHelper.addItem(wx.CheckBox(self, label=_("Announce if the message contains a reaction")))
        self.voice_the_presence_of_a_reaction.SetValue(conf.get("voice_the_presence_of_a_reaction"))
        
        # TRANSLATORS: Checkbox for fixing toggle button issues
        self.isFixedToggleButton = settingsSizerHelper.addItem(wx.CheckBox(self, label=_("Check this box if the voice message recording function or the voice message playback speed change function does not work properly")))
        self.isFixedToggleButton.SetValue(conf.get("isFixedToggleButton"))
        # TRANSLATORS: Checkbox for playing a sound while the other side is typing in the open chat
        self.play_typing_sound = settingsSizerHelper.addItem(wx.CheckBox(self, label=_("Play a sound while the other side is typing in the open chat")))
        self.play_typing_sound.SetValue(conf.get("play_typing_sound"))
        # TRANSLATORS: Checkbox for automatic update checking
        self.is_automatically_check_for_updates = settingsSizerHelper.addItem(wx.CheckBox(self, label=_("Check for UnigramPlus updates on NVDA startup")))
        self.is_automatically_check_for_updates.SetValue(conf.get("is_automatically_check_for_updates"))
        # TRANSLATORS: Button to manually check for updates
        self.checkForUpdates = settingsSizerHelper.addItem(wx.Button(self, label=_("Check for &updates")))
        self.checkForUpdates.Bind(wx.EVT_BUTTON, onCheckForUpdates)
    
    def updateChatListAnnouncementsCheckStates(self):
        """Update the check states of the chat list announcements list based on configuration."""
        check_states = [
            conf.get("announce_muted_chats", True),
            conf.get("announce_pinned_chats", True),
            conf.get("announce_premium_accounts", True),
            conf.get("announce_verified_accounts", True),
            conf.get("announce_online_status", True)
        ]
        
        for i, checked in enumerate(check_states):
            self.chatListAnnouncementsList.Check(i, checked)
    
    def onChatListAnnouncementsChange(self, event):
        """Handle changes to the chat list announcements checklist."""
        # Get the index of the changed item
        index = event.GetSelection()
        # Toggle the check state
        is_checked = self.chatListAnnouncementsList.IsChecked(index)
        
        # Update the appropriate configuration setting
        if index == 0:  # Muted chats
            conf.set("announce_muted_chats", is_checked)
        elif index == 1:  # Pinned chats
            conf.set("announce_pinned_chats", is_checked)
        elif index == 2:  # Premium accounts
            conf.set("announce_premium_accounts", is_checked)
        elif index == 3:  # Verified accounts
            conf.set("announce_verified_accounts", is_checked)
        elif index == 4:  # Online
            conf.set("announce_online_status", is_checked)
        
        # Notify NVDA of the state change
        import winUser
        winUser.NotifyWinEvent(
            winUser.EVENT_OBJECT_STATECHANGE,
            self.chatListAnnouncementsList.GetHandle(),
            winUser.OBJID_CLIENT,
            index + 1,
        )

    def get_key(self, d, value):
        for k, v in d.items():
            if v == value: return k

    def onSave(self):
        conf.set("voiceTypeAfterChatName", self.get_key(self.listVoiceTypeAfterChatName, self.voiceTypeAfterChatName.GetStringSelection()))
        conf.set("saySenderName", self.get_key(self.listSaySenderName, self.saySenderName.GetStringSelection()))
        conf.set("unreadBeforeMessageContent", self.unreadBeforeMessageContent.IsChecked())
        conf.set("notify administrators in messages",
                 self.notify_administrators_in_messages.IsChecked())
        conf.set("voiceFolderNames", self.voiceFolderNames.IsChecked())
        conf.set("confirmation_at_deletion", self.confirmation_at_deletion.IsChecked())
        conf.set("audioPlaybackWhenDeleted", self.audioPlaybackWhenDeleted.IsChecked())
        conf.set("voiceMessageRecordingIndicator", self.get_key(self.listVoiceMessageRecordingIndicator, self.voiceMessageRecordingIndicator.GetStringSelection()))
        conf.set("voicingPerformanceIndicators", self.get_key(self.listVoicingPerformanceIndicators, self.voicingPerformanceIndicators.GetStringSelection()))
        conf.set("lang", self.get_key(listLanguages, self.lang.GetStringSelection()))
        conf.set("action_when_pressing_up_arrow_in_text_field", self.get_key(self.list_actions_when_pressing_up_arrow_in_text_field, self.action_when_pressing_up_arrow_in_text_field.GetStringSelection()))
        conf.set("actionDescriptionForLinks", self.actionDescriptionForLinks.IsChecked())
        conf.set("voiceFullDescriptionOfLinkToYoutube", self.voiceFullDescriptionOfLinkToYoutube.IsChecked())
        conf.set("voice_the_presence_of_a_reaction", self.voice_the_presence_of_a_reaction.IsChecked())
        
        # Chat list announcements are already saved in onChatListAnnouncementsChange
        
        conf.set("isFixedToggleButton", self.isFixedToggleButton.IsChecked())
        conf.set("play_typing_sound", self.play_typing_sound.IsChecked())
        if not conf.get("play_typing_sound"):
            # When the setting is turned on, the check starts on the next focus change in Unigram
            Typing_sound_tracking.stop()
        conf.set("is_automatically_check_for_updates", self.is_automatically_check_for_updates.IsChecked())