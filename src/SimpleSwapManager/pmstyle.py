# -*- coding: utf-8 -*-
# Copyright (C) 2026 PadMan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# pmstyle – gemeinsames Aussehen der eigenen Enigma2-Plugins (AutoDownmix, Simple Swap Manager, EPGMapFix, NightLight):
# Farben, Rahmen mit Akzentlinie, Farbtasten, Listen, Plaketten, Scrollbalken, Balken, Auswahl-, Text- und
# Einstellungsfenster. Die Skins sind für 1920x1080 entworfen und werden auf die Bildschirmgröße umgerechnet – so sieht
# es mit HD-, FullHD- und UHD-Skins gleich aus.
#
# NICHT IM PLUGIN ÄNDERN: Die Vorlage liegt in PMStyle/pmstyle.py, PMStyle/sync.sh kopiert sie in jedes Plugin.
# Jedes Plugin liefert seine eigene Kopie mit (Übersetzungen über das _ seines __init__.py).

import re

from enigma import eListbox, eListboxPythonMultiContent, eSize, ePoint, getDesktop, gFont, \
	RT_HALIGN_LEFT, RT_HALIGN_CENTER, RT_HALIGN_RIGHT, RT_VALIGN_CENTER

from Components.ActionMap import ActionMap
from Components.config import configfile, KEY_LEFT, KEY_RIGHT
from Components.Label import Label
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryText
from Components.ScrollLabel import ScrollLabel
from Screens.Screen import Screen

from . import _

PMSTYLE_VERSION = "1.0"

# ---------------------------------------------------------------- Farben

C_BG = 0x0F141B          # Fensterhintergrund
C_CARD = 0x1A2230        # Karten (Statusfelder)
C_SEL = 0x26344A         # Auswahlbalken
C_LINE = 0x2C3A4F        # Trennlinien
C_TEXT = 0xE6EDF3
C_MUTED = 0x8B98A5       # Nebentexte, Tastenhinweise
C_HELP = 0xB4BFCA        # Erklärtexte: heller als C_MUTED, ruhiger als C_TEXT
C_ACCENT = 0x3FA9F5      # Akzentlinie oben, Werte, Überschriften, Scrollbalken
C_PURPLE = 0xA371F7
C_GREEN = 0x2EA043
C_RED = 0xDA3633
C_YELLOW = 0xD29922
C_BLUE = 0x1F6FEB
C_ORANGE = 0xDB6D28
C_TRACK = 0x303A4A       # leere Bahn von Balken
C_SCROLL = 0x223042      # Bahn des Scrollbalkens: knapp heller als der Hintergrund
C_RED_TEXT = 0xF85149    # Rot als Schriftfarbe, auch auf dem Auswahlbalken lesbar
# dunklere Plaketten, damit die weiße Schrift einen Kontrast von 4,5:1 erreicht
PILL_COLORS = {C_GREEN: 0x238636, C_ORANGE: 0xBD561D, C_YELLOW: 0x9E6A03}

# im Skin als $name$
COLORS = {
	"bg": C_BG, "card": C_CARD, "sel": C_SEL, "line": C_LINE, "text": C_TEXT, "muted": C_MUTED, "help": C_HELP,
	"accent": C_ACCENT, "purple": C_PURPLE, "green": C_GREEN, "red": C_RED, "yellow": C_YELLOW, "blue": C_BLUE,
	"orange": C_ORANGE, "track": C_TRACK, "scroll": C_SCROLL, "redtext": C_RED_TEXT,
}

# ---------------------------------------------------------------- Umrechnung und Skin-Bausteine

_DESKTOP_W = getDesktop(0).size().width() or 1280
_F = _DESKTOP_W / 1920.0


def S(v):
	"""Wert für 1920x1080 auf die Bildschirmgröße umrechnen."""
	return int(round(v * _F))


def scaleSkin(xml):
	"""Skin für 1920x1080 umrechnen (position, size, font) und Farben ($name$) einsetzen."""
	def pair(m):
		return '%s="%d,%d"' % (m.group(1), S(int(m.group(2))), S(int(m.group(3))))

	def font(m):
		return 'font="%s;%d"' % (m.group(1), S(int(m.group(2))))

	xml = re.sub(r'\b(position|size)="(\d+),(\d+)"', pair, xml)
	xml = re.sub(r'font="(\w+);(\d+)"', font, xml)
	for name, value in COLORS.items():
		xml = xml.replace("$%s$" % name, "#00%06X" % value)
	return xml


def frameSkin(name, w, h):
	"""Beginn eines Fensters: randlos, dunkler Hintergrund, blaue Akzentlinie oben. Mit '</screen>' abschließen."""
	return ('<screen name="%s" position="center,center" size="%d,%d" flags="wfNoBorder" backgroundColor="$bg$">'
		'<eLabel position="0,0" size="%d,%d" backgroundColor="$bg$" zPosition="-1" />'
		'<eLabel position="0,0" size="%d,6" backgroundColor="$accent$" zPosition="1" />') % (name, w, h, w, h, w)


def titleSkin(width, version=True):
	"""Fenstertitel links, wahlweise Version rechts (Widgets "title" und "version")."""
	out = ('<widget name="title" position="40,28" size="%d,56" font="Regular;40" foregroundColor="$text$" '
		'backgroundColor="$bg$" transparent="1" noWrap="1" />') % (width - 80 - (180 if version else 0))
	if version:
		out += ('<widget name="version" position="%d,40" size="160,40" font="Regular;24" halign="right" '
			'foregroundColor="$muted$" backgroundColor="$bg$" transparent="1" />') % (width - 200)
	return out


def scrollbarSkin():
	"""Schmaler, abgerundeter Scrollbalken ohne Rahmen: blauer Schieber auf dunkler Bahn. Die Slider-Namen verstehen
	auch ältere Images, Rundung und Abstand nur neuere – unbekannte Attribute überspringt Enigma2."""
	return ('scrollbarMode="showOnDemand" scrollbarWidth="%d" scrollbarOffset="%d" scrollbarRadius="%d" '
		'scrollbarSliderBorderWidth="0" scrollbarSliderForegroundColor="$accent$" '
		'scrollbarBackgroundColor="$scroll$"') % (max(4, S(8)), S(12), max(2, S(4)))


def listSkin(name, x, y, w, h):
	"""Liste im gemeinsamen Stil (für ModernList)."""
	return ('<widget name="%s" position="%d,%d" size="%d,%d" %s backgroundColor="$bg$" backgroundColorSelected="$sel$" '
		'foregroundColor="$text$" foregroundColorSelected="$text$" />') % (name, x, y, w, h, scrollbarSkin())


def lineSkin(x, y, w):
	return '<eLabel position="%d,%d" size="%d,2" backgroundColor="$line$" />' % (x, y, w)


def hintSkin(x, y, w, h=50, size=24):
	"""Tastenhinweise in grauer Schrift (Widget "hint")."""
	return ('<widget name="hint" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="$muted$" '
		'backgroundColor="$bg$" transparent="1" valign="center" />') % (x, y, w, h, size)


def footerSkin(y, width, keys=("red", "green", "yellow", "blue")):
	"""Farbtasten: schmaler Farbbalken und daneben die Beschriftung (Widgets über KeyLabel)."""
	out = []
	step = width // len(keys)
	for i, key in enumerate(keys):
		x = 40 + i * step
		out.append('<widget name="keybar_%s" position="%d,%d" size="6,36" backgroundColor="$%s$" zPosition="2" />'
			% (key, x, y + 7, key))
		out.append('<widget name="key_%s" position="%d,%d" size="%d,50" font="Regular;26" halign="left" valign="center" '
			'foregroundColor="$text$" backgroundColor="$bg$" transparent="1" zPosition="2" />' % (key, x + 18, y, step - 30))
	return "".join(out)


# ---------------------------------------------------------------- Bausteine

class KeyLabel(Label):
	"""Beschriftung einer Farbtaste; ohne Text verschwindet auch der Farbbalken."""

	def __init__(self, screen, color, text=""):
		self.bar = Label("")
		Label.__init__(self, text)
		screen["keybar_" + color] = self.bar
		screen["key_" + color] = self
		screen.onLayoutFinish.append(self._sync)

	def setText(self, text):
		if text != self.getText():
			Label.setText(self, text)
		self._sync()

	def _sync(self):
		bar = getattr(self, "bar", None)
		if bar is not None and bar.instance:
			if self.getText():
				bar.show()
			else:
				bar.hide()


class ModernList(MenuList):
	"""MenuList mit MultiContent-Zeilen und umgerechneten Schriften: 0 = 32 (Titel), 1 = 24, 2 = 20 (Plaketten),
	3 = 26 (Zeile unter dem Titel)."""

	def __init__(self, items=None, itemHeight=80):
		MenuList.__init__(self, items or [], enableWrapAround=True, content=eListboxPythonMultiContent)
		self.l.setFont(0, gFont("Regular", S(32)))
		self.l.setFont(1, gFont("Regular", S(24)))
		self.l.setFont(2, gFont("Regular", S(20)))
		self.l.setFont(3, gFont("Regular", S(26)))
		self.l.setItemHeight(S(itemHeight))

	def move(self, how):
		"""how: eListbox.moveUp, moveDown, pageUp, pageDown."""
		if self.instance:
			self.instance.moveSelection(how)

	def moveUp(self):
		self.move(eListbox.moveUp)

	def moveDown(self):
		self.move(eListbox.moveDown)

	def pageUpList(self):
		self.move(eListbox.pageUp)

	def pageDownList(self):
		self.move(eListbox.pageDown)

	def index(self):
		return self.getSelectionIndex() if self.instance else 0


def textCell(x, y, w, h, font, text, color=C_TEXT, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, back=None, back_sel=None,
		color_sel=None):
	"""Text in einer Listenzeile (Maße für 1920x1080)."""
	return MultiContentEntryText(pos=(S(x), S(y)), size=(S(w), S(h)), font=font, flags=flags, text=text,
		color=color, color_sel=color if color_sel is None else color_sel, backcolor=back,
		backcolor_sel=back if back_sel is None else back_sel)


def pill(x, y, w, text, color):
	"""Plakette mit weißer Schrift, 40 hoch (z. B. AKTIV, UMWANDELN)."""
	return textCell(x, y, w, 40, 2, text, color=0xFFFFFF, flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER,
		back=PILL_COLORS.get(color, color))


def rightCell(x, y, w, h, text, color=C_ACCENT, font=1):
	"""Rechtsbündiger Wert in einer Listenzeile."""
	return textCell(x, y, w, h, font, text, color=color, flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER)


def setTimer(timer, fnc):
	"""Rückruf an einen eTimer hängen (alte und neue Images). Die Rückgabe aufbewahren, solange der Timer läuft."""
	try:
		timer.callback.append(fnc)
		return None
	except AttributeError:
		return timer.timeout.connect(fnc)


class Bar(object):
	"""Flacher Fortschrittsbalken aus zwei Labels (geht mit jedem Image). Skin: barSkin()."""

	def __init__(self, screen, name):
		self.screen = screen
		self.name = name
		screen[name + "_track"] = Label("")
		screen[name + "_fill"] = Label("")
		self.value = 0.0

	def set(self, fraction):
		self.value = max(0.0, min(1.0, fraction))
		track = self.screen[self.name + "_track"].instance
		fill = self.screen[self.name + "_fill"].instance
		if track is None or fill is None:
			return
		size = track.size()
		w = int(size.width() * self.value)
		if w <= 0:
			fill.hide()
		else:
			fill.move(track.position())     # setSegment() kann ihn verschoben haben
			fill.resize(eSize(w, size.height()))
			fill.show()

	def setSegment(self, start, length):
		"""Ohne bekannten Fortschritt: ein wanderndes Stück zeigen."""
		track = self.screen[self.name + "_track"].instance
		fill = self.screen[self.name + "_fill"].instance
		if track is None or fill is None:
			return
		size = track.size()
		pos = track.position()
		x = int(size.width() * start)
		w = max(1, min(int(size.width() * length), size.width() - x))
		fill.move(ePoint(pos.x() + x, pos.y()))
		fill.resize(eSize(w, size.height()))
		fill.show()


def barSkin(name, x, y, w, h, color):
	return ('<widget name="%s_track" position="%d,%d" size="%d,%d" backgroundColor="$track$" zPosition="1" />'
		'<widget name="%s_fill" position="%d,%d" size="%d,%d" backgroundColor="$%s$" zPosition="2" />') % (
		name, x, y, w, h, name, x, y, w, h, color)


class StackBar(object):
	"""Balken mit zwei farbigen Teilen nebeneinander. Skin: stackBarSkin()."""

	def __init__(self, screen, name):
		self.screen = screen
		self.name = name
		for part in ("track", "a", "b"):
			screen["%s_%s" % (name, part)] = Label("")

	def set(self, first, second):
		track = self.screen[self.name + "_track"].instance
		a = self.screen[self.name + "_a"].instance
		b = self.screen[self.name + "_b"].instance
		if track is None or a is None or b is None:
			return
		size = track.size()
		pos = track.position()
		first = max(0.0, min(1.0, first))
		second = max(0.0, min(1.0 - first, second))
		wa = int(size.width() * first)
		wb = int(size.width() * second)
		if wa > 0:
			a.resize(eSize(wa, size.height()))
			a.show()
		else:
			a.hide()
		if wb > 0:
			b.move(ePoint(pos.x() + wa, pos.y()))
			b.resize(eSize(wb, size.height()))
			b.show()
		else:
			b.hide()


def stackBarSkin(name, x, y, w, h, color_a, color_b):
	return ('<widget name="%s_track" position="%d,%d" size="%d,%d" backgroundColor="$track$" zPosition="1" />'
		'<widget name="%s_a" position="%d,%d" size="%d,%d" backgroundColor="$%s$" zPosition="2" />'
		'<widget name="%s_b" position="%d,%d" size="%d,%d" backgroundColor="$%s$" zPosition="2" />') % (
		name, x, y, w, h, name, x, y, w, h, color_a, name, x, y, w, h, color_b)


# Hinweis für alle Fenster: in onLayoutFinish nur gebundene Methoden eintragen – OpenATV führt alles andere (z. B. ein
# lambda) per exec() aus, Enigma2 stürzt dann ab.

# ---------------------------------------------------------------- Auswahlfenster

class SelectScreen(Screen):
	"""Auswahl (ersetzt ChoiceBox und MessageBox).
	items: (Schlüssel, Titel[, Zeile darunter[, Plakette[, Plakettenfarbe]]]) – Schlüssel None ist eine
	Zwischenüberschrift und lässt sich nicht wählen. Gibt den gewählten Schlüssel zurück, bei EXIT None."""
	skinMessage = scaleSkin(frameSkin("PMStyleSelect", 1100, 800)
		+ titleSkin(1100, False) + """
		<widget name="message" position="40,100" size="1020,206" font="Regular;30" foregroundColor="$help$" backgroundColor="$bg$" transparent="1" valign="top" />
		""" + listSkin("list", 40, 316, 1020, 400) + lineSkin(40, 734, 1020) + hintSkin(40, 742, 1020) + "</screen>")
	skinList = scaleSkin(frameSkin("PMStyleSelectList", 1100, 840)
		+ titleSkin(1100, False) + """
		<widget name="message" position="40,100" size="1020,2" font="Regular;30" foregroundColor="$help$" backgroundColor="$bg$" transparent="1" />
		""" + listSkin("list", 40, 110, 1020, 640) + lineSkin(40, 774, 1020) + hintSkin(40, 782, 1020) + "</screen>")

	def __init__(self, session, title, message, items, selected=None):
		self.skin = SelectScreen.skinMessage if message else SelectScreen.skinList
		Screen.__init__(self, session)
		self.skinName = "PMStyleSelect" if message else "PMStyleSelectList"
		self.entries = items
		self.selected = selected
		self.rows = []
		self["title"] = Label(title)
		self["message"] = Label(message or "")
		self["hint"] = Label(_("OK  Select     EXIT  Back"))
		self["list"] = ModernList(itemHeight=80)
		self["actions"] = ActionMap(["OkCancelActions", "DirectionActions"], {
			"ok": self.ok,
			"cancel": self.cancel,
			"up": self.up,
			"down": self.down,
			"left": self.pageUp,
			"right": self.pageDown,
		}, -1)
		self.onLayoutFinish.append(self.build)

	def build(self):
		self.setTitle(self["title"].getText())
		rows = []
		start = None
		for i, item in enumerate(self.entries):
			key, title = item[0], item[1]
			detail = item[2] if len(item) > 2 else ""
			badge = item[3] if len(item) > 3 else None
			badgeColor = item[4] if len(item) > 4 else C_ACCENT
			width = 700 if badge else 960
			row = [key]
			if key is None:                                         # Zwischenüberschrift
				row.append(textCell(24, 28, 960, 52, 1, title, color=C_ACCENT))
			elif detail:
				row.append(textCell(24, 2, width, 44, 0, title))
				row.append(textCell(24, 44, width, 32, 3, detail, color=C_MUTED))
			else:
				row.append(textCell(24, 0, width, 80, 0, title))
			if badge and key is not None:
				row.append(pill(740, 20, 240, badge, badgeColor))
			rows.append(row)
			if key is not None and (start is None or key == self.selected):
				start = i                       # gewählter Eintrag, sonst der erste wählbare
		self.rows = rows
		self["list"].setList(rows)
		if start is not None:
			self["list"].moveToIndex(start)

	def step(self, how, then=None):
		"""Bewegen und Zwischenüberschriften überspringen."""
		lst = self["list"]
		if not any(r[0] is not None for r in self.rows):
			return
		lst.move(how)
		for i in range(len(self.rows)):
			if self.rows[lst.index()][0] is not None:
				break
			lst.move(then or how)

	def up(self):
		self.step(eListbox.moveUp)

	def down(self):
		self.step(eListbox.moveDown)

	def pageUp(self):
		self.step(eListbox.pageUp, eListbox.moveDown)

	def pageDown(self):
		self.step(eListbox.pageDown, eListbox.moveDown)

	def ok(self):
		cur = self["list"].getCurrent()
		if cur and cur[0] is not None:
			self.close(cur[0])

	def cancel(self):
		self.close(None)


def openMessage(session, title, message, callback=None):
	"""Hinweis mit OK; callback() danach."""
	session.openWithCallback(lambda r: callback and callback(), SelectScreen, title, message, [("ok", _("OK"))])


def openConfirm(session, callback, title, message, yesText, noText=None, default="yes"):
	"""Ja/Nein-Frage; callback(True/False)."""
	items = [("yes", yesText), ("no", noText or _("Cancel"))]
	session.openWithCallback(lambda r: callback(r == "yes"), SelectScreen, title, message, items, default)


# ---------------------------------------------------------------- Textfenster

class TextScreen(Screen):
	"""Längerer Text zum Blättern. text: Zeichenkette oder Funktion – dann holt OK den Text neu."""
	skin = scaleSkin(frameSkin("PMStyleText", 1300, 860) + titleSkin(1300, False) + """
		<widget name="text" position="40,110" size="1220,650" font="Regular;28" foregroundColor="$text$" backgroundColor="$bg$" """
		+ scrollbarSkin() + " />" + lineSkin(40, 782, 1220) + hintSkin(40, 794, 1220) + "</screen>")

	def __init__(self, session, title, text):
		Screen.__init__(self, session)
		self.skinName = "PMStyleText"
		self.source = text
		self["title"] = Label(title)
		self["text"] = ScrollLabel(self.getText())
		self["hint"] = Label(_("OK  Refresh     ▲▼  Scroll     EXIT  Close") if callable(text)
			else _("▲▼  Scroll     EXIT  Close"))
		self["actions"] = ActionMap(["OkCancelActions", "DirectionActions"], {
			"ok": self.refresh,
			"cancel": self.close,
			"up": self["text"].pageUp,
			"down": self["text"].pageDown,
			"left": self["text"].pageUp,
			"right": self["text"].pageDown,
		}, -1)
		self.onLayoutFinish.append(self.layoutFinished)

	def getText(self):
		return self.source() if callable(self.source) else self.source

	def refresh(self):
		if callable(self.source):
			self["text"].setText(self.getText())
		else:
			self.close()

	def layoutFinished(self):
		self.setTitle(self["title"].getText())


# ---------------------------------------------------------------- Einstellungen

class SettingsScreen(Screen):
	"""Einstellungsseiten: Titel links, Wert rechts als ‹ Wert ›, Erklärung darunter. Die erste Seite (root=None)
	speichert bzw. verwirft alles, Unterseiten geben ihre Änderungen an sie zurück.

	Unterklassen liefern:
	  options(page) -> Liste von Zeilen (dict), bei jeder Änderung neu geholt:
	      id, title, help (Text oder Funktion), kind: "config" (elem: ConfigElement; value: Funktion für die Anzeige,
	      sonst An/Aus bzw. getText()) | "page" (summary; OK öffnet Seite id) | "action" (summary; action: Funktion),
	      indent (0, 1), enabled (False: grau, nicht änderbar)
	  elements() -> alle ConfigElements, die gemeinsam gespeichert bzw. verworfen werden
	  pageTitle(page), version() und afterSave() (z. B. Einstellungen sofort anwenden)"""
	skin = scaleSkin(frameSkin("PMStyleSettings", 1300, 880) + titleSkin(1300) + listSkin("list", 40, 110, 1220, 480)
		+ """<widget name="help" position="40,604" size="1220,156" font="Regular;26" foregroundColor="$help$" backgroundColor="$bg$" transparent="1" valign="top" />"""
		+ lineSkin(40, 770, 1220) + footerSkin(780, 1220, ("red", "green")) + hintSkin(40, 832, 1220, 40, 22) + "</screen>")

	def __init__(self, session, page="main", root=None):
		Screen.__init__(self, session)
		self.skinName = "PMStyleSettings"
		self.page = page
		self.root = root
		if root is None:
			self.saved = [(e, e.value) for e in self.elements()]
			title = self.pageTitle(page)
		else:
			title = self.pageTitle("main") + u"  ›  " + self.pageTitle(page)
		self["title"] = Label(title)
		self["version"] = Label(("v%s" % self.version()) if self.version() else "")
		self["help"] = Label("")
		self["hint"] = Label(_("‹ ›  Change     OK  Change / open     EXIT  Back"))
		KeyLabel(self, "red", _("Cancel") if root is None else _("Back"))
		KeyLabel(self, "green", _("Save"))
		self["list"] = ModernList(itemHeight=80)
		self.opts = []
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
			"ok": self.ok,
			"cancel": self.exit,
			"red": self.cancel if root is None else self.exit,
			"green": self.save,
			"up": self.up,
			"down": self.down,
			"left": self.left,
			"right": self.right,
		}, -1)
		self.onLayoutFinish.append(self.build)

	# -- von Unterklassen zu liefern ----------------------------------

	def options(self, page):
		return []

	def elements(self):
		return []

	def pageTitle(self, page):
		return _("Settings")

	def version(self):
		return ""

	def afterSave(self):
		pass

	# -- Anzeige ------------------------------------------------------

	@staticmethod
	def valueText(o):
		if o.get("value"):
			return o["value"]()
		elem = o["elem"]
		if isinstance(elem.value, bool):
			return _("On") if elem.value else _("Off")
		return elem.getText()

	def build(self):
		self.setTitle(self["title"].getText())
		old = self.opts[self["list"].index()]["id"] if self.opts else None
		self.opts = self.options(self.page)
		rows = []
		for i, o in enumerate(self.opts):
			enabled = o.get("enabled", True)
			x = 24 + 40 * o.get("indent", 0)
			kind = o.get("kind", "config")
			if kind == "page":
				value = o.get("summary", "") + u"   ›"
			elif kind == "action":
				value = o.get("summary", "")
			else:
				value = u"‹  %s  ›" % self.valueText(o)
			color = o.get("color", C_ACCENT)
			# Wertspalte nur so breit wie nötig (geschätzt), damit lange Titel neben kurzen Werten Platz haben
			valueW = max(140, min(460, len(value) * 13 + 30))
			rows.append([i,
				textCell(x, 0, 1160 - valueW - x, 80, 0, o["title"], color=C_TEXT if enabled else C_MUTED),
				rightCell(1180 - valueW, 0, valueW, 80, value, color=color if enabled else C_MUTED)])
		self["list"].setList(rows)
		ids = [o["id"] for o in self.opts]
		self["list"].moveToIndex(ids.index(old) if old in ids else 0)
		self.updateHelp()

	def current(self):
		return self.opts[self["list"].index()] if self.opts else None

	def updateHelp(self):
		o = self.current()
		text = (o["help"]() if callable(o["help"]) else o["help"]) if o else ""
		self["help"].setText(text)

	# -- Tasten -------------------------------------------------------

	def up(self):
		self["list"].moveUp()
		self.updateHelp()

	def down(self):
		self["list"].moveDown()
		self.updateHelp()

	def left(self):
		self.change(-1)

	def right(self):
		self.change(1)

	def change(self, direction):
		o = self.current()
		if not o or o.get("kind", "config") != "config" or not o.get("enabled", True):
			return
		o["elem"].handleKey(KEY_RIGHT if direction > 0 else KEY_LEFT)
		self.build()

	def ok(self):
		o = self.current()
		if not o or not o.get("enabled", True):
			return
		kind = o.get("kind", "config")
		if kind == "page":
			self.session.openWithCallback(self.subClosed, self.__class__, o["id"], self.root or self)
		elif kind == "action":
			o["action"]()
		else:
			choices = self.choiceList(o["elem"])
			if choices and len(choices) > 1:   # wie bei Enigma2: OK öffnet die Liste aller Werte, nur Ja/Nein schaltet direkt
				self.choosing = o["elem"]
				current = next((k for k, t in choices if str(k) == str(o["elem"].value)), None)
				self.session.openWithCallback(self.choiceChosen, SelectScreen, o["title"], "", choices, current)
			else:
				self.change(1)

	@staticmethod
	def choiceList(elem):
		"""(Schlüssel, Text) aller Werte einer Auswahl (ConfigSelection, ConfigSelectionNumber …), sonst None."""
		if isinstance(getattr(elem, "value", None), bool):
			return None
		try:
			return [(k, elem.description[k]) for k in list(elem.choices)]
		except Exception:
			return None

	def choiceChosen(self, key):
		elem, self.choosing = getattr(self, "choosing", None), None
		if elem is not None and key is not None:
			elem.value = key
			self.build()

	def subClosed(self, result=None):
		if result == "save":
			self.save()
		else:
			self.build()                        # Zusammenfassungen der Unterseiten neu

	def changed(self):
		return any(e.value != value for e, value in self.saved)

	def save(self):
		if self.root is not None:
			self.close("save")                  # die erste Seite speichert alles
			return
		for e, value in self.saved:
			e.save()
		configfile.save()
		self.afterSave()
		self.close(True)

	def cancel(self):
		for e, value in self.saved:
			e.cancel()
		self.close(False)

	def exit(self):
		if self.root is not None:
			self.close(None)
			return
		if not self.changed():
			self.close(False)
			return
		items = [("save", _("Save")), ("discard", _("Discard changes")), ("back", _("Back to the settings"))]
		self.session.openWithCallback(self.exitAnswered, SelectScreen, _("Save changes?"),
			_("Some settings were changed."), items, "save")

	def exitAnswered(self, key):
		if key == "save":
			self.save()
		elif key == "discard":
			self.cancel()
