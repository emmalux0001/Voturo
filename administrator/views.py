from django.shortcuts import render, reverse, redirect
from voting.models import Voter, Position, Candidate, Votes, ElectionSchedule, AuditLog, Election
from account.models import CustomUser
from account.forms import CustomUserForm
from voting.forms import *
from django.contrib import messages
from django.http import JsonResponse, HttpResponse
from django.conf import settings
from django.db.models import Count
from django_renderpdf.views import PDFView
from django.utils import timezone
import csv
import json  # Not used


def get_client_ip(request):
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_audit(request, action, target, description):
    actor = request.user if request.user.is_authenticated else None
    AuditLog.objects.create(
        actor=actor,
        election=Election.current(),
        action=action,
        target=target,
        description=description,
        ip_address=get_client_ip(request),
    )




def find_n_winners(data, n):
    """Read More
    https://www.geeksforgeeks.org/python-program-to-find-n-largest-elements-from-a-list/
    """
    final_list = []
    candidate_data = data[:]
    # print("Candidate = ", str(candidate_data))
    for i in range(0, n):
        max1 = 0
        if len(candidate_data) == 0:
            continue
        this_winner = max(candidate_data, key=lambda x: x['votes'])
        # TODO: Check if None
        this = this_winner['name'] + \
            " with " + str(this_winner['votes']) + " votes"
        final_list.append(this)
        candidate_data.remove(this_winner)
    return ", &nbsp;".join(final_list)


class PrintView(PDFView):
    template_name = 'admin/print.html'
    prompt_download = True

    @property
    def download_name(self):
        return "VOTURO_Election_Report.pdf"

    def get_context_data(self, *args, **kwargs):

        election = Election.current()
        title = election.title or "VOTURO Election Report"

        try:
            with open(settings.ELECTION_TITLE_PATH, "r") as file:
                title = file.read().strip()
        except Exception:
            pass

        context = super().get_context_data(*args, **kwargs)

        position_data = {}

        total_votes = 0

        for position in Position.objects.filter(election=election).order_by("priority"):

            candidate_data = []

            winner = ""

            for candidate in Candidate.objects.filter(position=position):

                votes = Votes.objects.filter(election=election, candidate=candidate).count()

                total_votes += votes

                candidate_data.append({
                    "name": candidate.fullname,
                    "votes": votes
                })

            if len(candidate_data) < 1:

                winner = "No candidates for this position."

            else:

                if position.max_vote > 1:

                    winner = find_n_winners(candidate_data, position.max_vote)

                else:

                    winner = max(candidate_data, key=lambda x: x["votes"])

                    if winner["votes"] == 0:

                        winner = "No votes have been recorded."

                    else:

                        count = sum(
                            1
                            for d in candidate_data
                            if d.get("votes") == winner["votes"]
                        )

                        if count > 1:

                            winner = f"Tie between {count} candidates with {winner['votes']} votes"

                        else:

                            winner = "ELECTED: " + winner["name"]

            position_data[position.name] = {
                "candidate_data": candidate_data,
                "winner": winner,
                "max_vote": position.max_vote,
            }

        log_audit(self.request, "export", "Election Report", "Generated PDF election report")

        context["title"] = title
        context["positions"] = position_data

        # NEW INFORMATION FOR PDF

        context["generated_on"] = timezone.now()

        context["total_voters"] = Voter.objects.filter(election=election).count()

        context["total_votes"] = Votes.objects.filter(election=election).count()

        context["total_positions"] = Position.objects.filter(election=election).count()

        context["total_candidates"] = Candidate.objects.filter(position__election=election).count()

        return context



def dashboard(request):
    election = Election.current()
    positions = Position.objects.filter(election=election).order_by('priority')
    candidates = Candidate.objects.filter(position__election=election)
    voters = Voter.objects.filter(election=election)
    voted_voters = Voter.objects.filter(election=election, voted=True)

    chart_data = {}

    for position in positions:
        list_of_candidates = []
        votes_count = []

        for candidate in Candidate.objects.filter(position=position):
            list_of_candidates.append(candidate.fullname)
            votes_count.append(
                Votes.objects.filter(election=election, candidate=candidate).count()
            )

        chart_data[position] = {
            'candidates': list_of_candidates,
            'votes': votes_count,
            'pos_id': position.id
        }

    voters_count = voters.count()
    voted_count = voted_voters.count()

    # Election turnout percentage
    turnout = 0
    if voters_count > 0:
        turnout = round((voted_count / voters_count) * 100, 1)

    context = {
        "position_count": positions.count(),
        "candidate_count": candidates.count(),
        "voters_count": voters_count,
        "voted_voters_count": voted_count,
        "turnout": turnout,
        "positions": positions,
        "chart_data": chart_data,
        "current_election": election,
        "recent_activity": AuditLog.objects.select_related("actor").filter(election=election)[:8],
        "page_title": "Dashboard",
    }

    return render(request, "admin/home.html", context)


def voters(request):
    election = Election.current()
    voters = Voter.objects.filter(election=election)
    userForm = CustomUserForm(request.POST or None)
    voterForm = VoterForm(request.POST or None)
    context = {
        'form1': userForm,
        'form2': voterForm,
        'voters': voters,
        'page_title': 'Voters List'
    }
    if request.method == 'POST':
        if userForm.is_valid() and voterForm.is_valid():
            user = userForm.save(commit=False)
            voter = voterForm.save(commit=False)
            voter.admin = user
            voter.election = election
            user.save()
            voter.save()
            log_audit(request, "create", "Voter", f"Created voter {voter}")
            messages.success(request, "New voter created")
        else:
            messages.error(request, "Form validation failed")
    return render(request, "admin/voters.html", context)


def view_voter_by_id(request):
    voter_id = request.GET.get('id', None)
    voter = Voter.objects.filter(id=voter_id)
    context = {}
    if not voter.exists():
        context['code'] = 404
    else:
        context['code'] = 200
        voter = voter[0]
        context['first_name'] = voter.admin.first_name
        context['last_name'] = voter.admin.last_name
        context['phone'] = voter.phone
        context['id'] = voter.id
        context['email'] = voter.admin.email
    return JsonResponse(context)


def view_position_by_id(request):
    pos_id = request.GET.get('id', None)
    pos = Position.objects.filter(id=pos_id)
    context = {}
    if not pos.exists():
        context['code'] = 404
    else:
        context['code'] = 200
        pos = pos[0]
        context['name'] = pos.name
        context['max_vote'] = pos.max_vote
        context['id'] = pos.id
    return JsonResponse(context)


def updateVoter(request):
    if request.method != 'POST':
        messages.error(request, "Access Denied")
    try:
        instance = Voter.objects.get(id=request.POST.get('id'))
        user = CustomUserForm(request.POST or None, instance=instance.admin)
        voter = VoterForm(request.POST or None, instance=instance)
        user.save()
        voter.save()
        log_audit(request, "update", "Voter", f"Updated voter {instance}")
        messages.success(request, "Voter's bio updated")
    except:
        messages.error(request, "Access To This Resource Denied")

    return redirect(reverse('adminViewVoters'))


def deleteVoter(request):
    if request.method != 'POST':
        messages.error(request, "Access Denied")
    try:
        voter = Voter.objects.get(id=request.POST.get('id'))
        description = f"Deleted voter {voter}"
        admin = voter.admin
        admin.delete()
        log_audit(request, "delete", "Voter", description)
        messages.success(request, "Voter Has Been Deleted")
    except:
        messages.error(request, "Access To This Resource Denied")

    return redirect(reverse('adminViewVoters'))


def viewPositions(request):
    election = Election.current()
    positions = Position.objects.filter(election=election).order_by('-priority').all()
    form = PositionForm(request.POST or None)
    context = {
        'positions': positions,
        'form1': form,
        'page_title': "Positions"
    }
    if request.method == 'POST':
        if form.is_valid():
            form = form.save(commit=False)
            form.priority = positions.count() + 1  # Just in case it is empty.
            form.election = election
            form.save()
            log_audit(request, "create", "Position", f"Created position {form.name}")
            messages.success(request, "New Position Created")
        else:
            messages.error(request, "Form errors")
    return render(request, "admin/positions.html", context)


def updatePosition(request):
    if request.method != 'POST':
        messages.error(request, "Access Denied")
    try:
        instance = Position.objects.get(id=request.POST.get('id'))
        pos = PositionForm(request.POST or None, instance=instance)
        pos.save()
        log_audit(request, "update", "Position", f"Updated position {instance.name}")
        messages.success(request, "Position has been updated")
    except:
        messages.error(request, "Access To This Resource Denied")

    return redirect(reverse('viewPositions'))


def deletePosition(request):
    if request.method != 'POST':
        messages.error(request, "Access Denied")
    try:
        pos = Position.objects.get(id=request.POST.get('id'))
        description = f"Deleted position {pos.name}"
        pos.delete()
        log_audit(request, "delete", "Position", description)
        messages.success(request, "Position Has Been Deleted")
    except:
        messages.error(request, "Access To This Resource Denied")

    return redirect(reverse('viewPositions'))


def viewCandidates(request):
    election = Election.current()
    candidates = Candidate.objects.filter(position__election=election)
    form = CandidateForm(request.POST or None, request.FILES or None)
    form.fields['position'].queryset = Position.objects.filter(election=election).order_by('priority')
    context = {
        'candidates': candidates,
        'form1': form,
        'page_title': 'Candidates'
    }
    if request.method == 'POST':
        if form.is_valid():
            form = form.save()
            log_audit(request, "create", "Candidate", f"Created candidate {form.fullname}")
            messages.success(request, "New Candidate Created")
        else:
            messages.error(request, "Form errors")
    return render(request, "admin/candidates.html", context)


def updateCandidate(request):
    if request.method != 'POST':
        messages.error(request, "Access Denied")
    try:
        candidate_id = request.POST.get('id')
        candidate = Candidate.objects.get(id=candidate_id)
        form = CandidateForm(request.POST or None,
                             request.FILES or None, instance=candidate)
        form.fields['position'].queryset = Position.objects.filter(election=Election.current()).order_by('priority')
        if form.is_valid():
            form.save()
            log_audit(request, "update", "Candidate", f"Updated candidate {candidate.fullname}")
            messages.success(request, "Candidate Data Updated")
        else:
            messages.error(request, "Form has errors")
    except:
        messages.error(request, "Access To This Resource Denied")

    return redirect(reverse('viewCandidates'))


def deleteCandidate(request):
    if request.method != 'POST':
        messages.error(request, "Access Denied")
    try:
        candidate = Candidate.objects.get(id=request.POST.get('id'))
        description = f"Deleted candidate {candidate.fullname}"
        candidate.delete()
        log_audit(request, "delete", "Candidate", description)
        messages.success(request, "Candidate Has Been Deleted")
    except:
        messages.error(request, "Access To This Resource Denied")

    return redirect(reverse('viewCandidates'))


def view_candidate_by_id(request):
    candidate_id = request.GET.get('id', None)
    candidate = Candidate.objects.filter(id=candidate_id)
    context = {}
    if not candidate.exists():
        context['code'] = 404
    else:
        candidate = candidate[0]
        context['code'] = 200
        context['fullname'] = candidate.fullname
        previous = CandidateForm(instance=candidate)
        previous.fields['position'].queryset = Position.objects.filter(election=Election.current()).order_by('priority')
        context['form'] = str(previous.as_p())
    return JsonResponse(context)


def ballot_position(request):
    context = {
        'page_title': "Ballot Position"
    }
    return render(request, "admin/ballot_position.html", context)


def election_schedule(request):
    election = Election.current()
    schedule = ElectionSchedule.current()
    form = ElectionScheduleForm(request.POST or None, instance=schedule)

    if request.method == 'POST':
        if form.is_valid():
            form.save()
            log_audit(request, "schedule", "Election Schedule", "Updated election voting window")
            messages.success(request, "Election schedule has been updated")
            return redirect(reverse('election_schedule'))
        messages.error(request, "Please correct the schedule form errors")

    context = {
        'form': form,
        'election': election,
        'schedule': schedule,
        'page_title': "Election Schedule",
        'page_subtitle': "Control when voters can access and submit ballots.",
    }
    return render(request, "admin/election_schedule.html", context)


def election_settings(request):
    election = Election.current()
    form = ElectionForm(request.POST or None, instance=election)

    if request.method == 'POST':
        action = request.POST.get("action")
        if action == "publish":
            election.publish_results()
            log_audit(request, "update", "Election", f"Published results for {election.title}")
            messages.success(request, "Election results have been published")
            return redirect(reverse("election_settings"))
        if action == "unpublish":
            election.unpublish_results()
            log_audit(request, "update", "Election", f"Unpublished results for {election.title}")
            messages.success(request, "Election results have been unpublished")
            return redirect(reverse("election_settings"))
        if form.is_valid():
            form.save()
            log_audit(request, "update", "Election", f"Updated election settings for {election.title}")
            messages.success(request, "Election settings have been updated")
            return redirect(reverse("election_settings"))
        messages.error(request, "Please correct the election settings form errors")

    context = {
        "form": form,
        "election": election,
        "page_title": "Election Settings",
        "page_subtitle": "Manage the current election identity, phase, and result visibility.",
    }
    return render(request, "admin/election_settings.html", context)


def update_ballot_position(request, position_id, up_or_down):
    try:
        context = {
            'error': False
        }
        position = Position.objects.get(id=position_id)
        if up_or_down == 'up':
            priority = position.priority - 1
            if priority == 0:
                context['error'] = True
                output = "This position is already at the top"
            else:
                Position.objects.filter(election=position.election, priority=priority).update(
                    priority=(priority+1))
                position.priority = priority
                position.save()
                log_audit(request, "update", "Ballot Position", f"Moved {position.name} up")
                output = "Moved Up"
        else:
            priority = position.priority + 1
            if priority > Position.objects.filter(election=position.election).count():
                output = "This position is already at the bottom"
                context['error'] = True
            else:
                Position.objects.filter(election=position.election, priority=priority).update(
                    priority=(priority-1))
                position.priority = priority
                position.save()
                log_audit(request, "update", "Ballot Position", f"Moved {position.name} down")
                output = "Moved Down"
        context['message'] = output
    except Exception as e:
        context['message'] = e

    return JsonResponse(context)


def ballot_title(request):
    from urllib.parse import urlparse
    url = urlparse(request.META['HTTP_REFERER']).path
    from django.urls import resolve
    try:
        redirect_url = resolve(url)
        title = request.POST.get('title', 'No Name')
        file = open(settings.ELECTION_TITLE_PATH, 'w')
        file.write(title)
        file.close()
        log_audit(request, "update", "Election Title", f"Changed election title to {title}")
        messages.success(
            request, "Election title has been changed to " + str(title))
        return redirect(url)
    except Exception as e:
        messages.error(request, e)
        return redirect("/")


def viewVotes(request):
    election = Election.current()
    votes = Votes.objects.filter(election=election)
    context = {
        'votes': votes,
        'page_title': 'Votes'
    }
    return render(request, "admin/votes.html", context)


def export_votes_csv(request):
    election = Election.current()
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="VOTURO_votes_export.csv"'
    writer = csv.writer(response)
    writer.writerow(["Generated At", timezone.now().strftime("%Y-%m-%d %H:%M:%S %Z")])
    writer.writerow(["Election", election.title])
    writer.writerow([])
    writer.writerow(["Voter", "Candidate", "Position"])

    for vote in Votes.objects.filter(election=election).select_related("voter", "candidate", "position", "voter__admin"):
        writer.writerow([str(vote.voter), str(vote.candidate), str(vote.position)])

    log_audit(request, "export", "Votes", "Exported votes as CSV")
    return response


def resetVote(request):
    election = Election.current()
    vote_count = Votes.objects.filter(election=election).count()
    Votes.objects.filter(election=election).delete()
    Voter.objects.filter(election=election).update(voted=False, verified=False, otp=None)
    log_audit(request, "reset", "Votes", f"Reset {vote_count} votes and cleared voter verification state")
    messages.success(request, "All votes has been reset")
    return redirect(reverse('viewVotes'))


def audit_logs(request):
    logs = AuditLog.objects.select_related("actor").filter(election=Election.current())[:200]
    context = {
        "logs": logs,
        "page_title": "Audit Logs",
        "page_subtitle": "Review important system and election activity.",
    }
    return render(request, "admin/audit_logs.html", context)



