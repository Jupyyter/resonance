"""The admin, /admin: the shop's tables, for its staff. Its texts are in both languages too, in the
one the site is in (docs/limbi.md): Django's own come translated, ours are in _(...).
"""
import csv
import json

from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as UserAdminDjango
from django.core.exceptions import PermissionDenied
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Count
from django.http import HttpResponse
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from . import monede
from .grupuri import e_moderator
from .models import (
    Accesare,
    Address,
    Brand,
    Category,
    Department,
    Distributor,
    Employee,
    Favorite,
    IncercareLogare,
    Instrument,
    InstrumentPicture,
    MessageType,
    Nota,
    Order,
    OrderItem,
    Profile,
    Promotie,
    Question,
    Recording,
    Review,
    Service,
    TrackingEvent,
    User,
    Vizualizare,
)
from .vocabular import cuvant

# The admin's own texts. The look (colours, logo) is in templates/admin/base_site.html and css/admin.css.
admin.site.site_title = _("Resonance back office")  # the browser tab
admin.site.site_header = _("Resonance back office")  # the header of every admin page
admin.site.index_title = _("Catalogue and workshop")  # the admin's main page
# "View site" opens the shop's home page. reverse_lazy: the URLs aren't loaded yet when this file runs.
admin.site.site_url = reverse_lazy("instruments:index")


class MesajeDinModel:
    """Shows the error messages written in models.py also in the admin's forms.

    A form checks "required" and the email/URL format itself, before the model gets a say,
    so without this its generic messages would win. A model's "blank" or "null" message
    becomes the form's "required" message.
    """

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        mesaje = dict(getattr(db_field, "_error_messages", None) or {})  # only the ones we wrote
        if formfield is not None and mesaje:
            for cheie in ("blank", "null"):
                if cheie in mesaje:
                    mesaje.setdefault("required", mesaje[cheie])
            formfield.error_messages.update(mesaje)
        return formfield


@admin.register(Category)
class CategoryAdmin(MesajeDinModel, admin.ModelAdmin):
    list_display = ["name", "name_ro", "swatch", "icon", "display_order", "instrument_count"]
    list_editable = ["display_order"]
    search_fields = ["name", "name_ro", "description", "description_ro"]
    search_help_text = _("Searches category names and descriptions. Part of a word is enough.")

    def get_queryset(self, request):
        # counts each category's instruments in the same query as the list
        return super().get_queryset(request).annotate(numar_instrumente=Count("instruments"))

    @admin.display(description=_("colour"))
    def swatch(self, obj):
        return format_html(
            '<span style="display:inline-block;width:1.1em;height:1.1em;border-radius:3px;'
            'vertical-align:middle;background:{}"></span> {}',
            obj.color,
            obj.color,
        )

    @admin.display(description=_("instruments"), ordering="numar_instrumente")
    def instrument_count(self, obj):
        return obj.numar_instrumente


@admin.register(Brand)
class BrandAdmin(MesajeDinModel, admin.ModelAdmin):
    # The form's fields in a different order from models.py (there: name, country, website, founded_year).
    fields = ["name", "founded_year", "country", "website"]
    list_display = ["name", "country", "founded_year", "website"]
    list_filter = ["country"]
    search_fields = ["name", "country"]
    search_help_text = _("Searches brand names and countries, like Fender or Japan.")


@admin.register(Distributor)
class DistributorAdmin(MesajeDinModel, admin.ModelAdmin):
    list_display = ["name", "email", "phone"]
    search_fields = ["name", "email"]
    search_help_text = _("Searches distributor names and email addresses.")


@admin.display(description=_("price"), ordering="price")
def pret_lei(obj):
    """The price in a list, in lei in both languages: the admin shows and changes the database's
    prices; the pages of the shop turn them into euro for the visitors in English (monede.py)."""
    return monede.scrie(obj.price, monede.LEI)


@admin.register(Service)
class ServiceAdmin(MesajeDinModel, admin.ModelAdmin):
    # The description moves to the end of the form, after the fields people change most often.
    fields = ["name", "name_ro", "price", "duration_days", "available", "description", "description_ro"]
    list_display = ["name", "name_ro", pret_lei, "duration_days", "available"]
    list_filter = ["available"]
    search_fields = ["name", "name_ro", "description", "description_ro"]
    search_help_text = _("Searches service names and descriptions, like setup or frets.")


class RecordingInline(MesajeDinModel, admin.TabularInline):
    """A weak entity is edited inside the entity it depends on: recordings on their instrument's page."""

    model = Recording
    extra = 1
    fields = ["number", "title", "title_ro", "audio_file", "duration_s", "sound"]


class InstrumentPictureInline(MesajeDinModel, admin.TabularInline):
    """The gallery's pictures are added on their instrument's page, after its main picture."""

    model = InstrumentPicture
    extra = 1
    fields = ["position", "image", "caption", "caption_ro"]


@admin.register(Instrument)
class InstrumentAdmin(MesajeDinModel, admin.ModelAdmin):
    list_display = ["name", "category_name", "brand", "brand_country", "condition", pret_lei, "stock_status", "date_added"]
    list_select_related = ["category", "brand"]  # one query with joins, instead of one more per row
    list_filter = ["category", "brand", "condition", "left_handed", "date_added"]
    search_fields = ["name", "description", "description_ro"]
    search_help_text = _("Searches instrument names and descriptions, like Stratocaster or maple.")
    ordering = ["-price"]  # the list starts with the most expensive; a column title still re-sorts it
    list_per_page = 5
    date_hierarchy = "date_added"
    filter_horizontal = ["services"]
    inlines = [InstrumentPictureInline, RecordingInline]
    fieldsets = [
        (None, {"fields": ["name", "description", "description_ro", "category", "brand"]}),
        (_("Price and stock"), {"fields": ["price", "stock", "condition", "distributor", "date_added"]}),
        (
            _("Details"),
            {
                # "collapse": a section that starts closed and opens on click; only optional fields here
                "classes": ["collapse"],
                "description": _("All optional. They fill the product page and the tag filters."),
                "fields": ["image", "tags", "materials", "weight_kg", "left_handed", "services"],
            },
        ),
        (
            _("3D model"),
            {
                "classes": ["collapse"],
                "description": _("Optional. A .glb file shows on the product page as a model people can turn and zoom."),
                "fields": ["model_3d", "model_3d_variant", "model_3d_credit"],
            },
        ),
    ]
    actions = ["export_csv", "export_json", "mark_sold_out"]

    @admin.display(description=_("category"), ordering="category__name")
    def category_name(self, obj):
        # bold, in the colour the category has in the database
        return format_html('<b style="color:{}">{}</b>', obj.category.color, obj.category.nume_local)

    @admin.display(description=_("brand country"), ordering="brand__country")
    def brand_country(self, obj):
        # a field of the brand, the "1" side of the one-to-many relationship
        return cuvant(obj.brand.country, "country")

    @admin.display(description=_("stock"), ordering="stock")
    def stock_status(self, obj):
        if obj.out_of_stock:
            return format_html('<b style="color:#9b2c2c">{}</b>', _("sold out"))
        if obj.limited_stock:
            return format_html('<b style="color:#8a5a12"><i>{}</i></b>', _("only %(numar)s left") % {"numar": obj.stock})
        return obj.stock

    @admin.action(description=_("Export the selected instruments as CSV"))
    def export_csv(self, request, queryset):
        raspuns = HttpResponse(content_type="text/csv; charset=utf-8")
        raspuns["Content-Disposition"] = f'attachment; filename="instruments-{timezone.localdate()}.csv"'
        raspuns.write("﻿")  # tells Excel the file is UTF-8
        scriitor = csv.writer(raspuns)
        scriitor.writerow(["id", "name", "category", "brand", "condition", "price", "stock", "tags"])
        for i in queryset.select_related("category", "brand"):
            scriitor.writerow([
                i.id, i.name, i.category.name, i.brand.name, i.get_condition_display(),
                i.price, i.stock, ", ".join(i.tags),
            ])
        return raspuns  # an action that returns a response sends it instead of reloading the list

    @admin.action(description=_("Export the selected instruments as JSON"))
    def export_json(self, request, queryset):
        randuri = list(
            queryset.values(
                "id", "name", "category__name", "brand__name", "condition", "price", "stock", "tags", "date_added"
            )
        )
        raspuns = HttpResponse(
            json.dumps(randuri, cls=DjangoJSONEncoder, ensure_ascii=False, indent=2),
            content_type="application/json; charset=utf-8",
        )
        raspuns["Content-Disposition"] = f'attachment; filename="instruments-{timezone.localdate()}.json"'
        return raspuns

    @admin.action(description=_("Mark the selected instruments as sold out"))
    def mark_sold_out(self, request, queryset):
        numar = queryset.update(stock=0)  # one UPDATE for all of them
        self.message_user(request, ngettext(
            "%(numar)s instrument marked as sold out.", "%(numar)s instruments marked as sold out.", numar,
        ) % {"numar": numar}, messages.SUCCESS)


@admin.register(Recording)
class RecordingAdmin(MesajeDinModel, admin.ModelAdmin):
    list_display = ["instrument", "number", "title", "title_ro", "sound", "duration_s"]
    list_display_links = ["title"]
    list_filter = ["sound"]
    search_fields = ["title", "title_ro", "instrument__name"]
    search_help_text = _("Searches recording titles and the names of their instruments.")
    autocomplete_fields = ["instrument"]


# ---------- Contact (lab 5) ----------


@admin.register(Department)
class DepartmentAdmin(MesajeDinModel, admin.ModelAdmin):
    list_display = ["name", "name_ro", "slug", "head"]
    search_fields = ["name", "name_ro", "slug"]
    search_help_text = _("Searches department names and their slugs (the name in the /mesaje addresses).")
    prepopulated_fields = {"slug": ["name"]}  # the slug is typed for you from the name
    autocomplete_fields = ["head"]


@admin.register(MessageType)
class MessageTypeAdmin(MesajeDinModel, admin.ModelAdmin):
    list_display = ["name", "name_ro", "code", "min_days", "culoare", "lista_departamente"]
    search_fields = ["name", "name_ro", "code"]
    search_help_text = _("Searches the names of the kinds of message and their codes.")
    list_filter = ["departments"]
    # the link table: tick which departments may receive this kind of message
    filter_horizontal = ["departments"]

    @admin.display(description=_("Colour"))
    def culoare(self, tip):
        return format_html(
            '<span style="display:inline-block;width:1em;height:1em;border-radius:50%;background:{};vertical-align:middle"></span> {}',
            tip.color, tip.color,
        )

    @admin.display(description=_("Departments"))
    def lista_departamente(self, tip):
        return ", ".join(d.nume_local for d in tip.departments.all())

    def get_queryset(self, request):
        # the departments of every row in one query, instead of one per row
        return super().get_queryset(request).prefetch_related("departments")


# ---------- Accounts, orders and what users write (lab 6) ----------


class ProfileInline(admin.StackedInline):
    """The profile, on the user's page: it's only a few optional details of the same person."""

    model = Profile
    can_delete = True
    extra = 0
    max_num = 1


class EmployeeInline(admin.StackedInline):
    model = Employee
    extra = 0
    max_num = 1
    fk_name = "user"


@admin.register(User)
class UserAdmin(MesajeDinModel, UserAdminDjango):
    """Django's own user admin (password hashing, permissions), plus the delivery details and what labs
    7 and 8 added. Adding a user asks for the username and password (and the contact details); the
    page that opens after saving has every field, these ones included (lab 8, task 2).

    Moderators (lab 8, task 4) see the users, and on a user's page can change only the names, the
    email and whether it's blocked; everything else is read-only for them. They can't change staff
    accounts, their own, or anyone's password: with an email they could change, that would let them
    take over an administrator's account."""

    list_display = ["username", "email", "first_name", "last_name", "email_confirmat", "blocare", "is_staff"]
    list_filter = ["is_staff", "is_active", "email_confirmat", "blocat", "groups", "county"]
    search_fields = ["username", "first_name", "last_name", "email", "city"]
    search_help_text = _("Searches usernames, names, emails and cities.")
    fieldsets = [
        *UserAdminDjango.fieldsets,
        (_("Delivery details"), {"fields": ["phone", "country", "county", "city", "street"]}),
        (_("Email and language (labs 7 and 11)"), {"fields": ["limba", "email_confirmat", "cod", "cod_generat_la", "primeste_oferte"]}),
        (_("Suspended or blocked (labs 7 and 8)"), {"fields": ["suspendat_pana_la", "blocat", "data_blocarii"]}),
    ]
    add_fieldsets = [
        *UserAdminDjango.add_fieldsets,
        (_("Contact and delivery"), {"fields": ["email", "first_name", "last_name", "phone", "country", "county", "city", "street"]}),
    ]
    readonly_fields = ["cod", "cod_generat_la", "data_blocarii"]
    inlines = [ProfileInline, EmployeeInline]

    # what a moderator sees on a user's page; of these, they may change only CAMPURI_MODERATOR
    FIELDSETS_MODERATOR = [
        (None, {"fields": ["username"]}),
        (_("Name and email"), {"fields": ["first_name", "last_name", "email"]}),
        (_("Blocked"), {"fields": ["blocat", "data_blocarii"]}),
        (_("The account"), {"fields": ["email_confirmat", "is_active", "is_staff", "last_login", "date_joined"]}),
    ]
    CAMPURI_MODERATOR = {"first_name", "last_name", "email"}

    @admin.display(description=_("blocked"), ordering="blocat")
    def blocare(self, utilizator):
        """Lab 8: the blocked ones' rows are grey in the list (css/admin.css finds this class)."""
        if not utilizator.blocat:
            return "—"
        data = timezone.localtime(utilizator.data_blocarii).strftime("%d.%m.%Y") if utilizator.data_blocarii else "?"
        return format_html('<span class="utilizator-blocat">{}</span>', _("since %(data)s") % {"data": data})

    def get_fieldsets(self, request, obj=None):
        if obj is not None and e_moderator(request.user):
            return self.FIELDSETS_MODERATOR
        return super().get_fieldsets(request, obj)

    def get_readonly_fields(self, request, obj=None):
        campuri = list(super().get_readonly_fields(request, obj))
        if e_moderator(request.user):
            editabile = set(self.CAMPURI_MODERATOR)
            if request.user.has_perm("instruments.blocheaza_utilizatori"):
                editabile.add("blocat")
            campuri += [c for titlu, fs in self.FIELDSETS_MODERATOR for c in fs["fields"] if c not in editabile and c not in campuri]
        return campuri

    def get_inlines(self, request, obj):
        return [] if e_moderator(request.user) else super().get_inlines(request, obj)

    def has_change_permission(self, request, obj=None):
        # a moderator changes only the customers' accounts: not staff, not their own
        if obj is not None and e_moderator(request.user) and (obj.is_staff or obj.is_superuser or obj.pk == request.user.pk):
            return False
        return super().has_change_permission(request, obj)

    def user_change_password(self, request, id, form_url=""):
        if e_moderator(request.user):
            raise PermissionDenied  # the site's 403 page
        return super().user_change_password(request, id, form_url)


@admin.register(Profile)
class ProfileAdmin(MesajeDinModel, admin.ModelAdmin):
    """The Profile table on its own, as well as on each user's page: it shows which users have a row
    at all (lab 6: none for a user who filled in none of these details)."""

    list_display = ["user", "level", "favorite_category", "date_of_birth"]
    list_filter = ["level", "favorite_category"]
    search_fields = ["user__username", "user__email"]
    search_help_text = _("Searches the usernames and emails of the profiles' users.")
    autocomplete_fields = ["user"]


@admin.register(Employee)
class EmployeeAdmin(MesajeDinModel, admin.ModelAdmin):
    list_display = ["__str__", "job_title", "department", "hired_on"]
    list_filter = ["department"]
    search_fields = ["user__first_name", "user__last_name", "user__username", "job_title"]
    search_help_text = _("Searches names, usernames and job titles.")
    autocomplete_fields = ["user"]


class OrderItemInline(admin.TabularInline):
    """The order's instruments, on the order's page: the link table's rows, with quantity and price."""

    model = OrderItem
    extra = 1
    autocomplete_fields = ["instrument"]


class TrackingEventInline(admin.TabularInline):
    """The steps the order has been through, written by livrare.py. Read-only: they happened."""

    model = TrackingEvent
    extra = 0
    can_delete = False
    fields = ["happened_at", "title", "place"]
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(MesajeDinModel, admin.ModelAdmin):
    list_display = ["numar", "client", "placed_at", "status", "by_courier", "payment_method", "total"]
    list_filter = ["status", "by_courier", "payment_method", "placed_at"]
    search_fields = ["numar", "email", "full_name", "user__username"]
    search_help_text = _("Searches the order's number, the email, the customer's name and the username.")
    autocomplete_fields = ["user"]
    inlines = [OrderItemInline, TrackingEventInline]
    # set by the site, never typed: the order's number and secret link, and its payment on Stripe
    readonly_fields = ["numar", "cod", "stripe_session", "stripe_payment", "refund_id"]

    def get_readonly_fields(self, request, obj=None):
        # the currency is chosen when an order is added by hand; later, its prices are already in it
        return [*self.readonly_fields, "moneda"] if obj else self.readonly_fields

    @admin.display(description=_("customer"), ordering="email")
    def client(self, comanda):
        return comanda.user or comanda.email or None  # None: a dash (a visitor's order from the lab version)

    @admin.display(description=_("Total"))
    def total(self, comanda):
        return comanda.total_scris()  # in the order's own currency

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("user").prefetch_related("items")


@admin.register(Address)
class AddressAdmin(MesajeDinModel, admin.ModelAdmin):
    list_display = ["label", "user", "city", "county", "is_default"]
    list_filter = ["county"]
    search_fields = ["user__username", "full_name", "city"]
    search_help_text = _("Searches usernames, recipients and cities.")
    autocomplete_fields = ["user"]


@admin.register(Review)
class ReviewAdmin(MesajeDinModel, admin.ModelAdmin):
    list_display = ["instrument", "user", "rating", "created_at"]
    list_filter = ["rating"]
    search_fields = ["instrument__name", "user__username", "text"]
    search_help_text = _("Searches instrument names, usernames and the reviews' text.")
    autocomplete_fields = ["user", "instrument"]


@admin.register(Favorite)
class FavoriteAdmin(MesajeDinModel, admin.ModelAdmin):
    list_display = ["instrument", "user", "added_at", "price_alert"]
    list_filter = ["price_alert"]
    search_fields = ["instrument__name", "user__username"]
    search_help_text = _("Searches instrument names and usernames.")
    autocomplete_fields = ["user", "instrument"]


@admin.register(Question)
class QuestionAdmin(MesajeDinModel, admin.ModelAdmin):
    list_display = ["instrument", "user", "asked_at", "answered"]
    list_filter = ["asked_at"]
    search_fields = ["instrument__name", "user__username", "text", "answer"]
    search_help_text = _("Searches instrument names, usernames, questions and answers.")
    autocomplete_fields = ["user", "instrument", "answered_by"]

    @admin.display(description=_("Answered"), boolean=True)
    def answered(self, intrebare):
        return bool(intrebare.answer)


# ---------- Lab 7 ----------


@admin.register(Vizualizare)
class VizualizareAdmin(admin.ModelAdmin):
    """The instruments each account looked at: its last settings.VIZUALIZARI_PASTRATE, no more."""

    list_display = ["utilizator", "instrument", "data"]
    list_filter = ["instrument__category"]
    search_fields = ["utilizator__username", "instrument__name"]
    search_help_text = _("Searches usernames and instrument names.")
    autocomplete_fields = ["utilizator", "instrument"]
    date_hierarchy = "data"


@admin.register(Promotie)
class PromotieAdmin(admin.ModelAdmin):
    """The promotions made on /promotii. Saving one here doesn't email it: only that page does."""

    list_display = ["nume", "subiect", "lista_categorii", "data_creare", "data_expirare", "vizualizari_minime", "trimise"]
    list_filter = ["categorii", "data_creare"]
    search_fields = ["nume", "subiect", "mesaj"]
    search_help_text = _("Searches names, subjects and messages.")
    readonly_fields = ["trimise"]
    filter_horizontal = ["categorii"]

    @admin.display(description=_("categories"))
    def lista_categorii(self, promotie):
        return ", ".join(c.nume_local for c in promotie.categorii.all())

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("categorii")


@admin.register(IncercareLogare)
class IncercareLogareAdmin(admin.ModelAdmin):
    """The failed logins of the last minutes (securitate.py). Read-only: they happened."""

    list_display = ["username", "ip", "data"]
    search_fields = ["username", "ip"]
    search_help_text = _("Searches usernames and IP addresses.")
    date_hierarchy = "data"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Nota)
class NotaAdmin(admin.ModelAdmin):
    """Lab 11, task 2: the ratings given from the monthly emails (views_note.py). Read-only: they're
    the customers' own."""

    list_display = ["instrument", "utilizator", "valoare", "data"]
    list_filter = ["valoare", "data"]
    search_fields = ["instrument__name", "utilizator__username"]
    search_help_text = _("Searches instrument names and usernames.")
    date_hierarchy = "data"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Accesare)
class AccesareAdmin(admin.ModelAdmin):
    """The visits (lab 9: in the database now). Read-only: they happened. The old ones leave this
    table once a month, into a zip (programare.py)."""

    list_display = ["id", "data", "url", "ip_client", "utilizator"]
    list_select_related = ["utilizator"]
    search_fields = ["url", "ip_client", "utilizator__username"]
    search_help_text = _("Searches the addresses, IP addresses and usernames.")
    date_hierarchy = "data"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
