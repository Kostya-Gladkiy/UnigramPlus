"""Unigram 13.3 puts each page's controls in a UIA element of the page.

Unigram 13.3 (commit 7c2185cdb, "Replace Frame with NavigationFrame,
NavigationPage and a single navigation history") gave every page an automation
peer, NavigationPageAutomationPeer. Up to 13.2 a page had none, so the main
page's controls, and the open chat's, were children of the window, which is
where AppModule.getElements has always looked. In 13.3 the window's only child
is the main page's element (UIA Custom, no name, no automation id), and the
open chat is another such element inside it, between the menu button and the
chat list. Alt+M, Alt+Shift+M and Alt+1 in the settings, among others, found
nothing.
"""

import ast
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
SOURCE_PATH = ROOT / "addon" / "appModules" / "unigram.py"
ROLE = SimpleNamespace(
	UNKNOWN="unknown",
	WINDOW="window",
	PANE="pane",
	LIST="list",
	LISTITEM="listItem",
	BUTTON="button",
	TOGGLEBUTTON="toggleButton",
	LINK="link",
	EDITABLETEXT="editableText",
	STATICTEXT="staticText",
)
MODULE_FUNCTIONS = ("_relative", "_is_page_element", "_expand_page_elements")
METHODS = (
	"getElements",
	"getMessagesElement",
	"getChatsListElement",
	"script_showMenu",
	"script_toChatList",
	"_get_settings_page",
	"get_settings_list",
	"_get_settings_tab",
	"_get_settings_start",
	"script_openSettings",
	"_focus_settings_start",
)


class Element:
	def __init__(self, automation_id="", role=ROLE.UNKNOWN, name="", states=(), children=(), log=None, on_action=None):
		self.UIAAutomationId = automation_id
		self.role = role
		self.name = name
		self.states = set(states)
		self.log = log if log is not None else []
		self.on_action = on_action
		self.location = SimpleNamespace(width=100)
		self.set_children(children)

	def set_children(self, children):
		self._children = list(children)
		for item in self._children:
			item.next = item.previous = None
		for previous, following in zip(self._children, self._children[1:]):
			previous.next = following
			following.previous = previous

	@property
	def children(self):
		return list(self._children)

	@property
	def firstChild(self):
		return self._children[0] if self._children else None

	@property
	def lastChild(self):
		return self._children[-1] if self._children else None

	def doAction(self):
		self.log.append(("press", self.name))
		if self.on_action:
			self.on_action()

	def setFocus(self):
		self.log.append(("focus", self.name))


def _page(*children):
	"""The element of a Unigram 13.3 page: a Custom control with no name and no id."""
	return Element(children=children)


class SavedItems:
	def __init__(self):
		self.items = {}

	def get(self, key):
		return self.items.get(key)

	def save(self, key, value):
		self.items[key] = value


class Unigram:
	"""Runs the add-on's methods against a window the test builds."""

	def __init__(self, window_children):
		self.window = Element(role=ROLE.WINDOW, name="Unigram", children=window_children)
		# ApplicationFrameWindow: title bar, then the CoreWindow, then the input sink.
		self.foreground = Element(
			role=ROLE.WINDOW,
			children=[Element(automation_id="TitleBar", role=ROLE.WINDOW), self.window, Element(role=ROLE.PANE)],
		)
		self.focus = None
		self.messages = []
		self.pending = []
		self.saved_items = SavedItems()
		self.productVersion = "13.3.0.0"
		self._settings_focus_request = None
		module = ast.parse(SOURCE_PATH.read_text(encoding="utf-8"))
		functions = [
			node for node in module.body if isinstance(node, ast.FunctionDef) and node.name in MODULE_FUNCTIONS
		]
		constants = [
			node
			for node in module.body
			if isinstance(node, ast.Assign)
			and isinstance(node.targets[0], ast.Name)
			and (
				node.targets[0].id.startswith("_SETTINGS_FOCUS_POLL_")
				or node.targets[0].id == "_PAGE_ELEMENT_DEPTH_LIMIT"
			)
		]
		app_module = next(
			node for node in module.body if isinstance(node, ast.ClassDef) and node.name == "AppModule"
		)
		methods = [
			node for node in app_module.body if isinstance(node, ast.FunctionDef) and node.name in METHODS
		]
		assert {node.name for node in functions} == set(MODULE_FUNCTIONS)
		assert {node.name for node in methods} == set(METHODS)
		for method in methods:
			method.decorator_list = []
		namespace = {
			"Role": ROLE,
			"State": SimpleNamespace(SELECTED="selected", FOCUSABLE="focusable"),
			"api": SimpleNamespace(getForegroundObject=lambda: self.foreground, getFocusObject=lambda: self.focus),
			"message": self.messages.append,
			"log": SimpleNamespace(debug=lambda *args, **kwargs: None),
			"_": lambda text: text,
			"is_version_greater": lambda version, other: True,
			"core": SimpleNamespace(callLater=lambda delay, function, *args: self.pending.append((function, args))),
		}
		body = [*constants, *functions, *methods]
		exec(compile(ast.Module(body=body, type_ignores=[]), str(SOURCE_PATH), "exec"), namespace)
		self.namespace = namespace
		for name in METHODS:
			setattr(self, name, namespace[name].__get__(self))

	def run_pending(self):
		function, args = self.pending.pop(0)
		function(*args)


def _bar(log, on_settings=None):
	"""The Chats/Settings bar below the chat list (Unigram 13.1)."""
	return Element(
		automation_id="Navigation",
		role=ROLE.LIST,
		children=[
			Element(role=ROLE.LISTITEM, name="Chats", states=("selected",), log=log),
			Element(role=ROLE.LISTITEM, name="Settings", log=log, on_action=on_settings),
		],
	)


def _chat(log):
	return _page(
		Element(automation_id="BackButton", role=ROLE.BUTTON, name="Back"),
		Element(automation_id="Profile", role=ROLE.BUTTON, name="Ken"),
		Element(automation_id="Messages", role=ROLE.LIST),
		Element(automation_id="TextField", role=ROLE.EDITABLETEXT),
		Element(automation_id="btnVoiceMessage", role=ROLE.TOGGLEBUTTON, name="Record voice message"),
	)


def _chats_list(log):
	return Element(
		automation_id="ChatsList",
		role=ROLE.LIST,
		children=[Element(role=ROLE.LISTITEM, name="Saved Messages", log=log)],
	)


def _settings_page(log):
	categories = Element(
		automation_id="Navigation",
		role=ROLE.LIST,
		name="Settings",
		children=[
			Element(
				role=ROLE.LISTITEM,
				children=[Element(automation_id="Profile", role=ROLE.BUTTON, name="My profile", log=log)],
			),
			Element(
				role=ROLE.LISTITEM,
				states=("selected",),
				children=[Element(role=ROLE.BUTTON, name="Notifications and sounds", log=log)],
			),
		],
	)
	return Element(
		automation_id="ScrollingHost",
		role=ROLE.PANE,
		name="Settings",
		children=[
			Element(role=ROLE.LINK, name="Profile picture"),
			Element(automation_id="Title", role=ROLE.STATICTEXT, name="Ken"),
			Element(automation_id="Identity"),
			Element(automation_id="Subtitle", role=ROLE.STATICTEXT, name="online"),
			Element(automation_id="AddAccount", role=ROLE.BUTTON, name="Add account", log=log),
			categories,
		],
	)


def _main_page(log, *middle, on_settings=None):
	"""Unigram 13.3's main page, as its UIA tree reads with a chat open."""
	return _page(
		Element(automation_id="TitleBarLogo", role=ROLE.LINK),
		Element(automation_id="TitleText", role=ROLE.STATICTEXT, name="Unigram"),
		Element(automation_id="Photo", role=ROLE.BUTTON, name="Open menu", log=log),
		*middle,
		Element(automation_id="ComposeButton", role=ROLE.BUTTON, name="New chat", log=log),
		_bar(log, on_settings),
		Element(automation_id="Stack"),
	)


def _ids(elements):
	return [item.UIAAutomationId for item in elements]


def test_get_elements_opens_up_the_main_page_and_the_open_chat():
	log = []
	app = Unigram([_main_page(log, _chat(log), _chats_list(log))])

	assert _ids(app.getElements()) == [
		"TitleBarLogo",
		"TitleText",
		"Photo",
		"BackButton",
		"Profile",
		"Messages",
		"TextField",
		"btnVoiceMessage",
		"ChatsList",
		"ComposeButton",
		"Navigation",
		# A Custom control with an automation id is not a page: it stays as it is.
		"Stack",
	]


def test_get_elements_keeps_the_window_of_earlier_unigram_versions():
	"""Up to 13.2 pages had no element, so the controls were the window's children."""
	log = []
	flat = [
		Element(automation_id="Photo", role=ROLE.BUTTON, log=log),
		Element(automation_id="Messages", role=ROLE.LIST),
		Element(automation_id="ChatsList", role=ROLE.LIST),
		Element(role=ROLE.UNKNOWN, name="A named custom control"),
		_bar(log),
	]
	app = Unigram(flat)

	assert app.getElements() == flat


def test_get_elements_drops_a_page_that_is_released_while_it_is_read():
	class Released(Element):
		@property
		def children(self):
			raise OSError("element is no longer available")

	log = []
	app = Unigram([_page(Element(automation_id="Photo", role=ROLE.BUTTON), Released())])

	assert _ids(app.getElements()) == ["Photo"]

	app.foreground = Element(role=ROLE.WINDOW)
	assert app.getElements() == []


def test_get_elements_stops_at_the_page_depth_limit():
	limit = Unigram([]).namespace["_PAGE_ELEMENT_DEPTH_LIMIT"]
	inner = Element(automation_id="Messages", role=ROLE.LIST)
	nested = inner
	for _ in range(limit):
		nested = _page(nested)
	app = Unigram([nested])
	assert _ids(app.getElements()) == ["Messages"]

	app = Unigram([_page(nested)])
	assert _ids(app.getElements()) == [""]


def test_alt_m_opens_the_menu_in_unigram_13_3():
	log = []
	app = Unigram([_main_page(log, _chat(log), _chats_list(log))])

	app.script_showMenu(None)

	assert log == [("press", "Open menu")]
	assert app.messages == []


def test_shift_alt_m_opens_the_settings_in_unigram_13_3():
	log = []
	app = Unigram([])

	def show_settings():
		# ChatsRoot is collapsed and SettingsRoot is built in its place.
		app.window.set_children([_main_page(log, _chat(log), _settings_page(log))])

	app.window.set_children([_main_page(log, _chat(log), _chats_list(log), on_settings=show_settings)])

	app.script_openSettings(None)
	assert log == [("press", "Settings")]
	app.run_pending()

	assert log == [("press", "Settings"), ("focus", "Add account")]
	assert app.pending == []
	assert app.messages == []


def test_alt_1_in_the_settings_focuses_the_open_category_in_unigram_13_3():
	log = []
	app = Unigram([_main_page(log, _chat(log), _settings_page(log))])

	app.script_toChatList(None)

	assert log == [("focus", "Notifications and sounds")]
	assert app.messages == []


def test_alt_1_still_goes_to_the_chat_list_in_unigram_13_3():
	log = []
	app = Unigram([_main_page(log, _chat(log), _chats_list(log))])

	app.script_toChatList(None)

	assert log == [("focus", "Saved Messages")]
	assert app.messages == []


def test_the_open_chat_message_list_is_found_in_unigram_13_3():
	log = []
	app = Unigram([_main_page(log, _chat(log), _chats_list(log))])

	messages = app.getMessagesElement()

	assert messages.UIAAutomationId == "Messages"
	assert app.saved_items.get("messages") is messages


def test_the_window_children_are_no_longer_walked_one_by_one():
	"""get_first_item stopped at the main page's element, so it is gone."""
	source = SOURCE_PATH.read_text(encoding="utf-8")
	assert "get_first_item" not in source
