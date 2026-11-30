# -*- coding:utf-8 -*-
from NVDAObjects.UIA import ListItem
import winUser
import mouseHandler
from keyboardHandler import KeyboardInputGesture
import appModuleHandler
from ui import message, browseableMessage
import api
from controlTypes import Role, State
import scriptHandler
from scriptHandler import script
from NVDAObjects.UIA import UIA
import languageHandler
import addonHandler
import textInfos
import editableText
addonHandler.initTranslation()
import speech
from  threading import Timer
import time
import winsound
from nvwave import playWaveFile
import os
from logHandler import log
import queueHandler
import sys
import re
sys.path.insert(0, ".")
from .data import *
from .text_window import *
from .cnf import conf, lang

baseDir = os.path.join(os.path.dirname(__file__), "media\\")


class Audio_and_video_button:
	def script_enter(self, gesture):
		gesture.send()
		if self.UIAAutomationId == "Audio": new_name = self.next.name if self.next else self.name
		elif self.UIAAutomationId == "Video": new_name = _("Camera on") if self.firstChild.name == "\ue964" else _("Camera off") if self.firstChild.name == "\ue963" else self.name
		def spechState(): message(new_name)
		thr = Timer(.1, spechState).start()
	
	def initOverlayClass(self):
		self.bindGesture("kb:Enter", "enter")
		# self.bindGesture("kb:space", "enter")


class Message_list_item(ListItem):
	selected_media = -1
	media = None
	list_media = []
	UIAAutomationId = "Message_item"
	scriptCategory = "UnigramPlus"
	last_part_in_message = None
	index_last_part_in_message = 0

	@script(description=_("Announce the original message, the message that was replied to"), gesture="kb:leftArrow")
	def script_voice_answer(self, gesture):
		if self.selected_media > 0:
			self.script_next_media(gesture, True)
			return
		answer = next((item for item in self.children if item.UIAAutomationId == "Reply"), None)
		if answer and answer.name == "":
			answer = answer.firstChild
		if scriptHandler.getLastScriptRepeatCount() == 0 and answer: message(answer.name)
		elif scriptHandler.getLastScriptRepeatCount() == 1 and answer: answer.doAction()

	@script(description=_("Show message text in popup window"), gesture="kb:ALT+C")
	def script_show_text_message(self, gesture):
		text_message = next((item.name for item in self.children if item.UIAAutomationId in ("TextBlock", "Message", "Question")), "")
		recognized_text = next((item.name for item in self.children if item.UIAAutomationId == "RecognizedText"), "")
		if not text_message and not recognized_text:
			message(_("This message does not contain text"))
			return
		text_message = text_message.strip().replace("‍", "")
		recognized_text = recognized_text.strip().replace("‍", "")
		if text_message and recognized_text:
			text = "\n\n".join([text_message, recognized_text])
		else:
			text = text_message or recognized_text
		TextWindow(text, _("message text"), readOnly=False)

	@script(description=_("Open comments"), gesture="kb:control+ALT+C")
	def script_openComentars(self, gesture):
		targetButton = next((item for item in reversed(self.children) if item.role == Role.LINK and item.UIAAutomationId == "Thread"), False)
		if targetButton:
			# self.isSkipName = 1
			targetButton.doAction()
		else: message(_("Button to open comments not found"))

	@script(description=_("Edit message"), gesture="kb:backspace")
	def script_edit_message(self, gesture):
		self.appModule.activate_option_for_menu((icons_from_context_menu["edit"]), "Messages")
	
	@script(description=_("Reply to message"), gesture="kb:enter")
	def script_reply_to_message(self, gesture):
		self.appModule.activate_option_for_menu((icons_from_context_menu["reply"]), "Messages")

	def script_next_message(self, gesture):
		if self.parent.next: gesture.send()
		else: self.appModule.script_moveFocusToTextMessage(gesture)

	def script_next_media(self, gesture, revers=False):
		self.list_media = self.list_media or [item for item in self.children if item.role == Role.LISTITEM]
		obj = None
		if revers:
			self.selected_media -= 1
			obj = self.list_media[self.selected_media]
		elif self.selected_media < len(self.list_media)-1:
			self.selected_media += 1
			obj = self.list_media[self.selected_media]
		if not obj: return
		self.media = obj
		name = (obj.name or "").strip().rstrip(",").rstrip()
		children = obj.children
		title = next((item.name for item in children if item.UIAAutomationId == "Title" and item.name), "")
		if not title:
			button = next((item for item in children if item.UIAAutomationId == "Button"), None)
			if button:
				title = next((item.name for item in button.children if item.UIAAutomationId == "Title" and item.name), "")
		if title and title.casefold() not in name.casefold():
			name = f"{title}, {name}" if name else title
		if not name:
			first_id = getattr(obj.firstChild, "UIAAutomationId", "")
			name = {"Subtitle": _("Photo"), "Texture": _("Video")}.get(first_id, _("Media"))
		message(name)
		api.setNavigatorObject(obj.simpleFirstChild)

	@script(description=_("Announces the time a message was sent or received, as well as a list of reactions. Double-clicking toggles the announcement mode for this information."), gesture="kb:ALT+W")
	def script_toggle_sounding_message_information(self, gesture):
		if scriptHandler.getLastScriptRepeatCount() == 0:
			message(self.last_part_in_message)
		elif scriptHandler.getLastScriptRepeatCount() == 1:
			conf.set("announce_endthe_message", not conf.get("announce_endthe_message"))
			if conf.get("announce_endthe_message"): message(_("The display of message sending or receiving time and the list of installed emojis is enabled."))
			else: message(_("The display of message sending or receiving time and the list of installed emojis is  disabled."))

	def initOverlayClass(self):
		self.positionInfo = self.parent.positionInfo
		self.states.discard(State.SELECTABLE)
		keywords = keywordsInMessages.get(conf.get("lang"), keywordsInMessages["en"])
		self.keywords = keywords
		index = self.name.find(keywords[2])
		index = index if index != -1 else self.name.find(keywords[3])
		self.index_last_part_in_message = index
		self.last_part_in_message = self.name[index:]
		
		if conf.get("action_when_pressing_up_arrow_in_text_field") == "to_messages":
			self.bindGesture("kb:downArrow", "next_message")

	__gestures = {
		"kb:ALT+C": "show_text_message",
		"kb:rightArrow": "next_media",
		"kb:leftArrow": "voice_answer",
		"kb:backspace": "edit_message",
		"kb:enter": "reply_to_message",
		# "kb:control+leftArrow": "previous_reaction",
		# "kb:control+rightArrow": "next_reaction",
		# "kb:control+enter": "activate_reaction",
	}


class SettingsPanelListItem:

	def script_activate_element(self, gesture):
		self.firstChild.doAction()
		self.appModule.script_toLastMessage(gesture)

	__gestures = {
		"kb:enter": "activate_element",
		"kb:space": "activate_element",
	}


class ExplanationCorrectAnswerInQuiz:
	def script_activate_element(self, gesture):
		gesture.send()
		elements = self.appModule.getElements()
		try: obj = elements[1].firstChild.firstChild.firstChild
		except: obj = None
		if not obj: return False
		# message(obj.name)
		TextWindow(obj.name, _("Explanation"), readOnly=False)

	__gestures = {
		"kb:enter": "activate_element",
		"kb:space": "activate_element",
	}


class Saved_items:
	# store frequently used window elements in cache for faster access
	_items = {}
	def get(self, key):
		id = api.getFocusObject().windowHandle
		try: return self._items[id][key]
		except: return False
	def save(self, key, obj):
		# id = obj.windowHandle
		id = api.getFocusObject().windowHandle
		if id not in self._items: self._items[id] = {}
		self._items[id][key] = obj


class Title_change_tracking:
	active = False
	pouse = False
	interval = .5
	saved_items = False
	@classmethod
	def tick(cls):
		if not cls.active or cls.pouse: return
		title = cls.saved_items.get("profile name")
		if not title or not title.isInForeground:
			cls.pouse = True
			return False
		last_profile_name = cls.saved_items.get("last profile name") or ("",)
		if title.childCount > 1 and title.lastChild.name != last_profile_name[-1]:
			if title.firstChild.name == last_profile_name[0]:
				# Announce changes only if these changes are not related to switching to another chat
				text = title.lastChild.name
				queueHandler.queueFunction(queueHandler.eventQueue, message, text)
			new_title = [item.name for item in title.children]
			cls.saved_items.save("last profile name", new_title)
		Timer(cls.interval, cls.tick).start()
	@classmethod
	def toggle(cls, saved_items=False):
		if not conf.get("automatically announce activity in chats") or not saved_items:
			cls.saved_items = saved_items
			cls.active = True
			cls.pouse = False
			conf.set("automatically announce activity in chats", True)
			Timer(cls.interval, cls.tick).start()
			return True
		else:
			cls.active = False
			conf.set("automatically announce activity in chats", False)
			return False
	@classmethod
	def restore(cls, saved_items=False):
		cls.pouse = False
		cls.active = True
		cls.saved_items = saved_items
		cls.saved_items.save("last profile name", None)
		Timer(cls.interval, cls.tick).start()


class Chat_update:
	active = False
	pouse = False
	interval = .3
	app = False
	@classmethod
	def tick(cls):
		if not cls.active or cls.pouse: return
		try : last_message = cls.app.getMessagesElement().lastChild
		except: last_message = False
		if not last_message or not last_message.isInForeground:
			cls.pouse = True
			return False
		# The first item is the name of the chat in which the last message was recorded
		# The second item is the message index
		last_saved_message = cls.app.saved_items.get("last message") or ("", "")
		# If there is a problem getting the message index, terminate the function and call the next iteration
		try:
			last_message.positionInfo["indexInGroup"]
			last_message.positionInfo["similarItemsInGroup"]
		except:
			Timer(cls.interval, cls.tick).start()
			return
		if last_message.positionInfo["indexInGroup"] != last_saved_message[1] and last_message.positionInfo["indexInGroup"] == last_message.positionInfo["similarItemsInGroup"]:
			try:
				title = cls.app.saved_items.get("profile name").firstChild.name
			except:
				title = False
			keywords = keywordsInMessages.get(conf.get("lang"), keywordsInMessages["en"])
			if ((title == last_saved_message[0]) or not title) and keywords[3] in last_message.name[-60:]:
				text = cls.app.action_message_focus(last_message.firstChild)
				queueHandler.queueFunction(queueHandler.eventQueue, message, text)
			try:
				new_message = (title, last_message.positionInfo["indexInGroup"])
				cls.app.saved_items.save("last message", new_message)
			except: pass
		Timer(cls.interval, cls.tick).start()
	@classmethod
	def toggle(cls, app=False):
		if not conf.get("automatically announce new messages") or not app:
			cls.active = True
			conf.set("automatically announce new messages", True)
			cls.app = app
			Timer(cls.interval, cls.tick).start()
			return True
		else:
			cls.active = False
			conf.set("automatically announce new messages", False)
			return False
	@classmethod
	def restore(cls, app=False):
		cls.pouse = False
		cls.active = True
		cls.app = app
		cls.app.saved_items.save("last message", None)
		Timer(cls.interval, cls.tick).start()


class EditableText(editableText.EditableText):

	def script_caret_moveByLine(self, gesture):
		if gesture.mainKeyName != "upArrow":
			return super().script_caret_moveByLine(gesture)
		info = None
		try:
			info = self.makeTextInfo(textInfos.POSITION_ALL)
		except Exception:
			pass
		if info and info.text == "":
			if conf.get("action_when_pressing_up_arrow_in_text_field") == "to_messages":
				self.appModule.script_toLastMessage(None)
			else: message("")
			return
		return super().script_caret_moveByLine(gesture)


class AppModule(appModuleHandler.AppModule):
	
	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self.saved_items = Saved_items()
		if conf.get("automatically announce new messages") and not Chat_update.active: Chat_update.restore(self)
		if conf.get("automatically announce activity in chats") and not Title_change_tracking.active: Title_change_tracking.restore(self.saved_items)
		self.app_version = self.productVersion
		# assign hotkeys for the function of reading messages by numbering
		for i in range(10): self.bindGesture("kb:NVDA+control+%d" % i, "reviewRecentMessage")
		# assign hotkeys for the function rewind voice messages
		# for i in range(10): self.bindGesture("kb:control+ALT+%d" % i, "rewind_voice_message")
		# Binding reactions to the corresponding hotkeys
		# for i in range(1,8): self.bindGesture("kb:NVDA+ALT+%d" % i, "set_reaction")


	scriptCategory = "UnigramPlus"
	profile_panel_element = False
	isDelete = False
	isOpenProfile = False
	isSkipName = 0
	isRecord = False
	execute_context_menu_option = False
	is_exit_from_media = False
	keys = {
		"upArrow": KeyboardInputGesture.fromName("upArrow"),
		"downArrow": KeyboardInputGesture.fromName("downArrow"),
		"fixed_downArrow": KeyboardInputGesture.fromName("shift+downArrow"),
		"Applications": KeyboardInputGesture.fromName("Applications"),
		"escape": KeyboardInputGesture.fromName("escape"),
		"space": KeyboardInputGesture.fromName("space"),
	}


	def getMessagesElement(self):
		obj = self.saved_items.get("messages")
		if not obj or not obj.location or not obj.location.width:
			items = self.getElements()
			obj = next((item for item in items if getattr(item, "UIAAutomationId", "") == "Messages"), None)
			if obj is None:
				menu = next((item for item in items if getattr(item, "UIAAutomationId", "") == "Photo"), None)
				chat = menu.next if menu else None
				if chat:
					obj = next((item for item in chat.children if getattr(item, "UIAAutomationId", "") == "Messages"), None)
			if obj: self.saved_items.save("messages", obj)
		return obj

	def getChatsListElement(self):
		targetList = self.saved_items.get("chats")
		if targetList and targetList.location and targetList.location.width: return targetList
		if is_version_greater(self.productVersion, "11.2.13.0"):
			targetList = next((item for item in self.getElements() if item.role == Role.LIST and item.UIAAutomationId == "ChatsList"), False)
		else:
			targetList = next((item for item in reversed(self.getElements()) if item.role == Role.TABCONTROL and item.UIAAutomationId == "rpMasterTitlebar"), False)
			if not targetList: return False
			targetList = next((item for item in targetList.firstChild.children if item.role == Role.LIST and 	item.UIAAutomationId == "ChatsList"), False)
		if targetList: self.saved_items.save("chats", targetList)
		return targetList

	def parse_version(v):
		return list(map(int, v.split('.')))

	def getElements(self):
		try: return api.getForegroundObject().lastChild.previous.firstChild.children
		except: return []
	
	def get_first_item(self):
		try: return api.getForegroundObject().lastChild.previous.firstChild.firstChild
		except: return []


	def get_settings_panel(self):
		settings_panel = next((item for item in self.getElements() if item.role in (Role.PANE, Role.LIST) and item.UIAAutomationId in ("ScrollingHost", "List", "") and (item.previous.UIAAutomationId == "DetailHeaderPresenter"  or item.location.width > 320)), None)
		if not settings_panel: return False
		return next(( item for item in settings_panel.children if State.FOCUSABLE in item.states), settings_panel.firstChild)

	def get_contacts_list(self):
		try:
			message("11")
			dialog = next((item for item in self.getElements() if item.role == Role.DIALOG and item.firstChild.next.UIAAutomationId == "SearchField" and item.firstChild.next.next.role == Role.LIST and item.firstChild.next.next.UIAAutomationId == "ScrollingHost"), None)
			message("22")
			first_item = next((item for item in dialog.children if item.role == Role.LISTITEM), None)
			message("333")
			return first_item
		except Exception as e:
			print(e)
			return False

	def get_settings_list(self):
		a = next((item for item in self.getElements() if item.role == Role.PANE and item.UIAAutomationId == "ScrollingHost" and item.firstChild.next.UIAAutomationId == "Title" and item.firstChild.next.next.UIAAutomationId == "Identity"), None)
		if not a:
			return False
		try: b = a.firstChild.next.next.next.next.firstChild
		except: b = False
		if b: return b
		else: return False


	def is_message_object(self, obj):
		try:
			if obj.UIAAutomationId == "Message_item": return True
			else: return False
		except: return False

	# The function of changing the playback speed of a voice message
	@script(description=_("Increase/decrease the playback speed of voice messages"), gesture="kb:ALT+S")
	def script_voiceMessageAcceleration(self, gesture):
		targetButton = next((item for item in self._get_chat_controls() if item.role == Role.BUTTON and item.UIAAutomationId == "SpeedButton"), False)
		if not targetButton and self._get_chat_controls()[0].role == Role.WINDOW:
			targetButton = next((item for item in self._get_chat_controls()[0].children if item.role == Role.BUTTON and item.UIAAutomationId == "SpeedButton"), False)
		if targetButton: targetButton.doAction()
		else: message(_("Nothing is playing right now"))

	# Audio player close function
	def get_audio_player_close_button(self):
		# Current Unigram has no ShuffleButton to anchor on, and its close button has
		# no automation id and a localized name, so it is found by its icon. The
		# PlaybackButton must be present, so no other close button can be picked
		# while no player is open.
		elements = self._get_chat_controls()
		if not next((item for item in elements if item.UIAAutomationId == "PlaybackButton"), None): return False
		for item in elements:
			try:
				if item.role == Role.BUTTON and not item.UIAAutomationId and item.firstChild and item.firstChild.name == icons_in_audio_player["close"]:
					return item
			except: pass
		return False

	@script(description=_("Close audio player"), gesture="kb:ALT+E")
	def script_closingVoiceMessage(self, gesture, isMessage = True):
		targetButton = self.get_audio_player_close_button()
		if targetButton:
			lastFocus = api.getFocusObject()
			targetButton.doAction()
			lastFocus.setFocus()
			message(_("The audio player has been closed"))
		else: message(_("Nothing is playing right now"))

	# Voice message pause function
	@script(description=_("Play/pause the voice message currently playing"), gesture="kb:ALT+P")
	def script_pauseVoiceMessage(self, gesture):
		targetButton = next((item for item in self._get_chat_controls() if item.role == Role.BUTTON and item.UIAAutomationId == "PlaybackButton"), False)
		if targetButton:
			lastFocus = api.getFocusObject()
			targetButton.doAction()
			lastFocus.setFocus()
		else: message(_("Nothing is playing right now"))

	# Playing and opening media with the space bar
	def _activate_media_in_place(self, original, button, action):
		import core

		album = None
		if getattr(original, "media", None):
			album = (original.selected_media, original.list_media, original.media, api.getNavigatorObject())
		request = (button, original, time.monotonic() + 0.5, album)
		self._seek_focus = request
		try:
			action()
		except Exception:
			if self._seek_focus is request:
				self._seek_focus = None
			raise

		def restore_focus():
			if self._seek_focus is not request:
				return
			if api.getFocusObject() == button:
				original.setFocus()
			else:
				self._seek_focus = None
				if album and api.getFocusObject() == original:
					api.setNavigatorObject(album[3])

		core.callLater(120, restore_focus)

	def terminate(self):
		try:
			self._stop_download_progress()
		finally:
			super().terminate()

	def _stop_download_progress(self):
		self._download_progress_watch = None

	def _watch_download_progress(self, button, streaming=False):
		import core
		import UIAHandler

		self._stop_download_progress()
		if conf.get("voicingPerformanceIndicators") == "none":
			return
		watch = [UIAHandler.handler, button.UIAElement, 0, False, 0, streaming]
		self._download_progress_watch = watch
		core.callLater(1000, self._sample_download_progress, watch)

	def _sample_download_progress(self, watch):
		if getattr(self, "_download_progress_watch", None) is not watch:
			return
		if conf.get("voicingPerformanceIndicators") == "none":
			self._stop_download_progress()
			return

		def read_button():
			import UIAHandler

			try:
				element = watch[1]
				name = element.CurrentName
				value = element.GetCurrentPropertyValue(UIAHandler.UIA.UIA_ValueValuePropertyId)
			except Exception:
				name, value = None, None
			queueHandler.queueFunction(queueHandler.eventQueue, self._report_download_progress, watch, name, value)

		watch[0].MTAThreadQueue.put_nowait(read_button)

	def _report_download_progress(self, watch, name, value):
		import core

		if getattr(self, "_download_progress_watch", None) is not watch:
			return
		mode = conf.get("voicingPerformanceIndicators")
		if mode == "none" or name is None:
			self._stop_download_progress()
			return
		name = name.strip().casefold()
		if name in ("cancel download", "لغو دانلود") or (
			watch[5] and name in ("play", "pause", "پخش", "مکث", "توقف")
		):
			watch[3] = True
			match = re.fullmatch(r"(\d{1,3})\s*%", str(value).strip())
			if match:
				percent = int(match[1])
				step = {"every_3": 3, "every_5": 5, "every_10": 10, "every_15": 15, "every_20": 20}.get(mode, 10)
				if percent == 100 or watch[2] + step <= percent < 100:
					watch[2] = percent
					message(f"{percent}%")
				if percent == 100:
					self._stop_download_progress()
					return
		elif not watch[3] and name in ("download", "دانلود") and watch[4] < 3:
			watch[4] += 1
		else:
			if watch[3] and name in ("open file", "open photo", "play", "باز کردن فایل", "باز کردن عکس", "پخش") and str(value).strip() == "100%":
				message("100%")
			self._stop_download_progress()
			return
		core.callLater(1000, self._sample_download_progress, watch)

	def _announce_download_start(self, original, button, retries=3):
		import core
		import UIAHandler

		if api.getFocusObject() not in (original, button):
			return
		try:
			element = button.UIAElement
			name = (element.CurrentName or "").strip()
			if name.casefold() in ("cancel download", "لغو دانلود"):
				value = element.GetCurrentPropertyValue(UIAHandler.UIA.UIA_ValueValuePropertyId)
				percent = str(value).strip() if value is not None else ""
				match = re.fullmatch(r"(\d{1,3})\s*%", percent)
				watch = getattr(self, "_download_progress_watch", None)
				if match and watch and watch[0].clientObject.CompareElements(watch[1], element):
					watch[2] = max(watch[2], int(match[1]))
					watch[3] = True
				message(f"{name}, {percent}" if match else name)
				return
		except Exception:
			return
		if retries:
			core.callLater(150, self._announce_download_start, original, button, retries - 1)

	def _invoke_message_media_button(self, obj):
		import UIAHandler

		children = obj.children
		is_video = any(getattr(item, "UIAAutomationId", "") == "Texture" for item in children)
		is_video = is_video or (obj.name or "").casefold().partition(",")[0].strip() in (
			"video", "video message", "ویدیو", "ویدئو", "پیام ویدیویی",
		)
		media = getattr(obj, "media", None) or obj
		is_photo = (media.name or "").casefold().partition(",")[0].strip() in ("photo", "image", "عکس", "تصویر")
		for button in media.children if media is not obj else children:
			if getattr(button, "UIAAutomationId", "") not in ("Button", "Download", "Overlay"):
				continue
			try:
				element = button.UIAElement
				name = (button.name or "").strip().casefold()
				play_video = is_video and name in ("play", "پخش")
				photo_action = is_photo and name in (
					"download", "cancel download", "open file", "open photo",
					"دانلود", "لغو دانلود", "باز کردن فایل", "باز کردن عکس",
				)
				labels = {}
				audio_action = False
				if name in ("play", "pause", "download", "cancel download", "پخش", "مکث", "توقف", "دانلود", "لغو دانلود"):
					labels = {getattr(child, "UIAAutomationId", ""): child for child in button.children}
					subtitle = labels.get("Subtitle")
					audio_action = "Title" in labels and subtitle and ":" in (subtitle.name or "")
				if not (play_video or photo_action or audio_action):
					if button.UIAAutomationId == "Overlay":
						continue
					value = element.GetCurrentPropertyValue(UIAHandler.UIA.UIA_ValueValuePropertyId)
					percent = re.fullmatch(r"(\d{1,2})\s*%", str(value).strip())
					if not percent:
						continue
					if not labels:
						labels = {getattr(child, "UIAAutomationId", ""): child for child in button.children}
					subtitle = labels.get("Subtitle")
					is_file = "Title" in labels and subtitle and ":" not in (subtitle.name or "")
					cancel_file = "Title" in labels and name in ("cancel download", "لغو دانلود")
					if not (cancel_file or (is_file and int(percent[1]) == 0)):
						continue
				pattern = element.GetCurrentPattern(UIAHandler.UIA_InvokePatternId)
				if pattern:
					invoke = pattern.QueryInterface(UIAHandler.IUIAutomationInvokePattern).Invoke
					opens_viewer = play_video or (photo_action and name in (
						"open file", "open photo", "باز کردن فایل", "باز کردن عکس",
					))
					if opens_viewer:
						invoke()
					else:
						starts_download = name in ("download", "دانلود")
						streaming = False
						if audio_action and name in ("play", "پخش"):
							value = element.GetCurrentPropertyValue(UIAHandler.UIA.UIA_ValueValuePropertyId)
							streaming = bool(re.fullmatch(r"\d{1,2}\s*%", str(value).strip()))
						if starts_download or streaming:
							try:
								self._watch_download_progress(button, streaming)
							except Exception:
								log.warning("Could not watch Unigram download progress", exc_info=True)
						elif name in ("cancel download", "لغو دانلود"):
							watch = getattr(self, "_download_progress_watch", None)
							if watch and watch[0].clientObject.CompareElements(watch[1], element):
								self._stop_download_progress()
						self._activate_media_in_place(obj, button, invoke)
						if starts_download:
							import core
							core.callLater(150, self._announce_download_start, obj, button)
					return True
			except Exception:
				log.debug("Could not invoke message media button through UIA", exc_info=True)
		return False

	def script_actionMediaInMessage(self, gesture):
		obj = api.getFocusObject()
		message_states = obj.states
		if self.is_message_object(obj) and self._invoke_message_media_button(obj):
			return
		gesture.send()
		if not self.is_message_object(obj): return
		def spechState():
			is_save_focus = True
			targetButton = None
			if obj.states != message_states: return
			if obj.media:
				targetButton = next((item for item in obj.media.children if item.role in (Role.LINK, Role.BUTTON) and item.UIAAutomationId == "Button"), None)
				if targetButton and targetButton.previous and targetButton.previous.UIAAutomationId != "Button": is_save_focus = False
			else:
				item = obj.firstChild
				while item:
					if item.role in (Role.LINK, Role.BUTTON) and item.UIAAutomationId == "Button":
						targetButton = item
						if item.location.width > 150: is_save_focus = False
						break
					# elif item.role == Role.CHECKBOX and item.simpleFirstChild.UIAAutomationId == "Button":
						targetButton = item.simpleFirstChild
						if targetButton.location.width > 150 or item.firstChild.UIAAutomationId != "Button": is_save_focus = False
						break
					item = item.next
			if not targetButton: return
			if is_save_focus:
				self._activate_media_in_place(obj, targetButton, targetButton.doAction)
			else:
				targetButton.doAction()
				self.is_exit_from_media = True
		import core
		core.callLater(100, spechState)

	# Go to chat list
	@script(description=_("Move focus to chat list"), gesture="kb:ALT+1")
	def script_toChatList(self, gesture, arg = False):
		obj = api.getFocusObject()
		lastFocusChatElement = self.saved_items.get("last focused chat")
		if lastFocusChatElement and lastFocusChatElement.location and lastFocusChatElement.location.width:
			if obj == lastFocusChatElement: message(obj.name)
			else: lastFocusChatElement.setFocus()
			return
		try: targetList = self.getChatsListElement()
		except: targetList = None
		if not targetList:
			settings_list = self.get_settings_list()
			if settings_list:
				settings_list.setFocus()
				return True
			# contacts_list = self.get_contacts_list()
			# if contacts_list:
				# contacts_list.setFocus()
				# return True
			if not arg: message(_("Chat list not found"))
			return
		if targetList.firstChild:
			targetList = targetList.firstChild
			if targetList.role == Role.BUTTON and targetList.next: targetList =  targetList.next
			if targetList.role and targetList.role == Role.LISTITEM:
				targetList.setFocus()
				return
		if not arg: message(_("Chat list is empty"))

	# Go to the last message in the chat
	@script(description=_("Move focus to the last message in an open chat"), gesture="kb:ALT+2")
	def script_toLastMessage(self, gesture):
		focusObj = api.getFocusObject()
		if self.is_message_object(focusObj):
			if focusObj.parent.next: KeyboardInputGesture.fromName("end").send()
			else: message(focusObj.name)
			return True
		obj = self.getMessagesElement()
		try:
			obj.lastChild.setFocus()
			KeyboardInputGesture.fromName("end").send()
		except:
			if obj and not obj.lastChild:
				message(_("This chat is empty"))
				return True
			branch_list = self.get_branch_list()
			if branch_list:
				branch_list.firstChild.setFocus()
				return
			profile_panel = self.get_profile_panel()
			if profile_panel:
				profile_panel.setFocus()
				return
			settings_panel = self.get_settings_panel()
			if settings_panel:
				settings_panel.setFocus()
				return
			message(_("No open chat"))

	# Move focus to the list of chat folders 
	@script(description=_("Move focus to list of chat folders"), gesture="kb:ALT+4")
	def script_to_tabs_folder(self, gesture):
		obj = self.saved_items.get("tabs folder")
		if obj and obj.location and obj.location.width:
			el = next((item for item in self.tabs_folder_element.children if State.SELECTED in item.states), None)
			if el: el.setFocus()
			else: message(_("Chat folder list not found"))
		else:
			list = self.getChatsListElement()
			if list:
				obj = list.previous
				self.saved_items.save("tabs folder", obj)
				el = next((item for item in obj.children if State.SELECTED in item.states), None)
				if el: el.setFocus()
				else: message(_("Chat folder list not found"))
			else: message(_("Chat folder list not found"))


	def get_branch_list(self):
		branch_list = next((item for item in self._get_chat_controls() if item.role == Role.LIST and item.UIAAutomationId == "TopicList"), False)
		if branch_list: return branch_list
		else: return False

	@script(description=_("Move focus to the list of group threads"), gesture="kb:ALT+6")
	def script_move_focus_to_list_threads(self, gesture):
		branch_list = self.get_branch_list()
		if branch_list: branch_list.firstChild.setFocus()
		else: message(_("No list with threads was found"))

	def get_profile_panel(self):
		list = self.profile_panel_element
		if not list or not list.location.width:
			list = next((item for item in self.getElements() if (item.role == Role.LIST and item.UIAAutomationId == "ScrollingHost" and item.firstChild and item.firstChild.UIAAutomationId in ("Photo", "Segments")) or (item.role == Role.LINK and item.UIAAutomationId == "Photo" and item.next.UIAAutomationId == "Title")), None)
		if not list:
			return False
		if list.UIAAutomationId == "Photo":
			# If the profile does not contain any tabs, then the focus is set to the profile photo
			return list
		self.profile_panel_element = list
		list2 = list.firstChild
		for i in range(15):
			if list2.role == Role.LIST:
				# Now we find the selected element to set focus on it
				return next((item for item in list2.children if State.SELECTED in item.states), list2.firstChild)
			else: list2 = list2.next
		return list.firstChild

	# Move focus to open profile
	@script(description=_("Move focus to open profile"), gesture="kb:ALT+5")
	def script_to_open_prifile(self, gesture):
		profile_panel = self.get_profile_panel()
		if profile_panel: profile_panel.setFocus()
		else: message(_("There is no open profile"))

	def _get_chat_controls(self):
		items = self.getElements()
		menu = next((item for item in items if getattr(item, "UIAAutomationId", "") == "Photo"), None)
		chat = menu.next if menu else None
		if chat:
			children = chat.children
			if any(getattr(item, "UIAAutomationId", "") in ("Messages", "TextField") for item in children):
				return list(children) + list(items)
		return items

	# Announces the profile name and status in an open chat
	@script(description=_("Announce the name and status of an open chat"), gesture="kb:ALT+T")
	def script_read_prifile_name(self, gesture):
		if scriptHandler.getLastScriptRepeatCount() == 1:
			if Title_change_tracking.toggle(self.saved_items): message(_("Chat activity tracking is enabled"))
			else: message(_("Chat activity tracking is disabled"))
			return
		isGroupCall = False
		title = False
		obj = self.saved_items.get("profile name")
		if obj and obj.location.width != 0:
			title = obj
			message(obj.name)
		for item in self._get_chat_controls():
			if not title and item.role == Role.BUTTON and item.UIAAutomationId == "Profile":
				message(item.name)
				title = item
			elif item.role == Role.LINK and item.UIAAutomationId == "GroupCall": isGroupCall = item.firstChild.name
		if title:
			self.saved_items.save("profile name", title)
			if isGroupCall: message(isGroupCall)
		else: message(_("No open chat"))

	# Go to "unread messages" label
	@script(description=_("Move focus to 'unread messages' label"), gesture="kb:ALT+3")
	def script_goToTheLastUnreadMessage(self, gesture):
		messages = self.getMessagesElement()
		try: lastObj = messages.lastChild
		except:
			if not messages: message(_("No open chat"))
			elif not messages.lastChild: message(_("This chat is empty"))
			return False
		targetButton = False
		while lastObj:
			if lastObj.firstChild.role== Role.BUTTON  and lastObj.firstChild.firstChild.next.name == "\ue0e5":
				targetButton = lastObj
				break
			else: lastObj = lastObj.previous
		if targetButton: targetButton.setFocus()
		else: message(_("There are no unread messages in this chat"))

	# Call if it's a contact, or enter a voice chat if it's a group
	@script(description=_("Call if it's a contact, or enter a voice chat if it's a group"), gesture="kb:shift+alt+C")
	def script_call(self, gesture):
		try: targetButton = next((item for item in self._get_chat_controls() if (item.role == Role.BUTTON and item.UIAAutomationId == "Call") or (item.role == Role.LINK and item.UIAAutomationId == "GroupCall") or (item.next and item.next.UIAAutomationId == "Audio" and item.firstChild and item.firstChild.UIAAutomationId == "TitleInfo") ), False)
		except: targetButton =False
		if targetButton: targetButton.doAction()
		else: message(_("Call unavailable"))

	# Make a video call if it's a contact
	@script(description=_("Press the video call button"), gesture="kb:shift+alt+V")
	def script_videoCall(self, gesture):
		targetButton = next((item for item in self._get_chat_controls() if item.role == Role.BUTTON and item.UIAAutomationId == "VideoCall"), False)
		if targetButton: targetButton.doAction()
		else: message(_("Video call not available"))

	# Function to open instant view
	@script(description=_("Press \"Instant view\" button, if it is included in the current message"), gesture="kb:ALT+Q")
	def script_instantIew(self, gesture):
		obj = api.getFocusObject()
		if not self.is_message_object(obj): return
		targetButton = next((item.next for item in obj.children if item.UIAAutomationId == "TextBlock" and item.next.lastChild and item.next.lastChild.UIAAutomationId == "Button"), False)
		if targetButton:
			targetButton.doAction()
			targetList = next((item for item in self.getElements() if item.role == Role.LIST and item.UIAAutomationId == "ScrollingHost"), False)
			if targetList:
				item = next((item for item in targetList.children if item.name != ""), None)
				if item: item.setFocus()
		else: message(_("Button not found"))

	# End a call, decline call, or leave a voice chat
	def script_callCancellation(self, gesture):
		# The first check concerns the situation when the call is already ongoing
		# The second check concerns the situation when the user wants to leave the voice chat while in the voice chat window
		# The fourth check concerns the situation when an incoming call is received
		targetButton = next((item for item in self.getElements(self)[1:] if (item.UIAAutomationId == "Accept" and item.previous.UIAAutomationId == "Audio") or (item.UIAAutomationId == "Leave" and item.firstChild and item.firstChild.name == "\ue711") or (item.previous.UIAAutomationId == "Audio" and item.firstChild and item.firstChild.name == "\ue711")), False)
		if targetButton:
			lastFocus = api.getFocusObject()
			message(targetButton.name)
			self.fixedDoAction(self, targetButton)
			lastFocus.setFocus()

	# Mute/unmute the microphone
	@script(description=_("Press \"Mute/unmute microphone\" button"), gesture="kb:ALT+A")
	def script_microphone(self, gesture):
		obj = api.getFocusObject()
		targetButton = False
		isVoiceChat = False
		for item in self.getElements():
			if item.UIAAutomationId == "Audio" and item.previous.UIAAutomationId == "Video" and item.next.UIAAutomationId == "Accept":
				targetButton = item
				break
			elif item.UIAAutomationId == "Audio" and item.next.UIAAutomationId == "AudioInfo":
				targetButton = item
				isVoiceChat = True
				break
		if targetButton:
			if isVoiceChat:
				targetButton.doAction()
				obj.setFocus()
				def spechState(): message(targetButton.next.name)
				thr = Timer(.1, spechState).start()
				return True
			self.fixedDoAction(targetButton)
			obj.setFocus()
			def spechState(): message(targetButton.name)
			thr = Timer(.1, spechState).start()

	# Turn off/on the camera
	@script(description=_("Press \"Enable/disable camera\" button"), gesture="kb:ALT+V")
	def script_video(self, gesture):
		obj = api.getFocusObject()
		targetButton = False
		isVoiceChat = False
		for item in self.getElements():
			if item.UIAAutomationId == "Video" and item.next.UIAAutomationId == "Audio" and item.next.next.UIAAutomationId == "Accept":
				targetButton = item
				break
			elif item.UIAAutomationId == "Video" and item.next.UIAAutomationId == "VideoInfo":
				targetButton = item
				isVoiceChat = True
				break
		if targetButton:
			if isVoiceChat:
				targetButton.doAction()
				obj.setFocus()
				def spechState():
					if targetButton.firstChild.name == "\ue964": message(_("Camera on"))
					elif targetButton.firstChild.name == "\ue963": message(_("Camera off"))
				thr = Timer(.1, spechState).start()
				return
			self.fixedDoAction(targetButton)
			obj.setFocus()
			def spechState(): message(targetButton.name)
			thr = Timer(.1, spechState).start()

	# Copy current message to clipboard
	@script(description=_("Copy the message if it contains text. If the focus is on a link, the link will be copied"), gesture="kb:control+C")
	def script_copyMessage(self, gesture):
		gesture.send()
		obj = api.getFocusObject()
		# if self.is_message_object(obj):
			# textMessage = next((item.name for item in obj.children if item.UIAAutomationId in ("TextBlock", "Message", "Question", "RecognizedText")), False)
			# mes = _("Message copied")
		if obj.parent.UIAAutomationId in ("Message", "TextBlock"):
			textMessage = obj.name
			mes = _("Link copied")
		else: return
		if textMessage:
			api.copyToClip(textMessage.strip())
			message(mes)
		else: message(_("This message does not contain text"))

	# Copy message via context menu
	# @script(description=_("Copy messages with formatting preserved"), gesture="kb:control+shift+C")
	def script_copy(self, gesture):
		self.activate_option_for_menu((icons_from_context_menu["copy"]), "Messages")

	# Show message text in popup window
	# @script(description=_("Show message text in popup window"), gesture="kb:ALT+C")
	def _script_show_text_message(self, gesture):
		obj = api.getFocusObject()
		if not self.is_message_object(obj): return False
		textMessage = next((item.name for item in obj.children if item.UIAAutomationId in ("TextBlock", "Message", "Question")), False)
		if textMessage: TextWindow(textMessage.strip(), _("message text"), readOnly=False)
		else: message(_("This message does not contain text"))

	# Move the focus to the message input field. If the focus is already in this field, then move it to the last element that had focus before this field
	@script(description=_("Move the focus to the edit field. If the focus is already in the edit field, then after pressing the hotkey, it will move to where it was before"), gesture="kb:ALT+D")
	def script_moveFocusToTextMessage(self, gesture):
		obj = api.getFocusObject()
		lastFocusObject = self.saved_items.get("last focus object")
		if (obj.role == Role.EDITABLETEXT and obj.UIAAutomationId == "TextField") or (obj.role == Role.BUTTON and obj.UIAAutomationId == "ButtonAction"):
			if lastFocusObject and lastFocusObject.location: lastFocusObject.setFocus()
			return
		targetButton = self.saved_items.get("message box")
		if not targetButton or not targetButton.location or not targetButton.location.width:
			targetButton = False
			for item in reversed(self._get_chat_controls()):
				if item.role == Role.EDITABLETEXT and item.UIAAutomationId == "TextField":
					targetButton = item
					self.saved_items.save("message box", item)
					break
		if targetButton: targetButton.setFocus()
		elif lastFocusObject and lastFocusObject.location : lastFocusObject.setFocus()
		else: message(_("Message input field not found"))

	# Press the "Attach media" button
	@script(description=_("Press \"Attach file\" button"), gesture="kb:control+shift+A")
	def script_add_files(self, gesture):
		button = next((item for item in self._get_chat_controls() if item.UIAAutomationId and item.UIAAutomationId == "ButtonAttach"), None)
		if button: button.doAction()
		else: message(_("Button not found"))

	# Press the "New Conversation" button
	@script(description=_("Press \"New conversation\" button"), gesture="kb:control+N")
	def script_new_conversation(self, gesture):
		button = next((item for item in self.getElements() if item.UIAAutomationId and item.UIAAutomationId == "ComposeButton"), None)
		if button: button.doAction()
		else: message(_("Button not found"))

	# Press the "More options" button in an open chat
	# @script(description=_("Press \"More Options\" button in an open chat, voice chat, or call window"), gesture="kb:ALT+O")
	def script_showMoreOptions(self, gesture):
		labels_for_button = labels_for_button_more_options.get(conf.get("lang"), labels_for_button_more_options["en"])
		targetButton = next((item for item in self._get_chat_controls() if item.role == Role.BUTTON and (item.UIAAutomationId in ("Options", "Menu", "Settings") or item.name in labels_for_button) ), False)
		if targetButton: targetButton.doAction()
		else: message(_("Button not found"))

	# Open navigation menu
	@script(description=_("Open navigation menu"), gesture="kb:ALT+M")
	def script_showMenu(self, gesture):
		try:
			targetButton = next((item for item in self.getElements() if item.UIAAutomationId == "Photo" and item.role in (Role.BUTTON, Role.TOGGLEBUTTON)), False)
		except: targetButton = False
		if targetButton: targetButton.doAction()
		else: message(_("Navigation menu not available"))

	# Function to open the profile of the current chat
	@script(description=_("Open current chat profile"), gesture="kb:alt+shift+P")
	def script_openProfile(self, gesture):
		profile = self.saved_items.get("profile name")
		if not profile or profile.location.width == 0:
			# If the element was not cached, then we will try to find it in the window
			profile = next((item for item in self._get_chat_controls() if item.role ==Role.BUTTON and item.UIAAutomationId == "Profile"), None)
			if profile:
				# If we managed to find the element, then we cache it
				self.saved_items.save("profile name", profile)
		if profile and profile.location.width != 0:
			self.isOpenProfile = api.getFocusObject()
			profile.doAction()
		else:
			message(_("No open chat"))

	# Function of recording and sending a voice message
	@script(gesture="kb:control+R")
	def script_recordingVoiceMessage(self, gesture):
		lastFocus = api.getFocusObject()
		if conf.get("voiceMessageRecordingIndicator") == "none":
			gesture.send()
			return
		obj = False
		log.debug("We got into the voice message recording function")
		lastFocus.setFocus()
		for item in reversed(self._get_chat_controls()):
			if item.role == Role.TOGGLEBUTTON and item.UIAAutomationId == "btnVoiceMessage":
				log.debug("Record voice message button found")
				obj = item
				break
			elif item.role == Role.BUTTON and item.UIAAutomationId in ("btnSendMessage", "btnEdit"):
				message(_("Recording a voice message will not be available until the edit field is empty"))
				return
		if not obj: return
		if obj.next and obj.next.UIAAutomationId == "ElapsedLabel":
			log.debug("Second press of the record voice message button")
			if conf.get("voiceMessageRecordingIndicator") == "audio":
				winsound.PlaySound(baseDir+"send_voice_message.wav", winsound.SND_ASYNC | winsound.SND_NOSTOP)
				# Timer(.1, winsound.PlaySound, (baseDir+"send_voice_message.wav", winsound.SND_ASYNC | winsound.SND_NOSTOP)).start()
			else:
				message(_("Record sent"))
				# Timer(.1, message, (_("Voice message sent"),)).start()
		else:
			log.debug("First press of the record voice message button")
			if conf.get("voiceMessageRecordingIndicator") == "audio" and State.PRESSED in obj.states:
				winsound.PlaySound(baseDir+"start_recording_video_message.wav", winsound.SND_ASYNC)
				# Timer(.05, winsound.PlaySound, (baseDir+"start_recording_voice_message.wav", winsound.SND_ASYNC)).start()
			elif conf.get("voiceMessageRecordingIndicator") == "audio":
				winsound.PlaySound(baseDir+"start_recording_voice_message.wav", winsound.SND_ASYNC)
				# Timer(.05, winsound.PlaySound, (baseDir+"start_recording_voice_message.wav", winsound.SND_ASYNC)).start()
			elif conf.get("voiceMessageRecordingIndicator") == "text" and State.PRESSED in obj.states:
				message(_("Video"))
				# Timer(.05, message, (_("Recording voice messages"),)).start()
			else:
				message(_("Audio"))
				# Timer(.05, message, (_("Recording voice messages"),)).start()
		if conf.get("isFixedToggleButton"):
			log.debug("Standard button press")
			# self.isRecord = lastFocus
			self.isSkipName = 1
			gesture.send()
		else:
			# self.isSkipName = 2
			# gesture.send()
			obj.doAction()
			lastFocus.setFocus()

	# Voice message discard function
	# @script(gesture="kb:control+D")
	def script_cancelVoiceMessageRecording(self, gesture):
		if scriptHandler.getLastScriptRepeatCount() == 1:
			if conf.get("voiceMessageRecordingIndicator") == "none":
				conf.set("voiceMessageRecordingIndicator", "text")
				message(_("Voice recording notifications set to text"))
			elif conf.get("voiceMessageRecordingIndicator") == "text":
				conf.set("voiceMessageRecordingIndicator", "audio")
				message(_("Voice recording notifications set to sounds"))
			elif conf.get("voiceMessageRecordingIndicator") == "audio":
				conf.set("voiceMessageRecordingIndicator", "none")
				message(_("Recording voice messages has standard behavior"))
			return
		if conf.get("voiceMessageRecordingIndicator") == "none":
			gesture.send()
			return
		obj = next((item for item in reversed(self._get_chat_controls()) if (item.UIAAutomationId == "ElapsedLabel") or (item.role == Role.BUTTON and item.UIAAutomationId == "ComposerHeaderCancel")), False)
		lastFocus = api.getFocusObject()
		if obj and obj.UIAAutomationId == "ComposerHeaderCancel":
			obj.doAction()
			lastFocus.setFocus()
			if obj.previous.name == "\uea4a": message(_("Reply canceled"))
			else: message(_("Edit canceled"))
		elif obj and obj.UIAAutomationId == "ElapsedLabel":
			if conf.get("voiceMessageRecordingIndicator") == "audio": winsound.PlaySound(baseDir+"cancel_voice_message_recording.wav", winsound.SND_ASYNC | winsound.SND_NOSTOP)
			else: message(_("Recording canceled"))
		gesture.send()
		lastFocus.setFocus()
		lastFocus.setFocus()

	# Processing the message that got into focus
	def action_message_focus(self, obj):
		keywords = obj.keywords
		sender = ""
		# forward = ""
		header = False
		admin_label = ""
		reactions = []
		sender_message = self.sender_message or ""
		item = obj.firstChild
		while item:
			if item.UIAAutomationId == "Question":
				# Processing messages containing a poll
				options, votes = "", ""
				for el in obj.children:
					if el.UIAAutomationId == "Votes": votes = ". "+el.name+". "
					elif el.role == Role.TOGGLEBUTTON and el.firstChild.role == Role.PROGRESSBAR:
						if el.childCount == 3: options += self.processing_of_answer_options_in_surveys(el)
						elif el.childCount == 2: options+=el.children[1].name+", "
				if options: options = _("Answer options")+": "+options
				obj.name = obj.name.replace(item.name+", ", item.name+votes+options)
			elif conf.get("actionDescriptionForLinks")  and item.role == Role.LINK and len(item.name) > 30 and not item.UIAAutomationId and item.firstChild.UIAAutomationId == "Label":
				# Processing the description of the link contained in the message
				description = item.name.strip()
				if not conf.get("voiceFullDescriptionOfLinkToYoutube") and description.startswith("YouTube "):
					description = description.split("\n")
					description = "\n".join(description[:2])
				# We escape all symbols \
				description = description.replace("\\", "").replace("http:\\", "\\\\")
				obj.name =re.sub(r"[.,]?{}|{}".format(keywords[3], keywords[2]), r". \n{}\g<0>".format(description), obj.name)
				obj.name =re.sub(r"(https?://\S+)\?[^\s,]+", "\g<1>", obj.name)
			elif item.UIAAutomationId == "Subtitle" and len(item.name) < 15 and " / " in item.name:
				# Checking if a message is a voice message
				obj.name = item.name+", "+obj.name.replace(item.name[-5:], "")
			elif item.UIAAutomationId == "HeaderLabel": header = item
			item = item.next
		

		# Checking if a message is a call
		try:
			if obj.firstChild.role == Role.LINK and not obj.firstChild.name and obj.childCount == 7 and obj.children[1].UIAAutomationId == "TitleLabel" and obj.children[3].role == Role.STATICTEXT:
				a = obj.children[1].name
				b = ",".join(obj.children[3].name.split(",")[1:])
				obj.name = obj.name.replace(a, a+b)
				obj.index_last_part_in_message += len(b)
		except: pass

		# Checking Whether to Add a Message Sender Name
		profile_name = self.saved_items.get("profile name")
		if conf.get("saySenderName") in ("sent", "all") and sender_message == "send" and not header: sender = _("You")+".\n"
		elif conf.get("saySenderName") in ("received", "all") and profile_name and obj.simpleFirstChild.UIAAutomationId not in ("Photo", "1HeaderLabel", "PhotoRoot") and obj.simpleFirstChild.location.left - obj.location.left < 35 and not header: sender = profile_name.firstChild.name+".\n"
		
		# Check the status of the message, whether it is read and sent
		# Checking only sent messages
		if keywords[0] in self.end_text:
			# If the message is read, delete information about it
			obj.name = obj.name.replace(keywords[0], ".", -1)
		elif keywords[1] in self.end_text:
			# If the message is not read, check whether it is necessary to display information about it
			if (sender_message == "received") or (profile_name and profile_name.childCount == 1):
				obj.name = obj.name.replace(keywords[1], ".", -1)
			elif conf.get("unreadBeforeMessageContent"):
				obj.name = obj.name.replace(keywords[1], ".", -1)
				obj.name = keywords[1][2:]+". "+obj.name
		if not conf.get("announce_endthe_message") and obj.index_last_part_in_message:
			obj.name = obj.name[:obj.index_last_part_in_message]
		if keywords[3] in self.end_text:
			# Removal of the phrase "administrator" and the phrase "owner" in messages
			list_text = obj.name.split("\n")
			key_phrases = phrase_administrator_in_message.get(conf.get("lang"), phrase_administrator_in_message["en"])
			en_key_phrases = phrase_administrator_in_message["en"]
			if not conf.get("notify administrators in messages") and len(list_text) > 1 and list_text[1] in (", "+key_phrases[0]+". \r", ", "+key_phrases[1]+". \r", ", "+en_key_phrases[0]+". \r", ", "+en_key_phrases[1]+". \r"):
				del list_text[1]
				obj.name = "\n".join(list_text)


		obj.name = sender+obj.name
		# Check if a message is selected
		if State.SELECTED in obj.states: obj.name = _("Selected")+". "+obj.name
		return obj.name

	# Processing the focused element from the list of chats
	def actionChatElementInFocus(self, obj):
		# If the user does not want to change the order of elements in the chat name, then we immediately terminate the function to improve the response speed
		if conf.get("voiceTypeAfterChatName") == "beforeName": return obj.name
		item = obj.firstChild
		while item:
			if item.UIAAutomationId == "TitleLabel":
				title = item.name
				type = obj.name.split(", ")[0] if not obj.name.startswith(title) else ""
				if not type: break
				elif type and conf.get("voiceTypeAfterChatName") == "afterName":
					obj.name = obj.name.replace(type+", "+title, title+", "+type, 1)
				elif type and conf.get("voiceTypeAfterChatName") == "don'tVoice":
					obj.name = obj.name.replace(type+", ", "", 1)
				break
			item = item.next
		return obj.name

	# Change the announce level of progress bars
	@script(description=_("Toggle progress bar announcements"), gesture="kb:ALT+U")
	def script_toggleVoicingPerformanceIndicators(self, gesture):
		if conf.get("voicingPerformanceIndicators") == "none":
			conf.set("voicingPerformanceIndicators", "all")
			message(_("Announce all progress bars"))
		else:
			conf.set("voicingPerformanceIndicators", "none")
			message(_("Do not announce any progress bars"))

	def script_reviewRecentMessage(self, gesture):
		try: index = int(gesture.mainKeyName[-1])
		except (AttributeError, ValueError): return
		if index == 0: index = 10
		obj = self.getMessagesElement()
		if not obj:
			message(_("No open chat"))
			return
		target = obj.lastChild
		if not target:
			message(_("This chat is empty"))
			return
		i = 0
		while target:
			child = target.firstChild
			if child.role not in (Role.BUTTON, Role.GROUPING):
				i += 1
				if i == index:
					message(self.action_message_focus(target))
					api.setNavigatorObject(target)
					break
			target = target.previous
		if i < index:
			message(_("This chat is empty"))
			return


	# Focus change tracking
	def event_focusEntered(self, obj, nextHandler):
		seek_focus = getattr(self, "_seek_focus", None)
		if (
			seek_focus
			and time.monotonic() <= seek_focus[2]
			and obj.role == Role.LIST
			and getattr(obj, "UIAAutomationId", "") == "Messages"
		):
			return
		nextHandler()

	def event_gainFocus(self, obj, nextHandler):
		seek_focus = getattr(self, "_seek_focus", None)
		if seek_focus:
			slider, original, deadline = seek_focus[:3]
			if time.monotonic() <= deadline:
				if obj == slider:
					return
				if obj == original:
					self._seek_focus = None
					if len(seek_focus) == 4 and seek_focus[3]:
						obj.selected_media, obj.list_media, obj.media, navigator = seek_focus[3]
						queueHandler.queueFunction(queueHandler.eventQueue, api.setNavigatorObject, navigator)
					return
			self._seek_focus = None
		if conf.get("automatically announce new messages") and Chat_update.pouse:
			# Since the timer is suspended when the program window is minimized, it needs to be restored as soon as the focus is set on some element in the window
			Chat_update.restore(self)
		if conf.get("automatically announce activity in chats") and Title_change_tracking.pouse:
			# Since the timer is suspended when the program window is minimized, it needs to be restored as soon as the focus is set on some element in the window
			Title_change_tracking.restore(self.saved_items)
		if self.isSkipName:
			speech.cancelSpeech()
			self.isSkipName -= 1
			return True
		elif self.isOpenProfile:
			self.isOpenProfile = False
			panel = next((item for item in self.getElements() if item.UIAAutomationId == "ScrollingHost"), None)
			if panel:
				self.profile_panel_element = panel
				panel.firstChild.setFocus()
		elif self.execute_context_menu_option:
			try: targetButton = next((item for item in obj.parent.children if item.firstChild.name in self.execute_context_menu_option), False)
			except: targetButton = False
			self.execute_context_menu_option = False
			if targetButton: targetButton.doAction()
			else: self.keys["escape"].send()
			return
		elif self.isRecord:
			self.isRecord.setFocus()
			self.isRecord = False
			self.isSkipName = 1
			return True
		elif self.isDelete:
			self.deleteMessageAndChat(obj)
			return
		if obj.role == Role.LISTITEM:
			speech.cancelSpeech()
			if self.is_message_object(obj):
				self.saved_items.save("last focus object", obj)
				obj.name = self.action_message_focus(obj)
			elif obj.parent.UIAAutomationId == "ChatsList":
				self.saved_items.save("last focused chat", obj)
				obj.name = self.actionChatElementInFocus(obj)
			elif obj.parent.UIAAutomationId == "ScrollingHost":
				if obj.name == "" and obj.childCount != 0:
					for item in obj.children: obj.name+=item.name
				elif obj.name.startswith("inlineQueryResult"):
					# Processing inline results
					name = [item.name for item in obj.children if item.name != ""]
					obj.name = ". ".join(name)
			elif obj.name == "Unigram.ViewModels.MessageViewModel": obj.name = obj.firstChild.name
			elif obj.name.startswith("EETypeRva"): obj.name = ", ".join([item.name for item in obj.children[1:]])
			elif obj.name == "Unigram.Entities.StoragePhoto": obj.name = _("Image")
			elif obj.name == "Unigram.ViewModels.Folders.FilterFlag": obj.name = obj.children[1].name
			elif obj.name.startswith("chatTheme {"): obj.name = obj.firstChild.name
			elif obj.name.startswith("forumTopic {\n  info = forumTopicInfo {"):
				labels = [label.name for label in obj.children if label.UIAAutomationId in ("TitleLabel", "BriefInfo", "TimeLabel") ]
				obj.name = ". ".join((labels[0], labels[2], labels[1]))
		elif obj.role == Role.EDITABLETEXT:
			try:
				# Determining if this input field is a message input field. If yes, then check if its title needs to be changed
				if obj.UIAAutomationId == "TextField" and (obj.previous.UIAAutomationId == "ComposerHeaderCancel" or obj.previous.previous.UIAAutomationId == "ComposerHeaderCancel"):
					label = obj.previous.previous.previous if obj.previous.UIAAutomationId == "ButtonMore" else obj.previous.previous
					if label.name == "\uea4b": obj.name = _("Editing")
					elif label.name == "\uea4a": obj.name = _("Reply")
			except: pass
		elif obj.role == Role.LINK:
			try:
				if obj.UIAAutomationId in ("Button", "Download") and obj.parent.parent.parent.UIAAutomationId == "Messages":
					# Announcing the name and size of the file when the focus is on the button to open or download this file
					def action(title, subtitle):
						arr = subtitle.split(" - ")
						for index, value in enumerate(arr):
							if ":" in value: arr[index] = _("Duration")+": "+arr[index]
							else: arr[index] = _("Size")+": "+arr[index]
						subtitle = ". ".join(arr)
						return ": "+title+". "+subtitle
					if obj.next.UIAAutomationId == "Title" and obj.next.next.UIAAutomationId == "Subtitle": obj.name += action(obj.next.name, obj.next.next.name)
					elif obj.next.next.UIAAutomationId == "Title" and obj.next.next.next.UIAAutomationId == "Subtitle": obj.name += action(obj.next.next.name, obj.next.next.next.name)
				elif obj.parent.UIAAutomationId in ("TextBlock", "Message"): speech.cancelSpeech()
			except: pass
		elif obj.role == Role.BUTTON:
			try:
				# Add a label to unmute the microphone on a voice call
				# Add a label to turn on the camera on a voice call
				if obj.UIAAutomationId == "Audio" and obj.firstChild.name == "\ue720" and obj.next.UIAAutomationId == "AudioInfo": obj.name = obj.next.name
				elif obj.UIAAutomationId == "Video" and obj.firstChild.name == "\ue963": obj.name = _("Enable video")
				elif obj.UIAAutomationId == "Video" and obj.firstChild.name == "\ue964": obj.name = _("Disable video")
			except: pass
		elif obj.role == Role.TOGGLEBUTTON:
			try:
				# Checking if a toggle button is an answer option in a vote
				if "reactionTypeEmoji {" in obj.name:
					obj.name = re.sub(r"^(.+)reactionTypeEmoji.+\"(.)\".+", "\g<1>\g<2>", obj.name, flags=re.S)
				if obj.firstChild.UIAAutomationId == "Loading"  and obj.lastChild.UIAAutomationId == "Votes" and obj.childCount == 3: obj.name = self.processing_of_answer_options_in_surveys(obj)
			except: pass
		if obj.name == "":
			if obj.firstChild and obj.firstChild.name in labels_in_buttons: # If the button contains an icon, check if the dictionary contains the label for that icon
				obj.name = labels_in_buttons[obj.firstChild.name]
			elif obj.UIAAutomationId in labels_for_buttons: # If the button has a label, separate it by words and assign it as the item name
				obj.name = labels_for_buttons[obj.UIAAutomationId]
			elif obj.UIAAutomationId:
				obj.name = ''.join(' ' + char.lower() if char.isupper() else char for char in obj.UIAAutomationId)
				obj.name = "".join(obj.name[1:]).capitalize()
			elif obj.childCount > 1:
				name = [item.name for item in obj.children if item.name != ""]
				obj.name = "/. ".join(name)
		nextHandler()

	# Processing item initialization
	def chooseNVDAObjectOverlayClasses(self, obj, clsList):
		try:
			if obj.role == Role.LISTITEM and  obj.name and obj.isFocusable:
				parent = obj.parent
				if parent.UIAAutomationId == "ChatFolders":
					self.tabs_folder_element = parent
					if conf.get("voiceFolderNames") and State.SELECTED in obj.states: self.change_chats_folder(obj, parent.UIAAutomationId)
					return True
				elif parent.UIAAutomationId == "Navigation":
					clsList.insert(0, SettingsPanelListItem)
					return True
				elif parent.UIAAutomationId in ("ChatsList", "TopicList"): return
				# We check whether the element contains phrases that will help us identify it as a message
				keywords = keywordsInMessages.get(conf.get("lang"), keywordsInMessages["en"])
				name = obj.name[-200:]
				self.sender_message = "received" if keywords[3] in name else "send" if keywords[2] in name else ""
				self.end_text = name
				if self.sender_message or (parent.role == Role.LISTITEM and parent.location.width > 800):
					clsList.insert(0, Message_list_item)
			elif conf.get("action_when_pressing_up_arrow_in_text_field") != "normal" and obj.role == Role.EDITABLETEXT and obj.UIAAutomationId == "TextField":
				# Add processing for pressing the up arrow key to the message input field
				clsList.insert(0, EditableText)
			elif obj.role == Role.BUTTON and obj.UIAAutomationId == "Profile":
				self.saved_items.save("profile name", obj)
			elif obj.UIAAutomationId in ("Audio", "Video"):
				clsList.insert(0, Audio_and_video_button)
			# elif obj.role == Role.BUTTON and obj.UIAAutomationId == "Explanation":
				# clsList.insert(0, ExplanationCorrectAnswerInQuiz)
			# Current Unigram exposes the Seek slider as a custom control, not a slider
			elif obj.UIAAutomationId == "Slider" and (obj.role == Role.SLIDER or obj.name == "Seek"):
				self.saved_items.save("slider", obj)
			elif conf.get("voicingPerformanceIndicators") == "none" and obj.role == Role.PROGRESSBAR:
				clsList.pop(0)
		except Exception as e: pass

	def deleteMessageAndChat(self, obj):
		if not conf.get("confirmation_at_deletion"): speech.cancelSpeech()
		if self.isDelete["state"] == 0 and obj.role == Role.MENUITEM:
			for item in obj.parent.children:
				if item.firstChild.name == icons_from_context_menu["delete"]:
					self.isDelete["state"] = 1
					item.doAction()
					if conf.get("confirmation_at_deletion"): self.isDelete = False
					return
			self.isDelete = False
			self.keys["escape"].send()
		elif self.isDelete["state"] == 1 and obj.role in (Role.CHECKBOX, Role.BUTTON):
			targetButton = next((x for x in self.isDelete["elements"] if x.location and x.location.width), False)
			if obj.role == Role.CHECKBOX:
				# Checking if a checkbox needs to be checked to delete on both sidyes
				if obj.UIAAutomationId in ("CheckBox", "RevokeCheck") and ((self.isDelete["isCompleteDeletion"] and State.CHECKED not in obj.states) or (not self.isDelete["isCompleteDeletion"] and State.CHECKED in obj.states)): obj.doAction()
				obj.parent.lastChild.previous.doAction()
			elif obj.role == Role.BUTTON:
				obj.doAction()
			if targetButton: targetButton.setFocus()
			elif self.isDelete["list"] == "messages": self.script_toLastMessage(False)
			elif self.isDelete["list"] == "chats": self.script_toChatList(False)
			self.isDelete["state"] = 2
		elif self.isDelete["state"] != 1:
			if self.isDelete["message"] == "audio": winsound.PlaySound(baseDir+"delete.wav", winsound.SND_ASYNC)
			else: message(self.isDelete["message"])
			# if self.isDelete["list"] == "messages": message(self.action_message_focus(obj))
			if self.isDelete["list"] == "messages": message(obj.name)
			elif self.isDelete["list"] == "chats": message(self.actionChatElementInFocus(obj))
			self.isDelete = False

	@script(description=_("Delete a message or chat"), gesture="kb:ALT+delete")
	def script_deletion(self, gesture):
		if not self.isDelete and not self.startDeleteMessage(False): gesture.send()
	@script(description=_("Delete message or chat from both sides"), gesture="kb:shift+delete")
	def script_completeDeletion(self, gesture):
		if not self.isDelete and not self.startDeleteMessage(True): gesture.send()
	@script(description=_("Switch to selection mode"), gesture="kb:control+space")
	def script_selectMessage(self, gesture):
		self.activate_option_for_menu((icons_from_context_menu["select"]), "Messages")
	@script(description=_("Forward message"), gesture="kb:ALT+F")
	def script_forwardMessage(self, gesture):
		self.activate_option_for_menu((icons_from_context_menu["forward"]), "Messages")
	@script(description=_("Mark a chat as read"), gesture="kb:ALT+shift+R")
	def script_readMessage(self, gesture):
		self.activate_option_for_menu((icons_from_context_menu["read"], icons_from_context_menu["unread"]), "ChatsList")
	@script(description=_("Save file as..."))
	def script_save_file(self, gesture):
		self.activate_option_for_menu((icons_from_context_menu["save_as"]), "Messages")
	@script(description=_("Pin a message or chat"))
	def script_attach(self, gesture):
		self.activate_option_for_menu((icons_from_context_menu["attach"], icons_from_context_menu["unpin"]))
	def _select_from_raw_menu(self, request, process_id, retries=15):
		if getattr(self, "_selection_menu_request", None) is not request:
			return
		import core
		try:
			import UIAHandler
			client = UIAHandler.handler.clientObject
			walker = client.RawViewWalker
			focus = client.GetFocusedElement()
			if focus and focus.CurrentProcessId == process_id and focus.CurrentControlType == 50011:
				item = walker.GetFirstChildElement(walker.GetParentElement(focus))
				for _ in range(48):
					if not item:
						break
					if item.CurrentControlType == 50011:
						child = walker.GetFirstChildElement(item)
						for _ in range(12):
							if not child:
								break
							if child.CurrentName == icons_from_context_menu["select"]:
								pattern = item.GetCurrentPattern(UIAHandler.UIA_InvokePatternId)
								pattern.QueryInterface(UIAHandler.IUIAutomationInvokePattern).Invoke()
								self._selection_menu_request = None
								return
							child = walker.GetNextSiblingElement(child)
					item = walker.GetNextSiblingElement(item)
		except Exception:
			log.debug("Could not inspect the Unigram selection menu", exc_info=True)
		if retries:
			core.callLater(100, self._select_from_raw_menu, request, process_id, retries - 1)
		else:
			self._selection_menu_request = None

	def activate_option_for_menu(self, option, list_name=False):
		if self.execute_context_menu_option: return False
		obj = api.getFocusObject()
		if list_name == "Messages" and not self.is_message_object(obj): return False
		elif list_name == "ChatsList" and obj.parent.UIAAutomationId and obj.parent.UIAAutomationId != list_name: return False
		elif not list_name and (not self.is_message_object(obj) and obj.parent.UIAAutomationId and obj.parent.UIAAutomationId != "ChatsList"): return
		if option == icons_from_context_menu["select"]:
			import core
			request = self._selection_menu_request = object()
			self.keys["Applications"].send()
			core.callLater(100, self._select_from_raw_menu, request, obj.processID)
			return
		self._selection_menu_request = None
		self.execute_context_menu_option = option
		self.keys["Applications"].send()
	def script_action_escape_key(self, gesture):
		gesture.send()
		if self.is_exit_from_media:
			lastFocusObject = self.saved_items.get("last focus object")
			if lastFocusObject and lastFocusObject.location:
				lastFocusObject.setFocus()
			self.is_exit_from_media = False

	__gestures = {
		"kb:escape": "action_escape_key",
		"kb:space": "actionMediaInMessage",
		"kb:control+D": "cancelVoiceMessageRecording",
	}

	def startDeleteMessage(self, isCompleteDeletion = False):
		obj = api.getFocusObject()
		if self.is_message_object(obj) or obj.parent.UIAAutomationId == "ChatsList":
			self.isDelete = {"isCompleteDeletion": isCompleteDeletion, "elements": [], "message": "", "list": "", "state": 0}
			if self.is_message_object(obj):
				self.isDelete["list"] = "messages"
				if self.isDelete["isCompleteDeletion"]: self.isDelete["message"] = _("Message deleted on both sides")
				else: self.isDelete["message"] = _("Message deleted")
			elif obj.parent.UIAAutomationId == "ChatsList":
				self.isDelete["list"] = "chats"
				if obj.children[1].name == "": self.isDelete["message"] = _("You left the group")
				elif obj.children[1].name == "": self.isDelete["message"] = _("You left the channel")
				elif obj.children[1].name == "" and self.isDelete["isCompleteDeletion"]: self.isDelete["message"] = _("Bot removed and blocked")
				elif obj.children[1].name == "": self.isDelete["message"] = _("Bot removed")
				elif self.isDelete["isCompleteDeletion"]: self.isDelete["message"] = _("Chat deleted on both sides")
				else: self.isDelete["message"] = _("Chat deleted")
			if conf.get("audioPlaybackWhenDeleted"): self.isDelete["message"] = "audio"
			if obj.parent.role == Role.LISTITEM: obj = obj.parent
			if obj.next and obj.next.role == Role.LISTITEM and obj.next.childCount > 1: self.isDelete["elements"].append(obj.next.firstChild)
			if obj.previous and obj.previous.role == Role.LISTITEM and obj.previous.childCount > 1: self.isDelete["elements"].append(obj.previous.firstChild)
			if obj.previous and obj.previous.previous and obj.previous.previous.role == Role.LISTITEM and obj.previous.previous.childCount > 1: self.isDelete["elements"].append(obj.previous.previous.firstChild)
			if obj.next and obj.next.next and obj.next.next.role == Role.LISTITEM and obj.next.next.childCount > 1: self.isDelete["elements"].append(obj.next.next.firstChild)
			self.keys["Applications"].send()
			return True
		else: return False


	def fixedDoAction(self, obj):
		p = obj.location.center
		oldX, oldY = winUser.getCursorPos()
		winUser.setCursorPos(p.x, p.y)
		mouseHandler.executeMouseEvent(winUser.MOUSEEVENTF_LEFTDOWN, 0, 0)
		mouseHandler.executeMouseEvent(winUser.MOUSEEVENTF_LEFTUP, 0, 0)
		winUser.setCursorPos(oldX, oldY)

	def change_chats_folder(self, obj, parent):
		tab_items = obj.name.split(", ")
		count_chats = None
		last_selected_folder = self.saved_items.get("last selected folder")
		if last_selected_folder != tab_items[0]:
			self.saved_items.save("last selected folder", tab_items[0])
			if len(tab_items) > 1 and tab_items[1] != "0": count_chats = tab_items[1]
		else: return False
		text = self.saved_items.get("last selected folder")
		if count_chats: text+= ", "+count_chats
		queueHandler.queueFunction(queueHandler.eventQueue, message, text)

	# Data copy function for broadcasting
	@script(description=_("Copy data for broadcasting to the clipboard"), gesture="kb:ALT+shift+L")
	def script_copy_data_for_broadcast(self, gesture):
		dialog = next((item for item in self.getElements() if item.role == Role.DIALOG), False)
		if not dialog:
			message(_("Broadcast window not found"))
			return False
		data_area = next((item for item in dialog.children if item.role == Role.PANE and item.UIAAutomationId == "ContentScrollViewer"), False)
		if not data_area:
			message(_("Broadcast window not found"))
			return False
		url = next((item for item in data_area.children if item.UIAAutomationId == "Presenter"), False)
		key = url.next.next
		result_message = f"{url.previous.name}: {url.name}\n{key.previous.name}: {key.name}"
		api.copyToClip(result_message.strip())
		text_message = _("%url and %key copied to clipboard")
		text_message = text_message.replace("%url", url.previous.name)
		text_message = text_message.replace("%key", key.previous.name)
		message(text_message)


	def get_playback_slider(self):
		slider = self.saved_items.get("slider")
		if slider and slider.location and slider.location.width: return slider
		# The slider is only saved when NVDA has created it, which may never happen
		slider = next((item for item in self._get_chat_controls() if item.UIAAutomationId == "Slider" and (item.role == Role.SLIDER or item.name == "Seek")), None)
		if slider and slider.location and slider.location.width:
			self.saved_items.save("slider", slider)
			return slider
		return False

	def send_key_without_held_modifiers(self, key_name):
		# NVDA's send() only presses the modifiers of the gesture itself. The Ctrl and
		# Alt the user is still holding stay down, so Unigram received Ctrl+Alt+Arrow
		# and ignored it. Lift them around the key and press them back afterwards.
		held = [code for code in (winUser.VK_CONTROL, winUser.VK_MENU, winUser.VK_SHIFT, winUser.VK_LWIN, winUser.VK_RWIN) if winUser.getAsyncKeyState(code) & 32768]
		for code in held: winUser.keybd_event(code, 0, winUser.KEYEVENTF_KEYUP, 0)
		try: KeyboardInputGesture.fromName(key_name).send()
		finally:
			# Press back exactly what was lifted, or the shortcut stops repeating while held
			for code in held: winUser.keybd_event(code, 0, 0, 0)

	def rewind_voice_message(self, direction):
		slider = self.get_playback_slider()
		if not slider:
			message(_("Nothing is playing right now"))
			return False
		obj = api.getFocusObject()
		self._seek_focus = (slider, obj, time.monotonic() + 0.5)
		try:
			slider.setFocus()
			self.send_key_without_held_modifiers(direction)
			obj.setFocus()
			speech.cancelSpeech()
		except Exception:
			self._seek_focus = None
			raise

	def script_rewind_voice_message(self, gesture):
		try: index = int(gesture.mainKeyName[-1])
		except (AttributeError, ValueError): return
		slider = self.saved_items.get("slider")
		if not slider or slider.location.width == 0:
			message(_("Nothing is playing right now"))
			return False
		obj = api.getFocusObject()
		part = slider.location.width // 10
		x = slider.location.left + (part * index)
		y = slider.location.top + (slider.location.height // 2)
		winUser.setCursorPos(x, y)
		mouseHandler.executeMouseEvent(winUser.MOUSEEVENTF_LEFTDOWN, 0, 0)
		mouseHandler.executeMouseEvent(winUser.MOUSEEVENTF_LEFTUP, 0, 0)
	
	
	@script(description=_("Fast forward a voice message"), gesture="kb:control+ALT+rightArrow")	
	def script_rewindVoiceMessageForward(self, gesture):
		self.rewind_voice_message("rightArrow")

	@script(description=_("Rewind voice message"), gesture="kb:control+ALT+leftArrow")
	def script_rewindVoiceMessageBack(self, gesture):
		self.rewind_voice_message("leftArrow")

	def script_set_reaction(self, gesture):
		obj = api.getFocusObject()
		if not self.is_message_object(obj): return
		# p = obj.location.center
		# winUser.setCursorPos(p.x, p.y)
		# mouseHandler.executeMouseEvent(winUser.MOUSEEVENTF_RIGHTDOWN, 0, 0)
		# mouseHandler.executeMouseEvent(winUser.MOUSEEVENTF_RIGHTUP, 0, 0)
		self.keys["Applications"].send()
		try: index = int(gesture.mainKeyName[-1])
		except (AttributeError, ValueError): return
		self.is_set_reaction = index


	def processing_of_answer_options_in_surveys(self, obj):
		tmp_el = obj.firstChild
		processing_of_answer_options_in_surveys = False # Checking the correctness of the answer in the vote
		while tmp_el.next: # Going through the elements, checking if this option is the correct answer in the vote
			tmp_el = tmp_el.next
			if tmp_el.name == "\uf13e": processing_of_answer_options_in_surveys = True
		_("Right answer") # This is necessary for this phrase to appear in the translation dictionary
		return f'{_("Right answer")+": " if processing_of_answer_options_in_surveys else ""}{obj.name}, '


	# A timer that checks if the voice message has been converted to text
	def waiting_for_recognition(self, obj):
		interval = .5
		def tick(obj):
			if not obj or not obj.next: return
			if obj.next.UIAAutomationId == "RecognizedText" and obj.next.name:
				def speak_result():
					if obj and obj.next: text = obj.next.name
					else: text = ""
					queueHandler.queueFunction(queueHandler.eventQueue, message, text)
				Timer(.4, speak_result).start()
				try: playWaveFile(baseDir+"RecognitionFinish.wav")
				except: pass
				return
			else: 
				Timer(interval, tick, [obj]).start()
		Timer(interval, tick, [obj]).start()

	# Converting voice messages to text
	@script(description=_("Convert voice message to text"), gesture="kb:NVDA+ALT+R")
	def script_Recognize_voice_message(self, gesture):
		obj = api.getFocusObject()
		button = next((item for item in obj.children if item.UIAAutomationId == "Recognize"), None)
		if button:
			# if button.next and button.next.UIAAutomationId == "RecognizedText":
			if State.PRESSED in button.states or button.next and button.next.UIAAutomationId == "RecognizedText":
				if button.next.UIAAutomationId == "RecognizedText" and button.next.name: message(_("This voice message is already converted to text"))
				elif button.next.UIAAutomationId == "RecognizedText" and button.next.name == "": message(_("Converting this voice message is already in process"))
				return
			button.doAction()
			obj.setFocus()
			try: playWaveFile(baseDir+"RecognitionStart.wav")
			except: message("Conversion started")
			self.waiting_for_recognition(button)
		else: message(_("Button not found"))


	@script(description=_("Enable automatic reading of new messages in the current chat"), gesture="kb:ALT+L")
	def script_toggle_live_chat(self, gesture):
		if Chat_update.toggle(self): message(_("Automatic reading of messages is enabled"))
		else: message(_("Automatic reading of new messages is disabled"))
	
	@script(description=_("Show a list of all UnigramPlus shortcuts"), gesture="kb:ALT+H")
	def script_help(self, gesture):
		a = next((item for item in list(addonHandler.getAvailableAddons()) if item.name == "unigramPlus"), None)
		a = a.getDocFilePath()
		# We replace the file extension, because we need an md file
		a = a[:-4]+"md"
		with open(a, "r", encoding="utf-8") as file:
			text = file.read()
		blocks = text.split("\n\n")
		count_rows = [len(item.split("\n")) for item in blocks]
		index = count_rows.index(max(count_rows))
		text = blocks[index]
		text = text.replace("* ", "")
		text = text.replace("## ", "")
		TextWindow(text.strip(), _("List of shortcuts"), readOnly=True)


	@script(description=_("Go to the end"), gesture="kb:ALT+end")
	def script_to_down(self, gesture):
		button = next((button for button in self._get_chat_controls() if button.role == Role.BUTTON and button.UIAAutomationId == "MessagesButton"), None)
		if button: button.doAction()
		else: message(_("Button not found"))

	@script(description=_("Go to the list with search results"), gesture="kb:ALT+I")
	def script_go_to_list_search_results(self, gesture):
		obj = api.getFocusObject()
		btn = next((element.next for element in self._get_chat_controls()
			if element.role == Role.EDITABLETEXT and element.UIAAutomationId == "Field" and "/" in element.next.name and element.next.role == Role.BUTTON), None)
		if btn:
			btn.doAction()
		else: message(_("Button not found"))
	
	@script(description=_("Go to the next search result"), gesture="kb:F3")
	def script_go_to_previous_search_result(self, gesture):
		obj = api.getFocusObject()
		btn = next((element for element in self._get_chat_controls()
			if element.UIAAutomationId == "SearchPrevious"and element.role == Role.BUTTON), None)
		if btn and State.FOCUSABLE in btn.states: btn.doAction()
		elif btn: message(_("No next search result"))
		else: message(_("Button not found"))
	
	@script(description=_("Go to the previous search result"), gesture="kb:shift+F3")
	def script_go_to_next_search_result(self, gesture):
		obj = api.getFocusObject()
		btn = next((element for element in self._get_chat_controls()
			if element.UIAAutomationId == "SearchNext"and element.role == Role.BUTTON), None)
		if btn and State.FOCUSABLE in btn.states: btn.doAction()
		elif btn: message(_("No previous search result"))
		else: message(_("Button not found"))


def is_version_greater(v1, v2):
    parts1 = list(map(int, v1.split('.')))
    parts2 = list(map(int, v2.split('.')))
    
    # Equal the length of two lists by adding zero
    length = max(len(parts1), len(parts2))
    parts1 += [0] * (length - len(parts1))
    parts2 += [0] * (length - len(parts2))
    
    for p1, p2 in zip(parts1, parts2):
        if p1 > p2:
            return True
        elif p1 < p2:
            return False
    return False  # Equality
