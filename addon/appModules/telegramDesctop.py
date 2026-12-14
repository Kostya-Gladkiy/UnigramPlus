# -*- coding:utf-8 -*-
from collections import namedtuple
import appModuleHandler
import api
from controlTypes import Role, State
import speech
import core
from keyboardHandler import KeyboardInputGesture
import ui
from ui import message
from logHandler import log
from scriptHandler import script
import scriptHandler
import addonHandler
from NVDAObjects.UIA import UIA
import UIAHandler
import winUser
from .cnf import conf
from .telegram_desktop_message import (
	Cell, Vocabulary, learn_from_me, learn_reply_label, learn_seen, may_be_reply, ParsedMessage,
)
from .telegram_desktop_chat import learn_chat_labels, ParsedChat
from . import telegram_desktop_phrases as phrases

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
# Words learned from every message for free: when one of them changes, so has Telegram's language
_LANGUAGE_WORDS = ("from_me", "seen")

# UIA constants; fallback values are taken from UIAutomationClient.h
_UIA_ControlTypePropertyId = getattr(UIAHandler, "UIA_ControlTypePropertyId", 30003)
_TreeScope_Descendants = getattr(UIAHandler, "TreeScope_Descendants", 4)
_TreeScope_Children = getattr(UIAHandler, "TreeScope_Children", 2)
_UIA_ProcessIdPropertyId = getattr(UIAHandler, "UIA_ProcessIdPropertyId", 30002)
_UIA_MenuControlTypeId = getattr(UIAHandler, "UIA_MenuControlTypeId", 50009)
_UIA_MenuItemControlTypeId = getattr(UIAHandler, "UIA_MenuItemControlTypeId", 50011)
_UIA_SelectionPatternId = getattr(UIAHandler, "UIA_SelectionPatternId", 10001)
_UIA_NamePropertyId = getattr(UIAHandler, "UIA_NamePropertyId", 30005)
_UIA_ValueValuePropertyId = getattr(UIAHandler, "UIA_ValueValuePropertyId", 30045)
_AutomationElementMode_None = getattr(UIAHandler, "AutomationElementMode_None", 0)

# Waiting for the context menu of a message to open: a check every _MENU_POLL_MS, at most _MENU_POLLS times
_MENU_POLL_MS = 50
_MENU_POLLS = 30
# How long the focus events of a button pressed for a shortcut, and of the focus put back, are
# kept silent: NVDA gets them after the shortcut is done
_QUIET_PRESS_MS = 500

# Places the shortcuts move to. Telegram Desktop gives an element the path of its Qt widgets as the
# automation id, the same in every language, and the end of the path tells the place. The control type
# narrows the UIA search to a few elements, whose ids are then compared.
# rightmost: several elements end alike and the place is the one farthest to the right
Place = namedtuple("Place", ("control_type", "id_endings", "rightmost"), defaults=(False,))
_LIST = getattr(UIAHandler, "UIA_ListControlTypeId", 50008)
_BUTTON = getattr(UIAHandler, "UIA_ButtonControlTypeId", 50000)
_PLACES = {
	"chat_list": Place(_LIST, (_CHAT_LIST_ID,)),
	"message_list": Place(_LIST, _MESSAGE_LIST_IDS),
	# The chat folders in the side bar
	"chat_folders": Place(_LIST, ("::TabListLayout",)),
	# The player of voice messages and music, shown while something plays: its speed button, and its
	# close button, the rightmost of its own buttons (play, previous and next are on the left)
	"speed_button": Place(_BUTTON, ("class Media::Player::SpeedButton",)),
	"player_close_button": Place(_BUTTON, ("class Media::Player::Widget.class Ui::IconButton",), rightmost=True),
	"message_input": Place(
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


# What a request for the cells of a row brings: their names and values, nothing more (_cells)
_cells_request = None


def _cells(obj):
	"""The cells of a row. A row is read every time the focus moves, so all its cells are asked of Telegram
	in one request, which takes a third of the time of NVDA's children, an object and a request for the
	value of each, and none of the time those objects take to be made."""
	global _cells_request
	try:
		if _cells_request is None:
			request = UIAHandler.handler.clientObject.CreateCacheRequest()
			request.AddProperty(_UIA_NamePropertyId)
			request.AddProperty(_UIA_ValueValuePropertyId)
			request.TreeScope = _TreeScope_Children
			# The cells are only read, so no reference to them is kept
			request.AutomationElementMode = _AutomationElementMode_None
			_cells_request = request
		children = obj.UIAElement.BuildUpdatedCache(_cells_request).GetCachedChildren()
		elements = [children.GetElement(index) for index in range(children.Length if children else 0)]
		return [
			Cell(_text(element.GetCachedPropertyValue(_UIA_NamePropertyId)),
				_text(element.GetCachedPropertyValue(_UIA_ValueValuePropertyId)))
			for element in elements
		]
	except Exception:
		log.debugWarning("Telegram Desktop: cells of %r" % obj, exc_info=True)
		return []


def _text(value):
	"""A property's value as text: UIA gives something else when there is none."""
	return value if isinstance(value, str) else ""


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


def _chat_title():
	"""The name of the open chat, from the title of Telegram's window ("<chat> – (<unread>)"). Windows
	keeps the title, so it is taken at once, without a request to Telegram, and always as it is now."""
	try:
		title = winUser.getWindowText(api.getForegroundObject().windowHandle) or ""
	except Exception:
		return None
	title = title.strip("\u200e\u200f ")
	return title.rsplit(" – ", 1)[0] if " – " in title else title


def _has_selected_items(row):
	"""Messages are selected in the list of the row (Telegram's selection mode)."""
	try:
		pattern = row.parent._getUIAPattern(_UIA_SelectionPatternId, UIAHandler.IUIAutomationSelectionPattern)
		if pattern:
			return pattern.GetCurrentSelection().Length > 0
	except Exception:
		log.debugWarning("Telegram Desktop: selection of the list", exc_info=True)
	return State.SELECTED in row.states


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
		# The label is looked for in the messages around, which takes as long as reading thirty of them,
		# so only while it is not known (remember forgets it when Telegram's language changes), on a
		# message that may be a reply, and at most once a session in a chat
		if app.vocabulary().reply_label or not may_be_reply(cells):
			return
		if app.first_try("reply_label", _chat_title()):
			app.remember("reply_label", learn_reply_label(_neighbor_rows(self)))

	def _parse(self, cells, raw_name, vocabulary):
		return ParsedMessage(
			cells, raw_name, vocabulary,
			# TRANSLATORS: Sender of the user's own messages
			you=_("You"),
			chat_title=_chat_title(),
			say_sender=conf.get("saySenderName"),
		)

	@script(
		# TRANSLATORS: Input help message for announcing the original message that was replied to
		description=_("Announce the original message, the message that was replied to"),
		gesture="kb:leftArrow"
	)
	def script_announce_reply(self, gesture):
		reply = self._parsed().reply
		if reply:
			message(reply)

	@script(
		# TRANSLATORS: Input help message for replying to a message
		description=_("Reply to message"),
		gesture="kb:enter"
	)
	def script_reply_to_message(self, gesture):
		self.appModule.run_menu_command(phrases.REPLY, self.appModule.vocabulary().reply_label)

	@script(
		# TRANSLATORS: Input help message for editing a message
		description=_("Edit message"),
		gesture="kb:backspace"
	)
	def script_edit_message(self, gesture):
		if _has_selected_items(self):
			# Telegram deletes the selected messages with Backspace
			gesture.send()
			return
		self.appModule.run_menu_command(phrases.EDIT)


class Chat(_ParsedListItem):
	"""A chat of the chat list. Its name drops "Received" and "Seen" and puts the type of the chat where
	the add-on's setting for Unigram puts it."""

	def _learn(self, cells):
		app = self.appModule
		# Once a session, as Telegram's language may have changed
		if app.is_checked("chat_name_label"):
			return
		kept = app.vocabulary()
		known = kept.chat_name_label and kept.chat_delivery_label and kept.chat_muted_label
		if known and any(cell.label == kept.chat_name_label for cell in cells):
			# The labels kept from before are still Telegram's: the chat shows the name's
			app.remember("chat_name_label", kept.chat_name_label, checked=True)
			return
		# Else they are learned from the chats at the top, which takes as long as reading forty of them,
		# and so at most once a session
		if not app.first_try("chat_labels"):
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
		# The words looked for in this session, with where (first_try)
		self._tried = set()
		# The command of a context menu being run (run_menu_command), or None
		self._menu_command = None
		# A button pressed by _press_keeping_focus: the button and the focus before it, or None
		self._quiet_press = None

	def _find_place(self, place):
		"""The element of a place in the foreground window (see _PLACES), or None."""
		spec = _PLACES[place]
		try:
			window = api.getForegroundObject()
			client = UIAHandler.handler.clientObject
			root = client.ElementFromHandle(window.windowHandle)
			condition = client.CreatePropertyCondition(_UIA_ControlTypePropertyId, spec.control_type)
			# NVDA builds its objects from cached properties, so the search caches them
			found = root.FindAllBuildCache(_TreeScope_Descendants, condition, UIAHandler.handler.baseCacheRequest)
			elements = (found.GetElement(index) for index in range(found.Length if found else 0))
			matching = [element for element in elements if (element.CurrentAutomationId or "").endswith(spec.id_endings)]
			if spec.rightmost:
				matching.sort(key=lambda element: element.CurrentBoundingRectangle.right, reverse=True)
			if matching:
				return UIA(UIAElement=matching[0])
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

	@script(
		# TRANSLATORS: Input help message for changing voice message playback speed
		description=_("Increase/decrease the playback speed of voice messages"),
		gesture="kb:ALT+S"
	)
	def script_change_playback_speed(self, gesture):
		"""Presses the speed button of the player, which switches between 1x and the last other speed,
		and says its new name ("Playback speed: 1.5x")."""
		button = self._place("speed_button")
		if not button:
			# TRANSLATORS: Message spoken when nothing is playing
			message(_("Nothing is playing right now"))
			return
		# The NVDA object keeps the name it was found with, so the new one is asked of UIA
		self._press_keeping_focus(button, lambda: button.UIAElement.CurrentName)

	def _press_keeping_focus(self, button, announcement):
		"""Presses a button and says announcement(), keeping the focus where it is, all at once, as in
		Unigram. Pressing a button moves Telegram's focus to it, so the focus is put back right away. NVDA
		gets the events of both moves later; until they have come, they are not announced (event_gainFocus,
		event_focusEntered)."""
		focus = api.getFocusObject()
		press = self._quiet_press = {"button": button, "focus": focus}
		try:
			# UIA's Invoke returns when Telegram has done the press, so the focus is on the button now
			button.doAction()
			focus.setFocus()
			message(announcement())
		except Exception:
			log.error("Telegram Desktop: pressing %r" % button, exc_info=True)
		core.callLater(_QUIET_PRESS_MS, self._end_quiet_press, press)

	def _end_quiet_press(self, press):
		if self._quiet_press is press:
			self._quiet_press = None

	@script(
		# TRANSLATORS: Input help message for closing audio player
		description=_("Close audio player"),
		gesture="kb:ALT+E"
	)
	def script_close_player(self, gesture):
		button = self._place("player_close_button")
		if not button:
			# TRANSLATORS: Message spoken when nothing is playing
			message(_("Nothing is playing right now"))
			return
		# TRANSLATORS: Message spoken when audio player is closed
		self._press_keeping_focus(button, lambda: _("The audio player has been closed"))

	@script(description=_("Go to message input field"), gesture="kb:ALT+d")
	def script_go_to_message_input(self, gesture):
		self._focus_place("message_input")

	def vocabulary(self):
		"""The words of Telegram's language learned so far. They are kept in the settings, as a chat
		may not show them."""
		return Vocabulary(**{word: conf.get(_VOCABULARY_KEY_PREFIX + word, "") for word in Vocabulary._fields})

	def is_checked(self, word):
		return word in self._checked

	def first_try(self, word, where=None):
		"""Whether a word may be looked for here (where: a chat, or None for anywhere): looking reads many
		rows, so it is done once a session for each place, found or not."""
		if (word, where) in self._tried:
			return False
		self._tried.add((word, where))
		return True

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
		kept = conf.get(key)
		if learned == kept:
			return
		try:
			conf.set(key, learned)
			if word in _LANGUAGE_WORDS and kept:
				# Telegram's language has changed: the reply label, which is not checked again while it is
				# known, is learned anew
				conf.set(_VOCABULARY_KEY_PREFIX + "reply_label", "")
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

	def run_menu_command(self, *names):
		"""Opens the context menu of the focused message and presses the item with one of the names,
		given as sets of phrases (telegram_desktop_phrases) or single words. Without such an item (Edit on
		someone else's message) the menu is closed."""
		wanted = set()
		for name in names:
			if isinstance(name, str):
				name = (name,)
			wanted.update(phrases.normalize(item) for item in name or ())
		wanted.discard("")
		command = self._menu_command = {"wanted": wanted}
		KeyboardInputGesture.fromName("applications").send()
		core.callLater(_MENU_POLL_MS, self._run_menu_command, command, _MENU_POLLS)

	def _run_menu_command(self, command, polls):
		if self._menu_command is not command:
			return
		items = self._open_menu_items()
		if not items:
			if polls > 1:
				core.callLater(_MENU_POLL_MS, self._run_menu_command, command, polls - 1)
			else:
				self._menu_command = None
			return
		self._menu_command = None
		target = next((item for item in items if phrases.normalize(item.name) in command["wanted"]), None)
		try:
			if target:
				target.doAction()
			else:
				KeyboardInputGesture.fromName("escape").send()
		except Exception:
			log.error("Telegram Desktop: menu command", exc_info=True)

	def _open_menu_items(self):
		"""The items of the open context menu, a window of its own: by the focus when an item has it,
		else by a UIA search for a menu of Telegram among the top windows."""
		focus = api.getFocusObject()
		if focus.role == Role.MENUITEM and focus.parent:
			return [item for item in focus.parent.children if item.role == Role.MENUITEM]
		try:
			client = UIAHandler.handler.clientObject
			condition = client.CreateAndCondition(
				client.CreatePropertyCondition(_UIA_ProcessIdPropertyId, self.processID),
				client.CreatePropertyCondition(_UIA_ControlTypePropertyId, _UIA_MenuControlTypeId),
			)
			menu = client.GetRootElement().FindFirst(_TreeScope_Children, condition)
			if not menu:
				return []
			found = menu.FindAllBuildCache(
				_TreeScope_Descendants,
				client.CreatePropertyCondition(_UIA_ControlTypePropertyId, _UIA_MenuItemControlTypeId),
				UIAHandler.handler.baseCacheRequest,
			)
			return [UIA(UIAElement=found.GetElement(index)) for index in range(found.Length if found else 0)]
		except Exception:
			log.error("Telegram Desktop: search for the context menu", exc_info=True)
			return []

	def _is_quiet_press_focus(self, obj):
		"""obj gets the focus from _press_keeping_focus: the button, or the focus put back."""
		press = self._quiet_press
		return bool(press) and (obj == press["button"] or obj == press["focus"])

	def event_focusEntered(self, obj, nextHandler):
		# The player's panel, which the focus enters on its way to the button
		if self._quiet_press:
			return
		nextHandler()

	def event_gainFocus(self, obj, nextHandler):
		if self._is_quiet_press_focus(obj):
			return
		if self._menu_command and obj.role in (Role.MENUITEM, Role.POPUPMENU, Role.MENU):
			# The menu that run_menu_command opened: it closes at once, so it is not announced
			return
		if obj.role == Role.LISTITEM:
			speech.cancelSpeech()
		nextHandler()
