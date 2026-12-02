"""python manage.py programare

Lab 9's scheduled tasks (programare.py, taskuri.py), on their own: the way they'd run next to a
real server. The development server already runs them in a thread (apps.py).

    python manage.py programare                    runs the planner until Ctrl+C
    python manage.py programare --lista            shows each task and when it runs next
    python manage.py programare --acum newsletter  runs one task right away (for the presentation)
"""
from django.core.management.base import BaseCommand, CommandError

from instruments import programare, taskuri

TASKURI = {
    "neconfirmati": taskuri.sterge_neconfirmati,
    "newsletter": taskuri.trimite_newsletter,
    "stoc": taskuri.alerta_stoc,
    "curatenie": taskuri.curatenie,
    "arhiva": taskuri.arhiveaza_accesari,
    "date-lipsa": taskuri.marcheaza_date_lipsa,
    "note": taskuri.cere_note_acum,  # lab 11: every rating request due, now
}


class Command(BaseCommand):
    help = "Runs lab 9's scheduled tasks, or one of them right away."

    def add_arguments(self, parser):
        parser.add_argument("--lista", action="store_true", help="Show the tasks and when each runs next.")
        parser.add_argument("--acum", choices=list(TASKURI), help="Run this task now, once.")

    def handle(self, *args, **options):
        if options["acum"]:
            rezultat = TASKURI[options["acum"]]()
            self.stdout.write(self.style.SUCCESS(f"{options['acum']}: done. Result: {rezultat!r}"))
            return
        planificator = programare.planifica()
        programare.preia_de_adaugat()  # lab 11: the rating requests, from the database
        for job in planificator.get_jobs():
            self.stdout.write(f"  {job!r}")
        if options["lista"]:
            return
        self.stdout.write("Running the scheduled tasks. Ctrl+C to stop.")
        try:
            programare.bucla()
        except KeyboardInterrupt:
            self.stdout.write("Stopped.")
        except Exception as eroare:
            raise CommandError(str(eroare)) from eroare
