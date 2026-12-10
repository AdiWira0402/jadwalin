from django.conf import settings


def aplikasi(request):
    menu, notif = [], 0
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and hasattr(user, "daftar_menu"):
        menu = [m.item for m in user.daftar_menu()]
        notif = user.notifikasi.filter(dibaca=False).count()
    return {"APP_NAME": settings.APP_NAME, "APP_VERSION": settings.APP_VERSION, "menu_utama": menu,
            "jumlah_notif": notif}
