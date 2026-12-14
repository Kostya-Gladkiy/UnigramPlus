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
import UIAHandler
from .cnf import conf
from .telegram_desktop_message import Cell, Vocabulary, learn_from_me, learn_reply_label, may_be_reply, ParsedMessage

addonHandler.initTranslation()

# The message lists of Telegram Desktop, by the end of their automation id, which is the same in every
# language: the chat (HistoryInner) and the lists of replies, topics and scheduled messages (ListWidget)
_MESSAGE_LIST_IDS = ("class HistoryInner", "class HistoryView::ListWidget")
# How many messages on each side of the focused one show the label of the reply cell
_LEARNING_NEIGHBORS = 15
# Each word of the Vocabulary is kept in the settings under this prefix and its name
_VOCABULARY_KEY_PREFIX = "telegram_desktop_"

# UIA constants; fallback values are taken from UIAutomationClient.h
_UIA_ControlTypePropertyId = getattr(UIAHandler, "UIA_ControlTypePropertyId", 30003)
_TreeScope_Descendants = getattr(UIAHandler, "TreeScope_Descendants", 4)

# Places the shortcuts move to. Telegram Desktop gives an element the path of its Qt widgets as the
# automation id, the same in every language, and the end of the path tells the place. The control type
# narrows the UIA search to a few elements, whose ids are then compared.
_PLACES = {
	"chat_list": (getattr(UIAHandler, "UIA_ListControlTypeId", 50008), ("class Dialogs::InnerWidget",)),
	"message_list": (getattr(UIAHandler, "UIA_ListControlTypeId", 50008), _MESSAGE_LIST_IDS),
	"message_input": (
		getattr(UIAHandler, "UIA_EditControlTypeId", 50004),
		("class HistoryWidget.class Ui::InputField.class Ui::InputField::Inner",),
	),
}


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
		# TRANSLATORS: Sender of the user's own messages
		parsed = ParsedMessage(cells, raw_name, self.appModule.vocabulary(self, cells), you=_("You"))
		self._parsed_cache = parsed
		return parsed

	def _get_name(self):
		try:
			return self._parsed().name
		except Exception:
			log.error("Telegram Desktop message", exc_info=True)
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
		# The elements found by place, kept while they are still on screen
		self._places = {}
		# The reply label is checked against the open chat once a session: Telegram's language may have changed
		self._reply_label_checked = False

	def _find_place(self, place):
		"""The element of a place in the foreground window (see _PLACES), or None."""
		control_type, id_endings = _PLACES[place]
		try:
			window = api.getForegroundObject()
			client = UIAHandler.handler.clientObject
			root = client.ElementFromHandle(window.windowHandle)
			condition = client.CreatePropertyCondition(_UIA_ControlTypePropertyId, control_type)
			# NVDA builds its objects from cached properties, so the search caches them
			found = root.FindAllBuildCache(_TreeScope_Descendants, condition, UIAHandler.handler.baseCacheRequest)
			for index in range(found.Length if found else 0):
				element = found.GetElement(index)
				if (element.CurrentAutomationId or "").endswith(id_endings):
					return UIA(UIAElement=element)
		except Exception:
			log.error("Telegram Desktop: search for %s failed" % place, exc_info=True)
		return None

	def _focus_place(self, place):
		element = self._places.get(place)
		if not (element and element.location):
			element = self._find_place(place)
			self._places[place] = element
		if element:
			element.setFocus()

	@script(description=_("Go to chats"), gesture="kb:ALT+1")
	def script_go_to_list_chats(self, gesture):
		self._focus_place("chat_list")

	@script(description=_("Go to messages"), gesture="kb:ALT+2")
	def script_go_to_list_messages(self, gesture):
		self._focus_place("message_list")

	@script(description=_("Go to message input field"), gesture="kb:ALT+d")
	def script_go_to_message_input(self, gesture):
		self._focus_place("message_input")

	def vocabulary(self, message_obj, cells):
		"""The words of Telegram's language learned so far, updated from the focused message. They are
		kept in the settings, as a chat may not show them."""
		self._learn_reply_label(message_obj, cells)
		self._remember("from_me", learn_from_me(cells))
		return Vocabulary(**{word: conf.get(_VOCABULARY_KEY_PREFIX + word, "") for word in Vocabulary._fields})

	@staticmethod
	def _remember(word, learned):
		"""Keeps a learned word of the Vocabulary. A word taken again replaces the kept one, so a change
		of Telegram's language is followed. If the settings cannot be written, the word still holds
		until NVDA restarts: the message is read right all the same."""
		key = _VOCABULARY_KEY_PREFIX + word
		if not learned or learned == conf.get(key):
			return
		try:
			conf.set(key, learned)
		except Exception:
			log.error("Telegram Desktop: could not save %s" % key, exc_info=True)

	def _learn_reply_label(self, message_obj, cells):
		"""The label of the reply cell. The messages around are read only when the focused one may be
		a reply, and so may show the label."""
		if self._reply_label_checked or not may_be_reply(cells):
			return
		learned = learn_reply_label(_neighbor_rows(message_obj))
		if learned:
			self._reply_label_checked = True
			self._remember("reply_label", learned)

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
