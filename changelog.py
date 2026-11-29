# A fake funct so that Gettext can search this file.
def _(t): return t

value = _(
	"""- Ctrl+Shift+R is a new shortcut that switches the record button between voice and video messages and keeps the focus where it is.
- Removed Alt+P and Alt+E: use Unigram's own Ctrl+Shift+Space to play or pause the audio player in Unigram 13.0 and later, and Ctrl+Shift+W to close it in Unigram 11.14.1 and later.
- The "Attach file" shortcut is now Alt+Shift+A, because Unigram 13.0 and later use Ctrl+Shift+A to play the previous voice message or song in the audio player.
- The "Interface language in Unigram" list now has Portuguese (Brazil), Portuguese (Portugal) and Nepali, and a Portuguese choice saved before carries over.
- Updated the Polish and Vietnamese translations."""
)
