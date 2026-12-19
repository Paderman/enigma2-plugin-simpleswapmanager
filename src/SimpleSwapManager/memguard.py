# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Paderman
#
# Simple Swap Manager - memory watch
#
# Runs in the background inside enigma2: every five minutes it reads how much memory enigma2 uses
# (from /proc, nothing else is touched), writes a line to the log every half hour, warns when the
# limit is reached and - only in standby, without recordings or timers - restarts the GUI in time,
# before RAM and swap are full and the kernel has to end programs.
#
from __future__ import absolute_import, division

import os
import time

from enigma import eTimer
from Components.config import config, configfile

from . import _
from . import swaputil

CHECK_MS = 5 * 60 * 1000
# Set before an automatic restart; the next enigma2 start goes back to standby.
# /tmp is in RAM: it survives a GUI restart, but not switching the receiver off.
RESTART_MARKER = "/tmp/simpleswapmanager.restart"
TIMER_SOON = 20 * 60  # no automatic restart if a recording starts within this time
IPTV_TYPES = (4097, 5001, 5002, 5003, 8193, 8739)  # GStreamer, ServiceApp players, ...

guard = None


def usage():
	"""(enigma2 kB, RAM + swap kB, limit kB) right now."""
	rss, swap = swaputil.process_memory()
	total = swaputil.memory_total_kb()
	limit = total * int(config.plugins.simpleswapmanager.memguard_limit.value) // 100
	return rss + swap, total, limit


def cleanup(kind="manual"):
	"""Free what enigma2 can give back while running: Python objects that only keep each other alive
	(gc.collect) and memory that was freed inside enigma2 but is still reserved (glibc malloc_trim).
	A real leak is not fixed by this. Returns (kB before, kB after) for enigma2 (RAM + swap)."""
	import gc
	start = time.time()
	before = sum(swaputil.process_memory())
	gc.collect()
	try:
		import ctypes
		ctypes.CDLL("libc.so.6").malloc_trim(0)
	except Exception as e:  # not glibc (e.g. musl) or no ctypes: the gc part still ran
		print("[SimpleSwapManager] malloc_trim: %s" % e)
	after = sum(swaputil.process_memory())
	print("[SimpleSwapManager] memory watch: clean up (%s) %d kB -> %d kB in %.2f s" % (kind, before, after, time.time() - start))
	if config.plugins.simpleswapmanager.memlog.value:
		swaputil.append_memlog(swaputil.memlog_clean(time.time(), kind, max(0, before - after), after))
	return before, after


def restartGui(session, kind):
	"""Restart enigma2 to give its memory back. TryQuitMainloop still warns about recordings."""
	from Screens.Standby import TryQuitMainloop
	used = usage()[0]
	print("[SimpleSwapManager] memory watch: restarting the GUI (%s), enigma2 uses %d kB" % (kind, used))
	if config.plugins.simpleswapmanager.memlog.value:
		swaputil.append_memlog(swaputil.memlog_event(time.time(), kind, used))
	session.open(TryQuitMainloop, 3)


class MemoryGuard(object):

	def __init__(self, session):
		self.session = session
		self.cfg = config.plugins.simpleswapmanager
		self.counts = {}
		self.lastSample = 0
		self.lastWarn = 0
		self.standbySince = None
		self.timer = eTimer()
		self.conn = None
		try:
			self.timer.callback.append(self.tick)
		except AttributeError:
			self.conn = self.timer.timeout.connect(self.tick)
		samples = swaputil.read_memlog()[0]
		if samples:
			self.lastSample = samples[-1]["time"]
		self.timer.start(CHECK_MS, False)
		self.backToStandby()

	def backToStandby(self):
		"""After an automatic restart: the receiver was in standby, so it goes back there."""
		try:
			age = time.time() - os.path.getmtime(RESTART_MARKER)
			os.remove(RESTART_MARKER)
		except OSError:
			return
		if age < 15 * 60:
			from Screens.Standby import Standby
			import Tools.Notifications
			print("[SimpleSwapManager] memory watch: back to standby after the restart")
			Tools.Notifications.AddNotification(Standby)

	# -- what the receiver is doing -------------------------------------------

	def inStandby(self):
		import Screens.Standby
		return Screens.Standby.inStandby is not None

	def state(self):
		if self.inStandby():
			return "s"
		try:
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
		except Exception:
			ref = None
		if ref is None or not ref.valid():
			return "-"
		path = ref.getPath() or ""
		if path.startswith("/"):
			return "m"
		if ref.type in IPTV_TYPES or "%3a//" in ref.toString().lower():
			return "i"
		return "t" if ref.type == 1 else "-"

	def busy(self, now):
		"""A recording, a stream to another device or a timer soon: never restart then."""
		nav = self.session.nav
		try:
			if nav.getRecordings():
				return True
		except Exception:
			pass
		try:
			nxt = nav.RecordTimer.getNextRecordingTime()
			if nxt > 0 and nxt - now < TIMER_SOON:
				return True
		except Exception:
			pass
		try:
			from enigma import eStreamServer
			if eStreamServer.getInstance().getConnectedClients():
				return True
		except Exception:
			pass
		return False

	# -- every five minutes ---------------------------------------------------

	def tick(self):
		try:
			self.check()
		except Exception as e:
			print("[SimpleSwapManager] memory watch: %s" % e)

	def check(self):
		now = time.time()
		if now < 1500000000:  # clock not set yet
			return
		state = self.state()
		self.counts[state] = self.counts.get(state, 0) + 1
		if state == "s":
			if self.standbySince is None:
				self.standbySince = now
		else:
			self.standbySince = None
		due = now - self.lastSample >= swaputil.MEMLOG_INTERVAL - 60
		if due and self.cfg.memclean.value:  # before the sample, so the log shows what enigma2 really keeps
			cleanup("auto")
		used, total, limit = usage()
		if not used:
			return
		if due and not self.cfg.memlog.value:
			self.lastSample = now  # keeps the clean-up every 30 minutes without the log
		if self.cfg.memlog.value and due:
			common = max(self.counts, key=lambda k: self.counts[k])
			swaputil.append_memlog(swaputil.memlog_sample(now, os.getpid(), used, common))
			self.lastSample = now
			self.counts = {}
		try:
			lastRestart = float(self.cfg.memguard_last.value or 0)
		except ValueError:
			lastRestart = 0
		standbySecs = now - self.standbySince if self.standbySince is not None else None
		action = swaputil.guard_decision(self.cfg.memguard.value, used, total,
			int(self.cfg.memguard_limit.value), standbySecs,
			standbySecs is not None and self.busy(now), now, self.lastWarn, lastRestart)
		if action == "restart":
			self.cfg.memguard_last.value = "%d" % now
			self.cfg.memguard_last.save()
			configfile.save()
			try:
				with open(RESTART_MARKER, "w") as f:
					f.write("%d\n" % now)
			except (IOError, OSError):
				pass
			restartGui(self.session, "auto")
		elif action == "warn":
			self.lastWarn = now
			self.warn(used, total)

	def warn(self, used, total):
		from .pmstyle import SelectScreen
		import Tools.Notifications
		auto = self.cfg.memguard.value == "auto"
		msg = _("enigma2 uses %(used)s of %(total)s (RAM + swap) and keeps growing. A restart of the GUI gives the memory back (about 20 seconds).") % {
			"used": swaputil.human_kb(used), "total": swaputil.human_kb(total)}
		if auto:
			msg += "\n" + _("Otherwise the GUI is restarted the next time the receiver is in standby.")
		items = [
			("restart", _("Restart GUI now"), _("Recordings are not interrupted: you are asked first")),
			("later", _("Later"), _("Asks again in six hours")),
		]
		Tools.Notifications.AddNotificationWithCallback(self.warnAnswered, SelectScreen,
			_("Memory almost full"), msg, items, "restart")

	def warnAnswered(self, key):
		if key == "restart":
			restartGui(self.session, "manual")


def start(session):
	global guard
	if guard is None:
		guard = MemoryGuard(session)
