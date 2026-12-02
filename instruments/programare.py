"""Lab 9: the scheduled tasks, on the `schedule` library (pip install schedule).

`schedule` says when, with every(): every(2).minutes, every().tuesday.at("10:00"). Its own units go
from seconds to weeks; lab 9 (task 4) asks for one it doesn't have: the last day of the month, or
the one before it. That's what the two classes below add, as properties of every():

    planificator.every().ultima_zi_din_luna.at("23:30").do(task)      # every month, on its last day
    planificator.every(3).penultima_zi_din_luna.at("08:00").do(task)  # every 3 months, the day before the last

The tasks themselves are in taskuri.py; the times, in settings.py (the "Lab 9" part), so they're
changed in one place. porneste() puts them on the planner and runs it, in a background thread:
`python manage.py runserver` calls it by itself (apps.py), like the deliveries' loop (fundal.py).
`python manage.py programare` runs it on its own, and can run one task right away (--acum).
"""
import calendar
import datetime
import functools
import logging
import queue
import re
import threading
import time
import unicodedata

import schedule
from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone

jurnal = logging.getLogger(__name__)

# The Romanian day names settings.py uses, and the properties `schedule` has for them
ZILE = {
    "luni": "monday",
    "marti": "tuesday",
    "miercuri": "wednesday",
    "joi": "thursday",
    "vineri": "friday",
    "sambata": "saturday",
    "duminica": "sunday",
}

LUNI = "luni"  # the new unit: a job that runs once every `interval` months


class Job(schedule.Job):
    """schedule's Job, plus a day of the month counted from its end, or a date's day.

    zi_din_luna: -1 for the last day, -2 for the one before it (the month's own length decides
    which date that is: 31, 30, 29 or 28); 1 to 31 for that day (lab 11: lunar_de_la). unit is
    LUNI, and interval is how many months apart.
    """

    zi_din_luna = None
    ancora = None  # lab 11: the moment lunar_de_la counts the months from

    @property
    def ultima_zi_din_luna(self):
        """every(K).ultima_zi_din_luna: on the last day of the month, every K months."""
        return self._din_luna(-1)

    @property
    def penultima_zi_din_luna(self):
        """every(K).penultima_zi_din_luna: on the day before the last, every K months."""
        return self._din_luna(-2)

    def _din_luna(self, zi):
        self.unit = LUNI
        self.zi_din_luna = zi
        return self

    def lunar_de_la(self, moment):
        """Lab 11: every(K).lunar_de_la(moment): K months after `moment`, then K more, and so on,
        on its day and at its hour (a purchase on 31 January: 28 or 29 February, 31 March...).
        moment: a datetime, aware or not; it's read in the server's time zone."""
        if timezone.is_aware(moment):
            moment = timezone.localtime(moment).replace(tzinfo=None)
        self._din_luna(moment.day)
        self.at_time = moment.time().replace(microsecond=0)
        self.ancora = moment
        return self

    def at(self, time_str, tz=None):
        """For our unit, the hour of that day, like a daily job's: "HH:MM" or "HH:MM:SS"."""
        if self.unit != LUNI:
            return super().at(time_str, tz)
        if tz is not None:
            raise schedule.ScheduleValueError("A monthly job runs in the server's own time zone.")
        if not isinstance(time_str, str) or not re.match(r"^[0-2]\d:[0-5]\d(:[0-5]\d)?$", time_str):
            raise schedule.ScheduleValueError("Invalid time format for a monthly job (valid format is HH:MM(:SS)?)")
        ore, minute, *secunde = (int(x) for x in time_str.split(":"))
        self.at_time = datetime.time(ore, minute, secunde[0] if secunde else 0)
        return self

    def data_in(self, an, luna):
        """When it runs in that month: its day, at its hour (midnight without .at())."""
        ultima = calendar.monthrange(an, luna)[1]  # (weekday of the 1st, number of days)
        if self.zi_din_luna > 0:  # a date's day; a shorter month: its last day
            zi = datetime.date(an, luna, min(self.zi_din_luna, ultima))
        else:  # -1 → the last, -2 → the one before
            zi = datetime.date(an, luna, ultima + 1 + self.zi_din_luna)
        return datetime.datetime.combine(zi, self.at_time or datetime.time(0, 0))

    def _schedule_next_run(self):
        """schedule calls this after .do() and after each run, to set next_run. For our unit:
        this month's day if it's still ahead (the first time), otherwise `interval` months
        after the last run's month."""
        if self.unit != LUNI:
            return super()._schedule_next_run()
        acum = datetime.datetime.now()
        if self.last_run is None and self.ancora is not None:
            # lab 11: the first is `interval` months after the moment, and then every `interval`
            an, luna = _plus_luni(self.ancora.year, self.ancora.month, self.interval)
            pas = self.interval
        elif self.last_run is None:
            an, luna, pas = acum.year, acum.month, 1
        else:
            an, luna = _plus_luni(self.last_run.year, self.last_run.month, self.interval)
            pas = self.interval
        urmatoarea = self.data_in(an, luna)
        while urmatoarea <= acum:  # also: the server was off on that day; the next one counts
            an, luna = _plus_luni(an, luna, pas)
            urmatoarea = self.data_in(an, luna)
        self.next_run = urmatoarea

    def __repr__(self):
        if self.unit != LUNI:
            return super().__repr__()
        zi = {-1: "its last day", -2: "its second-to-last day"}.get(self.zi_din_luna, f"day {self.zi_din_luna}")
        luni = "month" if self.interval == 1 else f"{self.interval} months"
        functie = getattr(self.job_func, "func", self.job_func)  # do(f, a, b) keeps f in a functools.partial
        nume = getattr(functie, "__name__", repr(functie))
        argumente = ", ".join(map(repr, getattr(self.job_func, "args", ())))
        return f"Every {luni} on {zi} at {self.at_time or '00:00'} do {nume}({argumente}) (next run: {self.next_run:%Y-%m-%d %H:%M})"


def _plus_luni(an, luna, cate):
    """(year, month) `cate` months later: (2026, 11) + 3 → (2027, 2)."""
    index = an * 12 + (luna - 1) + cate
    return index // 12, index % 12 + 1


class Planificator(schedule.Scheduler):
    """schedule's Scheduler, whose every() makes our Job, so the new properties are there."""

    def every(self, interval=1):
        return Job(interval, self)


planificator = Planificator()


def _fara_diacritice(text):
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def saptamanal(zi, ora):
    """every().<day>.at(ora), from a Romanian day name in settings ("marti", or "marți")."""
    return getattr(planificator.every(), ZILE[_fara_diacritice(zi)]).at(ora)


def lunar(care, ora, la_luni=1):
    """every(la_luni).ultima_zi_din_luna.at(ora), or .penultima_zi_din_luna."""
    job = planificator.every(la_luni)
    job = job.ultima_zi_din_luna if _fara_diacritice(care) == "ultima" else job.penultima_zi_din_luna
    return job.at(ora)


def sigur(functie):
    """A task as the planner runs it: the database connection fresh before and after, and an
    error written to the log instead of stopping the planner (the other tasks go on)."""

    @functools.wraps(functie)
    def ruleaza(*args, **kwargs):
        close_old_connections()
        try:
            jurnal.debug("Task %s starts.", functie.__name__)
            # what it returns goes back to the planner: schedule.CancelJob takes the task off it
            return functie(*args, **kwargs)
        except Exception:
            jurnal.exception("The scheduled task %s failed this time; it runs again at its next time.", functie.__name__)
        finally:
            close_old_connections()

    return ruleaza


def planifica():
    """Puts every task on the planner, with its time from settings.py. Returns the planner."""
    from . import taskuri

    planificator.clear()
    s = settings
    # task 3.1: the accounts that never confirmed their email
    planificator.every(s.NECONFIRMATI_VERIFICARE_MINUTE).minutes.do(sigur(taskuri.sterge_neconfirmati))
    # task 3.2: the newsletter
    saptamanal(s.NEWSLETTER_ZI, s.NEWSLETTER_ORA).do(sigur(taskuri.trimite_newsletter))
    # task 3.3, ours: every M minutes, and every Z2 at O2
    planificator.every(s.STOC_VERIFICARE_MINUTE).minutes.do(sigur(taskuri.alerta_stoc))
    saptamanal(s.CURATENIE_ZI, s.CURATENIE_ORA).do(sigur(taskuri.curatenie))
    # task 4: the visits' archive, with the new property of every()
    lunar(s.ARHIVA_ZI, s.ARHIVA_ORA, s.ARHIVA_LA_LUNI).do(sigur(taskuri.arhiveaza_accesari))
    # task 5: the accounts missing their important details, every day
    planificator.every().day.at(s.DATE_LIPSA_ORA).do(sigur(taskuri.marcheaza_date_lipsa))
    # lab 11, task 2: a rating request for each instrument bought and not rated yet, read from the
    # database by the planner's own thread, at its first look (not while the site is starting:
    # Django advises against queries then). The ones bought later are added by the post_save
    # signal, the same way (note.py).
    from . import note

    de_adaugat.put(note.programeaza_toate)
    return planificator


# Lab 11: tasks to add, from another thread. A page's request (a signal) doesn't touch the planner
# while its own thread may be running a task: it leaves the task here, and the planner's loop adds
# it before it looks for what's due. A Queue is safe to share between threads.
de_adaugat = queue.SimpleQueue()


def preia_de_adaugat():
    """Adds the tasks left in de_adaugat: each one is a function that puts its job on the planner."""
    while True:
        try:
            adauga = de_adaugat.get_nowait()
        except queue.Empty:
            return
        adauga()


def bucla(opreste=None):
    """Runs whatever task is due, then looks again a second later, until opreste is set."""
    while not (opreste and opreste.is_set()):
        preia_de_adaugat()
        planificator.run_pending()
        time.sleep(1)


def porneste():
    """The planner, in a daemon thread: it stops by itself when the server stops."""
    planifica()
    for job in planificator.get_jobs():
        jurnal.debug("Scheduled: %r", job)
    fir = threading.Thread(target=bucla, name="resonance-programare", daemon=True)
    fir.start()
    return fir
