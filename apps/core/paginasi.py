from django.core.paginator import Paginator


def halaman(request, qs, per_halaman=30):
    page = Paginator(qs, per_halaman).get_page(request.GET.get("hal"))
    params = request.GET.copy()
    params.pop("hal", None)
    page.query_tanpa_hal = params.urlencode()
    return page
