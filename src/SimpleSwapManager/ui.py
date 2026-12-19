# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Paderman
#
# Simple Swap Manager - user interface
#
# The skin is designed for 1920x1080 and scaled to the current desktop,
# so it looks the same on HD, FullHD and UHD skins and on every image.
#
from __future__ import absolute_import, division

import os
import signal
import time

from enigma import eConsoleAppContainer, eTimer, RT_HALIGN_RIGHT, RT_VALIGN_CENTER

from Components.ActionMap import ActionMap
from Components.config import config, configfile
from Components.Label import Label
from Screens.Screen import Screen

from . import _
from . import swaputil

# ---------------------------------------------------------------- look & feel
# Colors, skin helpers, lists, bars and the selection screen come from pmstyle (shared look of the
# author's plugins). Never edit pmstyle.py here: the master copy lives in PMStyle/, PMStyle/sync.py copies it.

from .pmstyle import C_BG, C_CARD, C_SEL, C_LINE, C_TEXT, C_MUTED, C_HELP, C_ACCENT, C_PURPLE, C_GREEN, C_RED, \
	C_YELLOW, C_BLUE, C_ORANGE, C_TRACK, C_RED_TEXT, S, scaleSkin, frameSkin, titleSkin, scrollbarSkin, listSkin, \
	lineSkin, hintSkin, footerSkin, KeyLabel, ModernList, textCell as _text, pill as _pill, setTimer, Bar, barSkin, \
	StackBar, stackBarSkin, SelectScreen as SwapSelectScreen, openMessage, openConfirm


def kindName(kind):
	return {"hdd": _("Hard disk"), "usb": _("USB storage"), "sd": _("SD card"), "flash": _("Internal flash")}.get(kind, kind)


# ---------------------------------------------------------------- task / progress screen

# messages printed by our own shell scripts -> readable, translated text
KNOWN_ERRORS = {
	"zram device not found": _("The zram device could not be created. This kernel probably does not support zram."),
}

class SwapTaskScreen(Screen):
	"""Runs a list of shell steps asynchronously and shows the progress.

	steps: list of dicts: {"label": str, "cmd": str, "progress": (path, bytes) optional,
	                       "cancel": bool, "fallback": str}
	Closes with (success, message).
	"""
	skin = scaleSkin(frameSkin("SimpleSwapTask", 1100, 520) + titleSkin(1100, False) + """
		<widget name="step" position="40,120" size="760,50" font="Regular;30" foregroundColor="$text$" backgroundColor="$bg$" transparent="1" valign="center" />
		<widget name="percent" position="800,100" size="260,80" font="Regular;64" halign="right" foregroundColor="$accent$" backgroundColor="$bg$" transparent="1" valign="center" />
		""" + barSkin("bar", 40, 200, 1020, 26, "accent") + """
		<widget name="detail" position="40,250" size="1020,130" font="Regular;26" foregroundColor="$muted$" backgroundColor="$bg$" transparent="1" valign="top" />
		""" + lineSkin(40, 430, 1020) + footerSkin(450, 1020, ("red",)) + "</screen>")

	def __init__(self, session, title, steps, autoClose=False, doneText=""):
		Screen.__init__(self, session)
		self.skinName = "SimpleSwapTask"
		self.steps = steps
		self.autoClose = autoClose
		self.doneText = doneText
		self.index = -1
		self.output = ""
		self.running = False
		self.cancelled = False
		self.finished = False
		self.success = False
		self.anim = 0.0
		self["title"] = Label(title)
		self["step"] = Label("")
		self["percent"] = Label("")
		self["detail"] = Label("")
		KeyLabel(self, "red")
		self.bar = Bar(self, "bar")
		self.container = eConsoleAppContainer()
		self._connect(self.container, "appClosed", self.stepClosed)
		self._connect(self.container, "dataAvail", self.dataAvail)
		try:
			self._connect(self.container, "stderrAvail", self.dataAvail)
		except AttributeError:
			pass
		self.timer = eTimer()
		self._connect(self.timer, "callback", self.tick)
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.okPressed,
			"cancel": self.cancelPressed,
			"red": self.cancelPressed,
		}, -1)
		self.onLayoutFinish.append(self.startNext)
		self.onClose.append(self.cleanup)

	def _connect(self, obj, signal, fnc):
		if not hasattr(self, "_conns"):
			self._conns = []
		if signal == "callback":
			try:
				obj.callback.append(fnc)
				return
			except AttributeError:
				self._conns.append(obj.timeout.connect(fnc))
				return
		sig = getattr(obj, signal)
		try:
			sig.append(fnc)
		except AttributeError:
			self._conns.append(sig.connect(fnc))

	def currentStep(self):
		return self.steps[self.index] if 0 <= self.index < len(self.steps) else None

	def startNext(self):
		self.setTitle(self["title"].getText())
		self.index += 1
		step = self.currentStep()
		if step is None:
			self.done(True)
			return
		self.runStep(step, step["cmd"])

	def runStep(self, step, cmd):
		self.output = ""
		self["step"].setText(step["label"])
		self["key_red"].setText(_("Cancel") if step.get("cancel") else "")
		if step.get("progress"):
			self.bar.set(0)
			self["percent"].setText("0%")
		else:
			self["percent"].setText("")
			self.anim = 0.0
			self.bar.setSegment(0, 0.2)
		self["detail"].setText(_("Please wait..."))
		self.running = True
		print("[SimpleSwapManager] run: %s" % cmd)
		if self.container.execute(cmd):
			self.running = False
			self.fail(_("Could not start command."))
			return
		self.timer.start(250, False)

	def tick(self):
		step = self.currentStep()
		if step is None:
			return
		prog = step.get("progress")
		if prog:
			path, total = prog
			try:
				cur = os.path.getsize(path)
			except OSError:
				cur = 0
			frac = float(cur) / total if total else 0
			self.bar.set(frac)
			self["percent"].setText("%d%%" % int(frac * 100))
			self["detail"].setText(_("%s of %s written") % (swaputil.human_bytes(cur), swaputil.human_bytes(total)))
		else:
			self.anim = (self.anim + 0.03) % 1.0
			self.bar.setSegment(self.anim * 0.8, 0.2)

	def dataAvail(self, data):
		if isinstance(data, bytes):
			data = data.decode("utf-8", "ignore")
		self.output += data

	def stepClosed(self, retval):
		self.timer.stop()
		self.running = False
		if self.cancelled:
			return
		step = self.currentStep()
		if retval != 0:
			fallback = step.get("fallback")
			if fallback and not step.get("_fallbackUsed"):
				step["_fallbackUsed"] = True
				self.runStep(step, fallback)
				return
			msg = self.output.strip().splitlines()
			self.fail(msg[-1] if msg else _("Error code %d") % retval)
			return
		if step.get("progress"):
			self.bar.set(1)
			self["percent"].setText("100%")
		self.startNext()

	def fail(self, message):
		self.finished = True
		self.success = False
		self.message = message
		self.timer.stop()
		self["step"].setText(_("Error"))
		self["percent"].setText("")
		self.bar.set(0)
		message = KNOWN_ERRORS.get(message.strip(), message)
		self.message = message
		self["detail"].setText(u"%s\n%s" % (self.currentStep()["label"], message))
		self["key_red"].setText(_("Close"))
		failed = self.currentStep()
		if failed and failed.get("onFail"):
			try:
				failed["onFail"]()
			except Exception as e:
				print("[SimpleSwapManager] cleanup error: %s" % e)

	def done(self, success):
		self.finished = True
		self.success = success
		self.message = ""
		self.bar.set(1)
		self["percent"].setText("")
		self["step"].setText(_("Done"))
		self["detail"].setText(self.doneText)
		self["key_red"].setText(_("Close"))
		if self.autoClose:
			self.close((True, ""))
		else:
			self["percent"].setText("100%")

	def okPressed(self):
		if self.finished:
			self.close((self.success, self.message))

	def cancelPressed(self):
		if self.finished:
			self.close((self.success, self.message))
			return
		step = self.currentStep()
		if step and step.get("cancel") and self.running:
			self.cancelled = True
			self.timer.stop()
			self.killProcessGroup()
			if step.get("onCancel"):
				try:
					step["onCancel"]()
				except Exception as e:
					print("[SimpleSwapManager] cancel cleanup error: %s" % e)
			self.close((False, _("Cancelled.")))

	def killProcessGroup(self):
		"""Kill the shell and its children (dd) - the container runs them in their own session."""
		try:
			pid = self.container.getPID()
			if pid and pid > 0:
				os.killpg(pid, signal.SIGKILL)
		except Exception as e:
			print("[SimpleSwapManager] killpg: %s" % e)
		try:
			self.container.kill()
		except Exception:
			pass

	def cleanup(self):
		self.timer.stop()
		if self.running:
			self.killProcessGroup()


# ---------------------------------------------------------------- capabilities

def zramReasonText(reason, kernel=""):
	"""Human readable explanation of swaputil.zram_status()."""
	return {
		"loaded": _("zram is loaded and ready to use."),
		"builtin": _("zram is built into the kernel."),
		"module": _("zram is available as a kernel module and is loaded when needed."),
		"not_in_kernel": _("The kernel of this receiver (%s) was built without zram. A swap file on a drive is the best solution here.") % kernel,
		"module_missing": _("The kernel supports zram as a module, but the module is not installed (kernel %s).") % kernel,
		"unknown": _("No zram support was found in the kernel (%s).") % kernel,
	}.get(reason, reason)


def zramShortText(supported, reason):
	if supported:
		return _("available")
	if reason == "module_missing":
		return _("module missing")
	return _("not supported")


class SwapInfoScreen(Screen):
	"""What does this receiver support? Box, kernel, zram, zswap, drives."""
	skin = scaleSkin(frameSkin("SimpleSwapInfo", 1300, 860) + titleSkin(1300, False) + listSkin("list", 40, 104, 1220, 490) + """
		<widget name="help" position="40,606" size="1220,180" font="Regular;30" foregroundColor="$help$" backgroundColor="$bg$" transparent="1" valign="top" />
		""" + lineSkin(40, 790, 1220) + hintSkin(40, 800, 1220) + "</screen>")

	def __init__(self, session):
		Screen.__init__(self, session)
		self.skinName = "SimpleSwapInfo"
		self["title"] = Label(_("System information"))
		self["help"] = Label("")
		self["hint"] = Label(_("UP/DOWN  Details     EXIT  Back"))
		self["list"] = ModernList(itemHeight=70)
		self.rows = []
		self["actions"] = ActionMap(["OkCancelActions", "DirectionActions"], {
			"ok": self.close,
			"cancel": self.close,
			"up": self.up,
			"down": self.down,
			"left": self.pageUp,
			"right": self.pageDown,
		}, -1)
		self.onLayoutFinish.append(self.build)

	def collect(self):
		si = swaputil.system_info()
		yes, no = C_GREEN, C_ORANGE
		rows = []

		def add(label, value, color=C_TEXT, help=""):
			rows.append((label, value, color, help))

		add(_("Receiver"), si["model"] or "-")
		add(_("Image"), si["image"] or "-")
		add(_("Kernel"), u"%s  (%s)" % (si["kernel"], si["arch"]), help=_("The kernel decides which memory features are available. It is part of the image and cannot be changed by a plugin."))
		add(_("Python"), si["python"])
		add(_("RAM"), swaputil.human_kb(si["ram_kb"]))
		oom = swaputil.update_oom_history()
		if oom["total"]:
			last = oom["events"][-1] if oom["events"] else None
			ov = _("%d times") % oom["total"]
			if last:
				ov += u"  ·  " + _("last: %s, %s") % (last["name"], time.strftime("%Y-%m-%d %H:%M", time.localtime(last["time"])))
			oc = C_RED
		else:
			ov, oc = _("never"), yes
		add(_("Out of memory"), ov, oc,
			_("How often RAM and swap were full and the kernel had to end a program (counted since the plugin was installed). If it happens, a swap file - or a bigger one - helps."))
		add(_("Swap support"), _("yes") if si["swap_kernel"] else _("no"), yes if si["swap_kernel"] else C_RED,
			_("Required for swap files, swap partitions and zram."))

		supported, reason = swaputil.zram_status()
		zhelp = zramReasonText(reason, si["kernel"]) + "\n" + _("zram compresses swapped out memory inside the RAM (about 2-3:1) - no drive needed.")
		add(_("zram (compressed RAM)"), zramShortText(supported, reason), yes if supported else no, zhelp)
		if supported:
			algos, current = swaputil.zram_algorithms()
			loaded = reason == "loaded"
			add(_("zram algorithms"), ", ".join(algos) if loaded else _("known after loading"), help=_("Compression algorithms offered by the kernel. lz4 is fastest, zstd compresses best."))

		zs = swaputil.zswap_status()
		if zs["available"]:
			zv = _("active (%s)") % zs["compressor"] if zs["enabled"] else _("available, inactive")
		else:
			zv = _("not supported")
		add(_("zswap"), zv, yes if zs["available"] else C_MUTED,
			_("zswap is a compressed cache in front of a swap file. It is only shown here for information."))

		locs = swaputil.find_locations()
		drives = [l for l in locs if l["kind"] != "flash"]
		if drives:
			dv = ", ".join(l["mount"] for l in drives)
			dc = yes
		else:
			dv = _("none (only internal flash)") if locs else _("none")
			dc = no
		add(_("Drives for swap files"), dv, dc, _("Drives with a Linux file system (ext2/3/4, xfs, ...) that can hold a swap file."))

		kc = _("yes") if si["kconfig"] else _("no")
		add(_("Kernel configuration"), kc, help=_("/proc/config.gz lets the plugin see exactly which features the kernel was built with."))
		add(_("Swappiness"), str(swaputil.get_swappiness()))
		add(_("Page size"), _("%d bytes") % si["page_size"])
		return rows

	def build(self):
		self.setTitle(self["title"].getText())
		self.rows = self.collect()
		lst = []
		for i, (label, value, color, help) in enumerate(self.rows):
			lst.append([i,
				_text(24, 0, 470, 70, 1, label, color=C_MUTED),
				_text(500, 0, 680, 70, 1, value, color=color, flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER),
			])
		self["list"].setList(lst)
		# start on the zram line - that is what people usually look for
		# ... unless memory already ran out: then that is the important line
		start = None
		for i, r in enumerate(self.rows):
			if r[0] == _("zram (compressed RAM)") and start is None:
				start = i
			if r[0] == _("Out of memory") and r[2] == C_RED:
				start = i
		if start is not None:
			self["list"].moveToIndex(start)
		self.updateHelp()

	def updateHelp(self):
		i = self["list"].index()
		self["help"].setText(self.rows[i][3] if 0 <= i < len(self.rows) else "")

	def up(self):
		self["list"].moveUp()
		self.updateHelp()

	def down(self):
		self["list"].moveDown()
		self.updateHelp()

	def pageUp(self):
		self["list"].pageUpList()
		self.updateHelp()

	def pageDown(self):
		self["list"].pageDownList()
		self.updateHelp()


# ---------------------------------------------------------------- memory of enigma2

def guardModeText(mode):
	return {"off": _("Off"), "warn": _("Warn only"), "auto": _("Warn, restart in standby")}.get(mode, mode)


def levelColor(used, limit):
	"""Green well below the limit, yellow close to it, red above."""
	if not limit or used < limit * 3 // 4:
		return C_GREEN
	return C_YELLOW if used < limit else C_RED


def growthText(kbPerDay):
	if kbPerDay is None:
		return _("being measured (needs 6 hours)")
	if kbPerDay < 1024:
		return _("not growing")
	return _("+%s per day") % swaputil.human_kb(kbPerDay)


def confirmRestart(session):
	from . import memguard

	def answer(yes):
		if yes:
			memguard.restartGui(session, "manual")
	used, total, limit = memguard.usage()
	openConfirm(session, answer, _("Restart GUI?"),
		_("enigma2 uses %s. A restart of the GUI gives this memory back; it takes about 20 seconds. Running recordings are not interrupted: you are asked first.") % swaputil.human_kb(used),
		_("Restart now"), _("Cancel"))


class MemoryScreen(Screen):
	"""How much memory enigma2 uses, how fast it grows and while doing what."""
	skin = scaleSkin(frameSkin("SimpleSwapMemory", 1300, 860) + titleSkin(1300, False) + listSkin("list", 40, 104, 1220, 420) + """
		<widget name="help" position="40,536" size="1220,246" font="Regular;30" foregroundColor="$help$" backgroundColor="$bg$" transparent="1" valign="top" />
		""" + lineSkin(40, 790, 1220) + footerSkin(800, 1220, ("red", "green", "yellow")) + hintSkin(860, 800, 400) + "</screen>")

	def __init__(self, session):
		Screen.__init__(self, session)
		self.skinName = "SimpleSwapMemory"
		self["title"] = Label(_("Memory of enigma2"))
		self["help"] = Label("")
		self["hint"] = Label(_("UP/DOWN  Details     EXIT  Back"))
		KeyLabel(self, "red", _("Restart GUI"))
		KeyLabel(self, "green", _("Clean up"))
		KeyLabel(self, "yellow")  # only so the footer has three columns
		self["list"] = ModernList(itemHeight=70)
		self.rows = []
		self["actions"] = ActionMap(["OkCancelActions", "DirectionActions", "ColorActions"], {
			"ok": self.close,
			"cancel": self.close,
			"red": self.restart,
			"green": self.cleanup,
			"up": self.up,
			"down": self.down,
			"left": self.pageUp,
			"right": self.pageDown,
		}, -1)
		self.onLayoutFinish.append(self.build)

	def collect(self):
		from . import memguard
		cfg = config.plugins.simpleswapmanager
		now = time.time()
		used, total, limit = memguard.usage()
		samples, events = swaputil.read_memlog()
		growth = swaputil.growth_per_day(samples, os.getpid(), now)
		rows = []

		def add(label, value, color=C_TEXT, help=""):
			rows.append((label, value, color, help))

		add(_("enigma2 now"), _("%(used)s  ·  %(pct)d %% of RAM + swap") % {
			"used": swaputil.human_kb(used), "pct": used * 100 // total if total else 0}, levelColor(used, limit),
			_("Memory that enigma2 itself uses, in RAM and swapped out. It includes all plugins, the skin, the EPG and the players. Emptying caches does not make it smaller; only a restart of the GUI does."))
		add(_("Growth"), growthText(growth), C_RED if growth and growth >= 50 * 1024 else C_TEXT,
			_("Measured over the last two days since the GUI was started. A few MB per day are normal (EPG, pictures). If enigma2 grows by 50 MB or more every day, a part of it does not give memory back (a memory leak)."))
		value = u"%s %%  =  %s" % (cfg.memguard_limit.value, swaputil.human_kb(limit))
		days = swaputil.days_until(used, limit, growth)
		if days is not None:
			value += u"  ·  " + _("reached in about %d days") % max(1, int(round(days)))
		add(_("Limit"), value, help=_("When enigma2 uses more than this share of RAM + swap, the memory watch becomes active. Can be changed in the settings."))
		add(_("Memory watch"), guardModeText(cfg.memguard.value), C_ACCENT,
			_("Warn only: a message suggests restarting the GUI.\nWarn, restart in standby: in addition, the GUI is restarted automatically after ten minutes in standby, never during a recording or shortly before a timer. Afterwards the receiver goes back to standby."))
		ram = swaputil.read_meminfo().get("MemTotal", 0)
		tmpUsed = swaputil.tmpfs_used_kb()
		pct = tmpUsed * 100 // ram if ram else 0
		top = swaputil.largest_files()
		tmp = os.path.realpath("/tmp") + "/"

		def short(path):  # /var/volatile/tmp/x -> /tmp/x
			return "/tmp/" + path[len(tmp):] if tmp != "/tmp/" and path.startswith(tmp) else path
		biggest = u", ".join(u"%s (%s)" % (short(path), swaputil.human_kb(kb)) for path, kb in top) if top else _("no files")
		add(_("Files in RAM (tmpfs)"), _("%(used)s  ·  %(pct)d %% of RAM") % {"used": swaputil.human_kb(tmpUsed), "pct": pct},
			C_RED if pct >= swaputil.TMPFS_ALERT_PCT else (C_ORANGE if pct >= swaputil.TMPFS_WARN_PCT else C_TEXT),
			_("Files in /tmp and other file systems in RAM (tmpfs) use memory like programs do. A restart of the GUI does not free it, only deleting the files or restarting the receiver. Plugins may still need them, so nothing is deleted automatically.")
			+ "\n" + _("Largest: %s") % biggest)
		count, freed = swaputil.cleaned(events, now)
		if not cfg.memclean.value:
			value = _("off")
		elif count:
			value = _("%(freed)s freed in 24 h (%(count)d times)") % {"freed": swaputil.human_kb(freed), "count": count}
		else:
			value = _("every 30 minutes")
		add(_("Clean up"), value, C_TEXT if cfg.memclean.value else C_MUTED,
			_("Removes unused Python objects and gives memory back that enigma2 has freed but still holds - without a restart. The green key does it at once. Can be switched off in the settings."))
		if not cfg.memlog.value:
			add(_("Memory log"), _("off"), C_ORANGE, _("Without the log, growth and history cannot be shown. It can be switched on in the settings."))
			return rows

		byState = swaputil.growth_by_state(samples)
		helpState = _("How much enigma2 grew while the receiver was doing this (last 7 days). If it grows mainly during one activity, the cause is there - for IPTV, for example, the player for streams.")
		stateLabels = (
			("i", _("While watching IPTV")),
			("t", _("While watching TV")),
			("m", _("During media playback")),
			("s", _("In standby")),
			("-", _("Other")),
		)
		for state, label in stateLabels:
			kb, secs = byState.get(state, (0, 0))
			if secs < 3600:
				continue
			hours = int(round(secs / 3600.0))
			text = _("%(kb)s in %(hours)d h") % {"kb": (u"+" if kb >= 0 else u"\u2013") + swaputil.human_kb(abs(kb)), "hours": hours}
			add(label, text, C_RED if kb >= 100 * 1024 else C_TEXT, helpState)

		if swaputil.restarts(events):
			last = swaputil.restarts(events)[-1]
			how = _("automatically") if last["kind"] == "auto" else _("from the plugin")
			add(_("Last GUI restart"), u"%s  ·  %s" % (time.strftime("%Y-%m-%d %H:%M", time.localtime(last["time"])), how),
				help=_("Last restart of the GUI by the memory watch or from the plugin. enigma2 used %s before.") % swaputil.human_kb(last["kb"]))
		for day, lo, hi in swaputil.daily_ranges(samples):
			add(day, u"%s \u2013 %s" % (swaputil.human_kb(lo), swaputil.human_kb(hi)), C_MUTED,
				_("Lowest and highest value of enigma2 on that day. After a restart of the GUI it starts low again."))
		if not samples:
			add(_("History"), _("first value in 30 minutes"), C_MUTED, _("The memory watch writes one value every 30 minutes and keeps one week."))
		return rows

	def build(self):
		self.setTitle(self["title"].getText())
		self.rows = self.collect()
		self["list"].setList([[i,
			_text(24, 0, 520, 70, 1, label, color=C_MUTED),
			_text(550, 0, 630, 70, 1, value, color=color, flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER),
		] for i, (label, value, color, help) in enumerate(self.rows)])
		self.updateHelp()

	def updateHelp(self):
		i = self["list"].index()
		self["help"].setText(self.rows[i][3] if 0 <= i < len(self.rows) else "")

	def up(self):
		self["list"].moveUp()
		self.updateHelp()

	def down(self):
		self["list"].moveDown()
		self.updateHelp()

	def pageUp(self):
		self["list"].pageUpList()
		self.updateHelp()

	def pageDown(self):
		self["list"].pageDownList()
		self.updateHelp()

	def restart(self):
		confirmRestart(self.session)

	def cleanup(self):
		from . import memguard
		before, after = memguard.cleanup("manual")
		self.build()
		openMessage(self.session, _("Clean up memory"),
			_("%(freed)s freed: enigma2 used %(before)s before and uses %(after)s now.") % {
				"freed": swaputil.human_kb(max(0, before - after)), "before": swaputil.human_kb(before),
				"after": swaputil.human_kb(after)}
			+ "\n" + _("Unused Python objects were removed and free memory was given back to the system. A real memory leak is not fixed by this; then only a restart of the GUI helps."))


# ---------------------------------------------------------------- settings screen

class SwapSettingsScreen(Screen):
	skin = scaleSkin(frameSkin("SimpleSwapSettings", 1300, 760) + titleSkin(1300, False) + listSkin("list", 40, 110, 1220, 340) + """
		<widget name="help" position="40,464" size="1220,210" font="Regular;30" foregroundColor="$help$" backgroundColor="$bg$" transparent="1" valign="top" />
		""" + lineSkin(40, 680, 1220) + footerSkin(696, 1220, ("red", "green")) + "</screen>")

	def __init__(self, session, version=""):
		Screen.__init__(self, session)
		self.skinName = "SimpleSwapSettings"
		self.version = version
		self.checking = False
		self.closed = False
		self.onClose.append(self.setClosed)
		cfg = config.plugins.simpleswapmanager
		self["title"] = Label(_("Simple Swap Manager settings"))
		self["help"] = Label("")
		KeyLabel(self, "red", _("Cancel"))
		KeyLabel(self, "green", _("Save"))
		self["list"] = ModernList(itemHeight=85)

		files = [s["path"] for s in swaputil.list_swaps((cfg.bootfile.value,)) if s["type"] == "file"]
		if cfg.bootfile.value and cfg.bootfile.value not in files:
			files.append(cfg.bootfile.value)
		bootChoices = [("", _("Off"))] + [(f, f) for f in files]

		swapChoices = [("system", _("System default"))] + [(str(i), str(i)) for i in range(0, 101, 10)]
		current = swaputil.get_swappiness()

		self.options = [
			{
				"title": _("Swap file at startup"),
				"help": _("This swap file is activated automatically every time the receiver starts. The plugin waits up to three minutes for the storage device to be mounted."),
				"choices": bootChoices,
				"value": cfg.bootfile.value,
				"config": cfg.bootfile,
			},
			{
				"title": _("Swappiness"),
				"help": _("How eagerly the kernel moves memory to swap (0-100). Lower values keep data in RAM longer; 10-30 is a good choice for receivers. Current value: %d") % current
					+ "\n" + _("Lower values also mean fewer writes, which spares SD cards and USB sticks."),
				"choices": [(k, v) for k, v in swapChoices],
				"value": cfg.swappiness.value,
				"config": cfg.swappiness,
			},
		]
		zsupported, zreason = swaputil.zram_status()
		kernel = swaputil.system_info()["kernel"]
		self.options.append({
			"title": _("zram (compressed RAM)"),
			"help": zramReasonText(zreason, kernel),
			"choices": [("info", zramShortText(zsupported, zreason))],
			"value": "info",
			"config": None,
			"color": C_GREEN if zsupported else C_ORANGE,
		})
		if zsupported:
			algos = swaputil.zram_algorithms()[0]
			algoChoices = [("auto", _("Automatic (%s)") % (swaputil.zram_best_algorithm(algos) or "-"))] + [(a, a) for a in algos]
			if cfg.zram_algo.value not in dict(algoChoices):
				algoChoices.append((cfg.zram_algo.value, cfg.zram_algo.value))
			self.options.append({
				"title": _("zram compression"),
				"help": _("Compression algorithm for the compressed RAM swap. lz4 is fastest, zstd compresses best but needs more CPU. A change takes effect the next time zram is set up."),
				"choices": algoChoices,
				"value": cfg.zram_algo.value,
				"config": cfg.zram_algo,
			})
			if cfg.zram_size.value:
				self.options.append({
					"title": _("zram at startup"),
					"help": _("Set up the compressed RAM swap (%s) every time the receiver starts.") % swaputil.human_kb(cfg.zram_size.value * 1024),
					"choices": [(True, _("On")), (False, _("Off"))],
					"value": cfg.zram_autostart.value,
					"config": cfg.zram_autostart,
				})
		total = swaputil.memory_total_kb()
		self.options += [
			{
				"title": _("Memory watch"),
				"help": _("Watches the memory of enigma2 itself. If it keeps growing, RAM and swap fill up over days until the kernel ends programs; only a restart of the GUI gives the memory back.")
					+ "\n" + _("Warn, restart in standby: restarts the GUI after ten minutes in standby, never during a recording or shortly before a timer."),
				"choices": [(k, guardModeText(k)) for k in ("off", "warn", "auto")],
				"value": cfg.memguard.value,
				"config": cfg.memguard,
			},
			{
				"title": _("Clean up automatically"),
				"help": _("Every 30 minutes, removes unused Python objects and gives memory back that enigma2 has freed but still holds. Takes a fraction of a second; the picture keeps running. A real memory leak is not fixed by this."),
				"choices": [(True, _("On")), (False, _("Off"))],
				"value": cfg.memclean.value,
				"config": cfg.memclean,
			},
			{
				"title": _("Limit for enigma2"),
				"help": _("The memory watch becomes active when enigma2 uses more than this share of RAM + swap (%s). Without a swap file, the limit is reached sooner.") % swaputil.human_kb(total),
				"choices": [(str(p), u"%d %%  (%s)" % (p, swaputil.human_kb(total * p // 100))) for p in swaputil.GUARD_LIMITS],
				"value": cfg.memguard_limit.value,
				"config": cfg.memguard_limit,
			},
			{
				"title": _("Memory log"),
				"help": _("Writes the memory of enigma2 every 30 minutes into a small file (%s, one week). It shows how fast enigma2 grows and during which activity - this helps to find the cause.") % swaputil.MEMLOG_FILE,
				"choices": [(True, _("On")), (False, _("Off"))],
				"value": cfg.memlog.value,
				"config": cfg.memlog,
			},
			{
				"title": _("Memory of enigma2"),
				"help": _("Shows how much memory enigma2 uses, how fast it grows and while doing what. A restart of the GUI is possible there. Press OK to open."),
				"choices": [("open", _("Open"))],
				"value": "open",
				"config": None,
				"action": self.openMemory,
			},
			{
				"title": _("Check for updates"),
				"help": _("When the plugin is opened, it asks GitHub at most once a day whether a new version exists, and shows a hint at the top. Only your IP address is transmitted; nothing is installed automatically. Downloads: %s") % swaputil.RELEASES_URL.replace("https://", ""),
				"choices": [(True, _("On")), (False, _("Off"))],
				"value": cfg.update_check.value,
				"config": cfg.update_check,
			},
			{
				"title": _("Check for updates now"),
				"help": _("Asks GitHub right away whether a new version is available, also when the automatic check is off. Only your IP address is transmitted; nothing is installed automatically."),
				"choices": [("go", _("Check now")), ("busy", _("Checking..."))],
				"value": "go",
				"config": None,
				"action": self.checkNow,
			},
			{
				"title": _("Show plugin in"),
				"help": _("Where Simple Swap Manager can be opened. A change takes effect after restarting the GUI."),
				"choices": [("both", _("Plugins and storage menu")), ("plugins", _("Plugin browser only"))],
				"value": cfg.menu.value,
				"config": cfg.menu,
			},
			{
				"title": _("System information"),
				"help": _("Shows what this receiver supports: kernel, zram, zswap and drives. Press OK to open."),
				"choices": [("open", _("Open"))],
				"value": "open",
				"config": None,
				"action": self.openInfo,
			},
			{
				"title": _("Uninstall plugin..."),
				"help": _("Removes Simple Swap Manager from this receiver. You can choose whether the swap space is kept or deleted."),
				"choices": [("go", _("Uninstall"))],
				"value": "go",
				"config": None,
				"action": self.uninstall,
				"color": C_RED_TEXT,
			},
		]
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
			"ok": lambda: self.change(1),
			"cancel": self.close,
			"red": self.close,
			"green": self.save,
			"up": self.up,
			"down": self.down,
			"left": lambda: self.change(-1),
			"right": lambda: self.change(1),
		}, -1)
		self.onLayoutFinish.append(self.build)

	def build(self):
		self.setTitle(self["title"].getText())
		idx = self["list"].index()
		rows = []
		for i, o in enumerate(self.options):
			label = dict(o["choices"]).get(o["value"], o["value"])
			rows.append([i,
				_text(24, 0, 600, 85, 0, o["title"]),
				_text(620, 0, 520, 85, 1, label if o["config"] is None else u"\u2039  %s  \u203A" % label,
					color=o.get("color", C_ACCENT), flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER),
			])
		self["list"].setList(rows)
		self["list"].moveToIndex(idx)
		self.updateHelp()

	def updateHelp(self):
		self["help"].setText(self.options[self["list"].index()]["help"])

	def up(self):
		self["list"].moveUp()
		self.updateHelp()

	def down(self):
		self["list"].moveDown()
		self.updateHelp()

	def openInfo(self):
		self.session.open(SwapInfoScreen)

	def openMemory(self):
		self.session.open(MemoryScreen)

	def setClosed(self):
		self.closed = True

	# -- manual update check ------------------------------------------

	def checkNow(self):
		"""Ask GitHub right away; only on a key press, so it also works with the automatic check off."""
		if self.checking:
			return
		try:
			from twisted.internet import threads
		except ImportError:
			return
		self.checking = True
		self.setCheckLabel("busy")
		threads.deferToThread(swaputil.fetch_latest_version, self.version).addCallback(self.checkedNow)

	def setCheckLabel(self, value):
		for o in self.options:
			if o.get("action") == self.checkNow:
				o["value"] = value
		self.build()

	def checkedNow(self, latest):
		self.checking = False
		if self.closed:
			return
		self.setCheckLabel("go")
		title = _("Check for updates")
		if not latest:
			openMessage(self.session, title, _("GitHub could not be reached. Please check the internet connection and try again later."))
			return
		# the main screen shows the hint from this result (if the automatic check is on)
		cfg = config.plugins.simpleswapmanager
		cfg.update_latest.value = latest
		cfg.update_latest.save()
		cfg.update_last.value = "%d" % time.time()
		cfg.update_last.save()
		configfile.save()
		if swaputil.is_newer(latest, self.version):
			openMessage(self.session, _("Update available: v%s") % latest,
				_("Simple Swap Manager %(new)s is available (installed: %(old)s).\nDownload: %(url)s") % {
					"new": latest, "old": self.version, "url": swaputil.RELEASES_URL.replace("https://", "")})
		else:
			openMessage(self.session, title, _("Simple Swap Manager is up to date (v%s).") % self.version)

	# -- uninstall ----------------------------------------------------

	def uninstall(self):
		cfg = config.plugins.simpleswapmanager
		bootfile = cfg.bootfile.value
		# swap files and an active zram; partitions are not ours
		self.uninstallSwaps = [s for s in swaputil.list_swaps((bootfile,) if bootfile else ())
			if s["type"] == "file" or (s["type"] == "zram" and s["active"])]
		title = _("Uninstall Simple Swap Manager")
		if not self.uninstallSwaps:
			openConfirm(self.session, lambda yes: yes and self.doUninstall(False), title,
				_("Simple Swap Manager will be removed from this receiver."), _("Uninstall"), default="no")
			return
		names = []
		for s in self.uninstallSwaps:
			if s["type"] == "zram":
				names.append(u"\u2022  " + _("Compressed RAM (zram)"))
			else:
				names.append(u"\u2022  %s (%s)" % (s["path"], swaputil.human_kb(s["size_kb"])))
		items = [
			("keep", _("Keep swap space"), _("Stays active until the next restart, then it is no longer used")),
			("delete", _("Delete swap space"), _("Deactivate now and free the disk space")),
			("cancel", _("Cancel"), ""),
		]
		self.session.openWithCallback(self.uninstallChosen, SwapSelectScreen, title,
			_("What should happen to the swap space?") + "\n" + "\n".join(names), items, "keep")

	def uninstallChosen(self, key):
		if key == "keep":
			self.doUninstall(False)
		elif key == "delete":
			# all swap spaces are switched off one after another: the RAM must hold everything
			used = sum(s["used_kb"] for s in self.uninstallSwaps if s["active"])
			if not swaputil.can_swapoff({"active": True, "used_kb": used}):
				openMessage(self.session, _("Not enough free memory"),
					_("%s are currently stored in this swap space, but there is not enough free RAM to take it back. Close some plugins or restart the GUI first.") % swaputil.human_kb(used))
				return
			self.doUninstall(True)

	def doUninstall(self, deleteSwap):
		cfg = config.plugins.simpleswapmanager
		steps = []
		if deleteSwap:
			for s in self.uninstallSwaps:
				q = swaputil.shell_quote(s["path"])
				if s["type"] == "zram":
					steps.append({"label": _("Moving data back to RAM..."), "cmd": swaputil.zram_stop_cmd(os.path.basename(s["path"]))})
					continue
				if s["active"]:
					steps.append({"label": _("Moving data back to RAM..."), "cmd": "swapoff %s" % q})
				steps.append({"label": _("Deleting swap file..."), "cmd": "rm -f %s" % q})
			# a clean removal: back to the defaults, enigma2 then drops the entries from its settings
			for item in (cfg.bootfile, cfg.swappiness, cfg.zram_size, cfg.zram_autostart, cfg.zram_algo, cfg.menu,
					cfg.update_check, cfg.update_asked, cfg.update_last, cfg.update_latest,
					cfg.memguard, cfg.memguard_limit, cfg.memlog, cfg.memclean, cfg.memguard_last):
				item.value = item.default
				item.save()
			configfile.save()
		try:
			cmd = swaputil.uninstall_cmd(os.path.dirname(os.path.abspath(__file__)))
		except ValueError as e:
			openMessage(self.session, _("Error"), str(e))
			return
		steps.append({"label": _("Removing plugin..."), "cmd": cmd})

		def finished(result):
			ok, msg = result if result else (False, "")
			if ok:
				self.close("uninstalled")
		self.session.openWithCallback(finished, SwapTaskScreen, _("Uninstall Simple Swap Manager"), steps,
			False, _("Simple Swap Manager has been removed."))

	def change(self, direction):
		o = self.options[self["list"].index()]
		if o.get("action"):
			if direction == 1:
				o["action"]()
			return
		if o["config"] is None:
			return
		keys = [k for k, v in o["choices"]]
		try:
			i = keys.index(o["value"])
		except ValueError:
			i = 0
		o["value"] = keys[(i + direction) % len(keys)]
		self.build()

	def save(self):
		for o in self.options:
			if o["config"] is None:
				continue
			o["config"].value = o["value"]
			o["config"].save()
		cfg = config.plugins.simpleswapmanager
		if not cfg.update_asked.value and cfg.update_check.value:
			cfg.update_asked.value = True  # switched on in the settings: no need to ask any more
			cfg.update_asked.save()
		if cfg.swappiness.value != "system":
			swaputil.set_swappiness(cfg.swappiness.value)
		configfile.save()
		self.close(True)


# ---------------------------------------------------------------- main screen

class SwapManagerScreen(Screen):
	skin = scaleSkin(frameSkin("SimpleSwapManager", 1300, 960) + """
		<widget name="title" position="40,26" size="900,60" font="Regular;44" foregroundColor="$text$" backgroundColor="$bg$" transparent="1" noWrap="1" />
		<widget name="version" position="940,40" size="320,40" font="Regular;24" halign="right" foregroundColor="$muted$" backgroundColor="$bg$" transparent="1" />
		<widget name="update" position="440,40" size="720,40" font="Regular;24" halign="right" foregroundColor="$accent$" backgroundColor="$bg$" transparent="1" />

		<eLabel position="40,110" size="1220,390" backgroundColor="$card$" zPosition="0" />
		<widget name="ram_label" position="70,130" size="155,50" font="Regular;30" foregroundColor="$text$" backgroundColor="$card$" transparent="1" valign="center" zPosition="1" />
		""" + barSkin("ram", 240, 145, 620, 20, "accent") + """
		<widget name="ram_value" position="880,130" size="350,50" font="Regular;26" halign="right" foregroundColor="$text$" backgroundColor="$card$" transparent="1" valign="center" zPosition="1" />
		<widget name="swap_label" position="70,190" size="155,50" font="Regular;30" foregroundColor="$text$" backgroundColor="$card$" transparent="1" valign="center" zPosition="1" />
		""" + barSkin("swap", 240, 205, 620, 20, "purple") + """
		<widget name="swap_value" position="880,190" size="350,50" font="Regular;26" halign="right" foregroundColor="$text$" backgroundColor="$card$" transparent="1" valign="center" zPosition="1" />
		<widget name="total_label" position="70,250" size="155,50" font="Regular;30" foregroundColor="$text$" backgroundColor="$card$" transparent="1" valign="center" zPosition="1" />
		""" + stackBarSkin("total", 240, 265, 620, 20, "accent", "purple") + """
		<widget name="total_value" position="880,250" size="350,50" font="Regular;26" halign="right" foregroundColor="$text$" backgroundColor="$card$" transparent="1" valign="center" zPosition="1" />
		<widget name="e2_label" position="70,310" size="155,50" font="Regular;30" foregroundColor="$text$" backgroundColor="$card$" transparent="1" valign="center" zPosition="1" />
		""" + barSkin("e2", 240, 325, 620, 20, "green") + """
		<widget name="e2_mark" position="240,317" size="4,36" backgroundColor="$text$" zPosition="3" />
		<widget name="e2_value" position="880,310" size="350,50" font="Regular;26" halign="right" foregroundColor="$text$" backgroundColor="$card$" transparent="1" valign="center" zPosition="1" />
		<widget name="cpu_label" position="70,370" size="155,50" font="Regular;30" foregroundColor="$text$" backgroundColor="$card$" transparent="1" valign="center" zPosition="1" />
		""" + barSkin("cpu", 240, 385, 620, 20, "green") + """
		<widget name="cpu_value" position="880,370" size="350,50" font="Regular;26" halign="right" foregroundColor="$text$" backgroundColor="$card$" transparent="1" valign="center" zPosition="1" />
		<widget name="info" position="70,436" size="1160,44" font="Regular;24" foregroundColor="$muted$" backgroundColor="$card$" transparent="1" valign="center" zPosition="1" />

		<widget name="section" position="40,525" size="320,44" font="Regular;28" foregroundColor="$accent$" backgroundColor="$bg$" transparent="1" valign="center" />
		<widget name="swapio" position="360,525" size="900,44" font="Regular;24" halign="right" foregroundColor="$muted$" backgroundColor="$bg$" transparent="1" valign="center" />
		<widget name="status" position="360,525" size="900,44" font="Regular;24" halign="right" foregroundColor="$green$" backgroundColor="$bg$" transparent="1" valign="center" zPosition="1" />
		""" + listSkin("list", 40, 580, 1220, 260) + """
		<widget name="empty" position="40,590" size="1220,240" font="Regular;30" halign="center" valign="center" foregroundColor="$muted$" backgroundColor="$bg$" transparent="1" zPosition="3" />

		""" + lineSkin(40, 858, 1220) + footerSkin(870, 1220) + hintSkin(40, 920, 1220, 34, 22) + "</screen>")

	def __init__(self, session, version="1.0"):
		Screen.__init__(self, session)
		self.skinName = "SimpleSwapManager"
		self.cfg = config.plugins.simpleswapmanager
		self.swaps = []
		self.swapFiles = None  # inactive swap files on the drives, searched on open and after actions
		self["title"] = Label(_("Simple Swap Manager"))
		self.version = version
		self.closed = False
		self["version"] = Label("v%s" % version)
		self["update"] = Label("")
		self["ram_label"] = Label(_("RAM"))
		self["swap_label"] = Label(_("Swap"))
		self["ram_value"] = Label("")
		self["swap_value"] = Label("")
		self["total_label"] = Label(_("Total"))
		self["total_value"] = Label("")
		self["e2_label"] = Label(_("Enigma2"))
		self["e2_value"] = Label("")
		self["e2_mark"] = Label("")
		self.e2Bar = Bar(self, "e2")
		self.e2Color = None
		self.e2Growth = None
		self["cpu_label"] = Label(_("CPU"))
		self["cpu_value"] = Label(u"\u2013")
		self["info"] = Label("")
		self["section"] = Label(_("Swap spaces"))
		self["status"] = Label("")
		self["swapio"] = Label("")
		self["empty"] = Label(_("No swap space found.\nPress YELLOW to create a swap file."))
		self["hint"] = Label(_("OK  Options     MENU  Settings     INFO  System info     EXIT  Close"))
		KeyLabel(self, "red")
		KeyLabel(self, "green")
		KeyLabel(self, "yellow", _("Create"))
		KeyLabel(self, "blue", _("Settings"))
		self["list"] = ModernList(itemHeight=106)
		self.ramBar = Bar(self, "ram")
		self.swapBar = Bar(self, "swap")
		self.totalBar = StackBar(self, "total")
		self.cpuBar = Bar(self, "cpu")
		self.cpuColor = None
		self.cpuPrev = swaputil.read_cpu_times()
		self.ioPrev = swaputil.read_swap_io()
		self.ioTime = time.time()
		self.cpuFreq = swaputil.cpu_freq_mhz()

		self["infoActions"] = ActionMap(["InfoActions"], {"info": self.openInfo}, -1)
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions", "MenuActions"], {
			"ok": self.options,
			"cancel": self.close,
			"red": self.deleteSwap,
			"green": self.toggleSwap,
			"yellow": self.createSwap,
			"blue": self.openSettings,
			"menu": self.openSettings,
			"up": self.up,
			"down": self.down,
			"left": self.pageUp,
			"right": self.pageDown,
		}, -1)

		self.refreshTimer = eTimer()
		self.statusTimer = eTimer()
		self.askTimer = eTimer()
		try:
			self.refreshTimer.callback.append(self.tick)
			self.statusTimer.callback.append(self.clearStatus)
			self.askTimer.callback.append(self.askUpdateCheck)
		except AttributeError:
			self._c1 = self.refreshTimer.timeout.connect(self.tick)
			self._c2 = self.statusTimer.timeout.connect(self.clearStatus)
			self._c3 = self.askTimer.timeout.connect(self.askUpdateCheck)
		self.onLayoutFinish.append(self.firstShow)
		self.onClose.append(self.stopTimers)

	# -- helpers ------------------------------------------------------

	def firstShow(self):
		self.setTitle(_("Simple Swap Manager"))
		self.cpuBar.set(0)  # the skin draws the fill full width until the first sample
		self.refresh()
		self.refreshTimer.start(3000, False)
		recent = swaputil.oom_this_boot(swaputil.update_oom_history())
		if recent:
			self.setStatus(_("Out of memory %d times since start - INFO for details") % len(recent), error=True)
		self.checkUpdate()

	def askUpdateCheck(self):
		"""Ask once whether the plugin may look for updates; nothing is sent before a yes."""
		self.askTimer.stop()
		if self.closed or self.cfg.update_asked.value:
			return
		items = [
			("yes", _("Yes, check for updates"), _("At most once a day, when the plugin is opened")),
			("no", _("No"), _("Can be switched on later in the settings")),
		]
		self.session.openWithCallback(self.updateCheckAnswered, SwapSelectScreen, _("Check for updates?"),
			_("Simple Swap Manager can ask GitHub whether a new version is available. Only the IP address of this receiver is transmitted; nothing is installed automatically.\nThis can be changed at any time in the settings."),
			items, "yes")

	def updateCheckAnswered(self, key):
		if key not in ("yes", "no"):
			return  # EXIT: no decision yet, ask again next time
		self.cfg.update_check.value = key == "yes"
		self.cfg.update_check.save()
		self.cfg.update_asked.value = True
		self.cfg.update_asked.save()
		configfile.save()
		self.checkUpdate()

	def checkUpdate(self):
		"""Show a hint when GitHub has a newer release (at most one request a day)."""
		if not self.cfg.update_asked.value:
			self.askTimer.start(200, True)  # open the question once this screen is shown
			return
		if not self.cfg.update_check.value:
			return
		self.showUpdate(self.cfg.update_latest.value)
		try:
			last = float(self.cfg.update_last.value or 0)
		except ValueError:
			last = 0
		if not swaputil.update_check_due(last):
			return
		try:
			from twisted.internet import threads
		except ImportError:
			return
		# remember the attempt right away: no new request on every open while GitHub is unreachable
		self.cfg.update_last.value = "%d" % time.time()
		self.cfg.update_last.save()
		configfile.save()
		threads.deferToThread(swaputil.fetch_latest_version, self.version).addCallback(self.updateChecked)

	def updateChecked(self, latest):
		if not latest:
			return
		if latest != self.cfg.update_latest.value:
			self.cfg.update_latest.value = latest
			self.cfg.update_latest.save()
			configfile.save()
		if not self.closed:  # the screen may have been closed meanwhile
			self.showUpdate(latest)

	def showUpdate(self, latest):
		self["update"].setText(_("Update available: v%s") % latest if swaputil.is_newer(latest, self.version) else "")

	def stopTimers(self):
		self.closed = True
		self.askTimer.stop()
		self.refreshTimer.stop()
		self.statusTimer.stop()

	def setStatus(self, text, error=False):
		self["status"].setText(text)
		self["swapio"].hide()
		inst = self["status"].instance
		if inst:
			from enigma import gRGB
			inst.setForegroundColor(gRGB(C_RED if error else C_GREEN))
		self.statusTimer.start(6000, True)

	def clearStatus(self):
		self["status"].setText("")
		self["swapio"].show()

	def current(self):
		cur = self["list"].getCurrent()
		if not cur:
			return None
		for s in self.swaps:
			if s["path"] == cur[0]:
				return s
		return None

	def up(self):
		self["list"].moveUp()
		self.updateKeys()

	def down(self):
		self["list"].moveDown()
		self.updateKeys()

	def pageUp(self):
		self["list"].pageUpList()
		self.updateKeys()

	def pageDown(self):
		self["list"].pageDownList()
		self.updateKeys()

	# -- display ------------------------------------------------------

	def tick(self):
		"""Every 3 s: values from /proc only, the drives are not touched (a sleeping disk stays asleep)."""
		self.refresh(scan=False)

	def refresh(self, scan=True):
		mi = swaputil.read_meminfo()
		total = mi.get("MemTotal", 0)
		avail = mi.get("MemAvailable", 0)
		used = max(0, total - avail)
		self.ramBar.set(float(used) / total if total else 0)
		self["ram_value"].setText(_("%s of %s used") % (swaputil.human_kb(used), swaputil.human_kb(total)))

		bootfile = self.cfg.bootfile.value
		zsize = self.cfg.zram_size.value if swaputil.zram_supported() else 0
		extra = (bootfile,) if bootfile else ()
		if scan or self.swapFiles is None:
			self.swapFiles = swaputil.find_swap_files(extra)
			self.e2Growth = swaputil.growth_per_day(swaputil.read_memlog()[0], os.getpid(), time.time())
		self.swaps = swaputil.list_swaps(extra, zsize, files=self.swapFiles)
		stotal = sum(s["size_kb"] for s in self.swaps if s["active"])
		sused = sum(s["used_kb"] for s in self.swaps if s["active"])
		self.swapBar.set(float(sused) / stotal if stotal else 0)
		if stotal:
			self["swap_value"].setText(_("%s of %s used") % (swaputil.human_kb(sused), swaputil.human_kb(stotal)))
		else:
			self["swap_value"].setText(_("not active"))

		# RAM + swap = memory the programs can really use
		vtotal = total + stotal
		self.totalBar.set(float(used) / vtotal if vtotal else 0, float(sused) / vtotal if vtotal else 0)
		self["total_value"].setText(_("%s of %s used") % (swaputil.human_kb(used + sused), swaputil.human_kb(vtotal)))
		self.updateEnigma2(vtotal)

		sw = swaputil.get_swappiness()
		parts = [_("Swappiness: %d") % sw]
		if bootfile:
			parts.append(_("Startup: %s") % bootfile)
		else:
			parts.append(_("Startup: off"))
		if zsize and self.cfg.zram_autostart.value:
			parts.append(_("zram: %s") % swaputil.human_kb(self.cfg.zram_size.value * 1024))
		self.updateCpu()
		self["info"].setText(u"   ·   ".join(parts))
		self.buildList()

	def updateEnigma2(self, vtotal):
		"""enigma2 itself (RAM + swapped out) on the scale of the total bar, with a mark at the limit."""
		rss, swap = swaputil.process_memory()
		e2 = rss + swap
		limit = vtotal * int(self.cfg.memguard_limit.value) // 100
		self.e2Bar.set(float(e2) / vtotal if vtotal else 0)
		self.setFillColor("e2", levelColor(e2, limit), "e2Color")
		if self.e2Growth is not None and self.e2Growth >= 1024:
			text = u"%s  ·  %s" % (swaputil.human_kb(e2), _("+%s per day") % swaputil.human_kb(self.e2Growth))
		else:
			text = u"%s  ·  %s" % (swaputil.human_kb(e2), _("limit %s") % swaputil.human_kb(limit))
		self["e2_value"].setText(text)
		track = self["e2_track"].instance
		mark = self["e2_mark"].instance
		if track and mark and vtotal:
			from enigma import ePoint
			pos = track.position()
			x = pos.x() + int(track.size().width() * limit / float(vtotal)) - mark.size().width() // 2
			mark.move(ePoint(x, mark.position().y()))
			if self.cfg.memguard.value == "off":
				mark.hide()
			else:
				mark.show()

	def setFillColor(self, name, color, attr):
		fill = self[name + "_fill"].instance
		if fill and color != getattr(self, attr):
			from enigma import gRGB
			try:
				fill.setBackgroundColor(gRGB(color))
				fill.invalidate()
			except Exception as e:
				print("[SimpleSwapManager] bar color: %s" % e)
			setattr(self, attr, color)

	def updateCpu(self):
		"""CPU load, clock, temperature and swap activity since the last sample."""
		cur = swaputil.read_cpu_times()
		now = time.time()
		if not cur or not self.cpuPrev or cur[1] - self.cpuPrev[1] < 50:
			return  # too short since the last sample (e.g. refresh after a key press)
		usage = swaputil.cpu_usage(self.cpuPrev, cur)
		self.cpuPrev = cur
		if usage is not None:
			self.cpuBar.set(usage)
			self.setFillColor("cpu", C_GREEN if usage < 0.7 else (C_YELLOW if usage < 0.9 else C_RED), "cpuColor")
			parts = [u"%d %%" % int(round(usage * 100))]
			freq = swaputil.cpu_freq_mhz() or self.cpuFreq
			if freq >= 1000:
				parts.append(u"%.1f GHz" % (freq / 1000.0))
			elif freq:
				parts.append(u"%d MHz" % freq)
			temp = swaputil.cpu_temperature()
			if temp is not None:
				parts.append(u"%d \u00b0C" % temp)
			self["cpu_value"].setText(u"  ·  ".join(parts))
		io = swaputil.read_swap_io()
		dt = now - self.ioTime
		if io and self.ioPrev and dt > 0:
			kb = swaputil.page_size() / 1024.0 / dt
			text = _("Swap in: %s/s, out: %s/s") % (
				swaputil.human_rate_kb((io[0] - self.ioPrev[0]) * kb),
				swaputil.human_rate_kb((io[1] - self.ioPrev[1]) * kb))
			if any(s["active"] for s in self.swaps):
				# total swapped out since boot = what the swap space really had to write (wear)
				text += u"   ·   " + _("Written since boot: %s") % swaputil.human_bytes(io[1] * swaputil.page_size())
			self["swapio"].setText(text)
		self.ioPrev = io
		self.ioTime = now

	def buildList(self):
		idx = self["list"].index()
		bootfile = self.cfg.bootfile.value
		rows = []
		for s in self.swaps:
			if s["type"] == "zram":
				rows.append(self.zramRow(s))
				continue
			if s["type"] == "partition":
				kind = _("Swap partition")
			else:
				m = swaputil.mount_of(s["path"])
				kind = _("Swap file")
				if m:
					kind = u"%s  ·  %s" % (kind, kindName(swaputil.device_kind(m["device"], m["mount"])))
			detail = u"%s  ·  %s" % (swaputil.human_kb(s["size_kb"]), kind)
			if s["active"]:
				detail += u"  ·  " + _("%s used") % swaputil.human_kb(s["used_kb"])
			row = [s["path"],
				_text(24, 8, 740, 48, 0, s["path"]),
				_text(24, 56, 740, 40, 3, detail, color=C_MUTED),
				_pill(990, 33, 200, _("ACTIVE") if s["active"] else _("INACTIVE"), C_GREEN if s["active"] else C_TRACK),
			]
			if s["path"] == bootfile:
				row.append(_pill(774, 33, 200, _("STARTUP"), C_BLUE))
			rows.append(row)
		self["list"].setList(rows)
		if rows:
			self["list"].moveToIndex(min(idx, len(rows) - 1))
			self["list"].show()
			self["empty"].hide()
		else:
			self["list"].hide()
			self["empty"].setText(self.emptyText())
			self["empty"].show()
		self.updateKeys()

	def emptyText(self):
		"""Hint when there is no swap yet - mention it if no external drive is mounted."""
		if any(l["kind"] != "flash" for l in swaputil.find_locations()):
			return _("No swap space found.\nPress YELLOW to create a swap file.")
		if swaputil.zram_supported():
			return _("No swap space found.\nNo external drive with a Linux file system (ext4, ...) is mounted - press YELLOW for compressed RAM (zram).")
		return _("No swap space found.\nNo external drive with a Linux file system (ext4, ...) is mounted. Connect a USB drive or hard disk and mount it in the image's drive settings.")

	def zramRow(self, s):
		parts = [swaputil.human_kb(s["size_kb"])]
		st = swaputil.zram_stats() if s["active"] else None
		if st:
			if st["algo"]:
				parts.append(st["algo"])
			parts.append(_("%s used") % swaputil.human_kb(s["used_kb"]))
			if st["mem_kb"]:
				parts.append(_("%s RAM") % swaputil.human_kb(st["mem_kb"]))
			ratio = swaputil.zram_ratio(st)
			if ratio:
				parts.append(_("ratio %.1f:1") % ratio)
		else:
			parts.append(_("compressed swap in RAM"))
		row = [s["path"],
			_text(24, 8, 740, 48, 0, _("Compressed RAM (zram)")),
			_text(24, 56, 740, 40, 3, u"  \u00B7  ".join(parts), color=C_MUTED),
			_pill(990, 33, 200, _("ACTIVE") if s["active"] else _("INACTIVE"), C_GREEN if s["active"] else C_TRACK),
		]
		if self.zramIsOurs(s) and self.cfg.zram_autostart.value:
			row.append(_pill(774, 33, 200, _("STARTUP"), C_BLUE))
		return row

	def zramIsOurs(self, s):
		return s["type"] == "zram" and s["path"] == swaputil.zram_path() and self.cfg.zram_size.value > 0

	def updateKeys(self):
		s = self.current()
		if s is None:
			self["key_red"].setText("")
			self["key_green"].setText("")
			return
		self["key_green"].setText(_("Deactivate") if s["active"] else _("Activate"))
		if s["type"] == "file":
			self["key_red"].setText(_("Delete"))
		elif s["type"] == "zram":
			self["key_red"].setText(_("Remove"))
		else:
			self["key_red"].setText("")

	# -- actions ------------------------------------------------------

	def runTask(self, title, steps, doneText, autoClose=True):
		def finished(result):
			ok, msg = result if result else (False, "")
			self.refresh()
			if ok:
				self.setStatus(doneText)
			elif msg:
				self.setStatus(msg, error=True)
		self.session.openWithCallback(finished, SwapTaskScreen, title, steps, autoClose)

	def options(self):
		s = self.current()
		if s is None:
			self.createSwap()
			return
		items = []
		if s["active"]:
			items.append(("toggle", _("Deactivate"), _("Stop using this swap space now")))
		else:
			items.append(("toggle", _("Activate"), _("Start using this swap space now")))
		if s["type"] == "zram":
			if self.zramIsOurs(s) and self.cfg.zram_autostart.value:
				items.append(("boot", _("Don't activate at startup"), _("Remove automatic activation")))
			else:
				items.append(("boot", _("Activate at startup"), _("Set up the compressed RAM swap every time the receiver starts")))
			items.append(("delete", _("Remove"), _("Deactivate zram and give the memory back")))
			items.append(("zram", _("Change size"), _("Set up zram again with a different size")))
		if s["type"] == "file":
			if self.cfg.bootfile.value == s["path"]:
				items.append(("boot", _("Don't activate at startup"), _("Remove automatic activation")))
			else:
				items.append(("boot", _("Activate at startup"), _("Use this swap file every time the receiver starts")))
			items.append(("resize", _("Change size"), _("Create the swap file again with a different size")))
			items.append(("delete", _("Delete"), _("Remove the swap file and free the disk space")))
		items.append(("create", _("Create new swap file"), ""))
		items.append(("memory", _("Memory of enigma2"), _("Growth, history, restart the GUI")))
		items.append(("info", _("System information"), _("What this receiver supports")))
		title = _("Compressed RAM (zram)") if s["type"] == "zram" else s["path"]
		self.session.openWithCallback(self.optionChosen, SwapSelectScreen, title,
			self.describe(s), items)

	def describe(self, s):
		lines = [_("Size: %s") % swaputil.human_kb(s["size_kb"])]
		if s["type"] == "zram":
			st = swaputil.zram_stats() if s["active"] else None
			if st:
				lines.append(_("Stored: %s, compressed to %s (%s RAM in use)") % (
					swaputil.human_kb(st["orig_kb"]), swaputil.human_kb(st["compr_kb"]), swaputil.human_kb(st["mem_kb"])))
				if st["algo"]:
					lines.append(_("Algorithm: %s, priority %d") % (st["algo"], s["prio"]))
			else:
				lines.append(_("Status: inactive"))
			return "\n".join(lines)
		if s["active"]:
			lines.append(_("Used: %s, priority %d") % (swaputil.human_kb(s["used_kb"]), s["prio"]))
		else:
			lines.append(_("Status: inactive"))
		return "\n".join(lines)

	def optionChosen(self, key):
		if key == "toggle":
			self.toggleSwap()
		elif key == "boot":
			self.toggleBoot()
		elif key == "delete":
			self.deleteSwap()
		elif key == "create":
			self.createSwap()
		elif key == "zram":
			self.chooseZramSize()
		elif key == "resize":
			self.resizeSwap()
		elif key == "info":
			self.openInfo()
		elif key == "memory":
			self.session.open(MemoryScreen)

	def toggleBoot(self):
		s = self.current()
		if s is not None and s["type"] == "zram":
			if self.zramIsOurs(s) and self.cfg.zram_autostart.value:
				self.cfg.zram_autostart.value = False
				msg = _("Startup activation disabled")
			else:
				if not self.cfg.zram_size.value:
					self.cfg.zram_size.value = max(64, s["size_kb"] // 1024)
					self.cfg.zram_size.save()
				self.cfg.zram_autostart.value = True
				msg = _("Activated at every startup")
			self.cfg.zram_autostart.save()
			configfile.save()
			self.refresh()
			self.setStatus(msg)
			return
		if s is None or s["type"] != "file":
			return
		if self.cfg.bootfile.value == s["path"]:
			self.cfg.bootfile.value = ""
			msg = _("Startup activation disabled")
		else:
			self.cfg.bootfile.value = s["path"]
			msg = _("Activated at every startup")
		self.cfg.bootfile.save()
		configfile.save()
		self.refresh()
		self.setStatus(msg)

	def toggleSwap(self):
		s = self.current()
		if s is None:
			return
		q = swaputil.shell_quote(s["path"])
		if s["type"] == "zram" and not s["active"]:
			size = s["size_kb"] // 1024
			self.runTask(_("Activate swap"), [{"label": _("Setting up compressed RAM swap..."),
				"cmd": swaputil.zram_setup_cmd(size, self.zramAlgo())}], _("Swap activated"))
			return
		if s["active"]:
			if not swaputil.can_swapoff(s):
				openMessage(self.session, _("Not enough free memory"),
					_("%s are currently stored in this swap space, but there is not enough free RAM to take it back. Close some plugins or restart the GUI first.") % swaputil.human_kb(s["used_kb"]))
				return
			cmd = swaputil.zram_stop_cmd(os.path.basename(s["path"])) if s["type"] == "zram" else "swapoff %s" % q
			self.runTask(_("Deactivate swap"), [{"label": _("Moving data back to RAM..."), "cmd": cmd}], _("Swap deactivated"))
		else:
			if s["type"] == "file" and not swaputil.is_swap_file(s["path"]):
				openMessage(self.session, _("Error"), _("The file is not a valid swap file."))
				return
			self.runTask(_("Activate swap"), [{"label": _("Activating swap..."), "cmd": "chmod 600 %s 2>/dev/null; swapon %s" % (q, q)}], _("Swap activated"))

	def deleteSwap(self):
		s = self.current()
		if s is not None and s["type"] == "zram":
			self.removeZram(s)
			return
		if s is None or s["type"] != "file":
			return
		if s["active"] and not swaputil.can_swapoff(s):
			openMessage(self.session, _("Not enough free memory"),
				_("%s are currently stored in this swap space, but there is not enough free RAM to take it back. Close some plugins or restart the GUI first.") % swaputil.human_kb(s["used_kb"]))
			return

		def confirmed(yes):
			if not yes:
				return
			q = swaputil.shell_quote(s["path"])
			steps = []
			if s["active"]:
				steps.append({"label": _("Moving data back to RAM..."), "cmd": "swapoff %s" % q})
			steps.append({"label": _("Deleting swap file..."), "cmd": "rm -f %s" % q})
			if self.cfg.bootfile.value == s["path"]:
				self.cfg.bootfile.value = ""
				self.cfg.bootfile.save()
				configfile.save()
			self.runTask(_("Delete swap file"), steps, _("Swap file deleted"))

		openConfirm(self.session, confirmed, _("Delete swap file?"),
			_("%s (%s) will be deactivated and deleted.") % (s["path"], swaputil.human_kb(s["size_kb"])),
			_("Delete"), default="no")

	def openSettings(self):
		self.session.openWithCallback(self.settingsClosed, SwapSettingsScreen, self.version)

	def settingsClosed(self, result=None):
		if result != "uninstalled":
			self.refresh()
			if self.cfg.update_check.value:
				self.checkUpdate()
			else:
				self["update"].setText("")
			return
		self.stopTimers()

		def restart(yes):
			if yes:
				from Screens.Standby import TryQuitMainloop
				# warns about running recordings; if the restart is declined we just close
				self.session.openWithCallback(lambda *args: self.close(), TryQuitMainloop, 3)
			else:
				self.close()
		openConfirm(self.session, restart, _("Restart GUI?"),
			_("The plugin is unloaded completely after restarting the GUI. Restart now?"),
			_("Restart now"), _("Later"))

	def openInfo(self):
		self.session.open(SwapInfoScreen)

	# -- create wizard ------------------------------------------------

	def createSwap(self):
		self.locations = swaputil.find_locations()
		zram = swaputil.zram_supported()
		if not self.locations and not zram:
			openMessage(self.session, _("No suitable storage"),
				_("No storage device with a Linux file system (ext2/3/4, xfs, ...) was found.\nSwap files cannot be created on FAT, exFAT, NTFS or network drives."))
			return
		bootfile = self.cfg.bootfile.value
		existing = dict((s["path"], s) for s in swaputil.list_swaps((bootfile,) if bootfile else ()) if s["type"] == "file")
		items = []
		if zram:
			items.append(("zram", _("Compressed RAM (zram)"), _("No drive needed  \u00B7  fastest  \u00B7  uses a little CPU"), _("FASTEST"), C_PURPLE))
		else:
			items.append(("zram_unsupported", _("Compressed RAM (zram)"), _("Not available on this receiver - press OK for details"), _("NOT SUPPORTED"), C_TRACK))
		for i, l in enumerate(self.locations):
			detail = u"%s  ·  %s  ·  %s" % (kindName(l["kind"]), l["fstype"], _("%s free") % swaputil.human_bytes(l["free"]))
			badge, color = None, C_ACCENT
			if l["kind"] == "flash":  # soldered in: if it wears out, the receiver itself is affected
				badge, color = _("NOT RECOMMENDED"), C_ORANGE
			elif l["kind"] == "sd":  # wears out too, but can be replaced
				badge, color = _("NOT IDEAL"), C_YELLOW
			elif i == 0:
				badge, color = _("RECOMMENDED"), C_GREEN
			if swaputil.max_size_mb(l["free"]) < swaputil.MIN_SIZE_MB:
				badge, color = _("FULL"), C_RED
			l["existing"] = existing.get(l["path"])
			if l["existing"]:  # one swap file per drive: choosing it again means changing its size
				detail = u"%s  ·  %s  ·  %s" % (kindName(l["kind"]), l["fstype"], _("swap file %s") % swaputil.human_kb(l["existing"]["size_kb"]))
				badge, color = _("EXISTS"), C_BLUE
			items.append((i, l["mount"], detail, badge, color))
		msg = _("Where should the swap file be stored?\nA hard disk or USB drive is best; internal flash wears out faster.")
		if zram:
			msg = _("Where should the swap space be created?\nzram compresses memory inside the RAM; it can be combined with a swap file on a drive.")
		if any(l.get("existing") for l in self.locations):
			msg += "\n" + _("A drive marked %s already has a swap file; choosing it changes the size.") % _("EXISTS")
		self.session.openWithCallback(self.locationChosen, SwapSelectScreen, _("Create swap file  1/2"), msg, items)

	def locationChosen(self, idx):
		if idx is None:
			return
		if idx == "zram":
			self.chooseZramSize()
			return
		if idx == "zram_unsupported":
			reason = swaputil.zram_status()[1]
			openMessage(self.session, _("zram not supported"),
				zramReasonText(reason, swaputil.system_info()["kernel"]),
				callback=self.createSwap)
			return
		loc = self.locations[idx]
		if loc.get("existing"):
			self.resizeSwap(loc["existing"])
			return
		if swaputil.max_size_mb(loc["free"]) < swaputil.MIN_SIZE_MB:
			openMessage(self.session, _("Not enough space"), _("There is not enough free space on %s.") % loc["mount"])
			return
		if loc["kind"] == "flash":
			def ok(yes):
				if yes:
					self.chooseSize(loc)
			openConfirm(self.session, ok, _("Use internal flash?"),
				_("Swapping to the internal flash memory causes many write cycles and may shorten its life. A USB drive or hard disk is recommended.")
				+ "\n" + _("The internal flash is soldered in and cannot be replaced like an SD card or USB drive - if it wears out, the receiver itself is affected."),
				_("Use internal flash anyway"), default="no")
			return
		if loc["kind"] == "sd":
			def okSd(yes):
				if yes:
					self.chooseSize(loc)
			openConfirm(self.session, okSd, _("Use SD card?"),
				_("Swapping writes to the card again and again, so SD cards wear out faster. A USB drive or hard disk is recommended.\nIf you use the card: a low swappiness (10-20) keeps the writes to a minimum."),
				_("Use SD card anyway"), default="no")
			return
		self.chooseSize(loc)

	def resizeSwap(self, s=None):
		"""Recreate a swap file with another size; startup and active state stay as they are."""
		if s is None:
			s = self.current()
		if s is None or s["type"] != "file":
			return
		if s["active"] and not swaputil.can_swapoff(s):
			openMessage(self.session, _("Not enough free memory"),
				_("%s are currently stored in this swap space, but there is not enough free RAM to take it back. Close some plugins or restart the GUI first.") % swaputil.human_kb(s["used_kb"]))
			return
		m = swaputil.mount_of(s["path"])
		if m is None:
			return
		free = swaputil.disk_space(m["mount"])[0] + s["size_kb"] * 1024  # the old file is removed first
		loc = {"mount": m["mount"], "device": m["device"], "fstype": m["fstype"], "path": s["path"],
			"kind": swaputil.device_kind(m["device"], m["mount"]), "free": free, "resize": s}
		self.chooseSize(loc)

	def chooseSize(self, loc):
		self.loc = loc
		mem = swaputil.read_meminfo().get("MemTotal", 0)
		items = []
		rec = None
		for size, isRec in swaputil.size_choices(mem, loc["free"]):
			items.append((size, swaputil.human_kb(size * 1024), "", _("RECOMMENDED") if isRec else None, C_GREEN))
			if isRec:
				rec = size
		items.append(("custom", _("Custom size..."), _("Enter a size between %d and %d MB") % (swaputil.MIN_SIZE_MB, swaputil.max_size_mb(loc["free"]))))
		if loc.get("resize"):
			title = _("Change size")
			msg = _("New size for %s (currently %s):") % (loc["path"], swaputil.human_kb(loc["resize"]["size_kb"]))
			msg += "\n" + _("RAM: %s  ·  available: %s") % (swaputil.human_kb(mem), swaputil.human_bytes(loc["free"]))
		else:
			title = _("Create swap file  2/2")
			msg = _("Select the size of the swap file on %s.\nRAM: %s  ·  free space: %s") % (loc["mount"], swaputil.human_kb(mem), swaputil.human_bytes(loc["free"]))
		self.session.openWithCallback(self.sizeChosen, SwapSelectScreen, title, msg, items, rec)

	def sizeChosen(self, size):
		if size is None:
			return
		if size == "custom":
			from Screens.InputBox import InputBox
			from Components.Input import Input
			self.session.openWithCallback(self.customSize, InputBox, title=_("Swap file size in MB (%d-%d)") % (swaputil.MIN_SIZE_MB, swaputil.max_size_mb(self.loc["free"])),
				text="512", maxSize=False, type=Input.NUMBER)
			return
		self.confirmCreate(int(size))

	def customSize(self, value):
		if value is None:
			return
		try:
			size = int(str(value).strip())
		except ValueError:
			size = 0
		limit = swaputil.max_size_mb(self.loc["free"])
		if size < swaputil.MIN_SIZE_MB or size > limit:
			openMessage(self.session, _("Invalid size"), _("Please enter a size between %d and %d MB.") % (swaputil.MIN_SIZE_MB, limit))
			return
		self.confirmCreate(size)

	def confirmCreate(self, size):
		loc = self.loc
		path = loc["path"]
		existing = None
		for s in swaputil.list_swaps((path,)):
			if s["path"] == path:
				existing = s
		if existing is None and os.path.exists(path):
			openMessage(self.session, _("File exists"), _("%s already exists and is not a swap file. Please remove it first.") % path)
			return
		if existing and existing["active"] and not swaputil.can_swapoff(existing):
			openMessage(self.session, _("Not enough free memory"),
				_("The existing swap file is in use and there is not enough free RAM to replace it."))
			return
		resize = loc.get("resize")
		if resize:
			msg = _("%s will be recreated with %s instead of %s.") % (path, swaputil.human_kb(size * 1024), swaputil.human_kb(resize["size_kb"]))
		else:
			msg = _("A swap file of %s will be created at\n%s\nand activated at every startup.") % (swaputil.human_kb(size * 1024), path)
			if existing:
				msg += "\n" + _("The existing swap file (%s) will be replaced.") % swaputil.human_kb(existing["size_kb"])
		seconds = size // 15
		if seconds > 20:
			msg += "\n" + _("This takes about %d seconds.") % seconds

		def ok(yes):
			if yes:
				self.doCreate(path, size, existing, resize=bool(resize))
		if resize:
			openConfirm(self.session, ok, _("Change size"), msg, _("Change size"))
		else:
			openConfirm(self.session, ok, _("Create swap file?"), msg, _("Create swap file"))

	def doCreate(self, path, size, existing, resize=False):
		q = swaputil.shell_quote(path)

		def removePartial():
			try:
				if os.path.exists(path) and not swaputil.is_swap_file(path):
					os.remove(path)
			except OSError:
				pass

		def removeAfterCancel():
			# dd was killed: the file is incomplete in any case
			try:
				os.remove(path)
			except OSError:
				pass

		steps = []
		if existing:
			if existing["active"]:
				steps.append({"label": _("Deactivating old swap file..."), "cmd": "swapoff %s" % q})
			steps.append({"label": _("Removing old swap file..."), "cmd": "rm -f %s" % q})
		steps.append({
			"label": _("Writing swap file..."),
			# nice + O_DIRECT: does not flood the page cache and keeps the box responsive.
			# IMPORTANT: never 'exec' dd. BusyBox dd moves the output file onto fd 1, which
			# closes the stdout pipe to enigma2; enigma2 then blocks in waitpid() until dd
			# has finished and the whole GUI freezes. The surrounding shell keeps the pipe open.
			"cmd": "nice -n 19 dd if=/dev/zero of=%s bs=1M count=%d oflag=direct 2>&1; exit $?" % (q, size),
			"fallback": "nice -n 19 dd if=/dev/zero of=%s bs=1M count=%d conv=fsync 2>&1; exit $?" % (q, size),
			"progress": (path, size * 1024 * 1024),
			"cancel": True,
			"onCancel": removeAfterCancel,
			"onFail": removeAfterCancel,
		})
		steps.append({"label": _("Formatting swap file..."), "cmd": "chmod 600 %s && mkswap %s" % (q, q), "onFail": removePartial})
		if not resize or existing is None or existing["active"]:
			steps.append({"label": _("Activating swap..."), "cmd": "swapon %s" % q})
		if not resize:  # a new swap file is used at every startup; resizing keeps the setting
			self.cfg.bootfile.value = path
			self.cfg.bootfile.save()
			configfile.save()
		doneText = _("Size changed") if resize else _("Swap file created and activated")

		def finished(result):
			ok, msg = result if result else (False, "")
			if not ok:
				if self.cfg.bootfile.value == path and not swaputil.is_swap_file(path):
					self.cfg.bootfile.value = ""
					self.cfg.bootfile.save()
					configfile.save()
			self.refresh()
			if ok:
				self.setStatus(doneText)
				if not resize and getattr(self, "loc", None) and self.loc.get("kind") == "sd":
					self.offerLowSwappiness()
			elif msg:
				self.setStatus(msg, error=True)
		self.session.openWithCallback(finished, SwapTaskScreen, _("Change size") if resize else _("Create swap file"), steps, False, doneText)

	def offerLowSwappiness(self):
		"""Swap on an SD card: offer swappiness 10 (fewer writes) if it is higher."""
		current = swaputil.get_swappiness()
		if current <= 20:
			return

		def answer(yes):
			if yes:
				self.cfg.swappiness.value = "10"
				self.cfg.swappiness.save()
				configfile.save()
				swaputil.set_swappiness("10")
				self.refresh()
				self.setStatus(_("Swappiness set to %d") % 10)
		openConfirm(self.session, answer, _("Protect the SD card?"),
			_("The swappiness is %d. With 10, the receiver swaps out less often and writes less to the card.") % current,
			_("Set swappiness to 10"), _("Keep %d") % current)

	# -- zram ---------------------------------------------------------

	def zramAlgo(self):
		from .plugin import zramAlgorithm
		return zramAlgorithm()

	def zramEntry(self):
		for e in swaputil.list_swaps(zram_size_mb=self.cfg.zram_size.value):
			if e["path"] == swaputil.zram_path():
				return e
		return None

	def chooseZramSize(self):
		mem = swaputil.read_meminfo().get("MemTotal", 0)
		items = []
		rec = None
		for size, isRec in swaputil.zram_size_choices(mem):
			# with ~2.5:1 compression a full zram needs about 40% of its size in RAM
			items.append((size, swaputil.human_kb(size * 1024), _("needs at most about %s RAM when full") % swaputil.human_kb(size * 1024 * 2 // 5),
				_("RECOMMENDED") if isRec else None, C_GREEN))
			if isRec:
				rec = size
		self.session.openWithCallback(self.zramSizeChosen, SwapSelectScreen, _("Compressed RAM (zram)  2/2"),
			_("Select the size of the compressed swap (RAM: %s).\nThe memory is only used when data is actually swapped out; about half the RAM is a good value.") % swaputil.human_kb(mem),
			items, rec)

	def zramSizeChosen(self, size):
		if size is None:
			return
		size = int(size)
		existing = self.zramEntry()
		if existing and existing["active"] and not swaputil.can_swapoff(existing):
			openMessage(self.session, _("Not enough free memory"),
				_("The existing swap file is in use and there is not enough free RAM to replace it."))
			return
		algo = self.zramAlgo()
		msg = _("A compressed RAM swap of %s will be set up (algorithm: %s) and activated at every startup.") % (
			swaputil.human_kb(size * 1024), algo or _("kernel default"))
		msg += "\n" + _("It is used before swap files on drives.")
		if existing and existing["active"]:
			msg += "\n" + _("The current zram swap (%s) will be replaced.") % swaputil.human_kb(existing["size_kb"])

		def ok(yes):
			if yes:
				self.doZram(size, algo)
		openConfirm(self.session, ok, _("Set up zram?"), msg, _("Set up zram"))

	def doZram(self, size, algo):
		old = (self.cfg.zram_size.value, self.cfg.zram_autostart.value)
		self.cfg.zram_size.value = size
		self.cfg.zram_autostart.value = True
		self.cfg.zram_size.save()
		self.cfg.zram_autostart.save()
		configfile.save()
		steps = [{"label": _("Setting up compressed RAM swap..."), "cmd": swaputil.zram_setup_cmd(size, algo)}]

		def finished(result):
			ok, msg = result if result else (False, "")
			if not ok:
				self.cfg.zram_size.value, self.cfg.zram_autostart.value = old
				self.cfg.zram_size.save()
				self.cfg.zram_autostart.save()
				configfile.save()
			self.refresh()
			if ok:
				self.setStatus(_("zram activated"))
			elif msg:
				self.setStatus(msg, error=True)
		self.session.openWithCallback(finished, SwapTaskScreen, _("Compressed RAM (zram)"), steps, False, _("zram activated"))

	def removeZram(self, s):
		if s["active"] and not swaputil.can_swapoff(s):
			openMessage(self.session, _("Not enough free memory"),
				_("%s are currently stored in this swap space, but there is not enough free RAM to take it back. Close some plugins or restart the GUI first.") % swaputil.human_kb(s["used_kb"]))
			return

		def confirmed(yes):
			if not yes:
				return
			if s["path"] == swaputil.zram_path():
				self.cfg.zram_size.value = 0
				self.cfg.zram_size.save()
				configfile.save()
			if s["active"]:
				self.runTask(_("Remove zram"), [{"label": _("Moving data back to RAM..."),
					"cmd": swaputil.zram_stop_cmd(os.path.basename(s["path"]))}], _("zram removed"))
			else:
				self.refresh()
				self.setStatus(_("zram removed"))

		openConfirm(self.session, confirmed, _("Remove zram?"),
			_("The compressed RAM swap will be deactivated and will no longer be set up at startup."),
			_("Remove"), default="no")
