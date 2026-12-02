"""Lab 9, task 2: the sitemap, /sitemap.xml, for search engines.

A sitemap lists the pages a search engine should know about, each with how often it changes and
how important it is next to the others. Django's sitemaps framework writes the XML; each class
below gives it one kind of page:

- PaginiStatice: the pages that are the same for everyone, logged in or not (no cart, no account);
- GenericSitemap, Django's ready-made class, for the models with their own pages: it only needs a
  QuerySet, and calls get_absolute_url() on each object (date_field gives <lastmod>):
  the instruments (/produse/<id>), the categories (/categorii/<name>), the brands (/branduri/<id>).
"""
from django.contrib.sitemaps import GenericSitemap, Sitemap
from django.urls import reverse

from .models import Brand, Category, Instrument


class PaginiStatice(Sitemap):
    """The pages whose address is fixed and whose content doesn't depend on who's logged in."""

    changefreq = "monthly"

    def items(self):
        # the names in urls.py; /produse first: it's the shop itself
        return ["produse", "index", "services", "despre", "istoric", "faq", "contact", "urmarire"]

    def location(self, nume):
        return reverse(f"instruments:{nume}")

    def priority(self, nume):
        """The shop's own pages matter most to a search engine."""
        return {"produse": 1.0, "index": 0.9}.get(nume, 0.5)


SITEMAPS = {
    "pagini": PaginiStatice,
    "instrumente": GenericSitemap(
        {"queryset": Instrument.objects.order_by("id"), "date_field": "date_added"},
        priority=0.8,
        changefreq="weekly",  # the price and the stock change
    ),
    "categorii": GenericSitemap(
        {"queryset": Category.objects.order_by("display_order", "name")},
        priority=0.7,
        changefreq="weekly",  # instruments come and go in each
    ),
    "branduri": GenericSitemap(
        {"queryset": Brand.objects.order_by("name")},
        priority=0.4,
        changefreq="monthly",
    ),
}
