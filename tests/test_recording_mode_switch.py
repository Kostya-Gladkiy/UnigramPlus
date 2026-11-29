"""Ctrl+Shift+R: switch Unigram's record button between voice and video messages.

ChatRecordButton (Telegram/Controls/Chats/ChatRecordButton.cs) has no command
for this. It is a toggle button whose toggle pattern does nothing
(AnimatedGlyphToggleButton.OnToggle), and its Click handler starts a 300 ms
timer on the press: a release before the timer switches the mode
(OnRelease), a later one records. So the add-on taps it with Space, as
UnigramPlusRussianMod does, and puts the focus back once the mode changed.
Unigram 12.10 and later announce the "Hold to record video. Tap to switch to
audio." toast themselves (commit 30abc2ed5).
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
	"_unigram_announces_toasts",
	"_finish_record_mode_switch",
	"_mute_record_mode_switch",
	"_same_uia_element",
	"event_stateChange",
	"event_nameChange",
)
FUNCTIONS = ("_is_video_record_mode", "_is_on_screen", "is_version_greater")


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

	def __init__(self, version="13.3.0.0", switch_after_polls=0, switches=True):
		self.log = []
		self.messages = []
		self.pending = []
		self.clock = 100.0
		self.productVersion = version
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

		module = ast.parse(SOURCE_PATH.read_text(encoding="utf-8"))
		constants = [
			node
			for node in module.body
			if isinstance(node, ast.Assign)
			and isinstance(node.targets[0], ast.Name)
			and node.targets[0].id.startswith(("_RECORD_MODE_", "_UNIGRAM_ANNOUNCES_TOASTS_"))
		]
		functions = [node for node in module.body if isinstance(node, ast.FunctionDef) and node.name in FUNCTIONS]
		assert {node.name for node in functions} == set(FUNCTIONS)
		app_module = next(
			node for node in module.body if isinstance(node, ast.ClassDef) and node.name == "AppModule"
		)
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
		}
		exec(compile(VOICE_RECORDING_PATH.read_text(encoding="utf-8"), str(VOICE_RECORDING_PATH), "exec"), namespace)
		body = [*constants, *functions, *methods]
		exec(compile(ast.Module(body=body, type_ignores=[]), str(SOURCE_PATH), "exec"), namespace)
		self.namespace = namespace
		for name in METHODS:
			setattr(self, name, namespace[name].__get__(self))

	def getElements(self):
		return list(self.elements)

	def _send_key_without_held_modifiers(self, key_name):
		self.log.append(("key", key_name, self.focus.name))
		if key_name == "space" and self.focus is self.button:
			self.taps += 1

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


def test_ctrl_shift_r_taps_the_record_button_and_puts_the_focus_back():
	app = Unigram()

	app.script_switchRecordingMode(None)
	# Space reaches the button: Ctrl+Shift+Space would be Unigram's play/pause.
	assert app.log == [("focus", "Record voice message"), ("key", "space", "Record voice message")]
	app.run_all()

	assert "pressed" in app.button.states
	assert app.log[-1] == ("focus", "Message field")
	assert app.focus is app.field
	# Unigram 12.10 and later announce the mode themselves.
	assert app.messages == []


def test_ctrl_shift_r_switches_back_to_voice():
	app = Unigram()
	app.button.states.add("pressed")

	app.script_switchRecordingMode(None)
	app.run_all()

	assert "pressed" not in app.button.states
	assert app.focus is app.field


def test_ctrl_shift_r_announces_the_mode_before_unigram_12_10():
	app = Unigram(version="12.9.1.0")

	app.script_switchRecordingMode(None)
	app.run_all()
	assert app.messages == ["Record a video message"]

	app.script_switchRecordingMode(None)
	app.run_all()
	assert app.messages == ["Record a video message", "Record a voice message"]


def test_the_focus_stays_on_the_button_until_unigram_has_switched():
	"""Leaving before the release is handled would let Unigram start recording."""
	app = Unigram(switch_after_polls=3)

	app.script_switchRecordingMode(None)
	for _ in range(3):
		app.run_pending()
		assert app.focus is app.button
	app.run_all()

	assert app.focus is app.field
	assert "pressed" in app.button.states


def test_moving_the_focus_while_waiting_keeps_it_where_the_user_put_it():
	"""A Tab during the wait must not be undone, nor its announcement muted."""
	app = Unigram(switch_after_polls=3)
	emoji = Element(app, "Emoji", "ButtonStickers")
	app.elements.append(emoji)

	app.script_switchRecordingMode(None)
	app.run_pending()
	emoji.setFocus()
	app.run_all()

	assert app.focus is emoji
	assert app.log[-1] == ("focus", "Emoji")
	assert app._record_mode_switch is None
	assert app._mute_record_mode_switch(emoji, "gainFocus") is False
	assert app._mute_record_mode_switch(app.field, "gainFocus") is False
	assert "pressed" in app.button.states


def test_moving_the_focus_off_a_restricted_button_keeps_it_there():
	app = Unigram(switches=False)

	app.script_switchRecordingMode(None)
	app.run_pending()
	app.field.setFocus()
	app.run_all()

	assert app.focus is app.field
	assert app.log.count(("focus", "Message field")) == 1
	assert app._record_mode_switch is None


def test_a_restricted_button_gives_the_focus_back_after_the_poll_limit():
	# Unigram explains the restriction in a toast and keeps waiting for a press.
	app = Unigram(switches=False)

	app.script_switchRecordingMode(None)
	polls = 0
	while app.pending:
		app.run_pending()
		polls += 1

	assert polls == app.namespace["_RECORD_MODE_POLL_LIMIT"]
	assert app.focus is app.field
	assert app.messages == []


def test_a_recording_that_started_anyway_keeps_the_focus_on_the_button():
	app = Unigram(switches=False)

	app.script_switchRecordingMode(None)
	app.start_recording()
	app.run_all()

	assert app.focus is app.button
	assert app._record_mode_switch is None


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


def test_ctrl_shift_r_on_the_record_button_leaves_the_focus_there():
	app = Unigram()
	app.focus = app.button

	app.script_switchRecordingMode(None)
	app.run_all()

	assert "pressed" in app.button.states
	assert app.focus is app.button
	assert app.log == [("focus", "Record voice message"), ("key", "space", "Record voice message")]


def test_a_second_press_before_the_focus_is_back_returns_to_the_first_focus():
	app = Unigram(switch_after_polls=1)

	app.script_switchRecordingMode(None)
	app.run_pending()
	app.script_switchRecordingMode(None)
	app.run_all()

	assert app.focus is app.field


def test_the_record_button_and_the_returning_focus_are_muted():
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
	assert app._mute_record_mode_switch(app.field, "gainFocus") is False

	app.run_all()
	# The field the focus returns to is not announced again, once.
	assert app._mute_record_mode_switch(app.field, "gainFocus") is True
	assert app._record_mode_switch is None
	assert app._mute_record_mode_switch(app.field, "gainFocus") is False
	assert app._mute_record_mode_switch(app.button, "gainFocus") is False


def test_the_mute_ends_on_its_own():
	app = Unigram()
	app.focus = app.button

	app.script_switchRecordingMode(None)
	app.run_all()
	assert app._mute_record_mode_switch(app.button, "nameChange") is True
	app.clock += app.namespace["_RECORD_MODE_MUTE_SECONDS"] + 0.1

	assert app._mute_record_mode_switch(app.button, "nameChange") is False
	assert app._record_mode_switch is None


def test_ctrl_shift_r_and_alt_shift_a_are_bound_and_documented():
	source = SOURCE_PATH.read_text(encoding="utf-8")
	assert '@script(description=_("Switch between recording voice and video messages"), gesture="kb:control+shift+R")' in source
	# Unigram 13.0 plays the previous track with Ctrl+Shift+A.
	assert '@script(description=_("Press \\"Attach file\\" button"), gesture="kb:alt+shift+A")' in source
	assert 'gesture="kb:control+shift+A"' not in source
	for manual in (ROOT / "readme.md", ROOT / "addon" / "doc" / "en" / "readme.md"):
		text = manual.read_text(encoding="utf-8")
		assert "| **Ctrl+Shift+R** | UnigramPlus | Switch between recording voice and video messages |" in text
		assert '| **ALT+Shift+A** | UnigramPlus | Press "Attach file" button |' in text
