from django import template
from django.templatetags.static import static
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def ikon(nama, kelas=""):
    return format_html('<svg class="ikon {}" aria-hidden="true"><use href="{}#{}"></use></svg>',
                       kelas, static("img/ikon.svg"), nama)


@register.filter
def get(d, key):
    try:
        return d.get(key)
    except AttributeError:
        return None


@register.simple_tag(takes_context=True)
def aktif(context, *url_names):
    match = getattr(context["request"], "resolver_match", None)
    if not match:
        return ""
    nama = f"{match.namespace}:{match.url_name}" if match.namespace else match.url_name
    return "aktif" if nama in url_names else ""


@register.filter
def menu_aktif(item, request):
    match = getattr(request, "resolver_match", None)
    if not match:
        return False
    nama = f"{match.namespace}:{match.url_name}"
    if nama == item.url_name:
        return True
    grup = {"master": "master:", "jadwal_tetap": "booking:jadwal_tetap", "riwayat": "booking:riwayat",
            "kelola_slot": "booking:slot", "konsultasi": "booking:konsultasi"}
    awalan = grup.get(item.kode)
    return bool(awalan and nama.startswith(awalan))
