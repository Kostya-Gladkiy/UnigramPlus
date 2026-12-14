# -*- coding:utf-8 -*-
import appModuleHandler
import api
from controlTypes import Role, State
import speech
import speech
import ui
from ui import message
from logHandler import log
from scriptHandler import script
import scriptHandler
import addonHandler
from NVDAObjects.UIA import UIA
from .cnf import conf
from .telegram_desktop_message import Cell, learn_reply_label, may_be_reply, ParsedMessage

addonHandler.initTranslation()

names = {
	"list_messages": ("Messages", "Повідомлення"),
	"message_input": ("Message...", "Повідомлення..."),
	"chat_list": ("Chats", "Чати"),
}

# The message lists of Telegram Desktop, by the end of their automation id, which is the same in every
# language: the chat (HistoryInner) and the lists of replies, topics and scheduled messages (ListWidget)
_MESSAGE_LIST_IDS = ("class HistoryInner", "class HistoryView::ListWidget")
# How many messages on each side of the focused one show the label of the reply cell
_LEARNING_NEIGHBORS = 15
_REPLY_LABEL_KEY = "telegram_desktop_reply_label"


def _is_message(obj):
	if obj.role != Role.LISTITEM:
		return False
	automation_id = getattr(obj, "UIAAutomationId", "") or ""
	return automation_id.endswith(_MESSAGE_LIST_IDS)


def _cells(obj):
	try:
		return [Cell(child.name or "", child.value or "") for child in obj.children]
	except Exception:
		return []


def _neighbor_rows(obj):
	rows = [_cells(obj)]
	for step in ("previous", "next"):
		current = obj
		for _ in range(_LEARNING_NEIGHBORS):
			current = getattr(current, step, None)
			if current is None:
				break
			if current.role == Role.LISTITEM:
				rows.append(_cells(current))
	return rows


class Message(UIA):
	"""A message in a chat. Its name drops "Read" and the replied message, which the Left arrow tells."""
	scriptCategory = "UnigramPlus"

	def _parsed(self):
		raw_name = super()._get_name()
		cached = getattr(self, "_parsed_cache", None)
		if cached and cached.raw_name == raw_name:
			return cached
		cells = _cells(self)
		parsed = ParsedMessage(cells, raw_name, self.appModule.reply_label(self, cells))
		self._parsed_cache = parsed
		return parsed

	def _get_name(self):
		try:
			return self._parsed().name
		except Exception:
			log.debugWarning("Telegram Desktop message", exc_info=True)
			return super()._get_name()

	@script(
		# TRANSLATORS: Input help message for announcing the original message that was replied to
		description=_("Announce the original message, the message that was replied to"),
		gesture="kb:leftArrow"
	)
	def script_announce_reply(self, gesture):
		reply = self._parsed().reply
		if reply:
			message(reply)


class AppModule(appModuleHandler.AppModule):
	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self.chat_list = None
		self.list_messages = None
		self.window = None
		self.message_input = None
		# The reply label is checked against the open chat once a session: Telegram's language may have changed
		self._reply_label_checked = False
		print("Initializing Telegram Desktop AppModule")
		
	@script(description=_("Go to chats"), gesture="kb:ALT+1")
	def script_go_to_list_chats(self, gesture):
		if self.chat_list and self.chat_list.location:
			self.chat_list.setFocus()
			return
		window = self.get_window()
		el = window.simpleFirstChild
		while el:
			if el.name in names["chat_list"] and el.role == Role.LIST:
				el.setFocus();
				self.chat_list = el
				return
			el = el.simpleNext
	
	@script(description=_("Go to messages"), gesture="kb:ALT+2")
	def script_go_to_list_messages(self, gesture):
		if self.list_messages and self.list_messages.location:
			self.list_messages.setFocus()
			return
		window = self.get_window()
		el = window.simpleFirstChild
		while el:
			if el.name in names["list_messages"] and el.role == Role.LIST:
				el.name = ""
				el.setFocus();
				self.list_messages = el
				return
			el = el.simpleNext
	
	@script(description=_("Go to message input field"), gesture="kb:ALT+d")
	def script_go_to_message_input(self, gesture):
		if self.message_input and self.message_input.location:
			self.message_input.setFocus()
			return
		window = self.get_window()
		el = window.simpleFirstChild
		while el:
			if el.name in names["message_input"] and el.role == Role.EDITABLETEXT:
				el.setFocus();
				self.message_input = el
				return
			el = el.simpleNext
	

	def reply_label(self, message_obj, cells):
		"""The label of the reply cell, in Telegram's language. Learned from the messages and kept in
		the settings, as a chat with no replies in sight does not show it. The messages around are read
		only when the focused one may be a reply, and so may show the label."""
		if not self._reply_label_checked and may_be_reply(cells):
			learned = learn_reply_label(_neighbor_rows(message_obj))
			if learned:
				self._reply_label_checked = True
				if learned != conf.get(_REPLY_LABEL_KEY):
					conf.set(_REPLY_LABEL_KEY, learned)
		return conf.get(_REPLY_LABEL_KEY, "")

	def chooseNVDAObjectOverlayClasses(self, obj, clsList):
		if UIA in clsList and _is_message(obj):
			clsList.insert(0, Message)

	def get_object(self, name):
		window = api.getForegroundObject().children
		for child in window:
			if child.name == name:
				return child
		return None

	def event_gainFocus(self, obj, nextHandler):
		# print(obj.name, obj.role)
		if obj.role == Role.LISTITEM:
			speech.cancelSpeech()
		nextHandler()

	def get_window(self):
		if self.window and self.window.location:
			return self.window
		focus = api.getFocusObject().simpleParent
		while focus:
			if focus.role == Role.WINDOW:
				window = focus
				self.window = window
				return window
			focus = focus.simpleParent