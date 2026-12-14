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
from .telegram_desktop_message import Cell, Vocabulary, learn_from_me, learn_reply_label, learn_seen, may_be_reply, ParsedMessage
from .telegram_desktop_chat import learn_chat_labels, ParsedChat

addonHandler.initTranslation()

# The message lists of Telegram Desktop, by the end of their automation id, which is the same in every
# language: the chat (HistoryInner) and the lists of replies, topics and scheduled messages (ListWidget)
_MESSAGE_LIST_IDS = ("class HistoryInner", "class HistoryView::ListWidget")
# The chat list, by the same end of its automation id
_CHAT_LIST_ID = "class Dialogs::InnerWidget"
# How many messages on each side of the focused one show the label of the reply cell
_LEARNING_NEIGHBORS = 15
# How many chats from the top of the chat list show the labels of a chat's cells
_LEARNING_CHATS = 40
# Each word of the Vocabulary is kept in the settings under this prefix and its name
_VOCABULARY_KEY_PREFIX = "telegram_desktop_"

# UIA constants; fallback values are taken from UIAutomationClient.h
_UIA_ControlTypePropertyId = getattr(UIAHandler, "UIA_ControlTypePropertyId", 30003)
_TreeScope_Descendants = getattr(UIAHandler, "TreeScope_Descendants", 4)

# Places the shortcuts move to. Telegram Desktop gives an element the path of its Qt widgets as the
# automation id, the same in every language, and the end of the path tells the place. The control type
# narrows the UIA search to a few elements, whose ids are then compared.
_PLACES = {
	"chat_list": (getattr(UIAHandler, "UIA_ListControlTypeId", 50008), (_CHAT_LIST_ID,)),
	"message_list": (getattr(UIAHandler, "UIA_ListControlTypeId", 50008), _MESSAGE_LIST_IDS),
	# The chat folders in the side bar
	"chat_folders": (getattr(UIAHandler, "UIA_ListControlTypeId", 50008), ("::TabListLayout",)),
	"message_input": (
		getattr(UIAHandler, "UIA_EditControlTypeId", 50004),
		("class HistoryWidget.class Ui::InputField.class Ui::InputField::Inner",),
	),
}


def _list_item_class(obj):
	"""The class for a row of a list of Telegram Desktop that the add-on reads, by the list's id."""
	if obj.role != Role.LISTITEM:
		return None
	automation_id = getattr(obj, "UIAAutomationId", "") or ""
	if automation_id.endswith(_MESSAGE_LIST_IDS):
		return Message
	if automation_id.endswith(_CHAT_LIST_ID):
		return Chat
	return None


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


def _rows_from_top(obj, count):
	"""The cells of the first rows of the list that holds obj."""
	rows = []
	current = getattr(obj.parent, "firstChild", None) if obj.parent else None
	while current is not None and len(rows) < count:
		if current.role == Role.LISTITEM:
			rows.append(_cells(current))
		current = current.next
	return rows


class _ParsedListItem(UIA):
	"""A row of a Telegram Desktop list whose name the add-on makes from Telegram's own, by its cells.
	A subclass learns words of Telegram's language from the cells (_learn) and parses the row (_parse)
	into an object with the name to say and the raw name it was made from."""
	scriptCategory = "UnigramPlus"

	def _learn(self, cells):
		pass

	def _parse(self, cells, raw_name, vocabulary):
		raise NotImplementedError

	def _parsed(self):
		raw_name = super()._get_name()
		cached = getattr(self, "_parsed_cache", None)
		if cached and cached.raw_name == raw_name:
			return cached
		cells = _cells(self)
		self._learn(cells)
		parsed = self._parse(cells, raw_name, self.appModule.vocabulary())
		self._parsed_cache = parsed
		return parsed

	def _get_name(self):
		try:
			return self._parsed().name
		except Exception:
			log.error("Telegram Desktop: %s" % type(self).__name__, exc_info=True)
			return super()._get_name()


class Message(_ParsedListItem):
	"""A message in a chat. Its name drops "Read" and the replied message, which the Left arrow tells."""

	def _learn(self, cells):
		app = self.appModule
		app.remember("from_me", learn_from_me(cells))
		app.remember("seen", learn_seen(cells))
		# The messages around are read only when the focused one may be a reply, and so may show
		# the label; once a session, as Telegram's language may have changed
		if not app.is_checked("reply_label") and may_be_reply(cells):
			learned = learn_reply_label(_neighbor_rows(self))
			if learned:
				app.remember("reply_label", learned, checked=True)

	def _parse(self, cells, raw_name, vocabulary):
		# TRANSLATORS: Sender of the user's own messages
		return ParsedMessage(cells, raw_name, vocabulary, you=_("You"))

	@script(
		# TRANSLATORS: Input help message for announcing the original message that was replied to
		description=_("Announce the original message, the message that was replied to"),
		gesture="kb:leftArrow"
	)
	def script_announce_reply(self, gesture):
		reply = self._parsed().reply
		if reply:
			message(reply)


class Chat(_ParsedListItem):
	"""A chat of the chat list. Its name drops "Received" and "Seen" and puts the type of the chat where
	the add-on's setting for Unigram puts it."""

	def _learn(self, cells):
		app = self.appModule
		# Once a session, as Telegram's language may have changed
		if app.is_checked("chat_name_label"):
			return
		name_label, delivery_label, muted_label = learn_chat_labels(_rows_from_top(self, _LEARNING_CHATS))
		if name_label and delivery_label:
			app.remember("chat_name_label", name_label, checked=True)
			app.remember("chat_delivery_label", delivery_label, checked=True)
			app.remember("chat_muted_label", muted_label)

	def _parse(self, cells, raw_name, vocabulary):
		return ParsedChat(
			cells, raw_name, vocabulary.chat_name_label, vocabulary.chat_delivery_label, vocabulary.seen,
			type_position=conf.get("voiceTypeAfterChatName"),
			muted_label=None if conf.get("announce_muted_chats", True) else vocabulary.chat_muted_label,
		)


class AppModule(appModuleHandler.AppModule):
	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		# The elements found by place, kept while they are still on screen
		self._places = {}
		# The words of the Vocabulary already learned in this session
		self._checked = set()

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

	def _place(self, place):
		"""The element of a place, kept while it is still on screen."""
		element = self._places.get(place)
		if not (element and element.location):
			element = self._find_place(place)
			self._places[place] = element
		return element

	def _focus_place(self, place):
		element = self._place(place)
		if element:
			element.setFocus()

	@script(description=_("Go to chats"), gesture="kb:ALT+1")
	def script_go_to_list_chats(self, gesture):
		self._focus_place("chat_list")

	@script(description=_("Go to messages"), gesture="kb:ALT+2")
	def script_go_to_list_messages(self, gesture):
		self._focus_place("message_list")

	@script(
		# TRANSLATORS: Input help message for moving focus to chat folders list
		description=_("Move focus to list of chat folders"),
		gesture="kb:ALT+4"
	)
	def script_go_to_chat_folders(self, gesture):
		"""Focuses the selected folder, as in Unigram."""
		folders = self._place("chat_folders")
		selected = next((item for item in folders.children if State.SELECTED in item.states), None) if folders else None
		if selected:
			selected.setFocus()
		else:
			# TRANSLATORS: Message spoken when chat folder list is not found
			message(_("Chat folder list not found"))

	@script(description=_("Go to message input field"), gesture="kb:ALT+d")
	def script_go_to_message_input(self, gesture):
		self._focus_place("message_input")

	def vocabulary(self):
		"""The words of Telegram's language learned so far. They are kept in the settings, as a chat
		may not show them."""
		return Vocabulary(**{word: conf.get(_VOCABULARY_KEY_PREFIX + word, "") for word in Vocabulary._fields})

	def is_checked(self, word):
		return word in self._checked

	def remember(self, word, learned, checked=False):
		"""Keeps a learned word of the Vocabulary; checked marks it learned for this session. A word
		taken again replaces the kept one, so a change of Telegram's language is followed. If the
		settings cannot be written, the word still holds until NVDA restarts: rows are read right
		all the same."""
		if not learned:
			return
		if checked:
			self._checked.add(word)
		key = _VOCABULARY_KEY_PREFIX + word
		if learned == conf.get(key):
			return
		try:
			conf.set(key, learned)
		except Exception:
			log.error("Telegram Desktop: could not save %s" % key, exc_info=True)

	def chooseNVDAObjectOverlayClasses(self, obj, clsList):
		if UIA in clsList:
			cls = _list_item_class(obj)
			if cls:
				clsList.insert(0, cls)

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
