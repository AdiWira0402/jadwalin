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


@register.filter
def md_ringan(teks):
    """Markdown sederhana untuk jawaban AI: **tebal**, *miring*, ### judul, --- garis.
    Teks di-escape dulu, jadi HTML dari AI tidak pernah dijalankan (aman dari XSS)."""
    import re

    from django.utils.html import escape
    from django.utils.safestring import mark_safe

    baris = []
    for b in escape(teks or "").splitlines():
        if b.strip() in ("---", "***"):
            baris.append('<hr class="garis-ai">')
            continue
        judul = re.match(r"^\s*#{1,6}\s+(.*)$", b)
        if judul:
            b = f"<b>{judul.group(1)}</b>"
        b = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", b)
        b = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", b)
        b = re.sub(r"^(\s*)[*-]\s+", r"\1• ", b)
        baris.append(b)
    return mark_safe("<br>".join(baris).replace('<br><hr class="garis-ai"><br>', '<hr class="garis-ai">'))
