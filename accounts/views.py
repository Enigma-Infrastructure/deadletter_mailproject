from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from .forms import PreferencesForm
from .models import ReputationEvent

def leaderboard(request):
    return render(request, 'leaderboard.html', {'leaders': ReputationEvent.leaderboard(limit=25)})

@never_cache
@require_http_methods(['GET', 'POST'])
def register(request):
    """The retired letters registration path, kept resolving (A1 in docs/auth-surface.md).

    One registration surface: anonymous visitors are redirected to allauth's
    ``/accounts/signup/``, signed-in visitors to their own status page -- which is exactly what
    this view already did with a signed-in reader. The URL and the name stay, so bookmarks, QR
    links and every template that reverses ``register`` keep resolving.

    What is lost by not rendering this view anymore (the QR ``?source=`` attribution, the
    view-level rate limit, the two visibility defaults, the copy this page used to show) is
    written down in ``docs/auth-surface.md`` section 4, decision A1, and the retired copy is
    kept verbatim in section 5.
    """
    if request.user.is_authenticated:
        return redirect('participant_status')
    return redirect('account_signup')

@never_cache
@login_required
@require_http_methods(['GET'])
def participant_status(request):
    request.user.refresh_from_db(fields=['participant_status'])
    my_requests = request.user.letter_requests_owned.select_related('recipient', 'destination_place').order_by('-created_at')[:20]
    my_letters = request.user.letters_written.select_related('recipient', 'destination_place', 'request').prefetch_related('instances', 'instances__stamps').order_by('-created_at')[:20]
    return render(
        request,
        'registration/participant_status.html',
        {
            'status': request.user.participant_status,
            'my_requests': my_requests,
            'my_letters': my_letters,
        },
    )

@never_cache
@login_required
@require_http_methods(['GET', 'POST'])
def preferences(request):
    if request.method == 'POST':
        from letters.ratelimit import check_rate_limit, rate_limit_response
        if not check_rate_limit(request, 'account_preferences', max_requests=20, window_seconds=60):
            return rate_limit_response(request=request)
    form = PreferencesForm(request.POST if request.method == 'POST' else None, instance=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        return redirect('account_preferences')
    return render(request, 'registration/preferences.html', {'form': form})
