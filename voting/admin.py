from django.contrib import admin
from .models import * 

# Register your models here.
admin.site.register(Voter)
admin.site.register(Position)
admin.site.register(Candidate)
admin.site.register(Votes)
admin.site.register(Election)
admin.site.register(ElectionSchedule)
admin.site.register(AuditLog)
