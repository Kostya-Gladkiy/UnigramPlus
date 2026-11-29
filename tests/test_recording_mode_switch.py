"""Ctrl+Shift+R: switch Unigram's record button between voice and video messages.

ChatRecordButton (Telegram/Controls/Chats/ChatRecordButton.cs) has no command
for this. It is a toggle button whose toggle pattern does nothing
(AnimatedGlyphToggleButton.OnToggle), and its Click handler starts a 300 ms
timer on the press: a release before the timer switches the mode
(OnRelease), a later one records. So the add-on taps it with Space and leaves
the focus on it, as UnigramPlusRussianMod does. Ctrl+Shift stay lifted after
the tap: pressed back, the user's own release of them was a bare Ctrl+Shift,
which can switch the Windows keyboard layout. Unigram 12.10 and later announce
the "Hold to record video. Tap to switch to audio." toast themselves (commit
30abc2ed5); the add-on announces the button once it has switched.
"""

import ast
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
SOURCE_PATH = ROOT / "addon" / "appModules" / "unigram.py"
VOICE_RECORDING_PATH = ROOT / "addon" / "appModules" / "voice_recording.py"
METHODS = (
	"script_switchRecordingMode",
	"_get_record_mode_button",
	"_finish_record_mode_switch",
	"_mute_record_mode_switch",
	"_same_uia_element",
	"event_stateChange",
	"event_nameChange",
)
FUNCTIONS = ("_is_video_record_mode", "_is_on_screen")


def _app_class():
	module = ast.parse(SOURCE_PATH.read_text(encoding="utf-8"))
	return module, next(node for node in module.body if isinstance(node, ast.ClassDef) and node.name == "AppModule")


class Element:
	def __init__(self, app, name, automation_id="", states=(), width=40):
		self.app = app
		self.name = name
		self.UIAAutomationId = automation_id
		self.states = set(states)
		self.location = SimpleNamespace(width=width)
		self.next = None

	def setFocus(self):
		self.app.log.append(("focus", self.name))
		self.app.focus = self


class Unigram:
	"""Runs the add-on's methods against a record button that behaves like Unigram's."""

	def __init__(self, switch_after_polls=0, switches=True):
		self.log = []
		self.messages = []
		self.pending = []
		self.clock = 100.0
		self.isUnigramWindow = True
		self._record_mode_switch = None
		# Polls that pass before Unigram has handled the release of Space.
		self.switch_after_polls = switch_after_polls
		self.switches = switches
		self.taps = 0
		self.field = Element(self, "Message field", "TextField")
		self.button = Element(self, "Record voice message", "btnVoiceMessage")
		self.elements = [self.field, self.button]
		self.focus = self.field

		module, app_module = _app_class()
		constants = [
			node
			for node in module.body
			if isinstance(node, ast.Assign)
			and isinstance(node.targets[0], ast.Name)
			and node.targets[0].id.startswith("_RECORD_MODE_")
		]
		functions = [node for node in module.body if isinstance(node, ast.FunctionDef) and node.name in FUNCTIONS]
		assert {node.name for node in functions} == set(FUNCTIONS)
		methods = [
			node for node in app_module.body if isinstance(node, ast.FunctionDef) and node.name in METHODS
		]
		assert {node.name for node in methods} == set(METHODS)
		for method in methods:
			method.decorator_list = []
		namespace = {
			"State": SimpleNamespace(PRESSED="pressed"),
			"message": self.messages.append,
			"log": SimpleNamespace(debug=lambda *args, **kwargs: None),
			"_": lambda text: text,
			"core": SimpleNamespace(callLater=lambda delay, function, *args: self.pending.append((delay, function, args))),
			"api": SimpleNamespace(getFocusObject=lambda: self.focus),
			"time": SimpleNamespace(monotonic=lambda: self.clock),
			"eventHandler": SimpleNamespace(queueEvent=self._queue_event),
		}
		exec(compile(VOICE_RECORDING_PATH.read_text(encoding="utf-8"), str(VOICE_RECORDING_PATH), "exec"), namespace)
		body = [*constants, *functions, *methods]
		exec(compile(ast.Module(body=body, type_ignores=[]), str(SOURCE_PATH), "exec"), namespace)
		self.namespace = namespace
		for name in METHODS:
			setattr(self, name, namespace[name].__get__(self))

	def getElements(self):
		return list(self.elements)

	def _send_key_without_held_modifiers(self, key_name, press_back=True):
		self.log.append(("key", key_name, self.focus.name, press_back))
		if key_name == "space" and self.focus is self.button:
			self.taps += 1

	def _queue_event(self, event_name, obj):
		"""Deliver a queued event as NVDA would: the focus moves, then the add-on may mute it."""
		assert event_name == "gainFocus"
		self.focus = obj
		if not self._mute_record_mode_switch(obj, "gainFocus"):
			self.log.append(("announce", obj.name, "pressed" in obj.states))

	def run_pending(self):
		"""Run the next delayed call, as NVDA's core.callLater would, after Unigram's UI thread."""
		delay, function, args = self.pending.pop(0)
		assert delay == self.namespace["_RECORD_MODE_POLL_DELAY_MS"]
		if self.taps and self.switches:
			if self.switch_after_polls:
				self.switch_after_polls -= 1
			else:
				self.taps -= 1
				self.button.states ^= {"pressed"}
				self.button.name = "Record video message" if "pressed" in self.button.states else "Record voice message"
		function(*args)

	def run_all(self):
		while self.pending:
			self.run_pending()

	def start_recording(self):
		elapsed = Element(self, "0:01", "ElapsedLabel")
		self.button.next = elapsed
		self.elements.append(elapsed)


def test_ctrl_shift_r_taps_the_record_button_and_leaves_the_focus_on_it():
	app = Unigram()

	app.script_switchRecordingMode(None)
	# Space reaches the button: Ctrl+Shift+Space would be Unigram's play/pause.
	# Ctrl+Shift are not pressed back afterwards.
	assert app.log == [("focus", "Record voice message"), ("key", "space", "Record voice message", False)]
	app.run_all()

	assert "pressed" in app.button.states
	assert app.focus is app.button
	assert ("focus", "Message field") not in app.log
	# NVDA announces the button in its new mode; nothing else is said.
	assert app.log[-1] == ("announce", "Record video message", True)
	assert app.messages == []


def test_ctrl_shift_r_switches_back_to_voice():
	app = Unigram()
	app.button.states.add("pressed")

	app.script_switchRecordingMode(None)
	app.run_all()

	assert "pressed" not in app.button.states
	assert app.focus is app.button
	assert app.log[-1] == ("announce", "Record voice message", False)


def test_the_button_is_announced_only_once_unigram_has_switched():
	"""Announced any earlier, the button would name the mode it is leaving."""
	app = Unigram(switch_after_polls=3)

	app.script_switchRecordingMode(None)
	for _ in range(3):
		app.run_pending()
		assert app.focus is app.button
		assert not any(entry[0] == "announce" for entry in app.log)
	app.run_all()

	assert [entry for entry in app.log if entry[0] == "announce"] == [("announce", "Record video message", True)]


def test_moving_the_focus_while_waiting_keeps_it_where_the_user_put_it():
	"""A Tab during the wait is announced, and the button is not announced over it."""
	app = Unigram(switch_after_polls=3)
	emoji = Element(app, "Emoji", "ButtonStickers")
	app.elements.append(emoji)

	app.script_switchRecordingMode(None)
	app.run_pending()
	emoji.setFocus()
	assert app._mute_record_mode_switch(emoji, "gainFocus") is False
	app.run_all()

	assert app.focus is emoji
	assert app._record_mode_switch is None
	assert not any(entry[0] == "announce" for entry in app.log)
	assert app._mute_record_mode_switch(app.button, "gainFocus") is False


def test_a_restricted_button_is_announced_after_the_poll_limit():
	# Unigram explains the restriction in a toast and keeps waiting for a press.
	app = Unigram(switches=False)

	app.script_switchRecordingMode(None)
	polls = 0
	while app.pending:
		app.run_pending()
		polls += 1

	assert polls == app.namespace["_RECORD_MODE_POLL_LIMIT"]
	assert app.focus is app.button
	assert app.log[-1] == ("announce", "Record voice message", False)
	assert app.messages == []


def test_a_recording_that_started_anyway_keeps_the_focus_on_the_button():
	app = Unigram(switches=False)

	app.script_switchRecordingMode(None)
	app.start_recording()
	app.run_all()

	assert app.focus is app.button
	assert app.log[-1][0] == "announce"


def test_ctrl_shift_r_during_a_recording_only_announces_it():
	"""A tap would send the recording (ChatRecordButton.OnClick completes a locked one)."""
	app = Unigram()
	app.start_recording()

	app.script_switchRecordingMode(None)
	app.button.states.add("pressed")
	app.script_switchRecordingMode(None)

	assert app.messages == ["Recording a voice message", "Recording a video message"]
	assert app.log == []
	assert app.pending == []


def test_ctrl_shift_r_without_a_record_button_reports_it():
	# Unigram shows Send instead while the message field has text, and no chat may be open.
	app = Unigram()
	app.elements = [app.field]

	app.script_switchRecordingMode(None)

	assert app.messages == ["Button not found"]
	assert app.log == []


def test_ctrl_shift_r_ignores_a_hidden_record_button():
	app = Unigram()
	app.button.location = SimpleNamespace(width=0)

	app.script_switchRecordingMode(None)

	assert app.messages == ["Button not found"]
	assert app.log == []


def test_ctrl_shift_r_again_on_the_record_button_switches_it_back():
	app = Unigram()

	app.script_switchRecordingMode(None)
	app.run_all()
	app.script_switchRecordingMode(None)
	app.run_all()

	assert "pressed" not in app.button.states
	assert app.focus is app.button
	assert [entry for entry in app.log if entry[0] == "announce"] == [
		("announce", "Record video message", True),
		("announce", "Record voice message", False),
	]


def test_the_record_button_is_muted_until_it_is_announced():
	app = Unigram()

	app.script_switchRecordingMode(None)
	# The button's focus, pressed state and new name while it is tapped.
	assert app._mute_record_mode_switch(app.button, "gainFocus") is True
	calls = []
	app.event_stateChange(app.button, lambda: calls.append("state"))
	app.event_nameChange(app.button, lambda: calls.append("name"))
	assert calls == []
	# Other objects keep their events.
	app.event_stateChange(app.field, lambda: calls.append("state"))
	assert calls == ["state"]

	app.run_all()
	# The focus handed to NVDA once Unigram has switched goes through.
	assert app.log[-1] == ("announce", "Record video message", True)
	# Unigram may still raise the switch's own events for a moment: they stay muted.
	late = Element(app, "Record video message", "btnVoiceMessage", states=("pressed",))
	assert app._mute_record_mode_switch(late, "stateChange") is True
	assert app._mute_record_mode_switch(late, "gainFocus") is True
	# Then the button is heard as usual again.
	app.clock += app.namespace["_RECORD_MODE_MUTE_TAIL_SECONDS"] + 0.1
	assert app._mute_record_mode_switch(late, "nameChange") is False
	assert app._record_mode_switch is None


def test_the_mute_ends_on_its_own():
	app = Unigram(switches=False)

	app.script_switchRecordingMode(None)
	assert app._mute_record_mode_switch(app.button, "nameChange") is True
	app.clock += app.namespace["_RECORD_MODE_MUTE_SECONDS"] + 0.1

	assert app._mute_record_mode_switch(app.button, "nameChange") is False
	assert app._record_mode_switch is None


def _send_key_against(held, press_back):
	"""Run _send_key_without_held_modifiers with the given modifiers physically held."""
	module, app_module = _app_class()
	(method,) = [node for node in app_module.body if isinstance(node, ast.FunctionDef) and node.name == "_send_key_without_held_modifiers"]
	codes = {"VK_CONTROL": 17, "VK_MENU": 18, "VK_SHIFT": 16, "VK_LWIN": 91, "VK_RWIN": 92}
	state = {codes[name]: True for name in held}
	events = []

	def keybd_event(code, scan, flags, extra):
		state[code] = not flags & 2
		events.append(("up" if flags & 2 else "down", code))

	class Gesture:
		def send(self):
			events.append(("key", tuple(sorted(code for code, down in state.items() if down))))

	namespace = {
		"winUser": SimpleNamespace(
			**codes,
			getAsyncKeyState=lambda code: 32768 if state.get(code) else 0,
			keybd_event=keybd_event,
		),
		"_KEYEVENTF_KEYUP": 2,
		"KeyboardInputGesture": SimpleNamespace(fromName=lambda name: Gesture()),
	}
	exec(compile(ast.Module(body=[method], type_ignores=[]), str(SOURCE_PATH), "exec"), namespace)
	instance = SimpleNamespace(_MODIFIER_KEYS=tuple(codes))
	namespace["_send_key_without_held_modifiers"](instance, "space", press_back=press_back)
	return events, state


def test_ctrl_shift_stay_lifted_after_the_tap():
	"""Pressed back, the user's own release of Ctrl+Shift is a bare Ctrl+Shift.

	Windows switches the keyboard layout on that, and NVDA reads the injected
	Shift press as its "pause speech" key.
	"""
	events, state = _send_key_against(("VK_CONTROL", "VK_SHIFT"), press_back=False)

	assert ("key", ()) in events, "Space must arrive without Ctrl+Shift"
	assert not any(kind == "down" for kind, _code in events)
	assert not state[17] and not state[16]


def test_seeking_still_presses_the_modifiers_back():
	# Ctrl+Alt+Left/Right repeat while held, so those modifiers go back down.
	events, state = _send_key_against(("VK_CONTROL", "VK_MENU"), press_back=True)

	assert ("key", ()) in events
	assert state[17] and state[18]


def test_ctrl_shift_r_and_alt_shift_a_are_bound_and_documented():
	source = SOURCE_PATH.read_text(encoding="utf-8")
	assert '@script(description=_("Switch between recording voice and video messages"), gesture="kb:control+shift+R")' in source
	assert 'self._send_key_without_held_modifiers("space", press_back=False)' in source
	# Unigram 13.0 plays the previous track with Ctrl+Shift+A.
	assert '@script(description=_("Press \\"Attach file\\" button"), gesture="kb:alt+shift+A")' in source
	assert 'gesture="kb:control+shift+A"' not in source
	for manual in (ROOT / "readme.md", ROOT / "addon" / "doc" / "en" / "readme.md"):
		text = manual.read_text(encoding="utf-8")
		assert "| **Ctrl+Shift+R** | UnigramPlus | Switch between recording voice and video messages |" in text
		assert '| **ALT+Shift+A** | UnigramPlus | Press "Attach file" button |' in text
		assert "The focus stays on the button" in text
		assert "puts the focus back" not in text
