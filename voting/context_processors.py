from django.conf import settings
from .models import Election


def ElectionTitle(request):
    context = {}
    election = Election.current()
    title = election.title or "No Title Yet"
    try:
        file = open(settings.ELECTION_TITLE_PATH, 'r')
        file_title = file.read().strip()
        if file_title:
            title = file_title
    except:
        pass
    context['CURRENT_ELECTION'] = election
    context['TITLE'] = title
    return context
